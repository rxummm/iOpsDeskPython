"""HTML whitelist sanitizer"""

import html
from html.parser import HTMLParser

_ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s", "del", "ins",
    "ul", "ol", "li", "blockquote", "pre", "code", "hr",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "a", "img", "span", "div",
}
_AUTO_CLOSE = {"br", "hr", "img"}
_ATTR_URL = {"href", "src"}
_ATTR_TEXT = {"title", "alt", "target", "rel", "class"}
# style 允许保留但不能携带可加载外部资源的 CSS（url / @import 等）
_STYLE_BLOCK_TOKENS = ("url(", "expression(", "@import", "javascript:", "behavior:")

class _Parser(HTMLParser):
    def __init__(self, out):
        super().__init__(convert_charrefs=True)
        self.out = out
        self._open = []
        self._drop = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "embed", "form"}:
            self._drop += 1
            return
        if self._drop > 0:
            return
        if tag not in _ALLOWED_TAGS:
            return
        cleaned = _clean_attrs(attrs)
        if tag in _AUTO_CLOSE:
            self.out.append("<%s%s />" % (tag, cleaned))
            return
        self.out.append("<%s%s>" % (tag, cleaned))
        self._open.append(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "embed", "form"}:
            if self._drop > 0:
                self._drop -= 1
            return
        if self._drop > 0 or tag not in _ALLOWED_TAGS or tag in _AUTO_CLOSE:
            return
        if tag in self._open:
            i = self._open[::-1].index(tag)
            del self._open[len(self._open) - i - 1 :]
            self.out.append("</%s>" % tag)

    def handle_data(self, data):
        if self._drop > 0:
            return
        self.out.append(html.escape(data, quote=False))

def _clean_attrs(attrs):
    result = []
    for name, value in attrs:
        key = (name or "").lower()
        value = (value or "").strip()
        if not value or key.startswith("on"):
            continue
        if key in _ATTR_URL:
            if not _safe_url(value):
                continue
            result.append(' %s="%s"' % (key, html.escape(value, quote=True)))
        elif key == "style":
            _style = _safe_style(value)
            if not _style:
                continue
            result.append(' style="%s"' % html.escape(_style, quote=True))
        elif key in _ATTR_TEXT:
            result.append(' %s="%s"' % (key, html.escape(value, quote=True)))
    return "".join(result)

def _safe_url(value):
    lower = value.strip().lower().replace("\\t", "").replace("\n", "").replace("\r", "")
    # 协议相对地址 //evil.com 与 /\evil.com（浏览器会规范成 //）都指向外站，
    # 旧实现用 startswith("/") 直接放行，属于可被利用的跳转/钓鱼面（A4 加固）。
    if lower.startswith("//") or lower.startswith("/\\") or lower.startswith("\\\\"):
        return False
    return lower.startswith(("http:", "https:", "mailto:", "tel:")) or lower.startswith("/") or lower.startswith("#")

def _safe_style(value):
    """过滤 style 值中的危险 CSS 载荷：含 url()/@import/expression 或反斜杠转义一律丢弃。"""
    lower = value.strip().lower()
    # CSS 转义（如 `u\72l(` 等价于 `url(`）无法靠字面子串稳定识别，
    # 这里直接拒绝含反斜杠的 style，接受面损失极小、安全性明确。
    if "\\" in lower or any(token in lower for token in _STYLE_BLOCK_TOKENS):
        return ""
    return value.strip()

def sanitize_html(raw):
    if not raw:
        return ""
    out = []
    parser = _Parser(out)
    try:
        parser.feed(raw)
        parser.close()
        body = "".join(out)
    except Exception:
        return html.escape(raw, quote=False)
    return body.strip()