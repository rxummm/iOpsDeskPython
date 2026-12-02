"""HTML 白名单清洗测试：脚本去除、危险 URL / style 拦截、安全内容保留。"""

from app.core.htmlsanitizer import sanitize_html


class TestSanitizeHtml:
    def test_empty_input(self):
        assert sanitize_html("") == ""
        assert sanitize_html(None) == ""

    def test_plain_text_passthrough(self):
        assert "hello" in sanitize_html("hello world")

    def test_script_tag_is_removed(self):
        result = sanitize_html("<script>alert(1)</script>安全<p>ok</p>")
        assert "<script" not in result.lower()
        assert "ok" in result

    def test_event_handler_attr_removed(self):
        result = sanitize_html('<a href="https://x.com" onclick="evil()">link</a>')
        assert "onclick" not in result.lower()
        assert 'href="https://x.com"' in result

    def test_javascript_url_blocked(self):
        result = sanitize_html('<a href="javascript:alert(1)">bad</a>')
        assert "javascript:" not in result.lower()
        assert "href" not in result

    def test_unsafe_style_blocked(self):
        result = sanitize_html('<div style="background:url(http://evil/x.png)">hi</div>')
        assert "url(" not in result.lower()
        # style 属性被整体丢弃
        assert "style=" not in result.lower()

    def test_safe_style_kept(self):
        result = sanitize_html('<p style="color:red">hi</p>')
        assert "style=" in result.lower()

    def test_unknown_tag_stripped_keeping_text(self):
        result = sanitize_html("<bogus>text</bogus>")
        assert "text" in result
        assert "bogus" not in result.lower()

    def test_known_tags_kept(self):
        result = sanitize_html("<ul><li>a</li></ul><strong>b</strong>")
        assert "<ul>" in result
        assert "<li>a</li>" in result
        assert "<strong>b</strong>" in result

    def test_safe_url_kept(self):
        result = sanitize_html('<a href="/orders/1" title="t">link</a>')
        assert 'href="/orders/1"' in result

    def test_protocol_relative_url_blocked(self):
        # //evil.com 是协议相对地址，实际指向外站，旧实现用 startswith("/") 放行
        result = sanitize_html('<a href="//evil.com/x">x</a>')
        assert "evil.com" not in result
        assert "href" not in result

    def test_css_escape_in_style_blocked(self):
        # u\72l( 等价于 url(，必须整体丢弃 style
        result = sanitize_html('<div style="background:u\\72l(http://evil/x)">x</div>')
        assert "style=" not in result.lower()

    def test_malformed_input_escaped(self):
        result = sanitize_html("<a")
        assert isinstance(result, str)