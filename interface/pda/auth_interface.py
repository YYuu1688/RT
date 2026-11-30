from __future__ import annotations

from interface.base_interface import BaseInterface


class PdaAuthInterface(BaseInterface):
    """PDA 登录接口。路径常量归属 Interface 层，供 conftest 复用。"""

    EMP_LOGIN_API = "/auto/sso/login/empLogin"
