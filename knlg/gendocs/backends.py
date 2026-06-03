"""生成后端(可插拔)。knlg 自身不内置 LLM —— 真实生成 shell out 到 `claude -p`。

- MockBackend:确定性桩,用于离线测试整条流水线(不烧 token)。
- ClaudeCLIBackend:调用 `claude -p`(DESIGN.md §7.6)。
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field

from .model import Node


@dataclass
class GenRequest:
    node: Node
    system_prompt: str
    user_content: str
    valid_links: list[str]
    language: str
    model: str = ""
    child_links: list[str] = field(default_factory=list)   # 子单元文档名(供综合链接)


class Backend:
    name = "base"

    def generate(self, req: GenRequest) -> str:
        raise NotImplementedError


class MockBackend(Backend):
    """不调用 LLM,按输入拼一个结构正确的桩文档,用于验证编排/frontmatter/链接。"""
    name = "mock"

    def generate(self, req: GenRequest) -> str:
        n = req.node
        # 选一个非自身的合法链接做"依赖"演示
        sibling = next((l for l in req.valid_links if l != _stem(n.doc)), None)
        link = f"\n\n## 依赖关系\n相关:[[{sibling}]]" if sibling else ""
        if n.role == "overview":
            kids = ", ".join(f"[[{s}]]" for s in req.child_links) or "(无)"
            return (f"# {n.title}\n\n"
                    f"{n.title}聚合了若干子单元,提供该层的整体视角(mock 占位)。\n\n"
                    f"## 架构与组件\n子单元:{kids}\n\n"
                    f"## 阅读导航\n{kids}{link}\n")
        files = "、".join(f"`{f}`" for f in n.source_files[:8])
        more = " 等" if len(n.source_files) > 8 else ""
        cl = "CHANGELOG: mock 占位更新(源码变更)\n\n" if "增量更新单元" in req.user_content else ""
        return (cl + f"# {n.title}\n\n"
                f"{n.title} 模块,覆盖 {len(n.source_files)} 个源文件(mock 占位概括)。\n\n"
                f"## 用途与职责\n本单元包含:{files}{more}。\n\n"
                f"## 对外接口\n（mock 占位)\n\n"
                f"## 关键流程\n（mock 占位){link}\n")


class ClaudeCLIBackend(Backend):
    """调用本机 `claude -p`,system prompt 用 --append-system-prompt 注入,内容走 stdin。"""
    name = "claude"

    def __init__(self, model: str = "", timeout: int = 240):
        self.model = model
        self.timeout = timeout

    def generate(self, req: GenRequest) -> str:
        cmd = ["claude", "-p", "--append-system-prompt", req.system_prompt]
        model = self.model or req.model
        if model:
            cmd += ["--model", model]
        r = subprocess.run(cmd, input=req.user_content, capture_output=True,
                           text=True, timeout=self.timeout)
        if r.returncode != 0:
            raise RuntimeError(f"claude -p 失败 (rc={r.returncode}): {r.stderr[:400]}")
        return r.stdout


def _stem(doc: str) -> str:
    from pathlib import Path
    return Path(doc).stem


def make_backend(name: str, model: str = "") -> Backend:
    if name == "mock":
        return MockBackend()
    if name == "claude":
        return ClaudeCLIBackend(model=model)
    raise ValueError(f"未知后端: {name}(可选 mock / claude)")
