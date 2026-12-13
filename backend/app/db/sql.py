"""SQL 文本与参数占位符（`:name` 写法，编译时换成 pyodbc 的 `?`）。

项目里的 SQL 一律写成 `:name` 命名参数；执行前由 `app.db.db2` 统一换成
ODBC 的 `?`。这样仓库层、服务层的 SQL 不必关心驱动差异，也不需要 ORM。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_NAME = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)")

# Db2 for i 的分页子句里不放参数标记：直接把已校验的整数写进 SQL
_PAGING = re.compile(
    r"(FETCH (?:FIRST|NEXT) |OFFSET ):[A-Za-z_][A-Za-z0-9_]*( ROWS)", re.IGNORECASE
)
_PAGING_MAX = 1_000_000


@dataclass(frozen=True)
class BindParam:
    name: str
    expanding: bool = False


def bindparam(name: str, expanding: bool = False) -> BindParam:
    return BindParam(name=name, expanding=expanding)


@dataclass(frozen=True)
class Sql:
    """一段带命名参数的 SQL。不可变，可安全在多次执行间复用。"""

    statement: str
    binds: tuple[BindParam, ...] = field(default=())

    def bindparams(self, *binds: BindParam) -> "Sql":
        return Sql(self.statement, tuple(binds))


def text(statement: str) -> Sql:
    return Sql(statement)


def compile_sql(sql: Sql | str, params: dict | None) -> tuple[str, tuple]:
    """`SELECT ... WHERE A = :a AND B IN :ids` -> `... ? ... ? , ?` 与取值顺序。"""
    statement = sql.statement if isinstance(sql, Sql) else str(sql)
    values = params or {}

    def inline_paging(match: re.Match) -> str:
        name = _NAME.search(match.group(0)).group(1)
        if name not in values:
            raise KeyError(f"SQL 参数缺失: :{name}")
        number = int(values[name])
        if number < 0 or number > _PAGING_MAX:
            raise ValueError(f"分页参数 :{name} 超出范围: {number}")
        return f"{match.group(1)}{number}{match.group(2)}"

    statement = _PAGING.sub(inline_paging, statement)
    expanding = {
        bind.name for bind in (sql.binds if isinstance(sql, Sql) else ()) if bind.expanding
    }
    ordered: list = []

    def replace(match: re.Match) -> str:
        name = match.group(1)
        if name not in values:
            raise KeyError(f"SQL 参数缺失: :{name}")
        value = values[name]
        if name in expanding:
            items = list(value or [])
            if not items:
                # DB2 不接受空 IN 列表；调用方本就该在空列表时跳过该条件
                raise ValueError(f"展开参数 :{name} 为空")
            ordered.extend(items)
            return ", ".join("?" for _ in items)
        ordered.append(value)
        return "?"

    return _NAME.sub(replace, statement), tuple(ordered)
