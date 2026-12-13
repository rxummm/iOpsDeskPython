"""当前登录主体（对齐 LoginUser）。

一个会话只属于一台 LPAR：server 就是登录时选定并校验口令的那台，
不再有「登录机 / 当前机」两个概念。
"""

from dataclasses import dataclass, field


@dataclass
class LoginUser:
    username: str
    groups: list = field(default_factory=list)
    super_admin: bool = False
    server: str | None = None
    token_version: int = 0
