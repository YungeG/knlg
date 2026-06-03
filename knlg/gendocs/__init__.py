"""代码 → 文档 生成子系统(DESIGN.md §7)。

管线:① survey 测绘 → ② plan 规划(单元树)→ ③④ generate 生成+综合
     → ⑤ lint 校验。knlg 做确定性编排,生成委托给可插拔后端(claude -p / mock)。
"""
