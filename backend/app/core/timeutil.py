"""统一时间语义（A3）。

约定：数据库统一存 **naive UTC**；API 输出与入参统一按 `DISPLAY_TIMEZONE`
（默认 Asia/Shanghai）转换。这样：
- 用户看到的时间是本地时间（此前库里是 UTC、界面原样输出，相差 8 小时）；
- 审计时间范围、授权过期时间等入参也按同一时区解析回 UTC 再比较。

`DISPLAY_TIMEZONE=UTC` 可关闭转换（历史数据若是本地时间时使用）。
"""

import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

_FALLBACK_OFFSET_HOURS = 8
_PARSE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)


def utc_now_naive() -> datetime:
    """当前 UTC 时间（去掉 tzinfo），用于写库比较。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _display_tz():
    name = ""
    try:
        from app.core.config import get_settings

        name = (get_settings().display_timezone or "").strip()
    except Exception:  # 配置不可用时（纯函数单测）按 UTC 处理，行为与旧版一致
        return timezone.utc
    if not name or name.upper() == "UTC":
        return timezone.utc
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name)
    except Exception as exc:  # 缺少 tzdata / 名称非法时不能让请求 500
        logger.warning("DISPLAY_TIMEZONE=%s 无法解析，回退到 UTC+%d: %s",
                       name, _FALLBACK_OFFSET_HOURS, exc)
        return timezone(timedelta(hours=_FALLBACK_OFFSET_HOURS))


def to_display_naive(value: datetime | None) -> datetime | None:
    """naive UTC -> 展示时区的 naive 时间；None 原样返回。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(_display_tz()).replace(tzinfo=None)


def to_utc_naive(value: datetime | None) -> datetime | None:
    """展示时区的 naive 时间 -> naive UTC；None 原样返回。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=_display_tz())
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def parse_display_datetime(value: str | None) -> datetime | None:
    """解析用户输入的时间字符串（展示时区），返回 naive UTC。

    支持 `YYYY-MM-DDTHH:mm:ss` / 空格分隔 / 分钟级 / 仅日期；
    非法格式抛 ValueError（沿用旧行为）。
    """
    if not value or not value.strip():
        return None
    text = value.strip()
    for fmt in _PARSE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return to_utc_naive(parsed)
    raise ValueError(f"时间格式应为 ISO-8601，例如 2026-12-31T23:59:59，收到: {value}")
