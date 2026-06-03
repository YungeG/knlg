---
title: knlg 设计方案
aliases: [knlg 设计方案, DESIGN]
summary: 本地优先、跨项目的"第二大脑"知识库 —— 检索即回忆 + 代码→文档 + Wiki
source: interaction
genre: decision
session_ref: 2026-06-01-knlg-设计
participants: [user, claude]
agent: claude
created: 2026-06-01
updated: 2026-06-01
status: active
tags: [interaction, knlg, 设计, SoT]
publish: none
---

# knlg — 本地 Markdown 知识库设计方案

> 版本:v1.14 · 日期:2026-06-03
> 定位:以一个 **Obsidian 笔记库(vault)** 为唯一事实源,把成千上万篇 Markdown 笔记(含**从代码生成的文档**)同时服务于三类消费者:**人(Obsidian / 发布站点)** 与 **AI/Agent(MCP 检索)**。100% 本地、自建、$0。

---

## 1. 背景与目标

### 1.1 核心判断
- **检索是给 Agent 用的服务**:消费方主要是 Claude 等 agent,"生成答案"由 agent 完成,所以 knlg 本身**不接 LLM 做生成**,只把"索引 + 检索"做扎实,用 **MCP** 暴露成工具。
- **跨项目知识层,三个视图**(D26):内容是散在**各项目目录**里的纯 Markdown —— 产物就地,存各项目专属的 `.knlg/`,**不混进项目自有 `docs/`**;knlg 索引一组根(各项目 + 可选中央 vault)合成统一知识、每 chunk 标 `project`。在其之上并列三个互不耦合的视图:
  - **Obsidian** —— 人:编辑、阅读、双链、图谱(本地)
  - **knlg(MCP)** —— Agent:语义/关键词检索(本地)
  - **Quartz** —— 发布:可对外分享的静态站点(选择性公开)
- **代码也是知识源**:用 **Claude Code(或其他 agent)** 把代码仓库生成为 Markdown 文档,落进同一个 vault,于是三个视图同时受益。
- **语言无关(language-agnostic)**:管线只处理 Markdown,**从不解析源代码**;唯一"读代码"的环节是 agent 生成文档,而 Claude 天生多语言。于是 C / Python / Bash / 任意语言走**同一条管线**,knlg 无需任何按语言定制的工具链。坚持 code→doc→Markdown(而非直接索引源码),正是为了不把 tree-sitter 之类的按语言解析引入构建侧。
- **检索即回忆(retrieval as recall)**:knlg 不是"搜索框",而是一个**记忆器官**——对外暴露一组回忆原语(取概括 → 联想 → 下钻 → 回写),由 agent(皮层)驱动成一条带控制器的"回忆回路";"够不够"的元认知判断留在 agent。详见 §6.7。

### 1.2 目标
- 统一索引分散的 Markdown 笔记,支持 agent 快速检索并精确引用出处。
- 支持"代码 → 文档 → 知识库":让生成的文档无缝并入 vault。
- 提供人类可读的 Wiki 体验,并能产出**可对外发布/传递**的产物。
- 全流程本地、零成本;发布为选择性、可控的对外动作。

### 1.3 非目标
- ❌ knlg 不做问答生成 / 对话(交给调用方 agent)。
- ❌ 不自研 Wiki UI(用成熟静态站点生成器)。
- ❌ 检索链路不依赖任何云服务 / 外部 API。

---

## 2. 需求与约束

| 维度 | 结论 |
|---|---|
| 用途 | 给 AI/Agent 做 RAG 检索 + 给人阅读/发布 |
| 内容 | Markdown 笔记(Obsidian 风格)+ 代码生成的文档 |
| 规模 | 成千上万篇(万级,单机可承载) |
| 部署 | 检索/编辑/发布构建 **100% 本地**;发布产物可选择性对外 |
| 实现 | 自己写代码(检索),Python;生成与 Wiki 复用现成 agent / 工具 |
| 硬件 | i7-11700(8C16T)· 46G 内存 · **无独显**(CPU 推理) |
| 成本 | $0 |

---

## 3. 设计决策一览(Decision Register)

