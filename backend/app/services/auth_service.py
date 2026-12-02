"""认证服务（对齐 AuthServiceImpl）。

分层：LOGIN_ATTEMPT 全局集中（4 台 LPAR 共用一份失败计数）；
用户目录 / 用户组 / 密码校验全部按「登录所选 LPAR」进行。
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import BusinessException, ErrorCode
from app.core.text import upper_or_empty
from app.db.as400_servers import get_as400_servers
from app.db.server_context import run_with as run_with_server
from app.repo.business import current_business_conn
from app.security.jwt import get_jwt_provider
from app.security.login_user import LoginUser
from app.services.access_evaluator import get_access_evaluator
from app.services.group_query import query_groups
from app.services.login_attempt_store import (
    delete_by_id,
    find_one,
    is_locked,
    record_failure,
)
from app.services.token_revocation import get_token_revocation_service
from app.services.token_version import get_token_version_service

logger = logging.getLogger(__name__)


@dataclass
class TokenVO:
    access_token: str
    refresh_token: str
    expires_in: int


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuthService:
    def __init__(self) -> None:
        self.servers = get_as400_servers()
        self.jwt_provider = get_jwt_provider()
        self.token_revocation = get_token_revocation_service()
        self.token_version = get_token_version_service()
        self.access_evaluator = get_access_evaluator()
        self.fake_mode = get_settings().fake_mode

    def login(self, username: str, password: str, server: Optional[str]) -> TokenVO:
        # 用户名统一大写后再参与「锁定查询 / 计数 / 密码校验」
        user = upper_or_empty(username)
        target = self.servers.normalize(server)
        now = _now_utc_naive()
        attempt = find_one(user)

        if attempt is not None and is_locked(attempt, now):
            # 锁定期内即使密码正确也拒绝，且与密码错误统一文案
            raise BusinessException(ErrorCode.LOGIN_FAILED)

        if not self._validate_signon(user, password, target):
            record_failure(user)
            raise BusinessException(ErrorCode.LOGIN_FAILED)

        if attempt is not None and attempt.id is not None:
            delete_by_id(attempt.id)
        # 登录机即当前机，后续切换只需重签 token 而不必重新输密码
        return self._with_server(target, lambda: self._build_tokens(user, target, target))

    def refresh(self, refresh_token: str) -> TokenVO:
        parsed = self.jwt_provider.parse_refresh_token(refresh_token)
        claims = parsed.user
        if self.token_revocation.is_revoked(parsed.jti):
            raise BusinessException(ErrorCode.UNAUTHORIZED)
        # 强制下线后，旧 refreshToken 也不能再换新令牌
        if not self.token_version.matches(claims.username, claims.token_version):
            raise BusinessException(ErrorCode.UNAUTHORIZED)
        server = self.servers.normalize(
            claims.server) if self.servers.contains(claims.server) else self.servers.get_default_server()
        login_server = (self.servers.normalize(claims.login_server)
                        if self.servers.contains(claims.login_server) else server)
        # 刷新时复检账号状态：禁用/删除后不能靠旧 refreshToken 续命
        if not self.exists_enabled(server, claims.username):
            raise BusinessException(ErrorCode.UNAUTHORIZED)
        # 轮换后旧 refreshToken 立即失效
        self.token_revocation.revoke_refresh(parsed.jti, parsed.expiration)
        return self._with_server(server, lambda: self._build_tokens(claims.username, server, login_server))

    def revoke_refresh(self, refresh_token: Optional[str]) -> None:
        if refresh_token is None or not refresh_token.strip():
            return
        try:
            parsed = self.jwt_provider.parse_refresh_token(refresh_token)
            self.token_revocation.revoke_refresh(parsed.jti, parsed.expiration)
        except Exception as exc:
            # 令牌已过期/被篡改时无需吊销，登出仍应成功
            logger.debug("登出时解析 refreshToken 失败，忽略: %s", exc)

    def reissue(self, username: str, server: str, login_server: Optional[str]) -> TokenVO:
        target = self.servers.normalize(server)
        login = self.servers.normalize(login_server) if self.servers.contains(login_server) else target
        return self._with_server(target, lambda: self._build_tokens(username, target, login))

    def exists_enabled(self, server: str, username: str) -> bool:
        user = upper_or_empty(username)
        if not user:
            return False
        target = self.servers.normalize(server)
        if self.fake_mode:
            # 模拟阶段也要校验「启用」状态（FAKE_USER.ENABLED，见 C14 迁移）
            return self._with_server(target, lambda: self._count_fake_user_enabled(user))
        # 真实 AS400：QSYS2.USER_INFO.STATUS
        return self._with_server(target, lambda: self._query_real_status(user))

    # 模拟阶段查询：FAKE_USER 表（ENABLED=1）
    def _count_fake_user_enabled(self, user: str):
        sql = (
            "SELECT COUNT(*) FROM FAKE_USER WHERE UPPER(USERNAME) = :username AND ENABLED = 1"
        )
        with current_business_conn() as conn:
            matched = conn.execute(text(sql), {"username": user}).scalar()
        return bool(matched and matched > 0)

    # 真实 AS400 状态查询
    def _query_real_status(self, user: str) -> bool:
        try:
            sql = (
                "SELECT STATUS FROM QSYS2.USER_INFO WHERE UPPER(AUTHORIZATION_NAME) = :username"
            )
            with current_business_conn() as conn:
                rows = conn.execute(text(sql), {"username": user}).fetchall()
            return bool(rows) and rows[0][0] is not None \
                and str(rows[0][0]).strip().upper() == "*ENABLED"
        except Exception as exc:
            logger.warning("查询用户 %s 状态失败: %s", user, exc)
            return False

    def _build_tokens(self, raw_username: str, server: str, login_server: str) -> TokenVO:
        user = upper_or_empty(raw_username)
        groups = query_groups(user)
        super_admin = self.access_evaluator.is_admin(user)
        login_user = LoginUser(user, groups, super_admin, server, login_server)
        # 新令牌带上当前版本：强制下线只递增控制库版本
        login_user.token_version = self.token_version.current(user)
        access, refresh, expires_in = self.jwt_provider.issue(login_user)
        return TokenVO(access_token=access, refresh_token=refresh, expires_in=expires_in)

    def _validate_signon(self, username: str, password: str, server: str) -> bool:
        if not username or not password:
            return False
        if self.fake_mode:
            # 模拟阶段：只查目标 LPAR 库的 FAKE_USER 表
            sql = (
                "SELECT COUNT(*) FROM FAKE_USER "
                "WHERE UPPER(USERNAME) = :username AND PASSWORD = :password AND ENABLED = 1"
            )
            matched = self._with_server(
                server,
                lambda: self._run_count(sql, {"username": username, "password": password}),
            )
            return bool(matched and matched > 0)
        # 真实 AS400 用 JTOpen validateSignon（当前阶段不实现）
        raise NotImplementedError("真实 AS400 登录校验尚未接入，请保持 fake-mode=true")

    def _run_count(self, sql: str, params: dict) -> int:
        with current_business_conn() as conn:
            return conn.execute(text(sql), params).scalar() or 0

    def _with_server(self, server: str, action):
        return run_with_server(server, action)


_auth_service: AuthService | None = None


def get_auth_service() -> AuthService:
    global _auth_service
    if _auth_service is None:
        _auth_service = AuthService()
    return _auth_service