"""refresh 增量:patch + 向上传播、幂等、gen_version 全量、删除清理、history。"""
from pathlib import Path

from knlg.gendocs import refresh as rf
from knlg.gendocs.backends import MockBackend

DOCS_GEN = Path(__file__).resolve().parents[1] / "docs-gen"
GV = "testgv"   # 须与 conftest.GV 一致(made_plan 用它)


def _run(plan, repo, vault, cfg, gv=GV):
    return rf.refresh(plan, repo, vault, cfg, MockBackend(), DOCS_GEN, gv, "sample", "generated")


def test_patch_propagation(built):
    plan, repo, vault, cfg = built
    (repo / "src/engine/alloc/alloc.c").write_text("void *bump(unsigned n){return 0;}\n", encoding="utf-8")
    _, log = _run(plan, repo, vault, cfg)
    assert any("src.engine.alloc" in p for p in log["patch"])
    # 向上传播两级:子总览 + 根
    assert "ov.src.engine" in log["overview"] and "_root" in log["overview"]
    assert log["full"] == []


def test_idempotent(built):
    plan, repo, vault, cfg = built
    _, log = _run(plan, repo, vault, cfg)
    assert log["patch"] == [] and log["full"] == [] and log["deleted"] == []


def test_gen_version_rebaseline(built):
    plan, repo, vault, cfg = built
    (repo / "src/store/db.py").write_text("class KV: pass\n", encoding="utf-8")
    _, log = _run(plan, repo, vault, cfg, gv="DIFFERENT_GV")
    assert any("src.store" in f for f in log["full"])          # 模型变 → 全量
    assert not any("src.store" in p for p in log["patch"])


def test_delete_cleans_unit_and_overview(built):
    import shutil
    plan, repo, vault, cfg = built
    shutil.rmtree(repo / "src/engine/alloc")
    _, log = _run(plan, repo, vault, cfg)
    assert "src.engine.alloc" in log["deleted"]               # 叶删
    assert "ov.src.engine" in log["deleted"]                  # 变空的总览也删
    assert not (vault / "generated" / "src.engine.alloc.md").exists()


def test_patch_writes_history(built):
    import re
    import yaml
    plan, repo, vault, cfg = built
    (repo / "src/store/db.py").write_text("class KV2: pass\n", encoding="utf-8")
    _run(plan, repo, vault, cfg)
    t = (vault / "generated" / "src.store.md").read_text(encoding="utf-8")
    fm = yaml.safe_load(re.match(r"^---\n(.*?)\n---", t, re.S).group(1))
    assert fm.get("history") and fm["history"][-1]["source_hash"]
