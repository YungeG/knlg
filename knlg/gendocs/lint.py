"""⑤ 校验(确定性为主,DESIGN.md §7.7)。

- 覆盖:源文件是否都被某单元覆盖(报未覆盖 / 孤儿文档)。
- 链接:[[链接]] 是否都解析到现存文档。
- 模块化:某层子项过多 / 单元过大 → 告警(D22)。
- 时效:source_hash 或 gen_version 变 → stale(M3)。
"""
from __future__ import annotations

import re
from pathlib import Path

from .model import DocPlan, GenConfig, hash_files
from . import survey, plan as planmod

LINK_RE = re.compile(r"\[\[([^\]|#]+)")
SPAN_RE = re.compile(r"`([^`]+)`")
CALL_RE = re.compile(r"\b([A-Za-z_]\w{2,})\s*\(")
PATH_RE = re.compile(r"\b([\w./-]+/[\w.-]+\.[A-Za-z]\w*)\b")
# 语言关键字/内建,避免误报
_KW = {"if", "for", "while", "int", "float", "str", "dict", "list", "set", "tuple",
       "bool", "print", "len", "return", "def", "class", "self", "None", "True",
       "False", "and", "or", "not", "in", "is", "with", "try", "except", "import",
       "from", "lambda", "yield", "await", "async", "range", "enumerate", "zip",
       "map", "filter", "open", "type", "super", "object", "Dict", "List", "Optional"}


def _symbol_check(plan: DocPlan, repo_root: Path, vault: Path) -> list[tuple[str, str]]:
    """确定性查幻觉:文档里的函数调用 / 文件路径在源码中是否真存在(只查单元)。"""
    issues: list[tuple[str, str]] = []
    for n in plan.nodes.values():
        if n.role != "unit" or not n.source_files:
            continue
        doc = vault / n.doc
        if not doc.exists():
            continue
        text = doc.read_text(encoding="utf-8", errors="replace")
        src = "\n".join((repo_root / f).read_text(encoding="utf-8", errors="replace")
                        for f in n.source_files if (repo_root / f).exists())
        src_ids = set(re.findall(r"\w+", src))
        stem, seen = Path(n.doc).stem, set()
        for span in SPAN_RE.findall(text):
            for name in CALL_RE.findall(span):
                if name in _KW or name in src_ids or name in seen:
                    continue
                seen.add(name)
                issues.append(("符号", f"{stem}: 疑似不存在的调用 `{name}(...)`(源码未见 → 可能幻觉)"))
            for p in PATH_RE.findall(span):
                if "/" in p and p not in seen and not (repo_root / p).exists() and p not in src:
                    seen.add(p)
                    issues.append(("符号", f"{stem}: 疑似不存在的路径 `{p}`"))
    return issues


def lint(plan: DocPlan, repo_root: Path, vault: Path, cfg: GenConfig) -> list[tuple[str, str]]:
    repo_root, vault = Path(repo_root), Path(vault)
    issues: list[tuple[str, str]] = []      # (级别, 信息)

    # —— 覆盖 ——
    covered = {f for n in plan.nodes.values() for f in n.source_files}
    all_src = set(survey.iter_source_files(repo_root, cfg))
    for miss in sorted(all_src - covered):
        issues.append(("覆盖", f"未被任何单元覆盖: {miss}"))

    # —— 孤儿文档:vault 里有、plan 里没有 ——
    planned_docs = {(vault / n.doc).resolve() for n in plan.nodes.values()}
    gen_dir = vault / plan.generated_into
    for md in sorted(gen_dir.glob("*.md")) if gen_dir.exists() else []:
        if md.resolve() not in planned_docs:
            issues.append(("孤儿", f"文档不在规划内(源已删?): {md.name}"))

    # —— 链接 ——
    valid = set(planmod.valid_link_names(plan))
    for n in plan.nodes.values():
        p = vault / n.doc
        if not p.exists():
            continue
        for m in LINK_RE.finditer(p.read_text(encoding="utf-8", errors="replace")):
            target = m.group(1).strip()
            if target not in valid:
                issues.append(("链接", f"{Path(n.doc).stem} → 悬空 [[{target}]]"))

    # —— 模块化 / 过大 ——
    for n in plan.nodes.values():
        if n.role == "overview" and len(n.children) > cfg.flat_warn_threshold:
            issues.append(("模块化", f"{n.id} 直接子项 {len(n.children)} 个 > 阈值,建议拆分模块"))
        if n.role == "unit" and len(n.source_files) > cfg.max_unit_files:
            issues.append(("过大", f"{n.id} 含 {len(n.source_files)} 文件 > {cfg.max_unit_files},应再拆"))

    # —— 时效 ——
    gv = None
    for n in plan.nodes.values():
        if n.role != "unit" or not n.source_files:
            continue
        cur = hash_files(repo_root, n.source_files)
        if cur != n.source_hash:
            issues.append(("时效", f"{n.id} 源码已变 → stale"))
        if gv is None:
            gv = n.gen_version

    issues += _symbol_check(plan, repo_root, vault)
    return issues
