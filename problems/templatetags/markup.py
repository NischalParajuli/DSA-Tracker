"""Markdown with highlighted code blocks."""
from django import template
from django.utils.safestring import mark_safe
from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

register = template.Library()


def highlight_code(code, language, attrs):
    try:
        lexer = get_lexer_by_name(language or "text")
    except ClassNotFound:
        lexer = get_lexer_by_name("text")
    return highlight(code, lexer, HtmlFormatter(cssclass="highlight"))


# "html": False escapes any raw HTML, so the output is safe to mark as such.
# markdown-it also refuses javascript: and similar link addresses.
renderer = MarkdownIt(
    "commonmark",
    {"html": False, "breaks": True, "linkify": True, "highlight": highlight_code},
).enable(["linkify", "table"])


@register.filter
def markdown(text):
    return mark_safe(renderer.render(text or ""))