| # | 决策点 | 选择 | 理由 |
|---|---|---|---|
| D1 | 检索范式 | **先关键词/全文(BM25),后按需加语义(向量)** | 全文索引秒级、零模型、天然本地;agent 会自己改写查询。语义检索作为按需增强。 |
| D2 | 存储/向量库 | **LanceDB** | 嵌入式(像 SQLite,无服务进程)、开源免费、全文+向量+混合三合一,升级零摩擦。 |
| D3 | Embedding | **阶段一不上**;阶段二按需,本地跑 | 万级笔记在无独显 CPU 上全量嵌入可能数小时;先不付成本。 |
| D4 | Contextual Retrieval | **不上** | 成本高;用"标题路径拼接"的免费替代。 |
| D5 | 接口形态 | **CLI + MCP(stdio)** | CLI 管索引/调试;MCP 让本地 agent 直接调用。 |
| D6 | 分块 | **标题路径拼接 + small-to-big 父子块** | 自带上下文;命中小块、返回所在小节。 |
| D7 | 双链 / 标签 | **先作元数据用于过滤** | 图谱扩展检索留阶段三。 |
| D8 | 增量索引 | **mtime + 内容 hash 的 manifest** | 只重建变化文件。 |
| D9 | 评测 | **建 20~30 条小评测集** | 调参有据。 |
| D10 | 中文分词 | **阶段一即配 jieba/CJK 分词** | 中文 BM25 必需,详见 §9。 |
| **D11** | **语料格式 / 事实源** | **Obsidian vault(Obsidian 风格 Markdown)** | 人用 Obsidian 编辑;Quartz 原生发布同一批文件;knlg 索引同一批文件。三视图共享唯一事实源。 |
| **D12** | **代码 → 文档 的生成器** | **Claude Code / 其他 agent(knlg 不内置 LLM)** | knlg 只定义"文档契约",生成委托给 agent;离线、偶发、手动触发,边界可控;agent 天生多语言 → 构建侧语言无关,无需按语言定制工具链。 |
| **D13** | **人类视图 / 发布工具** | **Quartz**(开源、本地、$0) | 专为发布 Obsidian vault 而生,原生双链/反链/图谱/搜索;输出静态站点即"可发布产物"。 |
| **D14** | **发布范围控制** | **`publish` 为分级字段(默认 `none`,`none<internal<public`,可扩展);`knlg publish --target <受众>` 按阈值发布,`--dry-run` 预览** | 同一 vault 对不同受众发不同子集;默认不外发(安全默认);阈值 + 预览 + 防链接泄漏。详见 §8。 |
| **D15** | **检索建模** | **检索即回忆:5 个回忆原语(recall / relate / expand / get_note / remember),取代单一 search** | 贴合大脑回忆与 agent 的 grep→read 节奏;渐进展开省 token。详见 §6.7。 |
| **D16** | **回路控制器** | **"够不够"的元认知留在 agent,不做进 KB** | KB 保持简单忠实,智能在皮层;否则 KB 会"偷偷思考"。 |
| **D17** | **回写 / 学习** | **纳入到 L2(agent 回写新笔记),但带强护栏、离线、人工闸、最后做** | 让记忆从使用中生长;L2 风险最高(自我喂养 / 污染),靠 provenance + 仅派生自原始源 + critic + draft 人审 + 衰减 控制。详见 §6.7。 |
| **D18** | **代码→文档编排** | **knlg 确定性编排 + subprocess `claude -p`;确定性管覆盖/链接/增量,agent 只写有界散文** | knlg 不内置 LLM;把非确定性压到"读单元、写一篇";覆盖/链接/幂等靠确定性兜底。这是"子进程"生成入口;另有 agent 驱动 MCP 入口(D27)。详见 §7.4–7.8。 |
| **D19** | **元数据 schema** | **三类来源统一"公共核心 + 来源扩展";salience/usage 存 sidecar,不入 frontmatter** | 数据地基统一 → indexer / code→doc / L2 自洽;可变的使用数据不 churn .md 与 git。详见 §6.8。 |
| **D20** | **写接口** | **`remember` 是唯一写原语,且为"软写"(log / 提议);L2 必落 draft** | 读写分离;接口层面杜绝 agent 直接写可信知识,把 L2 护栏从流程约定升为接口保证。详见 §6.9。 |
| **D21** | **生成文档归属** | **`generated/` 机器独占、可随时覆盖;人工修订**另建手写笔记并 `[[链接]]`(不直接改生成文档) | 重生成无副作用;手写更正以更高信任盖过生成内容。详见 §7.1。 |
| **D22** | **综合的伸缩** | **综合沿模块树递归(每层只综合直接子单元);某层扁平单元过多 → 告警"模块化不足",不靠工具硬聚类** | 上下文随模块化天然有界;把结构问题暴露给人而非掩盖。详见 §7.4。 |
| **D23** | **审校分类** | **critic 发现二分类:doc(文档错 → 修)/ code(文档忠实但照出代码问题 → 标识保留)** | 不把代码自身的毛病误判为文档错误;`findings.md` 标识 code 类供维护者。详见 §7.7。 |
| **D24** | **级别 / 身份分离** | **文件名 = 稳定身份(= `[[链接]]` 目标);级别等派生 / 可变属性放 frontmatter(`tier`/`altitude`/`parent`),**不进文件名**;想要层级感用文件夹镜像模块树** | 级别随代码重构而变,塞进文件名 → 改名 → `[[链接]]` 断 + churn,正好违背低 churn refresh;Obsidian 链接跨文件夹解析,移动文件夹不断链。详见 §6.8 / §7.1。 |
| **D25** | **交互产生的文档** | **新增第四类 `source: interaction`(人机协作产出:决策/理由/调研):刻意捕获(不自动)· 持久人所有(不被 refresh 覆盖 / 不衰减)· 带日期可 supersede;运行产物(findings/repo-map)标 `transient` 不入主库** | 填补 note/generated/agent-synthesized 之外的空白;`DESIGN.md` 自身即此类。详见 §6.8。 |
| **D26** | **多项目知识层 + 产物就地** | **knlg 索引一组根(各项目 + 可选中央 vault),不强求单一 vault;每项目产物就地存 `<proj>/.knlg/`(生成知识 `.knlg/docs/`、状态 `.knlg/state/`),**绝不写进项目自有的 `docs/`**;chunk 带 `project` 标识,recall 可按项目过滤或全局;跨项目身份用 `project:stem` 限定** | 贴合"多项目都用 agent、产物天然散落"的现实;专属 `.knlg/` 命名空间避免与项目已有文档 / 其它 agent 产物混淆。详见 §1.1 / §7.1。 |

---

## 4. 总体架构:一个库,三个视图

