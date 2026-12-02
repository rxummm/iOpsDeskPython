from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """对齐 Java 原版 iOpsDesk 的配置契约。

    环境变量名与 application.yml 保持一致，便于同一套 .env 直接迁移。
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "iOpsDesk Python Backend"
    app_host: str = "0.0.0.0"
    app_port: int = 8880
    debug: bool = False
    log_level: str = "info"
    # 结构化日志落盘：非空时按 JSON 行写入该文件（滚动），控制台仍保持人读文本
    log_file: str = ""
    log_file_max_bytes: int = 10 * 1024 * 1024
    log_file_backup_count: int = 5

    # 模拟模式：true = 用 MySQL 伪造 4 台 AS400 服务器；false = 真实 AS400
    fake_mode: bool = True

    # 控制库方言（仅 MySQL 当前支持；db2 预留）
    control_db_type: str = "mysql"

    # MySQL 公共参数（控制库 + 4 台 LPAR 业务库共用同一 MySQL 实例）
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_username: str = "root"
    mysql_password: str = "root"
    mysql_control_database: str = "iopsdeskdb"
    mysql_params: str = ""

    # AS400 服务器逻辑配置
    as400_default_server: str = "US400CND"
    as400_servers: str = "US400CND,US400CNA,US400HK,US400HKD"
    # 仅 fake_mode 使用：逻辑 server 名 -> 本地 MySQL 库名
    as400_server_databases: str = (
        "US400CND=iopsdeskdb,US400CNA=iopsdesk_us400cna,"
        "US400HK=iopsdesk_us400hk,US400HKD=iopsdesk_us400hkd"
    )
    as400_server_hosts: str = ""
    as400_host: str = "localhost"

    # JWT
    jwt_keys: str = ""
    jwt_active_kid: str = ""
    jwt_access_minutes: int = 30
    jwt_refresh_days: int = 7

    # Cookie：HTTPS 环境自动 Secure；本地 HTTP 调试需显式设置 COOKIE_SECURE=false
    cookie_secure: bool = True

    # CORS：允许的可信来源；`:[*]` 表示任意端口（本地 Vite 调试用），后端会展开
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:[*],http://127.0.0.1:[*]"
    # 允许的请求方法与头；可显式收紧为如 "GET,POST,OPTIONS"，默认 `*` 全部放行
    cors_allowed_methods: str = "*"
    cors_allowed_headers: str = "*"

    # 登录 IP 限流
    login_rate_limit_client_ip_source: str = "remote-addr"
    login_rate_limit_trusted_proxies: str = ""
    login_rate_limit_max_attempts_per_ip: int = 60
    login_rate_limit_max_failures_per_ip: int = 10
    login_rate_limit_window_seconds: int = 60
    login_rate_limit_proxy_suspect_threshold: int = 10

    # 用户令牌版本本地缓存秒数（强制下线的跨节点生效延迟上限）
    auth_token_version_cache_seconds: int = 10

    # 权限申请被决断后的冷却天数：同 (user, menu) 在冷却期内禁止再次申请；0 表示不限制
    access_decision_cooldown_days: int = 7

    # 错误码文案热加载刷新周期（毫秒）
    error_code_refresh_ms: int = 60000

    # 权限过期清理周期（秒）；0 表示不启用后台清理
    grant_expire_cleanup_seconds: int = 3600

    # 展示时区：数据库统一存 UTC，API 输出与入参按该时区转换（A3）。置为 UTC 可关闭
    display_timezone: str = "Asia/Shanghai"

    # refreshToken 吊销记录清理周期（秒）；0 表示不启用
    revoked_token_cleanup_seconds: int = 86400

    # 订单导入/导出资源上限（M5）
    order_import_max_bytes: int = 5 * 1024 * 1024
    order_import_max_rows: int = 5000
    order_export_max_rows: int = 20000

    # 监控告警：评估周期（秒），0 表示不启用后台告警
    monitor_alert_check_seconds: int = 60
    # 超阈值告警接收人（逗号分隔 username；告警写入这些账号所在的每台 LPAR）
    # 留空时兜底投给各 LPAR 的管理员账号
    monitor_alert_receivers: str = ""
    # 同指标冷却时长（秒）：冷却期内同一 (server, 指标) 不重复告警
    monitor_alert_cooldown_seconds: int = 1800
    # 阈值
    monitor_cpu_threshold: int = 90
    monitor_mem_threshold: int = 90
    monitor_disk_threshold: int = 90
    monitor_queue_threshold: int = 5000
    monitor_job_duration_minutes: int = 120

    @model_validator(mode="after")
    def validate_jwt_keys(self):
        """JWT 启动校验：密钥池禁止为空、活动 kid 必须在池中，避免启动后全部 500。"""
        kids = [part.split("=", 1)[0].strip() for part in (self.jwt_keys or "").split(",") if "=" in part]
        if not kids:
            raise ValueError("JWT_KEYS 为空：必须配置至少一个 'kid=密钥' 项")
        if self.jwt_active_kid not in kids:
            raise ValueError(
                f"JWT_ACTIVE_KID={self.jwt_active_kid!r} 不在 JWT_KEYS 中，可用: {kids}"
            )
        return self

    def cors_origin_list(self) -> list[str]:
        """将 CORS 配置拆分为精确 Origin 列表，`:[*]` 展开为常见本地调试端口。

        allow_credentials=True 时 Starlette 禁止裸 `*`，因此把通配端口显式展开。
        """
        expanded: list[str] = []
        for raw in (self.cors_allowed_origins or "").split(","):
            origin = raw.strip()
            if not origin:
                continue
            if origin.endswith(":[*]"):
                base = origin[:-len(":[*]")]
                expanded.extend(f"{base}:{port}" for port in (5173, 5174, 3000, 8080))
            else:
                expanded.append(origin)
        return expanded

    def cors_method_list(self) -> list[str]:
        """CORS 允许方法，`*` 代表全放行（Starlette 对 allow_credentials 无碍）。"""
        value = (self.cors_allowed_methods or "").strip()
        if value in ("", "*"):
            return ["*"]
        return [method.strip().upper() for method in value.split(",") if method.strip()]

    def cors_header_list(self) -> list[str]:
        """CORS 允许头，`*` 代表全放行。"""
        value = (self.cors_allowed_headers or "").strip()
        if value in ("", "*"):
            return ["*"]
        return [header.strip() for header in value.split(",") if header.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()