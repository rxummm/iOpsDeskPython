from functools import lru_cache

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

    # CORS
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:[*],http://127.0.0.1:[*]"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 登录 IP 限流
    login_rate_limit_client_ip_source: str = "remote-addr"
    login_rate_limit_trusted_proxies: str = ""
    login_rate_limit_max_attempts_per_ip: int = 60
    login_rate_limit_max_failures_per_ip: int = 10
    login_rate_limit_window_seconds: int = 60
    login_rate_limit_proxy_suspect_threshold: int = 10

    # 用户令牌版本本地缓存秒数（强制下线的跨节点生效延迟上限）
    auth_token_version_cache_seconds: int = 10

    # 错误码文案热加载刷新周期（毫秒）
    error_code_refresh_ms: int = 60000


@lru_cache
def get_settings() -> Settings:
    return Settings()