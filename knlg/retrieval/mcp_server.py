"""MCP server(stdio)—— 把回忆原语暴露给 Claude 等 agent(DESIGN.md §6.6/§6.9)。

让 agent 直接 recall 知识库:先取概括卡片 → 按需 get_note 读全文 / relate 顺双链。
索引库路径从 env KNLG_DB(或默认 ~/.knlg/index)读。
"""
from __future__ import annotations

import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from . import store

DB = Path(os.environ.get("KNLG_DB", str(Path.home() / ".knlg" / "index")))
mcp = FastMCP("knlg")


@mcp.tool()
def recall(query: str, k: int = 8, project: str | None = None,
           source: str | None = None) -> list[dict]:
    """按关键词从知识库回忆相关知识,返回概括卡片(title/summary/snippet/path/source/project/score)。

    用法:先用 recall 取概括;不够再用 get_note 读全文、relate 顺双链找关联。
    可用 project 只搜某项目,source 只搜某来源(note/generated/interaction/...)。
    """
    return store.recall(DB, query, k, project, source)


@mcp.tool()
def get_note(path: str) -> str:
    """读取某篇笔记的完整内容。path 取自 recall / relate 卡片的 path 字段。"""
    return store.get_note(DB, path) or f"(未找到: {path})"


@mcp.tool()
def relate(path: str, k: int = 8) -> list[dict]:
    """找与某篇笔记相关的笔记(顺其 [[双链]]),返回卡片。path 取自卡片的 path。"""
    return store.relate(DB, path, k)


@mcp.tool()
def list_projects() -> dict:
    """列出已索引的项目与统计(文档/块数、按项目/来源/级别分布)。"""
    return store.stats(DB)


def main() -> None:
    mcp.run()      # 默认 stdio


if __name__ == "__main__":
    main()
