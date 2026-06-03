"""③④ 生成 + 综合编排(DESIGN.md §7.4/§7.6)。

knlg 确定性地:挑单元、组装有界上下文、注入 frontmatter+banner、写文件、记状态;
生成本身委托给后端。综合沿模块树自底向上(子单元文档先于父总览)。
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

from .model import DocPlan, GenConfig, Node
from .backends import Backend, GenRequest
from . import survey, plan as planmod

CONTENT_BUDGET = 60_000          # 单次喂给 agent 的源码/子文档字符预算


def _read_prompt(docs_gen: Path, name: str) -> str:
    return (docs_gen / name).read_text(encoding="utf-8")


def _depths(plan: DocPlan) -> dict[str, int]:
    out: dict[str, int] = {}

    def walk(nid: str, d: int):
        out[nid] = d
        for c in plan.nodes[nid].children:
            walk(c, d + 1)

    walk(plan.root_id, 0)
    return out


def _bounded(blocks: list[tuple[str, str]], budget: int) -> str:
    """blocks=[(标题, 内容)],按预算拼接,超出则截断并标注。"""
    out, used = [], 0
    for i, (title, content) in enumerate(blocks):
        if used >= budget:
            out.append(f"\n（其余 {len(blocks) - i} 项略;单元过大,应再拆分模块)")
            break
        chunk = content[: max(0, budget - used)]
        out.append(f"### {title}\n```\n{chunk}\n```")
        used += len(chunk)
    return "\n\n".join(out)


def _clean_body(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        lines = t.splitlines()
        if len(lines) >= 2 and lines[-1].strip().startswith("```"):
            t = "\n".join(lines[1:-1]).strip()
    t = re.sub(r"^---\n.*?\n---\n", "", t, count=1, flags=re.S).strip()
    return t


def _summary(body: str, fallback: str) -> str:
    for ln in body.splitlines():
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith(">"):
            continue
        s = re.sub(r"[*_`\[\]]", "", s)
        s = re.split(r"[。.!?]", s)[0].strip()
        return s[:120] or fallback
    return fallback


def _nav(plan: DocPlan, node: Node, depths: dict) -> tuple[str, int, str | None]:
    """级别导航:tier / altitude / parent(放 frontmatter,不进文件名,D24)。"""
    if node.id == plan.root_id:
        tier = "system"
    elif node.role == "overview":
        tier = "subsystem"
    elif node.type == "build":
        tier = "build"
    else:
        tier = "module"
    parent = (Path(plan.nodes[node.parent].doc).stem
              if node.parent and node.parent in plan.nodes else None)
    return tier, depths.get(node.id, 0), parent


def _frontmatter(node: Node, repo: str, summary: str, by: str,
                 tier: str, altitude: int, parent: str | None,
                 history: list | None = None) -> str:
    fm = {
        "title": node.title,
        "summary": summary,
        "source": "generated",
        "source_ref": node.source_ref,
        "source_hash": node.source_hash,
        "gen_version": node.gen_version,
        "tier": tier,                 # system|subsystem|module|build(D24)
        "altitude": altitude,
        "parent": parent,
        "unit_id": node.id,
        "repo": repo,
        "project": repo,              # 跨项目检索标识(D26)
        "generated_at": date.today().isoformat(),
        "generated_by": by,
        "publish": "none",
        "tags": ["generated", repo, node.id.split(".")[-1]],
    }
    if history:
        fm["history"] = history       # 叶 patch 的变更记录(D-b)
    return yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()


def _write_doc(vault: Path, node: Node, repo: str, body: str, by: str,
               tier: str, altitude: int, parent: str | None,
               history: list | None = None) -> str:
    body = _clean_body(body)
    summary = _summary(body, node.title)
    refs = "、".join(f"`{r}`" for r in node.source_ref)
    banner = (f"> ⚠️ 本文由 knlg 自动生成(源:{refs})。"
              f"请勿直接编辑;需更正请另建手写笔记并链接到本文。")
    text = (f"---\n{_frontmatter(node, repo, summary, by, tier, altitude, parent, history)}\n"
            f"---\n\n{banner}\n\n{body}\n")
    out = vault / node.doc
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return summary


def _unit_content(repo_root: Path, node: Node, repo_map: str, valid: list[str],
                  lang: str) -> str:
    blocks = [(f, _safe_read(repo_root / f)) for f in node.source_files]
    return (f"【输出语言: {lang}】\n\n"
            f"# 待写单元: {node.title}  (id={node.id}, type={node.type})\n"
            f"覆盖路径: {', '.join(node.source_ref)}\n\n"
            f"## 合法链接名(只能用这些做 [[链接]])\n{', '.join(valid)}\n\n"
            f"## repo-map(全局骨架,用于定位)\n{repo_map}\n\n"
            f"## 本单元源码\n{_bounded(blocks, CONTENT_BUDGET)}\n")


def _overview_content(vault: Path, plan: DocPlan, node: Node, repo_map: str,
                      valid: list[str], lang: str) -> str:
    blocks = []
    for cid in node.children:
        cn = plan.nodes[cid]
        body = _safe_read(vault / cn.doc)
        blocks.append((f"{cn.title}  [[{Path(cn.doc).stem}]]", body))
    return (f"【输出语言: {lang}】\n\n"
            f"# 待写总览: {node.title}  (id={node.id})\n\n"
            f"## 合法链接名(只能用这些做 [[链接]])\n{', '.join(valid)}\n\n"
            f"## repo-map(用于定位本模块)\n{repo_map}\n\n"
            f"## 直接子单元文档\n{_bounded(blocks, CONTENT_BUDGET)}\n")


def _safe_read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def run(plan: DocPlan, repo_root: Path, vault: Path, cfg: GenConfig,
        backend: Backend, docs_gen: Path, only: str | None = None,
        force: bool = False) -> dict:
    repo_root, vault = Path(repo_root), Path(vault)
    unit_sys = _read_prompt(docs_gen, "unit_prompt.md")
    ov_sys = _read_prompt(docs_gen, "overview_prompt.md")
    repo_map = survey.build_repo_map(repo_root, cfg, head_per_file=0)
    valid = planmod.valid_link_names(plan)
    depths = _depths(plan)

    units = [n for n in plan.nodes.values() if n.role == "unit"]
    overviews = sorted((n for n in plan.nodes.values() if n.role == "overview"),
                       key=lambda n: depths.get(n.id, 0), reverse=True)  # 深的先

    targets = [n for n in (units + overviews)
               if (only is None or n.id == only)
               and (force or only is not None or n.status != "generated")]
    done, errors = [], []
    for node in targets:
        try:
            if node.role == "unit":
                uc = _unit_content(repo_root, node, repo_map, valid, cfg.doc_language)
                body = backend.generate(GenRequest(node, unit_sys, uc, valid,
                                                    cfg.doc_language, cfg.gen_model))
            else:
                uc = _overview_content(vault, plan, node, repo_map, valid, cfg.doc_language)
                child_links = [Path(plan.nodes[c].doc).stem for c in node.children]
                body = backend.generate(GenRequest(node, ov_sys, uc, valid,
                                                    cfg.doc_language, cfg.gen_model,
                                                    child_links=child_links))
            tier, altitude, parent = _nav(plan, node, depths)
            _write_doc(vault, node, plan.repo, body, backend.name, tier, altitude, parent)
            node.status = "generated"
            done.append(node.id)
            print(f"  ✓ {node.id}  → {node.doc}")
        except Exception as e:  # noqa: BLE001
            node.status = "error"
            errors.append((node.id, str(e)))
            print(f"  ✗ {node.id}: {e}")
    return {"done": done, "errors": errors}