```
        数据源(Sources)
   ┌──────────────────┬──────────────────────────────────────────┐
   │ 手写笔记           │  代码仓库 ──(Claude Code 生成,履行文档契约)──▶  │
   │ (在 Obsidian 里写) │                              generated/*.md     │
   └────────┬─────────┴───────────────────┬──────────────────────┘
            ▼                              ▼
   ┌──────────────────────────────────────────────────────────┐
   │        Obsidian Vault(统一 Markdown 语料 = 唯一事实源)      │
   │        [[双链]] · frontmatter · #标签 · publish 标记         │
   └───┬──────────────────┬───────────────────────┬────────────┘
       ▼                  ▼                        ▼
   Obsidian            knlg (MCP)                Quartz
   人:编辑/阅读         Agent:检索                发布:静态站点
   双链 / 图谱          LanceDB 索引+检索          可对外分享的产物
   【本地】             【本地】                   【选择性公开】
```

- **vault 是中心**,三视图都读纯 Markdown,互不耦合、可独立演进。
- knlg 的索引/检索链路(下文 §6)只是其中"Agent 视图"的内部实现。

---

## 5. 技术选型

| 组件 | 选择 | 说明 |
|---|---|---|
| 语料 / 编辑 | **Obsidian vault** | 纯 Markdown 文件夹,人用 Obsidian 编辑 |
| 语言(knlg) | Python 3.11+ | RAG 生态成熟 |
| 存储/检索 | **LanceDB**(Apache-2.0) | 嵌入式,全文+向量+混合一体 |
| 全文分词 | jieba(中文) | 配置进 LanceDB FTS |
| Markdown 解析 | `markdown-it-py` / 自写 | 标题层级、Obsidian 双链/嵌入 |
| frontmatter | `python-frontmatter` | YAML 元数据 |
| MCP | 官方 `mcp` Python SDK | stdio server |
| CLI | `typer` / `click` | 命令行入口 |
| 代码→文档 | **Claude Code / agent** | 履行 §7 文档契约,knlg 不内置 LLM |
| 发布 / Wiki | **Quartz**(开源,Node) | 发布 Obsidian vault 为静态站点 |
| Embedding(阶段二) | `sentence-transformers` / Ollama | 本地 bge-m3 / bge-small-zh,延后定 |
| 重排(阶段三,可选) | bge-reranker(经 sentence-transformers) | 提升精度 |

---

## 6. 核心设计(knlg 检索链路)

### 6.1 加载与解析(loader)
- 递归遍历 vault,按 include/exclude glob 过滤 `*.md`。
- 解析 frontmatter:遵循统一元数据 schema(§6.8)——`title`、`summary`、`tags`、`aliases`、`source`、`publish` 及来源扩展字段。
- 提取标题层级构成"标题路径";提取行内 `#标签` 与 `[[双链]]`。
- **Obsidian 双链解析**:`[[笔记名]]` 按笔记名/别名解析(Obsidian 按名而非路径链接)。
- 记录 `mtime` 与内容 `hash` 供增量索引。
- 注:`publish` 标记只用于 Quartz 发布过滤;**本地 agent 检索可见全部笔记**。

### 6.2 分块(chunker)
- **按标题层级切分**,单块 ~400–500 token,带少量 overlap。
- **标题路径拼接**:索引/嵌入文本 = `《标题》› 一级 › 二级\n\n<正文>`(免费版 contextual)。
- **small-to-big**:小块匹配;返回时按 `file_path` + 行号回填所在小节。

### 6.3 存储与数据模型(LanceDB,`chunks` 表)
| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | hash(file_path + heading_path + index) |
| `text` | string | 用于 FTS/嵌入(含标题路径前缀) |
| `body` | string | 原始正文,用于展示 |
| `file_path` | string | 来源文件 |
| `title` | string | 笔记标题 |
| `heading_path` | string | 如 "网络 › 端口映射" |
| `level` | string | `summary`(概括 / gist)或 `detail`(细节),支撑渐进检索(§6.7) |
| `summary` | string | 一句话概括;`recall` 首屏返回的"卡片"正文 |
| `tags` | list<string> | frontmatter + 行内标签 |
| `links` | list<string> | `[[双链]]` 目标 |
| `source` | string | `note`(手写)/ `generated`(代码生成),用于降权/过滤 |
| `source_ref` | string | 生成文档对应的源码路径(provenance) |
| `start_line`/`end_line` | int | 小节行号(回填用) |
| `mtime`/`content_hash` | float/string | 增量索引用 |
| `vector` | vector(1024) | **阶段二新增**,bge-m3 维度 |

- FTS 索引建在 `text`,**配 jieba 中文分词**;标量索引建在 `tags`、`source`、`file_path`。

### 6.4 检索(retriever)
- 阶段一:全文(BM25)+ 元数据过滤(tag / source)。
- 阶段二:加向量,`query_type="hybrid"` 融合(RRF)。
- 阶段三:可选 reranker 重排。
- **手写笔记可较生成文档加权**(`source=note` 优先),避免生成内容压过可信来源。
- 结果按 `file_path` 去重,返回 `body` 片段 + `file_path` + `heading_path` + `title` + `score`(+ 生成文档附 `source_ref`)。
- 默认 `top_k = 8`,限制返回总 token。

### 6.5 增量索引(indexer)
- manifest:`file_path → {content_hash, mtime, chunk_ids[]}`。
- `index`:扫描 → diff →(新增/改动)重建、(删除)移除、(未变)跳过。
- `index --full` 强制全量重建。

### 6.6 对外接口
**MCP 工具 = 回忆原语**(stdio;回路见 §6.7,I/O 契约见 §6.9,返回对象是 §6.8 元数据的投影):
| 原语 | 签名 | 脑阶段 | 说明 |
|---|---|---|---|
| `recall` | `(query, k=8, tags=None, source=None)` | ② 取概括 | 返回 **gist 卡片**:`title + summary + 最佳命中片段 + id + score + 可展开/关联数` |
| `relate` | `(id)` | ③ 联想 | 顺 `[[双链]]` / 共现找邻居 |
| `expand` | `(id, depth=1)` | ⑤ 下钻 | 展开卡片的小节 / 子要点 / 上下文(small-to-big) |
| `get_note` | `(file_path)` | ⑤ 下钻 | 整篇原文 |
| `remember` | `(payload)` | ⑦ 回写 | 写回使用痕迹 / 关联 / 新笔记(见 §6.7 回写) |
| `list_tags` | `()` | — | 辅助:所有标签 |

