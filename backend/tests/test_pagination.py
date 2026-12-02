"""统一分页规则测试（L3）：默认值、边界归一与超限报错。"""

import pytest

from app.core.errors import BusinessException
from app.core.pagination import MAX_SIZE, page_result, paginate


class TestPaginate:
    def test_defaults(self):
        assert paginate(None, None) == (1, 20)

    def test_custom_default_size(self):
        assert paginate(0, 0, default_size=10) == (1, 10)

    def test_page_normalized(self):
        assert paginate(-5, 50) == (1, 50)
        assert paginate(3, 50) == (3, 50)

    def test_size_over_limit_rejected(self):
        with pytest.raises(BusinessException) as exc:
            paginate(1, MAX_SIZE + 1)
        assert exc.value.code == 1001

    def test_size_at_limit_allowed(self):
        assert paginate(1, MAX_SIZE) == (1, MAX_SIZE)


class TestPageResult:
    def test_envelope_shape(self):
        assert page_result([1, 2], 2, 1, 10) == {
            "code": 0,
            "message": "success",
            "data": {"records": [1, 2], "total": 2, "page": 1, "size": 10},
        }
