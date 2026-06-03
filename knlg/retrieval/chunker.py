"""分块(DESIGN.md §6.2):按标题层级切分 + 标题路径拼接 + gist 块。

- 每篇先出一个 `summary` 级"概括块"(title + summary),供 gist 优先;
- 再按标题切成 `detail` 级小节块;过大的小节按段落再分。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .loader import Doc

MAX_CHARS = 1500          # 单块上限(约 ~400 token)
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass
class Chunk:
    id: str
    heading_path: str
    text: str             # 用于 FTS / 展示(含标题路径)
    body: str             # 小节正文
    level: str            # summary | detail
    index: int


def _sections(body: str):
    """按标题切成 [(heading_path, text)],heading_path 用 › 连接各级标题。"""
    lines = body.splitlines()
    stack: list[tuple[int, str]] = []     # (level, title)
    buf: list[str] = []
    cur_path = ""
    out = []

    def flush():
        text = "\n".join(buf).strip()
        if text:
            out.append((cur_path, text))

    for ln in lines:
        m = HEAD_RE.match(ln)
        if m:
            flush()
            buf.clear()
            level = len(m.group(1))
            title = m.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            cur_path = " › ".join(t for _, t in stack)
        else:
            buf.append(ln)
    flush()
    return out


def _split_big(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    parts, cur = [], ""
    for para in text.split("\n\n"):
        if cur and len(cur) + len(para) > MAX_CHARS:
            parts.append(cur.strip())
            cur = ""
        cur += para + "\n\n"
    if cur.strip():
        parts.append(cur.strip())
    return parts


def chunk_doc(doc: Doc) -> list[Chunk]:
    out: list[Chunk] = []
    base = doc.path
    # gist 块
    gist = doc.summary or doc.title
    out.append(Chunk(id=f"{base}#gist", heading_path=doc.title,
                     text=f"{doc.title}\n{gist}", body=gist, level="summary", index=0))
    # detail 块
    i = 1
    for hpath, sec in _sections(doc.body):
        full = f"{doc.title} › {hpath}" if hpath else doc.title
        for piece in _split_big(sec):
            out.append(Chunk(id=f"{base}#{i}", heading_path=hpath or doc.title,
                             text=f"{full}\n{piece}", body=piece, level="detail", index=i))
            i += 1
    return out