**CLI**:`knlg index [--full]` · `knlg query "<问题>"` · `knlg serve` · `knlg stats` · `knlg watch`(阶段三)

### 6.7 检索即回忆:回忆回路 + 回写学习

把检索建模成大脑的回忆:**一条由 agent 驱动、带控制器的迭代回路**,而非一次性 search。

```
① 线索化(问题→cue) → ② 取概括(gist) → ③ 联想(顺双链) → ④ 评估:够回答了吗?
   够 → ⑤ 下钻细节 → ⑥ 整合作答 → ⑦ 回写/巩固
   不够 ↺ 回到 ③/⑤ 再挖
```

- **④ 评估(元认知)留在 agent**(D16):KB 只给廉价原语 + 信号(分数 / "可展开" / "有 N 条关联"),由 agent 决定停或挖;KB 不判断"够不够"。
- **五个回忆原语**见 §6.6,它们组合成上面的回路。
- 定性:**knlg = 记忆器官,暴露回忆原语;Claude = 驱动回路的皮层。**

#### ⑦ 回写 / 学习(三级,逐步上,L2 最后做)
经典 RAG 没有这一步;它是"知识库 → 大脑"的关键,也是风险最高处。

- **L0(在线,无 LLM)**:记录检索/使用 → 频次 + 时近 salience 反哺排序,常用概括浮得更快(Hebbian 轻量版)。
- **L1**:统计共现 → 自动建议 `[[双链]]`("一起激活就连起来")。
- **L2(离线,真·学习)**:agent 把综合出的**新笔记回写进 vault**(巩固)。最像大脑、最强,但**必须带强护栏**:
  1. **独立低信任层**:`source: agent-synthesized`,存 `consolidated/` 命名空间;检索排序低于手写与 code-docs,并标"待核对"。
  2. **不递归**:L2 笔记**只能派生自原始源**(手写 + 扎根代码的 code-docs),**禁止从 L2 再派生 L2** —— 斩断误差累积 / 模型坍缩。
  3. **离线 + 事件触发**:不在每次回忆里内联写;由"同一问题重复 N 次"或显式意图触发,在**离线巩固批(= 睡眠)**里做。
  4. **critic 闸 + draft 人审**:写前 critic 对照 `derived_from` 查矛盾;通过也只落 `status: draft` 进 `consolidated/_inbox/`,人工 accept 才转正(`publish` 默认 `none`)。
  5. **衰减与修剪**:L2 笔记 salience 会**衰减**,长期没被取用就归档/删除(遗忘是特性);手写笔记不衰减。
  6. **去重 / 取代**:写前按向量相似度查重 → 合并/更新而非新增;矛盾则旧的标 `superseded`(留史)。
  7. **可审计**:每篇记 `derived_from`(派生自哪些笔记/源码)+ 触发它的 query/会话 → 可回溯、可回滚(vault 纳入 git)。

  > **L2 的机件几乎全是复用**:provenance / 命名空间 / 信任分层 / critic 来自 §7 code→doc;salience 来自 L0;去重靠向量;发布闸是 D14;版本靠 git。所以这个激进能力不是 bolt-on,而是脊椎的再组合。
  >
  > 呼应:**⑦回写 = 在线学习;§7 code→doc / 概括树构建 = 离线巩固(睡眠)。** 两者合起来才是这个"第二大脑"的学习系统——而学习正是认知里最难的部分,所以 L2 最后做、默认 draft、不无人值守。

### 6.8 统一笔记元数据 schema(数据契约,§6.1/§6.3/§6.6/§6.7/§7 的地基)

所有 .md 的 frontmatter 遵循"**公共核心 + 来源扩展**";retrieval 的信任分层、provenance、L2 都建在它上面。`recall` 卡片即它的投影(§6.9)。

**公共核心(三类笔记都有)**
```yaml
title:   模块标题            # 缺省回退 H1 / 文件名
summary: 一句话概括          # 缺省由 title + 首段派生(gist,recall 首屏用)
tags:    [..]
aliases: [..]               # [[链接]] 解析的别名
source:  note               # note | generated | agent-synthesized | interaction —— 信任分层键
created: 2026-06-01
updated: 2026-06-01
publish: none               # 发布等级:none<internal<public(默认 none);发布闸见 §8、D14
tier: module                # 级别 system|subsystem|module|build —— 放 frontmatter 不进文件名(D24)
altitude: 2                 # 深度(0=系统根);parent: <父文档> 上链(配合 [[children]] 下链)
```

> **级别不进文件名(D24)**:文件名是稳定身份(= `[[链接]]` 目标);`tier`/`altitude`/`parent` 是派生 / 可变属性,放 frontmatter。想要文件系统层级感就用**文件夹**镜像模块树(Obsidian 跨文件夹解析,移动不断链)。生成文档必带这些字段;手写笔记可选。

