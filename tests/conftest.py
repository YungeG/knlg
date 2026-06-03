"""共享测试夹具:全部用 tmp_path 合成,不碰真实仓库 / ~/.knlg / 用户 vault。

生成侧用 MockBackend(不调 claude);检索侧 monkeypatch embedder(不加载模型)。
"""
from pathlib import Path

import pytest
import yaml

from knlg.gendocs import plan as planmod, generate
from knlg.gendocs.model import GenConfig
from knlg.gendocs.backends import MockBackend

# 提示模板目录(MockBackend 会读但忽略内容)
DOCS_GEN = Path(__file__).resolve().parents[1] / "docs-gen"
GV = "testgv"


def _w(p: Path, content: str = "") -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


@pytest.fixture
def sample_repo(tmp_path):
    """结构已知的小仓库,精确覆盖 plan 各分支(见 test_plan)。"""
    r = tmp_path / "sample"
    _w(r / "Makefile", "all:\n\tgcc -o app src/net/conn.c\n")
    _w(r / "src/net/conn.c", '#include "conn.h"\nint conn_open(const char *h){return 0;}\n')
    _w(r / "src/net/conn.h", "int conn_open(const char *);\n")
    _w(r / "src/store/db.py", "class KV:\n    def put(self, k, v): pass\n")
    _w(r / "src/engine/run.py", "def run(): pass\n")
    _w(r / "src/engine/alloc/alloc.c", "void *bump_alloc(unsigned n){return 0;}\n")
    _w(r / "cli/main.py", "def main(): pass\n")
    _w(r / "tests/test_net.c", "int main(){return 0;}\n")   # 被排除
    return r


@pytest.fixture
def cfg():
    return GenConfig()


@pytest.fixture
def made_plan(sample_repo, cfg, tmp_path):
    vault = tmp_path / "vault"
    plan = planmod.make_plan(sample_repo, vault, "generated", cfg, GV, "sample")
    return plan, sample_repo, vault, cfg


@pytest.fixture
def built(made_plan):
    """plan + generate.run(MockBackend) 进临时 vault。"""
    plan, repo, vault, cfg = made_plan
    generate.run(plan, repo, vault, cfg, MockBackend(), DOCS_GEN)
    return plan, repo, vault, cfg


@pytest.fixture
def sample_docs(tmp_path):
    """几篇带 frontmatter 的 .md,供检索测试。"""
    d = tmp_path / "docs"

    def doc(name, fm, body):
        fmt = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).strip()
        _w(d / name, f"---\n{fmt}\n---\n\n{body}\n")

    doc("net.md", {"title": "网络模块", "source": "generated", "project": "p1", "tier": "module"},
        "# 网络模块\n\n## 风控\nRiskGate 风控 拦截 订单 预检。\n\n相关:[[存储模块]]")
    doc("store.md", {"title": "存储模块", "source": "generated", "project": "p1", "tier": "module"},
        "# 存储模块\n持仓 现金 成交 持久化。")
    doc("note.md", {"title": "风控手写", "source": "note", "project": "p1"},
        "# 风控手写\n风控 拦截 订单 预检。")
    # 信任测试:同文本、不同来源
    doc("dup_gen.md", {"title": "重复G", "source": "generated", "project": "p1"},
        "# 重复G\nalpha beta gamma delta")
    doc("dup_note.md", {"title": "重复N", "source": "note", "project": "p1"},
        "# 重复N\nalpha beta gamma delta")
    return d


@pytest.fixture
def fake_embedder(monkeypatch):
    """确定性假向量,免下载/加载模型。"""
    def vec(text):
        v = [0.0] * 8
        for ch in text:
            v[ord(ch) % 8] += 1.0
        n = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / n for x in v]

    monkeypatch.setattr("knlg.retrieval.embedder.embed_docs", lambda ts: [vec(t) for t in ts])
    monkeypatch.setattr("knlg.retrieval.embedder.embed_query", lambda t: vec(t))


@pytest.fixture
def index(sample_docs, fake_embedder, tmp_path):
    from knlg.retrieval import store
    db = tmp_path / "idx"
    store.build_index([sample_docs], db)
    return db
