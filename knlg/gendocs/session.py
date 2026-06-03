"""agent 驱动的生成会话(DESIGN.md §7,倒置控制流)。

不再由 knlg spawn claude;而是由**连进来的 agent** 调这些函数:
plan → 循环 next_work(取上下文)→〔agent 用自己的模型生成〕→ submit → lint。
knlg 只出确定性那半(规划、组装上下文、注入元数据、写、状态),LLM 永远在外面。
状态持久在 `<repo>/.knlg/state/doc_plan.yaml`,故各步无状态、可被任意 agent 接力。
"""
from __future__ import annotations

from pathlib import Path

from . import survey, plan as planmod, lint as lintmod
from .model import GenConfig, DocPlan, sha1_short
from .generate import (_unit_content, _overview_content, _read_prompt,
                       _nav, _depths, _write_doc)

DOCS_GEN = Path(__file__).resolve().parents[2] / "docs-gen"


def _paths(repo_root, out):
    repo_root = Path(repo_root).resolve()
    knlg_dir = Path(out).resolve() if out else repo_root / ".knlg"
    return repo_root, repo_root.name, knlg_dir / "docs", "generated", knlg_dir / "state"


def _gen_version(cfg: GenConfig) -> str:
    parts = [cfg.gen_model, cfg.doc_language]
    for n in ("unit_prompt.md", "overview_prompt.md"):
        p = DOCS_GEN / n
        parts.append(p.read_text(encoding="utf-8") if p.exists() else "")
    return sha1_short("\x00".join(parts))


def _load(repo_root, out):
    repo_root, repo_name, vault, gen_into, state = _paths(repo_root, out)
    pp = state / "doc_plan.yaml"
    if not pp.exists():
        return None, repo_root, vault, None
    return DocPlan.load(pp), repo_root, vault, pp


def plan_repo(repo_root, out=None, config=None) -> dict:
    cfg = GenConfig.load(config)
    repo_root, repo_name, vault, gen_into, state = _paths(repo_root, out)
    if not repo_root.exists():
        return {"error": f"仓库不存在: {repo_root}"}
    plan = planmod.make_plan(repo_root, vault, gen_into, cfg, _gen_version(cfg), repo_name)
    state.mkdir(parents=True, exist_ok=True)
    plan.save(state / "doc_plan.yaml")
    units = [n for n in plan.nodes.values() if n.role == "unit"]
    ovs = [n for n in plan.nodes.values() if n.role == "overview"]
    return {"repo": repo_name, "units": len(units), "overviews": len(ovs),
            "pending": len(units) + len(ovs), "tree": planmod.plan_summary(plan, cfg)}


def next_work(repo_root, out=None, config=None) -> dict:
    """返回下一个待生成节点的上下文;agent 据此生成正文,再调 submit。无则 done。"""
    cfg = GenConfig.load(config)
    plan, repo_root, vault, _ = _load(repo_root, out)
    if plan is None:
        return {"error": "未规划,先调 gendocs_plan"}
    repo_map = survey.build_repo_map(repo_root, cfg, head_per_file=0)
    valid = planmod.valid_link_names(plan)

    for n in plan.nodes.values():                     # 单元优先
        if n.role == "unit" and n.status != "generated":
            return {"id": n.id, "kind": "unit", "title": n.title,
                    "system_prompt": _read_prompt(DOCS_GEN, "unit_prompt.md"),
                    "content": _unit_content(repo_root, n, repo_map, valid, cfg.doc_language),
                    "instructions": "按 system_prompt 用 content 生成该单元的 Markdown 正文,"
                                    "然后调 gendocs_submit(repo_path, id, body)。"}

    depths = _depths(plan)                             # 再总览:子项都好了的,深的先
    for n in sorted((x for x in plan.nodes.values() if x.role == "overview"),
                    key=lambda x: depths.get(x.id, 0), reverse=True):
        if n.status == "generated":
            continue
        if all(plan.nodes[c].status == "generated" for c in n.children):
            return {"id": n.id, "kind": "overview", "title": n.title,
                    "system_prompt": _read_prompt(DOCS_GEN, "overview_prompt.md"),
                    "content": _overview_content(vault, plan, n, repo_map, valid, cfg.doc_language),
                    "instructions": "综合子单元文档生成总览正文,然后调 gendocs_submit。"}
    return {"done": True}


def submit(repo_root, node_id, body, out=None) -> dict:
    """接收 agent 生成的正文:校验、注入 frontmatter/banner、写文件、记状态。"""
    plan, repo_root, vault, pp = _load(repo_root, out)
    if plan is None:
        return {"error": "未规划"}
    if node_id not in plan.nodes:
        return {"error": f"未知单元: {node_id}"}
    n = plan.nodes[node_id]
    tier, alt, parent = _nav(plan, n, _depths(plan))
    _write_doc(vault, n, plan.repo, body, "agent", tier, alt, parent)
    n.status = "generated"
    plan.save(pp)
    remaining = sum(1 for x in plan.nodes.values() if x.status != "generated")
    return {"ok": True, "id": node_id, "path": str(vault / n.doc), "remaining": remaining}


def lint_repo(repo_root, out=None, config=None) -> dict:
    cfg = GenConfig.load(config)
    plan, repo_root, vault, _ = _load(repo_root, out)
    if plan is None:
        return {"error": "未规划"}
    issues = lintmod.lint(plan, repo_root, vault, cfg)
    return {"count": len(issues), "issues": [{"level": lv, "msg": m} for lv, m in issues]}
