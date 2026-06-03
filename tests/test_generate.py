"""generate:frontmatter 字段、级别(tier/altitude/parent)、banner、summary。"""
import re

import yaml


def _fm(path):
    t = path.read_text(encoding="utf-8")
    return yaml.safe_load(re.match(r"^---\n(.*?)\n---", t, re.S).group(1)), t


def test_unit_frontmatter(built):
    plan, repo, vault, cfg = built
    fm, t = _fm(vault / plan.nodes["src.net"].doc)
    assert fm["source"] == "generated" and fm["tier"] == "module"
    assert fm["project"] == "sample" and fm["unit_id"] == "src.net"
    assert fm["parent"] == "00-系统总览" and fm["summary"]
    assert fm["source_ref"][0].startswith("src/net/")
    assert "自动生成" in t                     # banner


def test_levels(built):
    plan, repo, vault, cfg = built
    fm_root, _ = _fm(vault / plan.nodes["_root"].doc)
    assert fm_root["tier"] == "system" and fm_root["altitude"] == 0
    fm_ov, _ = _fm(vault / plan.nodes["ov.src.engine"].doc)
    assert fm_ov["tier"] == "subsystem" and fm_ov["altitude"] == 1
    fm_alloc, _ = _fm(vault / plan.nodes["src.engine.alloc"].doc)
    assert fm_alloc["altitude"] == 2          # 根→子总览→叶


def test_all_docs_written(built):
    plan, repo, vault, cfg = built
    for n in plan.nodes.values():
        assert (vault / n.doc).exists()
