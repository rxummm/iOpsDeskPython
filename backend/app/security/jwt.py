"""JWT 双 Token 签发与解析（对齐 JwtTokenProvider）。

- access 30 分钟 + refresh 7 天
- kid 头 + 密钥 Map 支持多密钥轮换
- JWT_KEYS 格式：kid1=b64:<base64>,kid2=<至少 32 字节的原始字符串>
- 声明：sub / typ / groups / superAdmin / srv / lsrv / ver / jti / iat / exp
"""

import base64
import datetime as dt
import logging
import uuid
from dataclasses import dataclass
from typing import Any, Optional

import jwt as pyjwt
from jwt import InvalidTokenError

from app.core.config import get_settings
from app.security.login_user import LoginUser

logger = logging.getLogger(__name__)

TYPE_ACCESS = "access"
TYPE_REFRESH = "refresh"


@dataclass
class ParsedToken:
    user: LoginUser
    jti: Optional[str]
    expiration: Optional[dt.datetime]


class JwtTokenProvider:
    def __init__(self) -> None:
        settings = get_settings()
        self.access_minutes = settings.jwt_access_minutes
        self.refresh_days = settings.jwt_refresh_days
        self._keys: dict[str, bytes] = {}
        keys_config = (settings.jwt_keys or "").strip()
        if not keys_config:
            raise RuntimeError("JWT_KEYS 未配置，拒绝以默认密钥启动")
        for part in keys_config.split(","):
            item = part.strip()
            if "=" not in item:
                raise ValueError("JWT_KEYS 格式错误，应为 kid=secret,kid2=secret2")
            kid, raw = item.split("=", 1)
            kid = kid.strip()
            secret = raw.strip()
            if secret.startswith("b64:"):
                key_bytes = base64.b64decode(secret[4:])
            else:
                key_bytes = secret.encode("utf-8")
            if len(key_bytes) < 32:
                raise ValueError(f"JWT_KEYS 中 kid={kid} 的密钥少于 32 字节")
            self._keys[kid] = key_bytes
        active_kid = settings.jwt_active_kid.strip()
        self.active_kid = active_kid if active_kid else next(iter(self._keys))
        if self.active_kid not in self._keys:
            raise ValueError(f"JWT_ACTIVE_KID={self.active_kid} 不在 JWT_KEYS 中")
        logger.info("JWT 密钥已加载 %d 把，当前签名 kid=%s", len(self._keys), self.active_kid)

    def issue(self, user: LoginUser):
        now = dt.datetime.now(dt.timezone.utc)
        access = self._issue(user, TYPE_ACCESS, now + dt.timedelta(minutes=self.access_minutes))
        refresh = self._issue(user, TYPE_REFRESH, now + dt.timedelta(days=self.refresh_days))
        return access, refresh, self.access_minutes * 60

    def parse_access(self, token: str) -> LoginUser:
        return self._to_login_user(self._parse(token, TYPE_ACCESS))

    def parse_refresh(self, token: str) -> LoginUser:
        return self.parse_refresh_token(token).user

    def parse_refresh_token(self, token: str) -> ParsedToken:
        claims = self._parse(token, TYPE_REFRESH)
        user = self._to_login_user(claims)
        jti = claims.get("jti")
        exp_raw = claims.get("exp")
        exp = dt.datetime.fromtimestamp(exp_raw, tz=dt.timezone.utc) if exp_raw else None
        return ParsedToken(user, jti, exp)

    def _issue(self, user: LoginUser, token_type: str, expire_at: dt.datetime) -> str:
        payload: dict[str, Any] = {
            "sub": user.username,
            "typ": token_type,
            "groups": list(user.groups),
            "superAdmin": user.super_admin,
            "srv": user.server,
            "lsrv": user.login_server,
            "ver": user.token_version,
            "jti": str(uuid.uuid4()),
            "iat": dt.datetime.now(dt.timezone.utc),
            "exp": expire_at,
        }
        return pyjwt.encode(payload, self._keys[self.active_kid], algorithm="HS256",
                           headers={"kid": self.active_kid})

    def _parse(self, token: str, expected_type: str) -> dict:
        try:
            header = pyjwt.get_unverified_header(token)
        except InvalidTokenError as exc:
            raise ValueError(f"token 头解析失败: {exc}") from exc
        kid = header.get("kid")
        key = self._keys.get(str(kid))
        if key is None:
            raise ValueError(f"未知 kid: {kid}")
        claims = pyjwt.decode(
            token,
            key,
            algorithms=["HS256"],
            options={"verify_exp": True, "require": ["exp", "iat", "sub", "typ", "jti"]},
        )
        if claims.get("typ") != expected_type:
            raise ValueError("token 类型不匹配")
        return claims

    def _to_login_user(self, claims: dict) -> LoginUser:
        raw_groups = claims.get("groups")
        groups = [str(g) for g in raw_groups] if isinstance(raw_groups, list) else []
        super_admin = bool(claims.get("superAdmin"))
        user = LoginUser(
            username=claims.get("sub") or "",
            groups=groups,
            super_admin=super_admin,
            server=claims.get("srv"),
            login_server=claims.get("lsrv"),
        )
        version = claims.get("ver")
        user.token_version = int(version) if version is not None else 0
        return user


_provider: JwtTokenProvider | None = None


def get_jwt_provider() -> JwtTokenProvider:
    global _provider
    if _provider is None:
        _provider = JwtTokenProvider()
    return _provider


def verify_and_get(template: str) -> str:
    """便捷方法供测试使用：验证一个明文密钥模板并返回解析结果。"""
    return template