from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlencode

import requests

from interface.base_interface import BaseInterface

# 调度平台 Job 映射：job_id -> Job 业务名称。
# 15238（统配预占库存）：出库订单审核后触发，推进库存预占。
JOB_NAME_BY_ID: dict[str, str] = {
    "15238": "统配预占库存",
}


class FlygearInterface(BaseInterface):
    """统一调度平台（FLY-GEAR）接口：CAS 登录 + 手动触发 Job。"""

    LOGIN_PATH = "/login"
    TRIGGER_JOB_API = "/jobinfo/trigger"

    @staticmethod
    def job_name(job_id: str | int) -> str:
        """按 Job ID 返回维护的业务名称，未知 ID 返回空字符串。"""
        return JOB_NAME_BY_ID.get(str(job_id), "")

    @staticmethod
    def extract_execution(html: str) -> str:
        """从 CAS 登录页 HTML 中提取一次性 execution 隐藏字段。"""
        for tag in re.findall(
            r"<input\b[^>]*>",
            html,
            flags=re.IGNORECASE | re.DOTALL,
        ):
            if not re.search(
                r'name\s*=\s*["\']execution["\']',
                tag,
                flags=re.IGNORECASE,
            ):
                continue
            value = re.search(
                r'value\s*=\s*["\']([^"\']*)["\']',
                tag,
                flags=re.IGNORECASE,
            )
            if value and value.group(1).strip():
                return value.group(1).strip()
        raise ValueError("Flygear 登录页未找到 execution 隐藏字段")

    def login(
        self,
        login_cfg: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """CAS 表单登录。

        execution 与 JSESSIONID 都是会话级一次性数据：先 GET 登录页拿到
        隐藏字段 execution，再由同一个 Session 提交账号密码并跟随
        ticket 重定向，登录态 Cookie 会自动保存在 Session 中。
        """
        base_url = str(login_cfg.get("base_url") or "").rstrip("/")
        if not base_url:
            raise ValueError("flygear.login.base_url 未配置")
        path = str(login_cfg.get("path") or self.LOGIN_PATH)
        if not path.startswith("/"):
            path = f"/{path}"

        params: dict[str, str] = {}
        if login_cfg.get("locale"):
            params["locale"] = str(login_cfg["locale"])
        if login_cfg.get("service"):
            params["service"] = str(login_cfg["service"])
        login_url = f"{base_url}{path}"
        if params:
            login_url = f"{login_url}?{urlencode(params)}"

        page_headers = dict(headers or {})
        page_headers.setdefault(
            "Accept",
            "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        )
        page_response = self.request_api(
            "GET",
            login_url,
            headers=page_headers,
        )
        execution = self.extract_execution(page_response.text)

        fields = {
            str(key): "" if value is None else str(value)
            for key, value in (login_cfg.get("payload") or {}).items()
        }
        submit_payload = login_cfg.get("submit_payload") or {
            "_eventId": "submit",
            "submit": "登录",
        }
        fields.update(
            {
                str(key): "" if value is None else str(value)
                for key, value in submit_payload.items()
            }
        )
        fields["execution"] = execution

        form_headers = {
            **page_headers,
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": base_url,
            "Referer": login_url,
        }
        return self.request_api(
            "POST",
            login_url,
            raw_body=urlencode(fields),
            headers=form_headers,
        )

    def trigger_job(
        self,
        job_id: str | int,
        *,
        executor_param: str = "",
        address_list: str = "",
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """手动触发调度平台 Job；需要先登录并携带登录态 Cookie。"""
        base_url = str(
            self.config.get_env("flygear.base_url", "") or ""
        ).rstrip("/")
        trigger_headers = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": base_url,
            "Referer": f"{base_url}/jobinfo",
            "X-Requested-With": "XMLHttpRequest",
        }
        if headers:
            trigger_headers.update(headers)
        body = urlencode(
            {
                "id": str(job_id),
                "executorParam": executor_param,
                "addressList": address_list,
            }
        )
        return self.request_api(
            "POST",
            self.TRIGGER_JOB_API,
            raw_body=body,
            headers=trigger_headers,
        )
