"""`knlg index|query|stats` —— 检索侧命令(DESIGN.md §6.6)。

默认中央索引在 ~/.knlg/index;index 可吃多个根(各项目 .knlg/docs/ + 中央 vault)。
"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import store

DEFAULT_DB = Path.home() / ".knlg" / "index"


def cmd_index(args) -> int:
    roots = [Path(r).resolve() for r in args.roots]
    print(f"索引中(根 {len(roots)} 个)→ {args.db}")
    res = store.build_index(roots, Path(args.db))
    print(f"✓ {res['docs']} 篇文档 · {res['chunks']} 块")
    return 0


def cmd_query(args) -> int:
    cards = store.recall(Path(args.db), args.query, k=args.k,
                         project=args.project, source=args.source, mode=args.mode)
    if not cards:
        print("(无结果)")
        return 0
    for i, c in enumerate(cards, 1):
        loc = f"{c['project']}/{Path(c['path']).name}"
        print(f"\n{i}. [{c['score']}] {c['title']}  ·  {c['source']}/{c['tier'] or '-'}  ·  {loc}")
        if c["summary"]:
            print(f"   概括: {c['summary']}")
        print(f"   片段: {c['snippet'][:140]}…")
    return 0


def cmd_stats(args) -> int:
    s = store.stats(Path(args.db))
    if not s:
        print("(索引为空,先 index)")
        return 0
    print(f"文档 {s['docs']} · 块 {s['chunks']}")
    print("按项目:", s["by_project"])
    print("按来源:", s["by_source"])
    print("按级别:", s["by_tier"])
    return 0


def cmd_fetch_model(args) -> int:
    from . import embedder
    print(f"预置 embedding 模型 {embedder.MODEL} → {embedder.cache_dir()} …")
    embedder.fetch()
    print("✓ 完成。该 .models/ 目录随 knlg 安装一起迁移即可离线使用。")
    return 0


def cmd_serve(args) -> int:
    import os
    os.environ["KNLG_DB"] = str(Path(args.db).resolve())
    from .mcp_server import main      # 读 KNLG_DB,故先设环境
    main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", default=str(DEFAULT_DB), help=f"索引目录(默认 {DEFAULT_DB})")

    p = argparse.ArgumentParser(prog="knlg", description="knlg 检索(阶段一:关键词)")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("index", parents=[common], help="建立/重建索引(吃多个根)")
    pi.add_argument("roots", nargs="+", help="要索引的根目录(各项目 .knlg/docs/ 或中央 vault)")
    pi.set_defaults(func=cmd_index)

    pq = sub.add_parser("query", parents=[common], help="关键词检索")
    pq.add_argument("query")
    pq.add_argument("-k", type=int, default=8)
    pq.add_argument("--project", default=None, help="只搜某项目")
    pq.add_argument("--source", default=None, help="只搜某来源(note/generated/...)")
    pq.add_argument("--mode", choices=["hybrid", "keyword", "semantic"], default="hybrid")
    pq.set_defaults(func=cmd_query)

    sub.add_parser("stats", parents=[common], help="索引统计").set_defaults(func=cmd_stats)
    sub.add_parser("serve", parents=[common], help="启动 MCP server(stdio,供 Claude 调用)").set_defaults(func=cmd_serve)
    sub.add_parser("fetch-model", help="下载/预置 embedding 模型到 .models/(联网时跑一次)").set_defaults(func=cmd_fetch_model)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
