"""gen-docs MCP server(stdio)—— 让任意 agent 驱动"代码→文档"生成(中立)。

agent 连进来后:gendocs_plan → 循环 gendocs_next →〔用自己的模型生成正文〕→ gendocs_submit → gendocs_lint。
knlg 只出确定性那半(规划/组装上下文/注入元数据/写/校验),LLM 是连进来的 agent。

这是 §7 的中立入口;与子进程入口 `knlg gen-docs run --backend claude` **并存**。
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from . import session as gd

mcp = FastMCP("knlg-gendocs")


@mcp.tool()
def gendocs_plan(repo_path: str, out: str | None = None) -> dict:
    """① 规划:确定性分解一个代码仓库为单元树并返回概况。

    之后循环:gendocs_next 取下一个待生成单元 →(你生成正文)→ gendocs_submit。
    """
    return gd.plan_repo(repo_path, out)


@mcp.tool()
def gendocs_next(repo_path: str, out: str | None = None) -> dict:
    """② 取下一个待生成节点的上下文:{id, kind, title, system_prompt, content, instructions}。

    你(agent)按 system_prompt、用 content 生成该节点的 Markdown 正文,再调 gendocs_submit。
    返回 {done: true} 表示全部完成。
    """
    return gd.next_work(repo_path, out)


@mcp.tool()
def gendocs_submit(repo_path: str, id: str, body: str, out: str | None = None) -> dict:
    """③ 提交某节点的 Markdown 正文。knlg 会清洗、注入 frontmatter/banner、写文件、记状态。"""
    return gd.submit(repo_path, id, body, out)


@mcp.tool()
def gendocs_lint(repo_path: str, out: str | None = None) -> dict:
    """④ 校验生成结果(覆盖 / 链接 / 符号 / 时效 / 模块化),返回问题清单。"""
    return gd.lint_repo(repo_path, out)


def main() -> None:
    mcp.run()      # 默认 stdio


if __name__ == "__main__":
    main()
