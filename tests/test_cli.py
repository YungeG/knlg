"""cli:子命令解析 + __main__ 路由(gen-docs vs 检索)。"""
import sys

import knlg.__main__ as entry


def test_gendocs_parser():
    from knlg.gendocs.cli import build_parser
    a = build_parser().parse_args(["plan", "/tmp/x"])
    assert a.cmd == "plan" and a.repo_root == "/tmp/x"


def test_retrieval_parser():
    from knlg.retrieval.cli import build_parser
    a = build_parser().parse_args(["query", "hello", "-k", "3", "--mode", "semantic"])
    assert a.cmd == "query" and a.k == 3 and a.mode == "semantic"


def test_main_routes(monkeypatch):
    seen = {}
    monkeypatch.setattr("knlg.gendocs.cli.main", lambda argv: seen.setdefault("gen", argv) or 0)
    monkeypatch.setattr("knlg.retrieval.cli.main", lambda argv: seen.setdefault("ret", argv) or 0)

    monkeypatch.setattr(sys, "argv", ["knlg", "gen-docs", "status", "r"])
    entry.main()
    assert seen.get("gen") == ["status", "r"]

    monkeypatch.setattr(sys, "argv", ["knlg", "stats"])
    entry.main()
    assert seen.get("ret") == ["stats"]
