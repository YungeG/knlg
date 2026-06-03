"""survey:源文件发现(rglob 回退)、排除规则、构建文件、repo-map。"""
from knlg.gendocs.survey import iter_source_files, find_build_files, build_repo_map


def test_iter_source_files(sample_repo, cfg):
    files = iter_source_files(sample_repo, cfg)
    assert "src/net/conn.c" in files and "cli/main.py" in files
    assert not any(f.startswith("tests/") for f in files)     # tests 排除


def test_excludes_node_modules(sample_repo, cfg):
    (sample_repo / "node_modules").mkdir()
    (sample_repo / "node_modules" / "x.js").write_text("1", encoding="utf-8")
    files = iter_source_files(sample_repo, cfg)
    assert not any("node_modules" in f for f in files)


def test_find_build_files(sample_repo):
    assert "Makefile" in find_build_files(sample_repo)


def test_repo_map_smoke(sample_repo, cfg):
    m = build_repo_map(sample_repo, cfg, head_per_file=0)
    assert "src/net" in m and "conn.c" in m
