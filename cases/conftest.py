from __future__ import annotations

import base64
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pytest
from loguru import logger

from core.area_config import load_area_config
from core.assertion import ApiAssert
from core.auth import BearerLoginAuth
from core.config_loader import Config, load_config
from core.db_client import DBClient
from core.db_config import get_default_module, get_module_db_config, load_database_config
from core.logging import configure_logger
from core.request_client import RequestClient, RetryConfig
from core.utils import configure_entity_paths
from interface.pc.auth_interface import AuthInterface
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)
from interface.pc.wms.auth_interface import WmsAuthInterface
from interface.pc.wms.flygear_interface import FlygearInterface, JOB_NAME_BY_ID
from interface.pda.position_interface import PdaInterface

SUPER_ADMIN_USERNAME_ENV = "SUPER_ADMIN_USERNAME"
SUPER_ADMIN_PASSWORD_ENV = "SUPER_ADMIN_PASSWORD"


def pytest_configure(config: pytest.Config) -> None:
    project_config = load_config()
    configure_logger(
        log_dir=project_config.get("logging.dir", "logs"),
        level=str(project_config.get("logging.level", "INFO")),
    )
    ApiAssert.configure(
        code_field=str(project_config.get("response.code_field", "code")),
        msg_field=str(project_config.get("response.msg_field", "msg")),
        success_codes=tuple(project_config.get("response.success_codes", [200]) or [200]),
        success_msgs=tuple(project_config.get("response.success_msgs", ["ok"]) or ["ok"]),
    )
    configure_entity_paths(project_config.get("response.list_paths", []) or [])
    _write_allure_environment(config, project_config)


