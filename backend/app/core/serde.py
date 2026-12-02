"""序列化辅助：时间 / 数值统一输出契约（对齐 Java 侧 LocalDateTime / BigDecimal）。

- datetime -> ISO-8601 字符串（YYYY-MM-DDTHH:mm:ss），与前端字典与展示对齐
- Decimal 序列化为 number（int/float）
"""

from datetime import date, datetime
from decimal import Decimal

from app.core.timeutil import to_display_naive


def fmt_datetime(value) -> str | None:
    """UTC 时间 -> 展示时区的 ISO-8601（秒级）；None/非法输入返回 None。

    数据库存 UTC，这里统一转成 DISPLAY_TIMEZONE（默认 Asia/Shanghai），
    避免界面直接展示 UTC 造成 8 小时偏移（A3）。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        display = to_display_naive(value)
        return display.strftime("%Y-%m-%dT%H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, str):
        value = value.strip()
        return value if value else None
    return str(value)


def fmt_number(value):
    """BigDecimal -> number：整数给 int，小数给 float，None 保留。"""
    if value is None:
        return None
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    try:
        parsed = Decimal(str(value))
        if parsed == parsed.to_integral_value():
            return int(parsed)
        return float(parsed)
    except Exception:
        return value


def fmt_flag(value) -> bool:
    """数据库 tinyint/bool 字段 -> bool。"""
    if value is None:
        return False
    try:
        return bool(int(value))
    except Exception:
        return bool(value)