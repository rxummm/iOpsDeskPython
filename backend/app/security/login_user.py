"""当前登录主体（对齐 LoginUser）。"""

from dataclasses import dataclass, field


@dataclass
class LoginUser:
    username: str
    groups: list = field(default_factory=list)
    super_admin: bool = False
    server: str | None = None
    login_server: str | None = None
    token_version: int = 0