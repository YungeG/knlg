"""model:DocPlan yaml 往返、hash_files 稳定性。"""
from knlg.gendocs.model import DocPlan, hash_files


def test_docplan_roundtrip(made_plan, tmp_path):
    plan, *_ = made_plan
    plan.gen_model = "m1"
    plan.nodes["src.net"].patch_count = 3
    p = tmp_path / "dp.yaml"
    plan.save(p)
    loaded = DocPlan.load(p)
    assert loaded.gen_model == "m1"
    assert loaded.nodes["src.net"].patch_count == 3
    assert set(loaded.nodes) == set(plan.nodes)
    assert loaded.nodes["ov.src.engine"].children == plan.nodes["ov.src.engine"].children


def test_hash_files_stable_and_sensitive(sample_repo):
    h1 = hash_files(sample_repo, ["src/net/conn.c"])
    assert h1 == hash_files(sample_repo, ["src/net/conn.c"])
    (sample_repo / "src/net/conn.c").write_text("changed\n", encoding="utf-8")
    assert hash_files(sample_repo, ["src/net/conn.c"]) != h1