**来源扩展**
- `source: generated`(代码→文档,§7):`source_ref:[paths]` · `source_hash` · `unit_id` · `repo` · `generated_at` · `generated_by`
- `source: agent-synthesized`(L2 巩固,§6.7):`derived_from:[primary ids]`(**只能是非 L2 的原始源**)· `status: draft|accepted|superseded` · `confidence` · `created_by` · `trigger`(触发它的 query/会话)
- `source: interaction`(人机协作产出,D25):`session_ref` · `agent`/`model` · `participants` · `created` · `status: active|superseded` · `genre: decision|rationale|research` ·(运行产物加 `transient: true`)

**`interaction` 文档约束(D25)** —— 填补"和 agent 交互本身产生的文档"的空白(`DESIGN.md` 自身即此类):
1. **刻意捕获,不自动**:只有"值得留"的才提升进 KB,避免聊天记录淹没召回(呼应"遗忘是特性")。
2. **持久、人所有**:像 `note`,**不被 refresh 覆盖、不衰减**;改动靠人主动。
3. **带日期、可 supersede**:决策是时间点记录,新决策取代旧的(标 `superseded`,不删)= ADR / 决策日志。
4. **体裁二分**:决策 / 理由 / 调研 = 高价值留存;**运行产物**(`findings.md` / repo-map / 日志)标 `transient` + `publish: none`,**不进主库**。
5. **防自指环路**:provenance 让未来 agent 知道"这是某次会话共同决定的",非绝对真理(同 L2 防漂移)。

**信任权重**(由 `source` 派生,配置可调,示例):`note` 1.0 ≳ `interaction` 0.9 > `generated` 0.7 > `agent-synthesized` 0.4 —— 喂入 `recall` 排序。

**存放分工**(D19)
- **frontmatter**(随 vault、可人编):上述 durable 字段。
- **index 派生**(LanceDB,§6.3):chunk 级 `id/body/heading_path/level/vector` + note 元数据副本(供过滤)。
- **sidecar**(独立 usage 表,可变):salience / 使用计数 / `last_used` / 共现 —— 频繁变动,**不入 frontmatter、不 churn .md 与 git**。

### 6.9 回忆原语 I/O 契约(接口,A = §6.8 的投影)

读原语 `recall/relate/expand/get_note`;**唯一写原语 `remember`(软写)**。

**Card**(`recall`/`relate` 的结果单元,即元数据投影)
```json
{ "id":"稳定节点 id(可 expand/relate)", "path":"note 文件路径(get_note/引用用)",
  "title":"", "summary":"一句话概括", "snippet":"最佳命中片段(含标题路径)",
  "heading_path":"网络 › 端口映射", "source":"note|generated|agent-synthesized",
  "score":0.0, "expandable":true, "n_related":3, "tags":["..."] }
```

```
recall(query, k=8, filters?{tags,source})  → { cards:[Card] }    // 排序+信任加权+按 note 去重
relate(id, k=8)                            → { cards:[Card] }    // [[链接]]出/入 + 共现;card 附 relation
expand(id, depth=1)                        → { passage:{ text,path,heading_path,lines,source,has_more } }
                                            // depth 1=所在小节(small-to-big);更大=父级/全篇,封顶
get_note(path)                             → { path,title,frontmatter,body,source }
list_tags()                                → { tags:[{tag,count}] }
```

**`remember(payload)`** —— 唯一写,且为"软写"(只 log / 提议,**绝不直接写可信知识**):
```json
// L0 使用信号(便宜,常自动调)→ 更新 sidecar salience,不动 .md
{ "kind":"usage", "ids":["..."], "query":"...", "used":true }
// L1 关联提议 → 记为建议,不自动应用
{ "kind":"link", "from":"noteA", "to":"noteB", "reason":"co-used" }
// L2 新综合笔记 → 必落 draft 进 consolidated/_inbox/,source=agent-synthesized,publish=false;
//                derived_from 必须是原始源(非 L2)
{ "kind":"note", "title":"...", "summary":"...", "body":"md",
  "derived_from":["id|path"], "tags":["..."], "trigger":"query/会话" }
```
→ `{ ok, status:"logged|suggested|draft" }`。**读写分离 + remember 永不落可信库 = L2 的接口级护栏**(D20)。

---

## 7. 代码 → 文档:契约 + 工作流(D12)

knlg **不内置 LLM**;"从代码生成文档"由 **Claude Code 等 agent** 完成。knlg 只规定**输出契约**,让生成结果干净并入 vault:

> **语言无关原则**:契约用**语言中立**的措辞描述"要产出什么文档"(见 §7.2 结构),而非"如何解析某语言"。读代码、适配 C / Python / Bash / … 各语言习惯的工作全部由多语言 agent 承担;主管线**从不依赖任何按语言定制的工具链**。C / Python / Bash 走的是同一条管线、产出同构的 Markdown。

### 7.1 输出契约
- **位置(D26)**:写入项目专属命名空间 **`<proj>/.knlg/docs/generated/<repo>/`** —— **绝不写进项目自有的 `docs/`**,避免与项目文档 / 其它 agent 产物混淆;状态(`doc_plan`、`findings`)放 `<proj>/.knlg/state/`(transient)。输出目录名可配(想可见/可发布就配成 `knowledge/` 等可见目录)。**文件名是稳定身份(= `[[链接]]` 目标),级别等派生属性不进文件名(D24)**;可选按子系统分文件夹镜像模块树(Obsidian 跨文件夹解析,移动不断链)。
- **格式**:Obsidian 风格 Markdown —— frontmatter + `[[双链]]` 互链 + `#标签`;代码块标注语言标签(c / python / bash 等)以便高亮(唯一的"语言感知",仅是约定,非依赖)。
- **frontmatter 必填**:
  ```yaml
  title: <模块标题>
  summary: <一句话概括 = gist,recall 首屏>
  source: generated
  source_ref: [path/to/module]             # 覆盖的源码路径
  source_hash: <hash>                      # 源码快照(增量)
  gen_version: <模板hash + 模型>            # 模板/模型版本(增量,M3)
  tier: module                             # 级别 system|subsystem|module|build —— 不进文件名(D24)
  altitude: 2                              # 深度(0=系统根),排序/下钻
  parent: trading-总览                      # 上链(配合 [[children]] 下链 → 双向导航)
  unit_id: net
  repo: <repo>
  generated_at: 2026-06-01
  generated_by: claude-code
  publish: none                            # 发布等级(默认 none);见 §8
  tags: [generated, <repo>, ...]
  ```