def _write_allure_environment(pytest_config: pytest.Config, project_config: Config) -> None:
    allure_dir = pytest_config.getoption("allure_report_dir", default=None)
    if not allure_dir:
        return

    pc_module = str(project_config.get_env("pc.default_module", "") or "")
    pc_base_url = (
        project_config.get_env(f"pc.modules.{pc_module}.base_url", "")
        if pc_module
        else ""
    )

    environment_file = Path(allure_dir) / "environment.properties"
    environment_file.parent.mkdir(parents=True, exist_ok=True)
    environment_file.write_text(
        "\n".join(
            [
                f"env={project_config.current_env}",
                f"pc_module={pc_module}",
                f"pc_base_url={pc_base_url}",
                f"pda_base_url={project_config.get_env('pda.base_url', '')}",
                f"timeout={project_config.get_env('pc.timeout', 10)}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


@pytest.fixture(scope="session")
def project_config() -> Config:
    return load_config()


@pytest.fixture(scope="session")
def area_mapping() -> dict[str, str]:
    """全局区域映射：区域编码 -> 区域名称。"""
    return load_area_config()


def _create_db_client(module_name: str, db_config: dict[str, Any]) -> DBClient:
    """按模块创建并校验数据库连接。"""
    try:
        module_cfg = get_module_db_config(db_config, module_name)
    except KeyError:
        pytest.skip(f"未配置模块数据库：{module_name}，跳过数据库断言")

    host = str(module_cfg.get("host") or "").strip()
    user = str(module_cfg.get("user") or "").strip()
    database = str(module_cfg.get("database") or "").strip()
    if not host or not user or not database:
        pytest.skip(f"模块 {module_name} 未配置数据库连接，跳过数据库断言")

    client = DBClient(
        host=host,
        port=int(module_cfg.get("port", 3306) or 3306),
        user=user,
        password=str(module_cfg.get("password") or ""),
        database=database,
        charset=str(module_cfg.get("charset") or "utf8mb4"),
        connect_timeout=int(module_cfg.get("connect_timeout", 5) or 5),
    )
    try:
        client.ping()
    except Exception as exc:
        pytest.fail(f"模块 {module_name} 数据库连接失败：{exc}", pytrace=False)
    return client


@pytest.fixture(scope="session")
def module_db_client() -> Callable[[str], DBClient]:
    """按模块名获取数据库客户端：module_db_client("fresh_produce_supplier_quotation")。"""
    try:
        db_config = load_database_config()
    except FileNotFoundError:
        pytest.skip("未配置 config/databases.yaml，跳过数据库断言")

    cache: dict[str, DBClient] = {}

    def _get(module_name: str) -> DBClient:
        if module_name not in cache:
            cache[module_name] = _create_db_client(module_name, db_config)
        return cache[module_name]

    yield _get

    for client in cache.values():
        client.close()


@pytest.fixture(scope="session")
def db_client(module_db_client: Callable[[str], DBClient]) -> DBClient:
    """默认模块数据库客户端，模块取自 databases.yaml 的 default_module。"""
    try:
        db_config = load_database_config()
    except FileNotFoundError:
        pytest.skip("未配置 config/databases.yaml，跳过数据库断言")

    module_name = get_default_module(db_config)
    if not module_name:
        pytest.skip("databases.default_module 未配置")
    return module_db_client(module_name)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _module_config(project_config: Config, module: str) -> dict[str, Any]:
    value = project_config.get_env(module, {}) or {}
    if not isinstance(value, dict):
        pytest.fail(f"{module} 配置必须是对象", pytrace=False)
    return value


def _build_request_client(
    project_config: Config,
    *,
    base_url: str | None,
    headers: dict[str, str] | None = None,
    timeout: Any = None,
    verify_ssl: Any = None,
) -> RequestClient:
    retry_status_codes = set(project_config.get("retry.status_codes", []) or [])
    retry_config = RetryConfig(
        total=int(project_config.get("retry.total", 2) or 2),
        backoff_seconds=float(project_config.get("retry.backoff_seconds", 0.3) or 0.3),
        status_codes=retry_status_codes or {500, 502, 503, 504},
    )
    client = RequestClient(
        base_url=base_url or "",
        timeout=timeout if timeout is not None else project_config.get_env("timeout", 15, cast=float),
        retry_config=retry_config,
        failure_log_dir=project_config.get("logging.failure_dir", "logs/failures"),
        verify_ssl=_as_bool(verify_ssl if verify_ssl is not None else project_config.get_env("verify_ssl", True)),
    )
    if isinstance(headers, dict):
        client.update_default_headers({str(key): str(value) for key, value in headers.items()})
    return client


def _module_client(project_config: Config, module: str) -> RequestClient:
    module_cfg = _module_config(project_config, module)
    base_url = str(module_cfg.get("base_url") or "").strip()
    if not base_url:
        pytest.skip(f"未配置 {module}.base_url，跳过 {module} 用例")
    return _build_request_client(
        project_config,
        base_url=base_url,
        headers=module_cfg.get("headers") or {},
        timeout=module_cfg.get("timeout"),
        verify_ssl=module_cfg.get("verify_ssl"),
    )


def _login_url(login_cfg: dict[str, Any], default_base: str, default_path: str) -> str:
    login_path = str(login_cfg.get("path") or default_path or "").strip()
    login_base = str(login_cfg.get("base_url") or default_base or "").strip()
    if not login_path or not login_base:
        pytest.fail("登录配置缺少 base_url 或 path", pytrace=False)
    return urljoin(login_base.rstrip("/") + "/", login_path.lstrip("/"))


def _login(
    project_config: Config,
    client: RequestClient,
    login_cfg: dict[str, Any],
    *,
    default_base: str,
    default_path: str,
    payload: dict[str, Any] | None = None,
    require_token: bool = True,
) -> str:
    login_headers = login_cfg.get("headers") or {}
    auth = BearerLoginAuth(
        client.session,
        login_url=_login_url(login_cfg, default_base, default_path),
        payload=payload or login_cfg.get("payload") or None,
        headers=(
            {str(key): str(value) for key, value in login_headers.items()}
            if isinstance(login_headers, dict)
            else None
        ),
        params=login_cfg.get("query_params") or None,
        method=str(login_cfg.get("method", "POST")),
        content_type=str(login_cfg.get("content_type", "json")),
        token_keys=list(login_cfg.get("token_keys") or []) or None,
        token_paths=list(login_cfg.get("token_paths") or []) or None,
        cookie_name=str(login_cfg.get("cookie_name", "authorized-token")),
        timeout=client.timeout,
        verify_ssl=client.verify_ssl,
        code_field=str(
            login_cfg.get("code_field")
            or project_config.get("response.code_field", "code")
        ),
        success_codes=tuple(
            login_cfg.get("success_codes")
            or project_config.get("response.success_codes", [200])
            or [200]
        ),
        require_token=require_token,
    )
    return auth.login()


def _apply_auth_header(module_cfg: dict[str, Any], client: RequestClient, token: str) -> None:
    auth_cfg = module_cfg.get("auth") or {}
    header_name = str(auth_cfg.get("header_name", "Authorization"))
    value_prefix = str(auth_cfg.get("value_prefix", "Bearer "))
    client.set_default_header(header_name, f"{value_prefix}{token}")

    # 报价门户实际鉴权依赖 Cookie，不只是 Authorization 头
    cookie_name = str(auth_cfg.get("cookie_name", "") or "").strip()
    if cookie_name:
        client.session.cookies.set(cookie_name, token)


# ------------------------- PC 模块 -------------------------


def _pc_config(project_config: Config) -> dict[str, Any]:
    return _module_config(project_config, "pc")


def _pc_module_config(project_config: Config, module_name: str) -> dict[str, Any]:
    """读取 pc.modules.<module> 配置；模块名与目录名一致。"""
    pc_cfg = _pc_config(project_config)
    modules = pc_cfg.get("modules") or {}
    if not isinstance(modules, dict):
        pytest.fail("pc.modules 必须是对象", pytrace=False)

    module_cfg = modules.get(module_name)
    if not isinstance(module_cfg, dict):
        pytest.skip(f"未配置 pc.modules.{module_name}，跳过该模块用例")
    return module_cfg


def _build_pc_module_client(
    project_config: Config,
    module_name: str,
    token: str,
) -> RequestClient:
    """按模块 base_url 创建客户端，并注入 PC 公共鉴权。"""
    pc_cfg = _pc_config(project_config)
    module_cfg = _pc_module_config(project_config, module_name)
    base_url = str(module_cfg.get("base_url") or "").strip()
    if not base_url:
        pytest.skip(f"未配置 pc.modules.{module_name}.base_url")

    # 公共头 + 模块头，模块头覆盖公共头
    headers: dict[str, Any] = {}
    headers.update(pc_cfg.get("headers") or {})
    headers.update(module_cfg.get("headers") or {})

    client = _build_request_client(
        project_config,
        base_url=base_url,
        headers=headers,
        timeout=pc_cfg.get("timeout"),
        verify_ssl=pc_cfg.get("verify_ssl"),
    )
    _apply_auth_header(pc_cfg, client, token)
    return client


@pytest.fixture(scope="session")
def pc_login_client(project_config: Config) -> RequestClient:
    """PC 登录客户端：使用 SSO 独立域名，不带 Authorization。"""
    pc_cfg = _pc_config(project_config)
    login_cfg = pc_cfg.get("login") or {}
    login_base = str(login_cfg.get("base_url") or "")
    login_headers = login_cfg.get("headers") or pc_cfg.get("headers") or {}

    return _build_request_client(
        project_config,
        base_url=login_base,
        headers=login_headers,
        timeout=pc_cfg.get("timeout"),
        verify_ssl=pc_cfg.get("verify_ssl"),
    )


@pytest.fixture(scope="session")
def pc_token(project_config: Config, pc_login_client: RequestClient) -> str:
    """PC 端登录 token：调用 SSO 登录接口获取。"""
    pc_cfg = _pc_config(project_config)
    login_cfg = pc_cfg.get("login") or {}
    login_base = str(login_cfg.get("base_url") or "")

    token = _login(
        project_config,
        pc_login_client,
        login_cfg,
        default_base=login_base,
        default_path=AuthInterface.SSO_LOGIN_API,
    )
    logger.info("PC 登录成功")
    return token


@pytest.fixture(scope="session")
def pc_module_client(
    project_config: Config,
    pc_token: str,
) -> Callable[[str], RequestClient]:
    """按模块名获取客户端：pc_module_client("fresh_produce_supplier_quotation")。"""
    cache: dict[str, RequestClient] = {}

    def _get(module_name: str) -> RequestClient:
        if module_name not in cache:
            cache[module_name] = _build_pc_module_client(
                project_config,
                module_name,
                pc_token,
            )
        return cache[module_name]

    return _get


@pytest.fixture(scope="session")
def pc_client(project_config: Config, pc_token: str) -> RequestClient:
    """默认模块客户端，模块名取自 pc.default_module。"""
    pc_cfg = _pc_config(project_config)
    module_name = str(pc_cfg.get("default_module") or "").strip()
    if not module_name:
        pytest.skip("未配置 pc.default_module")
    return _build_pc_module_client(project_config, module_name, pc_token)


@pytest.fixture(scope="session")
def quote_whitelist_interface( # 已鉴权的 client
    project_config: Config,
    pc_module_client: Callable[[str], RequestClient],
) -> WhitelistInterface:
    """生鲜厂商报价系统 - 白名单接口对象。"""
    client = pc_module_client("fresh_produce_supplier_quotation")
    return WhitelistInterface(client, project_config)


@pytest.fixture(scope="session")
def quote_file_client(project_config: Config) -> RequestClient:
    """文件网关下载客户端：使用绝对 URL，不携带报价门户鉴权。"""
    pc_cfg = _pc_config(project_config)
    module_cfg = _pc_module_config(
        project_config,
        "fresh_produce_supplier_quotation",
    )
    module_headers = module_cfg.get("headers") or {}

    headers = {
        "Accept": "*/*",
        "User-Agent": str(module_headers.get("User-Agent") or ""),
        "Referer": str(module_headers.get("Referer") or ""),
    }
    return _build_request_client(
        project_config,
        base_url="",
        headers={key: value for key, value in headers.items() if value},
        timeout=pc_cfg.get("timeout"),
        verify_ssl=pc_cfg.get("verify_ssl"),
    )


@pytest.fixture(scope="session")
def api_client(pc_client: RequestClient) -> RequestClient:
    """兼容旧用例名：默认仍是 PC 客户端。"""
    return pc_client


# ------------------------- WMS 项目 -------------------------


def _wms_config(project_config: Config) -> dict[str, Any]:
    value = project_config.get_env("wms", {}) or {}
    if not isinstance(value, dict):
        pytest.fail("wms 配置必须是对象", pytrace=False)
    return value


@pytest.fixture(scope="session")
def wms_login_client(project_config: Config) -> RequestClient:
    """WMS 登录客户端：使用 WMS 域名，不带 Authorization。"""
    wms_cfg = _wms_config(project_config)
    login_cfg = wms_cfg.get("login") or {}
    base_url = str(
        login_cfg.get("base_url") or wms_cfg.get("base_url") or ""
    ).strip()
    if not base_url:
        pytest.skip("未配置 wms.base_url")
    headers = login_cfg.get("headers") or wms_cfg.get("headers") or {}
    return _build_request_client(
        project_config,
        base_url=base_url,
        headers=headers,
        timeout=wms_cfg.get("timeout"),
        verify_ssl=wms_cfg.get("verify_ssl"),
    )


@pytest.fixture(scope="session")
def wms_token(project_config: Config, wms_login_client: RequestClient) -> str:
    """WMS 登录 token：调用 /api/v1/sso/login/web 获取。

    若配置了 wms.login.switch_dc_code 且 token 的 dcCode 不一致，
    则调用 /api/v1/sso/switch 切换到目标配送中心后使用新 accessToken。
    """
    wms_cfg = _wms_config(project_config)
    login_cfg = wms_cfg.get("login") or {}
    login_base = str(
        login_cfg.get("base_url") or wms_cfg.get("base_url") or ""
    )
    token = _login(
        project_config,
        wms_login_client,
        login_cfg,
        default_base=login_base,
        default_path="/api/v1/sso/login/web",
    )

    target_dc = str(login_cfg.get("switch_dc_code") or "").strip()
    if target_dc:
        current_dc = str(_wms_jwt_claims(token).get("dcCode") or "")
        if current_dc != target_dc:
            logger.info(
                "WMS 登录 dcCode={} 与目标 {} 不一致，切换配送中心",
                current_dc,
                target_dc,
            )
            auth_interface = WmsAuthInterface(
                wms_login_client,
                project_config,
            )
            switch_response = auth_interface.switch_dc(target_dc, token)
            ApiAssert.status_code(switch_response, 200)
            ApiAssert.business_code(switch_response)
            ApiAssert.business_msg(switch_response)
            new_token = str(
                (switch_response.json().get("data") or {}).get("accessToken")
                or ""
            ).strip()
            assert new_token, "WMS 切换配送中心未返回新的 accessToken"
            new_dc = str(
                _wms_jwt_claims(new_token).get("dcCode") or ""
            )
            assert new_dc == target_dc, (
                f"WMS 切换配送中心失败：期望 {target_dc}，实际 {new_dc}"
            )
            token = new_token
    logger.info("WMS 登录成功")
    return token


@pytest.fixture(scope="session")
def wms_client(project_config: Config, wms_token: str) -> RequestClient:
    """WMS 业务客户端：已注入 Authorization: Bearer。"""
    wms_cfg = _wms_config(project_config)
    base_url = str(wms_cfg.get("base_url") or "").strip()
    if not base_url:
        pytest.skip("未配置 wms.base_url")
    headers = wms_cfg.get("headers") or {}
    client = _build_request_client(
        project_config,
        base_url=base_url,
        headers=headers,
        timeout=wms_cfg.get("timeout"),
        verify_ssl=wms_cfg.get("verify_ssl"),
    )
    _apply_auth_header(wms_cfg, client, wms_token)
    return client


@pytest.fixture
def wms_outbound_create_enabled(project_config: Config) -> None:
    """WMS 创建出库订单默认关闭，避免普通回归产生真实订单数据。"""
    if not _as_bool(
        project_config.get("write_api.wms_outbound_create.enabled", False)
    ):
        pytest.skip(
            "未启用 write_api.wms_outbound_create.enabled，跳过创建订单用例"
        )


def _wms_jwt_claims(token: str) -> dict[str, Any]:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        pytest.fail("WMS token 不是合法 JWT，无法解析 dcCode", pytrace=False)


@pytest.fixture(scope="session")
def wms_dc_code(wms_token: str) -> str:
    """从 WMS accessToken 解析 dcCode。"""
    claims = _wms_jwt_claims(wms_token)
    dc_code = claims.get("dcCode")
    if not dc_code:
        pytest.skip("WMS token 中没有 dcCode")
    return str(dc_code)


@pytest.fixture(scope="session")
def wms_dc_db_name(project_config: Config, wms_dc_code: str) -> str:
    """按 dcCode 查配送中心库名：8105 -> rt_e_wms_01，8106 -> rt_e_wms_02。"""
    mapping = project_config.get_env("wms.dc_db_mapping", {}) or {}
    db_name = mapping.get(wms_dc_code)
    if not db_name and wms_dc_code.isdigit():
        db_name = mapping.get(int(wms_dc_code))
    if not db_name:
        pytest.skip(f"未配置 dcCode={wms_dc_code} 对应的 WMS 配送中心库")
    return str(db_name)


@pytest.fixture(scope="session")
def wms_dc_db(module_db_client, wms_dc_db_name: str):
    """WMS 配送中心库客户端，按当前账号 dcCode 映射。"""
    return module_db_client(wms_dc_db_name)


@pytest.fixture(scope="session")
def wms_common_db(module_db_client):
    """WMS 公共库客户端，用于商品主数据校验。"""
    return module_db_client("rt_e_wms_common")


def _flygear_config(project_config: Config) -> dict[str, Any]:
    value = project_config.get_env("flygear", {}) or {}
    if not isinstance(value, dict):
        pytest.fail("flygear 配置必须是对象", pytrace=False)
    return value


@pytest.fixture(scope="session")
def flygear_client(project_config: Config) -> RequestClient:
    """调度平台客户端（FLY-GEAR）；Cookie 由同一个 Session 自动维护。"""
    flygear_cfg = _flygear_config(project_config)
    base_url = str(flygear_cfg.get("base_url") or "").strip()
    if not base_url:
        pytest.skip("未配置 flygear.base_url")
    return _build_request_client(
        project_config,
        base_url=base_url,
        headers=flygear_cfg.get("headers") or {},
        timeout=flygear_cfg.get("timeout"),
        verify_ssl=flygear_cfg.get("verify_ssl"),
    )


@pytest.fixture(scope="session")
def flygear_job_mapping(project_config: Config) -> dict[str, str]:
    """调度平台 Job 映射：job_id -> Job 名称（配置优先，代码维护值兜底）。"""
    flygear_cfg = _flygear_config(project_config)
    mapping = {
        str(job_id): str(name)
        for job_id, name in (flygear_cfg.get("jobs") or {}).items()
    }
    for job_id, name in JOB_NAME_BY_ID.items():
        mapping.setdefault(job_id, name)
    return mapping


@pytest.fixture(scope="session")
def flygear_stock_allocate_job(
    flygear_job_mapping: dict[str, str],
) -> dict[str, str]:
    """审核后推进订单流转的 Job：统配预占库存（15238）。"""
    target_name = "统配预占库存"
    for job_id, name in flygear_job_mapping.items():
        if name == target_name:
            return {"id": job_id, "name": name}
    pytest.fail(
        f"未维护调度平台 Job 映射：{target_name}",
        pytrace=False,
    )


@pytest.fixture
def flygear_interface(
    project_config: Config,
    flygear_client: RequestClient,
    wms_outbound_create_enabled,
) -> FlygearInterface:
    """调度平台接口对象：CAS 登录一次，后续触发 Job 复用登录态。

    依赖 wms_outbound_create_enabled，保证写流程关闭时不执行登录。
    """
    flygear_cfg = _flygear_config(project_config)
    login_cfg = flygear_cfg.get("login") or {}
    if not login_cfg.get("base_url") or not login_cfg.get("payload"):
        pytest.skip("未配置 flygear.login")
    interface = FlygearInterface(flygear_client, project_config)
    response = interface.login(login_cfg)
    assert response.status_code == 200, (
        f"调度平台登录失败：HTTP {response.status_code}"
    )
    expected_prefix = (
        str(flygear_cfg.get("base_url") or "").rstrip("/") + "/"
    )
    assert response.url.startswith(expected_prefix), (
        f"调度平台登录未跳转回业务页：{response.url}"
    )
    logger.info("Flygear 调度平台登录成功")
    return interface


# ------------------------- PDA 模块 -------------------------


@pytest.fixture(scope="session")
def pda_client(project_config: Config) -> RequestClient:
    """PDA 端客户端：独立域名，不注入 Authorization。"""
    return _module_client(project_config, "pda")


@pytest.fixture(scope="session")
def pda_interface(pda_client: RequestClient, project_config: Config) -> PdaInterface:
    """PDA 接口对象，用例直接注入，不用在 setup 里手工创建。"""
    return PdaInterface(pda_client, project_config)


@pytest.fixture(scope="session")
def pda_token(project_config: Config) -> str:
    """PDA 业务 token：直接读取配置，不调用登录接口。"""
    token = str(project_config.get_env("pda.token", "") or "").strip()
    if not token:
        pytest.fail("缺少 pda.token，请在 config/config.yaml 中配置", pytrace=False)

    logger.info("PDA 使用配置中的 token")
    return token


# ------------------------- PC 角色 -------------------------


@dataclass(frozen=True)
class RoleSession:
    """单个角色持有的 token 与独立请求客户端。"""

    token: str
    client: RequestClient


def _resolve_role_token(
    project_config: Config,
    pc_cfg: dict[str, Any],
    client: RequestClient,
    *,
    role_name: str,
    role_config: dict[str, Any],
) -> str:
    token = str(role_config.get("token", "") or "").strip()
    if token:
        logger.info("角色 {} 使用配置中的静态 token", role_name)
        return token

    login_cfg = pc_cfg.get("login") or {}
    login_base = str(login_cfg.get("base_url") or "")

    payload = role_config.get("payload")
    if isinstance(payload, dict) and payload:
        token = _login(
            project_config,
            client,
            login_cfg,
            default_base=login_base,
            default_path=AuthInterface.SSO_LOGIN_API,
            payload=payload,
        )
        logger.info("角色 {} 使用 payload 登录成功", role_name)
        return token

    username = str(role_config.get("username", "") or "").strip()
    password = str(role_config.get("password", "") or "").strip()
    if not username or not password:
        pytest.fail(
            f"角色 {role_name} 未配置 token、payload，也没有 username/password，无法获取登录态",
            pytrace=False,
        )
    token = _login(
        project_config,
        client,
        login_cfg,
        default_base=login_base,
        default_path=AuthInterface.SSO_LOGIN_API,
        payload={"username": username, "password": password},
    )
    logger.info("角色 {} 登录成功，账号：{}", role_name, username)
    return token


@pytest.fixture(scope="session")
def role_sessions(project_config: Config) -> dict[str, RoleSession]:
    """按 pc.roles 配置初始化所有角色。每个角色使用独立 Session。"""
    pc_cfg = _pc_config(project_config)
    roles = pc_cfg.get("roles") or {}
    if not isinstance(roles, dict):
        pytest.fail("pc.roles 必须是角色名到配置的映射", pytrace=False)

    module_name = str(pc_cfg.get("default_module") or "").strip()
    if not module_name:
        pytest.skip("未配置 pc.default_module，无法为角色创建业务客户端")

    login_cfg = pc_cfg.get("login") or {}
    login_base = str(login_cfg.get("base_url") or "")
    login_headers = login_cfg.get("headers") or pc_cfg.get("headers") or {}

    sessions: dict[str, RoleSession] = {}
    for role_name, role_config in roles.items():
        normalized_config = role_config or {}
        if not isinstance(normalized_config, dict):
            pytest.fail(f"pc.roles.{role_name} 必须是对象", pytrace=False)

        # 登录使用 SSO 客户端，业务请求使用默认模块的 base_url
        login_client = _build_request_client(
            project_config,
            base_url=login_base,
            headers=login_headers,
            timeout=pc_cfg.get("timeout"),
            verify_ssl=pc_cfg.get("verify_ssl"),
        )
        token = _resolve_role_token(
            project_config,
            pc_cfg,
            login_client,
            role_name=str(role_name),
            role_config=normalized_config,
        )
        client = _build_pc_module_client(project_config, module_name, token)
        sessions[str(role_name)] = RoleSession(token=token, client=client)
    return sessions


@pytest.fixture(scope="session")
def role_tokens(role_sessions: dict[str, RoleSession]) -> dict[str, str]:
    """全部角色的 token 字典：{角色名: token}。"""
    return {role_name: session.token for role_name, session in role_sessions.items()}


@pytest.fixture(scope="session")
def role_token(role_sessions: dict[str, RoleSession]) -> Callable[[str], str]:
    """按角色名取 token：role_token("admin")。"""

    def _get(role_name: str) -> str:
        if role_name not in role_sessions:
            available = "、".join(role_sessions.keys()) or "无"
            pytest.fail(f"未配置角色：{role_name}，当前可用：{available}", pytrace=False)
        return role_sessions[role_name].token

    return _get


@pytest.fixture(scope="session")
def role_client(role_sessions: dict[str, RoleSession]) -> Callable[[str], RequestClient]:
    """按角色名取独立客户端：role_client("admin")。"""

    def _get(role_name: str) -> RequestClient:
        if role_name not in role_sessions:
            available = "、".join(role_sessions.keys()) or "无"
            pytest.fail(f"未配置角色：{role_name}，当前可用：{available}", pytrace=False)
        return role_sessions[role_name].client

    return _get
