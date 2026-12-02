"""登录接口的 IP 级限流（对齐 LoginRateLimiter）。

两档计数：每 IP 的请求次数（挡脚本洪泛）与每 IP 的失败次数（挡密码喷洒）。
失败档不惩罚成功登录，办公网 NAT 后多人同时登录不会互相挤占额度。
"""

import logging
import threading
import time
from typing import Optional

from starlette.requests import Request

from app.core.cache import CountAtCache
from app.core.config import get_settings
from app.core.errors import BusinessException, ErrorCode
from app.services.trusted_proxy import TrustedProxyMatcher, parse_trusted_proxies

logger = logging.getLogger(__name__)

SOURCE_REMOTE_ADDR = "remote-addr"
SOURCE_FORWARDED_HEADER = "forwarded-header"

_FORWARDED_FOR = "X-Forwarded-For"


class LoginRateLimiter:
    def __init__(self) -> None:
        settings = get_settings()
        self.max_attempts_per_ip = settings.login_rate_limit_max_attempts_per_ip
        self.max_failures_per_ip = settings.login_rate_limit_max_failures_per_ip
        self.window_seconds = settings.login_rate_limit_window_seconds
        source = (settings.login_rate_limit_client_ip_source or SOURCE_REMOTE_ADDR).strip().lower()
        if source not in (SOURCE_REMOTE_ADDR, SOURCE_FORWARDED_HEADER):
            raise ValueError("login-rate-limit.client-ip-source 只能是 remote-addr 或 forwarded-header")
        self.forwarded_header_mode = source == SOURCE_FORWARDED_HEADER
        self.trusted_proxies = parse_trusted_proxies(settings.login_rate_limit_trusted_proxies)
        if self.forwarded_header_mode and self.trusted_proxies.is_empty():
            raise ValueError(
                "登录限流配置不完整：client-ip-source=forwarded-header 时必须同时配置 "
                "trusted-proxies，否则任何客户端都能伪造 X-Forwarded-For 绕过限流。"
            )
        self.proxy_suspect_threshold = max(2, settings.login_rate_limit_proxy_suspect_threshold)
        self.attempts = CountAtCache(self.window_seconds)
        self.failures = CountAtCache(self.window_seconds)
        self.successes = CountAtCache(self.window_seconds)
        self._proxy_warned: dict[str, float] = {}
        self._warn_lock = threading.Lock()
        self._log_policy()

    def _log_policy(self) -> None:
        if self.forwarded_header_mode:
            logger.info("登录限流：客户端 IP 取 X-Forwarded-For 中第一个非可信地址，可信代理=%s",
                        self.trusted_proxies.describe())
        else:
            logger.warning("登录限流：按 TCP 来源地址计数，X-Forwarded-For 不信任。"
                           "如果部署在反向代理后面，所有人会共用代理 IP 的额度，"
                           "请改为 forwarded-header 并配置 trusted-proxies。")
        logger.info("登录限流阈值：每 IP %s 次/%ss，其中失败 %s 次/%ss",
                    self.max_attempts_per_ip, self.window_seconds,
                    self.max_failures_per_ip, self.window_seconds)

    def check(self, request: Request, username: Optional[str]) -> None:
        ip = self.client_ip(request)
        attempt_count = self.attempts.increment(ip)
        if attempt_count > self.max_attempts_per_ip:
            raise self._too_many("请求次数", ip, attempt_count, username)
        failed = self.failures.get(ip) or 0
        if failed >= self.max_failures_per_ip:
            raise self._too_many("失败次数", ip, failed, username)

    def record_failure(self, request: Request) -> None:
        ip = self.client_ip(request)
        count = self.failures.increment(ip)
        if count == self.max_failures_per_ip:
            logger.warning("同一 IP 登录失败达到 %s 次/%ss，后续请求将被限流 ip=%s",
                           count, self.window_seconds, ip)

    def record_success(self, request: Request) -> None:
        if self.forwarded_header_mode:
            return
        ip = self.client_ip(request)
        count = self.successes.increment(ip)
        if count >= self.proxy_suspect_threshold:
            self._warn_once(ip, "疑似反向代理部署：同一来源地址 %s 在 %ss 内已有 %s 次成功登录，"
                             "但 client-ip-source=remote-addr。请改为 forwarded-header 并配置 trusted-proxies。"
                             % (ip, self.window_seconds, count))

    def client_ip(self, request: Request) -> str:
        peer = request.client.host if request.client else ""
        if not self.forwarded_header_mode or not peer:
            return peer
        if not self.trusted_proxies.matches(peer):
            return peer
        header = request.headers.get(_FORWARDED_FOR)
        if not header:
            self._warn_once(peer, "可信代理 %s 转发的登录请求没有 X-Forwarded-For，"
                             "真实客户端 IP 无法区分，登录限流会退化为按代理 IP 计数。" % peer)
            return peer
        hops = [hop.strip() for hop in header.split(",")]
        for i in range(len(hops) - 1, -1, -1):
            hop = hops[i]
            if not hop:
                continue
            if not self.trusted_proxies.matches(hop):
                return hop
        return peer

    def _warn_once(self, key: str, message: str) -> None:
        now = time.monotonic()
        with self._warn_lock:
            last = self._proxy_warned.get(key, 0)
            if now - last < 3600:
                return
            self._proxy_warned[key] = now
        logger.error("%s", message)

    def _too_many(self, dimension: str, ip: str, count: int, username: Optional[str]):
        logger.warning("登录请求触发 IP 限流（%s）ip=%s count=%s window=%ss username=%s",
                       dimension, ip, count, self.window_seconds, username)
        return BusinessException(ErrorCode.TOO_MANY_REQUESTS)


_limiter: LoginRateLimiter | None = None


def get_login_rate_limiter() -> LoginRateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = LoginRateLimiter()
    return _limiter