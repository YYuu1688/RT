"""业务接口对象层。"""

from interface.pc.auth_interface import AuthInterface
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)
from interface.pda.auth_interface import PdaAuthInterface
from interface.pda.position_interface import PdaInterface

__all__ = [
    "AuthInterface",
    "WhitelistInterface",
    "PdaAuthInterface",
    "PdaInterface",
]
