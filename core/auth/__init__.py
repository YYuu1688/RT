"""可插拔鉴权能力。"""

from core.auth.base import AuthProvider
from core.auth.bearer_login import BearerLoginAuth

__all__ = ["AuthProvider", "BearerLoginAuth"]
