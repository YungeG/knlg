"""加载与解析(DESIGN.md §6.1):遍历根目录,解析 .md 的 frontmatter / 正文 / 标题 / 双链。

支持多根(各项目 `.knlg/docs/` + 中央 vault),每篇带 `project` 来源(D26)。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

FM_RE = re.compile(r"^---\n(.*?)\n---\n?", re.S)
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$", re.M)
BANNER_RE = re.compile(r"^\s*>\s*⚠️.*$", re.M)        # 生成文档顶部横幅
LINK_RE = re.compile(r"\[\[([^\]|#]+)")

# 信任权重(§6.8)
TRUST = {"note": 1.0, "interaction": 0.9, "generated": 0.7, "agent-synthesized": 0.4}


@dataclass
class Doc:
    path: str
    project: str
    title: str
    summary: str
    source: str
    tier: str
    tags: list[str]
    links: list[str]
    body: str
    fm: dict = field(default_factory=dict)


def _project(path: Path, fm: dict, root: Path) -> str:
    if fm.get("project"):
        return str(fm["project"])
    parts = path.parts
    if ".knlg" in parts:
        i = parts.index(".knlg")
        if i > 0:
            return parts[i - 1]
    return root.name


def parse_doc(path: Path, root: Path) -> Doc | None:
    raw = path.read_text(encoding="utf-8", errors="replace")
    m = FM_RE.match(raw)
    fm, rest = ({}, raw)
    if m:
        try:
            fm = yaml.safe_load(m.group(1)) or {}
        except Exception:
            fm = {}
        rest = raw[m.end():]
    body = BANNER_RE.sub("", rest).strip()
    title = str(fm.get("title") or _first_h1(body) or path.stem)
    tags = fm.get("tags") or []
    if isinstance(tags, str):
        tags = [tags]
    return Doc(
        path=str(path), project=_project(path, fm, root), title=title,
        summary=str(fm.get("summary") or ""), source=str(fm.get("source") or "note"),
        tier=str(fm.get("tier") or ""), tags=[str(t) for t in tags],
        links=LINK_RE.findall(body), body=body, fm=fm,
    )


def _first_h1(body: str) -> str | None:
    m = re.search(r"^#\s+(.*)$", body, re.M)
    return m.group(1).strip() if m else None


def iter_docs(roots: list[Path]) -> list[Doc]:
    out: list[Doc] = []
    for root in roots:
        root = Path(root)
        if not root.exists():
            continue
        for p in sorted(root.rglob("*.md")):
            if any(part.startswith(".") and part != ".knlg" for part in p.relative_to(root).parts[:-1]):
                continue
            doc = parse_doc(p, root)
            if doc:
                out.append(doc)
    return out
