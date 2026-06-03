"""`knlg gen-docs ...` 命令行(DESIGN.md §7.6)。

knlg 做确定性编排;生成委托给可插拔后端(claude / mock)。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .model import GenConfig, DocPlan, sha1_short
from . import survey, plan as planmod, generate, lint as lintmod, critic as criticmod, refresh as refreshmod
from .backends import make_backend

# docs-gen 提示模板目录(项目根 / docs-gen)
DOCS_GEN = Path(__file__).resolve().parents[2] / "docs-gen"


def _gen_version(cfg: GenConfig) -> str:
    """模板 + 模型 的版本指纹;变了 → 文档 stale(M3)。"""
    parts = [cfg.gen_model, cfg.doc_language]
    for name in ("unit_prompt.md", "overview_prompt.md"):
        p = DOCS_GEN / name
        parts.append(p.read_text(encoding="utf-8") if p.exists() else "")
    return sha1_short("\x00".join(parts))


def _paths(args):
    """D26:产物就地存 <proj>/.knlg/(docs 生成知识、state 状态),绝不碰项目 docs/。"""
    repo_root = Path(args.repo_root).resolve()
    repo_name = repo_root.name
    knlg_dir = Path(args.out).resolve() if getattr(args, "out", None) else repo_root / ".knlg"
    vault = knlg_dir / "docs"               # node.doc 相对此目录
    generated_into = args.into or "generated"
    state_dir = knlg_dir / "state"
    return repo_root, repo_name, vault, generated_into, state_dir


def cmd_plan(args) -> int:
    cfg = GenConfig.load(args.config)
    repo_root, repo_name, vault, generated_into, state_dir = _paths(args)
    if not repo_root.exists():
        print(f"✗ 仓库不存在: {repo_root}", file=sys.stderr)
        return 2
    gv = _gen_version(cfg)
    plan = planmod.make_plan(repo_root, vault, generated_into, cfg, gv, repo_name)
    state_dir.mkdir(parents=True, exist_ok=True)
    plan.save(state_dir / "doc_plan.yaml")
    print(planmod.plan_summary(plan, cfg))
    print(f"\n✓ 规划已保存: {state_dir / 'doc_plan.yaml'}")
    print(f"  源文件: {len(survey.iter_source_files(repo_root, cfg))} 个"
          f"(已排除 tests / .gitignore)")
    return 0


def cmd_status(args) -> int:
    cfg = GenConfig.load(args.config)
    _, _, _, _, state_dir = _paths(args)
    plan_path = state_dir / "doc_plan.yaml"
    if not plan_path.exists():
        print(f"✗ 还没有规划,先跑 plan: {plan_path}", file=sys.stderr)
        return 2
    plan = DocPlan.load(plan_path)
    print(planmod.plan_summary(plan, cfg))
    from collections import Counter
    c = Counter(n.status for n in plan.nodes.values())
    print("\n状态:", dict(c))
    return 0


def _load_or_make_plan(args, cfg):
    repo_root, repo_name, vault, generated_into, state_dir = _paths(args)
    plan_path = state_dir / "doc_plan.yaml"
    if plan_path.exists():
        return DocPlan.load(plan_path), plan_path, repo_root, vault
    gv = _gen_version(cfg)
    plan = planmod.make_plan(repo_root, vault, generated_into, cfg, gv, repo_name)
    state_dir.mkdir(parents=True, exist_ok=True)
    plan.save(plan_path)
    return plan, plan_path, repo_root, vault


def cmd_run(args) -> int:
    cfg = GenConfig.load(args.config)
    if args.model:
        cfg.gen_model = args.model
    plan, plan_path, repo_root, vault = _load_or_make_plan(args, cfg)
    if args.model:
        plan.gen_model = cfg.gen_model           # 显式覆盖 → 持久化(下次将 re-baseline)
    elif plan.gen_model:
        cfg.gen_model = plan.gen_model           # sticky:沿用 plan 模型,gen_version 自洽
    backend = make_backend(args.backend, cfg.gen_model)
    print(f"生成中(backend={backend.name}, model={cfg.gen_model or '默认'}):")
    res = generate.run(plan, repo_root, vault, cfg, backend, DOCS_GEN,
                       only=args.unit, force=args.force)
    plan.save(plan_path)
    print(f"\n完成 {len(res['done'])} 篇,失败 {len(res['errors'])} 篇 → {vault}")
    return 1 if res["errors"] else 0


def cmd_refresh(args) -> int:
    cfg = GenConfig.load(args.config)
    repo_root, repo_name, vault, generated_into, state_dir = _paths(args)
    plan_path = state_dir / "doc_plan.yaml"
    if not plan_path.exists():
        print(f"✗ 还没有规划/生成,先跑 run: {plan_path}", file=sys.stderr)
        return 2
    old_plan = DocPlan.load(plan_path)
    cfg.gen_model = args.model or old_plan.gen_model or cfg.gen_model   # sticky / 显式覆盖
    backend = make_backend(args.backend, cfg.gen_model)
    gv = _gen_version(cfg)
    print(f"刷新中(backend={backend.name}, model={cfg.gen_model or '默认'}):")
    new_plan, log = refreshmod.refresh(old_plan, repo_root, vault, cfg, backend, DOCS_GEN,
                                       gv, repo_name, generated_into)
    new_plan.save(plan_path)
    print(f"\n全量 {len(log['full'])} · patch {len(log['patch'])} · 总览 {len(log['overview'])} "
          f"· 删除 {len(log['deleted'])} · 跳过 {len(log['skip'])}")
    for p in log["patch"]:
        print(f"  ✎ patch  {p}")
    for d in log["deleted"]:
        print(f"  ✗ 删除  {d}")
    for f in log["full"]:
        print(f"  ＋ 全量  {f}")
    return 0


def cmd_lint(args) -> int:
    cfg = GenConfig.load(args.config)
    repo_root, _, vault, _, state_dir = _paths(args)
    plan_path = state_dir / "doc_plan.yaml"
    if not plan_path.exists():
        print(f"✗ 还没有规划,先跑 plan: {plan_path}", file=sys.stderr)
        return 2
    plan = DocPlan.load(plan_path)
    issues = lintmod.lint(plan, repo_root, vault, cfg)
    if not issues:
        print("✓ lint 通过,无问题")
        return 0
    from collections import defaultdict
    by = defaultdict(list)
    for level, msg in issues:
        by[level].append(msg)
    for level in sorted(by):
        print(f"\n[{level}] {len(by[level])} 项")
        for msg in by[level][:50]:
            print(f"  - {msg}")
    print(f"\n共 {len(issues)} 项")
    return 0


def cmd_critic(args) -> int:
    cfg = GenConfig.load(args.config)
    if args.model:
        cfg.gen_model = args.model
    repo_root, _, vault, _, state_dir = _paths(args)
    plan_path = state_dir / "doc_plan.yaml"
    if not plan_path.exists():
        print(f"✗ 还没有规划/生成,先跑 plan + run: {plan_path}", file=sys.stderr)
        return 2
    plan = DocPlan.load(plan_path)
    cfg.gen_model = args.model or plan.gen_model or cfg.gen_model   # 默认沿用生成模型
    backend = make_backend(args.backend, cfg.gen_model)
    print(f"审校中(backend={backend.name}):")
    criticmod.run_critic(plan, repo_root, vault, cfg, backend, DOCS_GEN, only=args.unit)
    return 0


def cmd_serve(args) -> int:
    from .mcp_server import main      # 中立入口:agent 驱动生成(与 run --backend claude 并存)
    main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("repo_root")
    common.add_argument("--out", default=None, help="knlg 输出根(默认 <repo>/.knlg,D26)")
    common.add_argument("--into", default=None, help="docs 内子目录(默认 generated)")
    common.add_argument("--config", default=None, type=Path, help="config.yaml 路径")

    p = argparse.ArgumentParser(prog="knlg gen-docs", description="代码 → 文档 生成")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan", parents=[common], help="② 规划 → doc_plan.yaml(单元树)").set_defaults(func=cmd_plan)
    sub.add_parser("status", parents=[common], help="查看单元树与状态").set_defaults(func=cmd_status)

    r = sub.add_parser("run", parents=[common], help="③④ 生成(逐单元 + 综合)")
    r.add_argument("--backend", choices=["mock", "claude"], default="mock")
    r.add_argument("--model", default="", help="生成模型(claude 后端)")
    r.add_argument("--unit", default=None, help="只生成某个单元 id")
    r.add_argument("--force", action="store_true", help="忽略 stale 判定,强制重生成")
    r.set_defaults(func=cmd_run)

    rf = sub.add_parser("refresh", parents=[common], help="增量刷新(叶 patch / 总览全量 / 删除)")
    rf.add_argument("--backend", choices=["mock", "claude"], default="mock")
    rf.add_argument("--model", default="")
    rf.set_defaults(func=cmd_refresh)

    sub.add_parser("lint", parents=[common], help="⑤ 校验(覆盖/链接/模块化/时效/符号)").set_defaults(func=cmd_lint)

    cr = sub.add_parser("critic", parents=[common], help="⑤ LLM 审校(doc/code 二分类 → findings.md)")
    cr.add_argument("--backend", choices=["mock", "claude"], default="claude")
    cr.add_argument("--model", default="")
    cr.add_argument("--unit", default=None, help="只审某个单元 id")
    cr.set_defaults(func=cmd_critic)

    sub.add_parser("serve", help="启动 gen-docs MCP server(stdio,供任意 agent 驱动生成)").set_defaults(func=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