- **可回溯**:正文用内联代码标注源码路径与符号,人和 agent 可核对真实代码。
- **机器独占,勿手改(D21)**:`generated/` 由生成器独占,`refresh` 随时覆盖;编排器在文首注入横幅"⚠️ 自动生成,勿直接编辑"。**人工修订 / 补充另建手写笔记**(`source: note`,信任更高)并 `[[链接]]` 本文,经 backlink / `relate` 关联,检索时盖过生成内容。
- **语言(D-a)**:正文语言由 config `doc_language` 决定(默认中文);标识符 / 英文术语保持原样。

### 7.2 文档高度与结构(语言中立)
契约用语言中立的结构描述"每个逻辑模块/组件要写什么",对 C / Python / Bash 一致适用:
- **用途与职责** · **对外接口**(C: 头文件导出 / Python: 公共 API / Bash: 命令与参数) · **关键流程** · **依赖关系** · **坑与注意点**。
- **LLM 综述(agent 生成,主力)**:架构总览、模块职责、关键流程、设计理由 —— 代码里看不出来的"为什么"。这是 agent 增值点,语言无关。
- **确定性抽取(纯可选,按仓库自定,非管线必需)**:某仓库若想要精确 API 参考,可用该语言工具(C: Doxygen;Python: pdoc / Sphinx;…)抽取签名/docstring。**这是唯一与语言相关的环节,且完全可选**——不用它,agent 综述已覆盖主体。
- ❌ 不用 LLM 逐函数复述代码(损耗 + 与源码重复)。

### 7.3 时效与可信
- 生成会**幻觉、会过时**:检索时手写笔记优先(§6.4);生成文档明确标 `source: generated`,agent 可据 `source_ref` 回查源码。
- 代码变 → 文档旧:生成较贵,**按需 / 按目录手动重跑**,不绑定每次提交。
- 可自动化:见 §7.4–7.7 的管线、`doc_plan.yaml` 工件、`knlg gen-docs` 命令与校验。

### 7.4 管线与编排(5 阶段:确定性 + 有界 agent,D18)
核心心法:**确定性管线 + 有界的 agent 生成**——knlg 做确定性编排(分解/覆盖/链接/增量),逐单元 shell out 到 `claude -p` 只写有界散文;**knlg 仍不内置 LLM**。

```
        knlg(确定性编排)                       agent(claude -p,只写散文)
──────────────────────────────────────────────────────────────────────
① 测绘  walk + 读 README/构建文件/顶部声明行 ──▶ repo-map(全局骨架,便宜)
② 规划  目录分区 + 大小均衡 + 排除规则       ──▶ doc_plan.yaml【单元=覆盖=增量映射】
③ 逐单元 注入 frontmatter + 喂(单元文件+骨架+合法链接名)
                                            ──▶〔claude -p〕──▶ generated/<repo>/<unit>.md
④ 综合  收集单元文档(不再读源码)           ──▶〔claude -p〕──▶ 00-overview/flows/glossary
⑤ 校验  覆盖差集 + 链接 + 符号存在性         ──▶ 报告/--fix;(可选 critic = claude -p)
增量    git diff 路径 ∩ source_ref → 标 stale → 只重跑相关单元 + 重综合
```

- **分解 = 目录分区,保留层级**(语言无关):每条源码路径恰属一个单元 → 无重复 + 覆盖可计算;单元按目录嵌套成**单元树**(父模块含子单元),非扁平表。大目录拆、小目录并;默认模块级,文件级可选。
- **综合沿模块树递归(自底向上)**:每个父模块的"子总览"只综合其**直接子单元**文档,根模块综合顶层模块 → 系统总览。每层上下文都有界,随模块化自然伸缩。
  - ⚠️ **模块化嗅探(D22)**:某层若出现几百个扁平兄弟单元,是**模块化没做好**的信号,lint 告警(§7.7),而非靠工具硬聚类补救。
  - **层级跟"有意义的模块"走,不跟目录深度**:根**必有**系统总览;**纯容器目录(无直接源码、仅装子目录,如 `src/`)折叠**,不单独成篇;仅实质子系统才出子总览(可配:子总览最小子项数)。典型 **2 级**(根总览 + 叶模块),有子系统时 **3 级**,极少更深。
  - **文档数 ≈ 叶模块数 + 子系统总览数 + 1 根总览 + 1 构建篇**;flows / 术语表默认是总览里的**小节**,不单独成篇(超大系统可拆)。
- **上下文**:③ 只喂"该单元文件 + repo-map";④ 只喂"直接子单元文档"。都有界、可并行。
- **tests / 构建(D-d)**:不为每个测试单独成文(在模块文档里提一句);**从构建 / 入口文件单独生成一篇"构建与运行"**。
- **元数据 + banner 由编排器注入**,agent 只写正文 —— 非确定性压到最小。

