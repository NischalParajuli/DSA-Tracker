"""Split Markdown material into book-like pages."""
import re

from django.utils.safestring import mark_safe
from markdown_it.token import Token

from .templatetags.markup import renderer

PAGE_SIZE = 1800  # Rough number of characters on one page.


def top_level_blocks(tokens):
    """Group the flat token list into whole paragraphs, lists, code blocks..."""
    block = []
    for token in tokens:
        block.append(token)
        if token.level == 0 and token.nesting <= 0:
            yield block
            block = []


def split_paragraph(block):
    """Break up a very long pasted paragraph between lines or sentences."""
    if block[0].type != "paragraph_open" or len(block[1].content) <= PAGE_SIZE:
        return [block]
    chunks = [""]
    for part in re.split(r"(?<=\n)|(?<=[.!?] )", block[1].content):
        if chunks[-1] and len(chunks[-1]) + len(part) > PAGE_SIZE:
            chunks.append("")
        chunks[-1] += part
    pieces = []
    for chunk in chunks:
        inline = Token("inline", "", 0, content=chunk.strip(), level=1)
        inline.children = renderer.parseInline(inline.content)[0].children
        pieces.append([block[0], inline, block[2]])
    return pieces


def paginate(text):
    """Return a list of {"title", "html"}.

    A new page starts at each # or ## heading, at a --- line, and when the
    current page is full. A code block is never cut in two.
    """
    env = {}
    pages = []
    page, size, title = [], 0, ""

    def turn():
        nonlocal page, size, title
        if page:
            html = renderer.renderer.render(page, renderer.options, env)
            pages.append({"title": title, "html": mark_safe(html)})
        page, size, title = [], 0, ""

    for whole in top_level_blocks(renderer.parse(text or "", env)):
        if whole[0].type == "hr":
            turn()
            continue
        for block in split_paragraph(whole):
            heading = block[0].type == "heading_open"
            length = sum(len(token.content) for token in block)
            after_heading = len(page) >= 3 and page[-3].type == "heading_open"
            if page and (heading and block[0].tag in ("h1", "h2")):
                turn()
            elif page and size + length > PAGE_SIZE and not after_heading:
                turn()
            if heading and not title:
                title = block[1].content
            page += block
            size += length
    turn()
    return pages
