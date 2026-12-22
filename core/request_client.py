from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urljoin

import requests
import urllib3
from loguru import logger

from core.allure_handler import attach_json, attach_text, step
from core.exceptions import ApiRequestError

SENSITIVE_HEADERS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-token",
    "xtoken",
    "x-test-login-auth",
}
SENSITIVE_BODY_FIELDS = {
    "x-token",
    "xtoken",
    "token",
    "session_token",
    "access_token",
    "refresh_token",
    "password",
    "pwd",  # PC SSO 登录密码
    "s",  # PC SSO 返回的会话 token（data.s）
    "secret",
    "client_secret",
}


@dataclass
class RetryConfig:
    """请求重试配置。"""

    total: int = 2
    backoff_seconds: float = 0.3
    status_codes: set[int] = field(default_factory=lambda: {500, 502, 503, 504})


class RequestClient:
    """统一请求客户端，负责协议细节、重试、日志和失败响应落盘。"""

    def __init__(
        self,
        *,
        base_url: str,
        session: requests.Session | None = None,
        timeout: float = 10.0,
        retry_config: RetryConfig | None = None,
        failure_log_dir: str | Path = "logs/failures",
        default_headers: dict[str, str] | None = None,
        verify_ssl: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/") + "/" if base_url else ""
        self.session = session or requests.Session()
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        if not verify_ssl:
            # 对应 curl 的 --insecure：跳过证书校验时关闭告警噪音。
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        self.retry_config = retry_config or RetryConfig()
        self.failure_log_dir = Path(failure_log_dir)
        self.default_headers = dict(default_headers or {})
        self.trace_log: list[dict[str, Any]] = []
        self.context: dict[str, Any] = {}

    def update_default_headers(self, headers: dict[str, str]) -> None:
        """更新所有请求默认携带的请求头。"""
        self.default_headers.update(headers)

    def set_default_header(self, name: str, value: str) -> None:
        """设置一个所有请求默认携带的请求头。"""
        self.default_headers[name] = value

    def get_default_header(self, name: str) -> str | None:
        """按 header 名称大小写不敏感地读取默认请求头。"""
        target = name.lower()
        for key, value in self.default_headers.items():
            if key.lower() == target:
                return value
        return None

    def request(
        self,
        method: str,
        path: str,
        *,
        payload: Any = None,
        params: Any = None,
        headers: dict[str, str] | None = None,
        raw_body: str | bytes | None = None,
        files: dict[str, Any] | None = None,
    ) -> requests.Response:
        """发送请求，并对网络异常和指定状态码做重试。

        raw_body 用于签名基于原始 body 字节的接口：传入后不再交给
        requests 用 json= 重新序列化，避免空格/顺序差异导致签名失效。
        files 用于 multipart 上传，Content-Type 由 requests 自动生成 boundary。
        """
        method_upper = method.upper()
        url = self._url_for(path)
        max_attempts = self.retry_config.total + 1
        last_exception: Exception | None = None

        if method_upper in {"GET", "DELETE"}:
            query_params = params if params is not None else payload
            json_payload = None
            data_payload = None
        else:
            query_params = params
            json_payload = None if raw_body is not None or files is not None else payload
            data_payload = raw_body

        for attempt in range(1, max_attempts + 1):
            request_headers = dict(self.default_headers)
            if headers:
                request_headers.update(headers)
            if files:
                # multipart 的 Content-Type 必须由 requests 生成 boundary，
                # 不能沿用模块公共的 application/json
                request_headers = {
                    key: value
                    for key, value in request_headers.items()
                    if key.lower() != "content-type"
                }

            request_kwargs = self._build_request_kwargs(
                headers=request_headers,
                params=query_params,
                json_payload=json_payload,
                data_payload=data_payload,
                files_payload=files,
            )
            trace_body = (
                self._files_trace(files)
                if files
                else (data_payload if data_payload is not None else json_payload)
            )
            trace = self._request_trace(
                method_upper,
                url,
                request_headers,
                query_params,
                trace_body,
                attempt,
            )
            logger.debug("请求详情：{}", trace)

            with step(f"{method_upper} {url} 第 {attempt} 次请求"):
                attach_json("请求信息", trace)
                try:
                    logger.info("请求 [{}] {}，第 {} 次", method_upper, url, attempt)
                    response = self.session.request(method_upper, url, **request_kwargs)
                except requests.RequestException as exc:
                    last_exception = exc
                    trace["异常"] = repr(exc)
                    self.trace_log.append(trace)
                    attach_text("请求异常", repr(exc))
                    logger.exception("请求异常 [{}] {}：{}", method_upper, url, exc)
                    if attempt < max_attempts:
                        self._sleep_before_retry(attempt)
                        continue
                    self._save_failure_trace(trace)
                    raise ApiRequestError(f"接口请求失败：{method_upper} {url}") from exc

                self._record_response(trace, response)
                response_snapshot = self._response_snapshot(response)
                attach_json("响应信息", response_snapshot)
                logger.debug("响应详情：{}", response_snapshot)
                logger.info("响应 [{}] {} -> {}", method_upper, url, response.status_code)

                if self._should_retry(response) and attempt < max_attempts:
                    logger.warning("接口返回 {}，命中重试策略", response.status_code)
                    self._sleep_before_retry(attempt)
                    continue

                if response.status_code >= 400:
                    self._save_failure_trace(trace)
                return response

        raise ApiRequestError(f"接口请求失败：{method_upper} {url}") from last_exception

    def get(
        self,
        path: str,
        *,
        payload: Any = None,
        params: Any = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        return self.request("GET", path, payload=payload, params=params, headers=headers)

    def post(
        self,
        path: str,
        *,
        payload: Any = None,
        params: Any = None,
        headers: dict[str, str] | None = None,
        raw_body: str | bytes | None = None,
        files: dict[str, Any] | None = None,
    ) -> requests.Response:
        return self.request(
            "POST",
            path,
            payload=payload,
            params=params,
            headers=headers,
            raw_body=raw_body,
            files=files,
        )

    def put(
        self,
        path: str,
        *,
        payload: Any = None,
        params: Any = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        return self.request("PUT", path, payload=payload, params=params, headers=headers)

    def patch(
        self,
        path: str,
        *,
        payload: Any = None,
        params: Any = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        return self.request("PATCH", path, payload=payload, params=params, headers=headers)

    def delete(
        self,
        path: str,
        *,
        payload: Any = None,
        params: Any = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        return self.request("DELETE", path, payload=payload, params=params, headers=headers)

    def _build_request_kwargs(
        self,
        *,
        headers: dict[str, str],
        params: Any,
        json_payload: Any,
        data_payload: Any = None,
        files_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        request_kwargs: dict[str, Any] = {
            "headers": headers,
            "params": params,
            "timeout": self.timeout,
            "verify": self.verify_ssl,
        }
        if files_payload:
            request_kwargs["files"] = files_payload
        elif data_payload is not None:
            # 原始 body 字节：签名类接口必须走这里，不能再交给 requests 序列化
            request_kwargs["data"] = data_payload
        elif json_payload is not None:
            request_kwargs["json"] = json_payload
        return request_kwargs

    @staticmethod
    def _files_trace(files: dict[str, Any]) -> list[dict[str, Any]]:
        """记录上传文件元信息，不把文件内容写进日志。"""
        details: list[dict[str, Any]] = []
        for field_name, value in files.items():
            if isinstance(value, tuple) and len(value) >= 2:
                filename = value[0]
                content = value[1]
                content_type = value[2] if len(value) > 2 else None
                size = len(content) if isinstance(content, (bytes, bytearray)) else None
                details.append(
                    {
                        "字段": field_name,
                        "文件名": filename,
                        "大小": size,
                        "Content-Type": content_type,
                    }
                )
            else:
                details.append({"字段": field_name, "值": "<file>"})
        return details

    def _url_for(self, path: str) -> str:
        if path.startswith(("http://", "https://")):
            return path
        return urljoin(self.base_url, path.lstrip("/"))

    def _request_trace(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        params: Any,
        body: Any,
        attempt: int,
    ) -> dict[str, Any]:
        return {
            "请求方法": method,
            "请求地址": url,
            "请求头": self._redact_headers(headers),
            "查询参数": params,
            "请求体": self._redact_body(body),
            "重试序号": attempt,
            "上下文": self.context.copy(),
        }

    def _record_response(self, trace: dict[str, Any], response: requests.Response) -> None:
        trace["响应状态码"] = response.status_code
        trace["响应耗时(ms)"] = int(response.elapsed.total_seconds() * 1000)
        trace["响应头"] = self._redact_headers(dict(response.headers))
        trace["响应体"] = self._safe_response_body(response)
        self.trace_log.append(trace)

    def _response_snapshot(self, response: requests.Response) -> dict[str, Any]:
        return {
            "状态码": response.status_code,
            "响应耗时(ms)": int(response.elapsed.total_seconds() * 1000),
            "响应头": self._redact_headers(dict(response.headers)),
            "响应体": self._safe_response_body(response),
            "上下文": self.context.copy(),
        }

    def _safe_response_body(self, response: requests.Response) -> Any:
        content_type = response.headers.get("Content-Type", "")
        lower_type = content_type.lower()

        if "json" in lower_type:
            try:
                return self._redact_body(response.json())
            except ValueError:
                return response.text

        if lower_type.startswith("text/") or "xml" in lower_type:
            return response.text

        # 二进制响应（如 xlsx）不记录正文，避免日志乱码和超大附件
        content = response.content
        return {
            "content_type": content_type,
            "content_length": len(content),
            "first_bytes": content[:8].hex(),
        }

    def _save_failure_trace(self, trace: dict[str, Any]) -> None:
        self.failure_log_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = self.failure_log_dir / f"response_{timestamp}.json"
        target.write_text(json.dumps(trace, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        logger.error("失败响应已保存：{}", target)

    def _should_retry(self, response: requests.Response) -> bool:
        return response.status_code in self.retry_config.status_codes

    def _sleep_before_retry(self, attempt: int) -> None:
        delay = self.retry_config.backoff_seconds * attempt
        if delay > 0:
            time.sleep(delay)

    def _redact_headers(self, headers: dict[str, str]) -> dict[str, str]:
        return {
            key: "***" if key.lower() in SENSITIVE_HEADERS else value
            for key, value in headers.items()
        }

    def _redact_body(self, body: Any) -> Any:
        # raw_body 是字符串/字节时，先解析成对象再脱敏，避免 token 明文进日志
        if isinstance(body, (bytes, bytearray)):
            body = body.decode("utf-8", errors="replace")
        if isinstance(body, str):
            try:
                parsed = json.loads(body)
            except ValueError:
                # 表单编码（application/x-www-form-urlencoded）按字段脱敏，
                # 避免密码等敏感字段以原文进入日志
                if "=" not in body:
                    return body
                pairs = parse_qsl(body, keep_blank_values=True)
                if not pairs:
                    return body
                return {
                    key: "***" if key.lower() in SENSITIVE_BODY_FIELDS else value
                    for key, value in pairs
                }
            if isinstance(parsed, str):
                return parsed
            return self._redact_body(parsed)

        if isinstance(body, dict):
            return {
                key: "***" if key.lower() in SENSITIVE_BODY_FIELDS else self._redact_body(value)
                for key, value in body.items()
            }
        if isinstance(body, list):
            return [self._redact_body(item) for item in body]
        return body