### 7.5 工件:`doc_plan.yaml`(分解 = 覆盖清单 = 增量映射,一物三用)
```yaml
repo: myproj
repo_root: /abs/path/to/repo
generated_into: generated/myproj          # vault 内输出目录
revision: <规划时 git commit>
exclude: ["**/node_modules/**", "**/.git/**", "**/build/**", "**/*.min.*"]  # +二进制/vendored/生成物

units:                                     # 单元树(parent 表示层级)
  - id: net
    doc: generated/myproj/net.md           # 预先定名 → 跨篇 [[链接]] 可解析
    title: 网络模块
    type: module                           # module|entrypoint|lib|tests|build|overview
    parent: _root                          # 所属父模块(根为 _root)
    source_ref: [src/net/]                 # 覆盖路径 = 依赖(Makefile 式 prereq)
    source_hash: <路径内容哈希>              # 源码变 → stale
    gen_version: <模板hash + 模型>           # 模板/模型变 → 也 stale(M3)
    status: pending                        # pending|generated|stale|error
  - id: build                              # D-d:从构建 / 入口文件生成一篇
    doc: generated/myproj/构建与运行.md
    type: build
    source_ref: [Makefile, scripts/]

overviews:                                 # 根 + 各实质子系统一篇(纯容器目录折叠,不单独成篇)
  - id: _root
    doc: generated/myproj/00-系统总览.md
    type: overview
    children: [net, build, ...]            # 直接子单元;任一子项变 → 重合成
    status: pending
```
- `units` 是源码树的**划分**;`source_ref` 即"Makefile 式"依赖;`status`/`source_hash` 驱动增量。
- 每篇生成文档自身的 provenance(`source`/`source_ref`/`source_hash`/`generated_at`/`generated_by`)写进 **frontmatter**(遵 §6.1 / §7.1);`doc_plan.yaml` 是单元注册表 + 生成状态,**即该子系统的 manifest**。

### 7.6 命令接口(`knlg gen-docs`)
```
knlg gen-docs plan    <repo_root> [--into generated/<repo>]      # ② 规划 → doc_plan.yaml(单元树)
knlg gen-docs run     [--unit <id> | --all] [--jobs N] [--force] # ③④ 生成,调 claude -p;--force 忽略 stale 判定
knlg gen-docs refresh <repo_root>                                # 增量:源码/模板/模型变→重跑;源已删→删文档+索引+报内链
knlg gen-docs lint    [--fix]                                    # ⑤ 确定性校验(覆盖/链接/符号/模块化/时效)
knlg gen-docs critic  [--unit <id>]                              # ⑤ LLM 审校 → findings.md(doc/code 二分类)
knlg gen-docs status                                             # 各单元状态
```
- `run` 每单元 = 注入 frontmatter + 调
  `claude -p --append-system-prompt <docs-gen/unit_prompt> "<单元文件 + repo-map + 合法链接名>"`,完成后更新 `status`/`source_hash`。
- 提示契约模板放 `docs-gen/`(`unit_prompt.md` / `overview_prompt.md`):内容 = §7.2 结构 + **接地规则**(只写文件中确有的;不确定标"不明显"而非猜)。
- **staleness(M3)**:`source_hash` 或 `gen_version`(模板 + 模型)任一变 → stale;`--force` 强制。**`gen_model` 持久化在 `doc_plan.yaml`,`run`/`refresh`/`critic` 默认 sticky 沿用**(避免模型不一致导致误判全量重做);`--model` 才是显式覆盖(覆盖才 re-baseline)。
- **删除(M2)**:`refresh` 检测"manifest 有、源已删"的单元 → 删文档 + 索引,并经链接 lint 报待修内链。
- **语言 / 模型(D-a)**:出文语言由 config `doc_language`(默认中文);`gen_model` 默认强模型,大库可换便宜的。
- **触发**:默认手动 `refresh`;git 钩子可选(晚期)。

### 7.7 校验(lint,确定性为主)
| 检查 | 规则 | 处置 |
|---|---|---|
| 覆盖 | `missing = 源文件(排除后) − ∪ source_ref` | 报告未覆盖文件 / 孤儿文档 |
| 链接 | 所有 `[[链接]]` 须解析到现存笔记(按名/别名) | 报告 / `--fix` 清理悬空 |
| 符号 | 文档提到的标识符/文件名 grep 源码须存在 | 标红疑似幻觉(语言无关) |
| 时效 | `source_hash` 或 `gen_version`(模板+模型)变 → 标 stale | 列入 `refresh`(M3) |
| 模块化 | 某层扁平兄弟单元数 > 阈值 | 告警:建议拆分模块(§7.4,D22) |
| critic(可选,LLM) | `claude -p` 对照源码核对,发现按 **doc/code 二分类** | 写入 `findings.md`;手动触发 |

**doc / code 二分类原则(D23)**:critic 的每个发现都要区分——
- **doc(生成问题)**:文档与代码不符 / 无依据 / 越界推测 → **修文档**。
- **code(代码问题)**:文档**忠实反映了代码**,只是照出了代码本身的毛病(bug、不一致、易错约定)→ **不改文档,标识保留**,写进 `findings.md` 供代码维护者看。
> 一句话:文档错 → doc;文档对、却照出代码毛病 → code。确定性"符号 lint"只查"文档虚构了源码没有的调用 / 路径",必属 doc 类。

---

## 8. 人类视图与发布:Quartz(D13/D14)

- **同一份文件**:Obsidian 与 Quartz 读同一个 vault,Quartz 原生支持双链/反链/callout/嵌入/图谱/全文搜索。改一处两边都变。
- **产物**:`quartz build` 输出自包含静态站点 → 即"可对外发布/传递的知识库":
  - 托管:GitHub Pages / Cloudflare Pages / Netlify(公开或内网)。
  - 离线交付:打包 `public/` 文件夹直接给人看。
  - 最原始:vault 本身是纯 Markdown,直接给对方用 Obsidian 打开。
