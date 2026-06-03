"""refresh —— 增量刷新(DESIGN.md §7.6 + 层面 B)。

层面 A 增量选择:只处理 变化/新增/删除 的单元,向上重综合受影响总览。
层面 B 分治:叶单元 **patch**(旧文档参考 + `history` 注明)· 总览**全量重综合**;
       `gen_version` 变 或 patch 累计到阈值 → 全量 **re-baseline**(防漂移)。
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

from .model import DocPlan, GenConfig
from .backends import Backend, GenRequest
from . import survey, plan as planmod
from .generate import (_depths, _unit_content, _overview_content, _write_doc, _nav,
                       _read_prompt, _safe_read, _bounded, CONTENT_BUDGET)

BASELINE_N = 5      # patch 累计到此次数 → 全量 re-baseline


def _strip_frontmatter(text: str) -> str:
    return re.sub(r"^---\n.*?\n---\n", "", text, count=1, flags=re.S).strip()


def _read_history(path: Path) -> list:
    if not path.exists():
        return []
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8", errors="replace"), re.S)
    if not m:
        return []
    try:
        return (yaml.safe_load(m.group(1)) or {}).get("history") or []
    except Exception:
        return []


def _split_changelog(out: str) -> tuple[str, str]:
    lines = out.strip().splitlines()
    for i, ln in enumerate(lines):
        if ln.strip().startswith("CHANGELOG:"):
            return ln.split("CHANGELOG:", 1)[1].strip(), "\n".join(lines[i + 1:]).strip()
    return "(未提供)", out.strip()


def _patch_content(repo_root, node, old_body, repo_map, valid, lang):
    blocks = [(f, _safe_read(repo_root / f)) for f in node.source_files]
    return (f"【输出语言: {lang}】\n\n"
            f"# 增量更新单元: {node.title}  (id={node.id})\n\n"
            f"## 旧文档(上一版,尽量逐字保留)\n{old_body}\n\n"
            f"## 合法链接名\n{', '.join(valid)}\n\n"
            f"## repo-map\n{repo_map}\n\n"
            f"## 当前源码\n{_bounded(blocks, CONTENT_BUDGET)}\n")


def refresh(old_plan: DocPlan, repo_root: Path, vault: Path, cfg: GenConfig,
            backend: Backend, docs_gen: Path, gen_version: str, repo_name: str,
            generated_into: str) -> tuple[DocPlan, dict]:
    repo_root, vault = Path(repo_root), Path(vault)
    new_plan = planmod.make_plan(repo_root, vault, generated_into, cfg, gen_version, repo_name)
    old = old_plan.nodes
    unit_sys = _read_prompt(docs_gen, "unit_prompt.md")
    patch_sys = _read_prompt(docs_gen, "unit_patch_prompt.md")
    ov_sys = _read_prompt(docs_gen, "overview_prompt.md")
    repo_map = survey.build_repo_map(repo_root, cfg, head_per_file=0)
    valid = planmod.valid_link_names(new_plan)
    depths = _depths(new_plan)
    log = {"full": [], "patch": [], "deleted": [], "overview": [], "skip": []}

    # —— 分类单元 ——
    dirty: set[str] = set()
    full_units, patch_units = [], []
    for nid, n in new_plan.nodes.items():
        if n.role != "unit":
            continue
        o = old.get(nid)
        if o is None:                                     # 新增
            full_units.append(n); dirty.add(nid)
        elif n.source_hash != o.source_hash or n.gen_version != o.gen_version:
            dirty.add(nid)
            if n.gen_version != o.gen_version or o.patch_count + 1 >= BASELINE_N:
                n.patch_count = 0; full_units.append(n)   # re-baseline
            else:
                n.patch_count = o.patch_count + 1; patch_units.append((n, o))
        else:                                             # 未变:沿用状态
            n.patch_count = o.patch_count
            n.status = "generated" if (vault / n.doc).exists() else "pending"

    # —— 删除:旧有、新无(单元或总览,清孤儿文件)——
    for oid, o in old.items():
        if oid not in new_plan.nodes:
            f = vault / o.doc
            if f.exists():
                f.unlink()
            log["deleted"].append(oid)
            if o.parent:
                dirty.add(o.parent)

    # —— 全量单元 ——
    for n in full_units:
        uc = _unit_content(repo_root, n, repo_map, valid, cfg.doc_language)
        body = backend.generate(GenRequest(n, unit_sys, uc, valid, cfg.doc_language, cfg.gen_model))
        t, a, p = _nav(new_plan, n, depths)
        _write_doc(vault, n, new_plan.repo, body, backend.name, t, a, p)
        n.status = "generated"; log["full"].append(n.id)

    # —— patch 叶单元(读旧文档/历史 → 最小改 → 追加 history)——
    for n, o in patch_units:
        old_body = _strip_frontmatter(_safe_read(vault / n.doc))
        history = _read_history(vault / n.doc)
        uc = _patch_content(repo_root, n, old_body, repo_map, valid, cfg.doc_language)
        out = backend.generate(GenRequest(n, patch_sys, uc, valid, cfg.doc_language, cfg.gen_model))
        change, body = _split_changelog(out)
        history = history + [{"date": date.today().isoformat(), "change": change,
                              "source_hash": n.source_hash}]
        t, a, p = _nav(new_plan, n, depths)
        _write_doc(vault, n, new_plan.repo, body, backend.name, t, a, p, history=history)
        n.status = "generated"; log["patch"].append(f"{n.id}: {change}")

    # —— 总览:子项 dirty / 子集变化 → 重综合(深的先)——
    for ov in sorted((x for x in new_plan.nodes.values() if x.role == "overview"),
                     key=lambda x: depths.get(x.id, 0), reverse=True):
        o = old.get(ov.id)
        if not (ov.id in dirty or any(c in dirty for c in ov.children)
                or o is None or set(ov.children) != set(o.children)):
            log["skip"].append(ov.id); continue
        dirty.add(ov.id)                       # 让更上层祖先也重综合(深的先处理)
        uc = _overview_content(vault, new_plan, ov, repo_map, valid, cfg.doc_language)
        cl = [Path(new_plan.nodes[c].doc).stem for c in ov.children]
        body = backend.generate(GenRequest(ov, ov_sys, uc, valid, cfg.doc_language,
                                            cfg.gen_model, child_links=cl))
        t, a, p = _nav(new_plan, ov, depths)
        _write_doc(vault, ov, new_plan.repo, body, backend.name, t, a, p)
        ov.status = "generated"; log["overview"].append(ov.id)

    return new_plan, log