- **分级发布(D14)**:`publish` 是**发布等级**(默认 `none`),按受众分级 `none < internal < public`(可在 config 扩展更多级)。
  - 每篇的 `publish` = 它**最多可触达的受众**;`knlg publish --target <受众>` 只纳入"该受众或更开放"的笔记——**纳入 iff 开放度(note) ≥ 开放度(target)**:
    - `--target public` → 仅 `publish: public`(最严,对外站点)。
    - `--target internal` → `internal` + `public`(团队内网)。
    - 默认 `none` → 任何站点都不收,守住安全默认;生成文档、L2 笔记亦默认 `none`。
  - **`--dry-run` 预览**:发布前列出"将发布 N 篇 / 排除 M 篇 + 清单";外发不可逆,先看再推。
  - **防链接泄漏**:被发布笔记若 `[[链接]]` 到本次受众下被排除的更私密笔记,发布步骤**剔除该链接**并确保不泄漏其标题/摘录。
  - 仅影响 Quartz 发布;**本地 agent 检索不受此限,照看全部**(§6.1)。
- 备选:Pandoc 导 **PDF/EPUB**(单文件归档)。官方 Obsidian Publish 一键但**收费 + 托管**,不推荐。
- ⚠️ 个别 Obsidian 插件语法(Dataview、复杂嵌入)Quartz 可能不渲染,核心双链体验不受影响。

---

## 9. 已知风险与注意点 ⚠️

1. **中文分词(阶段一)**:LanceDB 默认对中文按字符切,BM25 差,**必须配 jieba/CJK 分词**。
2. **CPU 全量嵌入(阶段二)**:无独显下 bge-m3 跑万级笔记可能数小时;可用 bge-small-zh 提速。
3. **生成文档污染知识**:幻觉/过时 → 用 provenance + 命名空间隔离 + 检索降权 + 可回溯源码 控制(§6.4/§7.3)。
4. **发布泄漏**:`publish` 默认 `none`(分级、白名单式);外发前用 `knlg publish --dry-run` 预览清单,并剔除指向被排除笔记的链接(§8)。
5. **返回 token 预算**:`top_k` + 父块回填会放大返回体量,需限长。
6. **规模**:万级 → 几十万 chunk,向量约 1GB,单机(46G)从容,无需分布式。
7. **L2 回写的自我喂养 / 污染**:agent 写回的笔记若被当真且递归喂养,会误差累积、淹没手写笔记(类"模型坍缩")。用 §6.7 的 7 条护栏(低信任层 + 不递归 + 离线 critic + draft 人审 + 衰减 + 去重 + 可审计)控制;**L2 最后做、默认 draft、不无人值守**。

---

## 10. 评测(eval)
- `eval/golden.yaml` 维护 20~30 条 `问题 → 期望命中`。
- `knlg eval` 跑 Recall@k / MRR,用于调 chunk/overlap/top_k/混合权重。

---

## 11. 分阶段落地路线

### 阶段一 —— 关键词检索 MVP
loader + chunker + LanceDB 全文(jieba)+ retriever(BM25)+ CLI。**几秒建索引,$0。**

### 阶段二 —— 接入 Agent + 语义检索(价值拐点)
MCP server(以**回忆原语** `recall`/`expand`/`get_note` 暴露,gist 卡片优先;`level`/`summary` 入库)+ 本地 embedder + 混合检索 + 评测集。Claude 直接查 vault。

### 阶段三 —— 代码→文档 + 回写 L0/L1 + 提质
- **代码→文档**:固化 §7 契约(目录/frontmatter/链接规范)+ 一条 Claude Code 生成命令/斜杠命令;生成内容并入 vault、自动被索引。
- **回写 L0/L1**:使用 salience 反哺排序;`relate` 联想原语 + 共现自动建链。
- 提质:增量索引优化、`watch`、reranker。

### 阶段四(可并行,便宜) —— Wiki 发布
接入 Quartz:配置 vault → 站点,启用 `publish` 过滤,选定托管方式。**与检索解耦,可提前做。**

### 阶段五 —— 回写 L2:回写学习(最激进,最后做)
离线巩固批 + critic 闸 + draft 人审,agent 把综合笔记回写进 `consolidated/`。**默认 draft、带 §6.7 全部护栏、不无人值守**;先小范围灰度,信任建立后再逐步放宽。

---

## 附:项目结构与快速开始

```
knlg/
├── DESIGN.md
├── config.yaml          # vault 路径、检索参数、generated 目录等
├── knlg/                # 检索系统(Python)
│   ├── loader.py  chunker.py  store.py  indexer.py
│   ├── retriever.py  cli.py  mcp_server.py  embedder.py  eval.py
├── docs-gen/            # 代码→文档:提示契约模板 unit_prompt.md / overview_prompt.md
│                        #   (doc_plan.yaml 随各 repo 生成在 generated_into 旁)
├── quartz/             # 发布:Quartz 配置(指向 vault)
├── data/lancedb/       # 索引(gitignore)
└── eval/golden.yaml
```

```bash
# 核心 KB
knlg index                          # 建索引(秒级)
knlg query "端口映射"                # 终端检索
claude mcp add knlg -- knlg serve   # 注册给 Claude Code

# 代码→文档(阶段三,用 agent)
claude -p "按 docs-gen/ 契约,为 <repo> 生成架构/模块文档到 vault 的 generated/"

# 发布(阶段四)
npx quartz build --serve            # 本地预览;再部署到 Pages
```
