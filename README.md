# knlg 使用说明

本地优先、跨项目的知识库:**把代码变成文档 → 索引 → 让任意 agent 通过 MCP 检索**。
设计原理见 [`DESIGN.md`](./DESIGN.md);本文只讲怎么用(基于当前实现)。

```
代码仓库 ──(claude 生成)──▶ Markdown 文档 ──(索引)──▶ 关键词+语义检索 ──(MCP)──▶ Claude / Codex / …
   gen-docs                  <proj>/.knlg/docs/        ~/.knlg/index            recall / get_note / relate
```

---

## 1. 安装

一键安装(建 venv、装齐依赖、生成 `knlg` 命令):

```bash
cd ~/agent-projs/knlg
./install.sh
```

得到命令 `~/agent-projs/knlg/.venv/bin/knlg`。让它全局可用(可选,需 `~/.local/bin` 在 PATH):

```bash
ln -sf ~/agent-projs/knlg/.venv/bin/knlg ~/.local/bin/knlg
```

> 下文都用 `knlg ...` 指这个命令。

- **生成侧**(`gen-docs`)还需本机有 `claude` CLI 并已登录(生成委托给它,knlg 不内置 LLM)。
- **检索侧**首次会自动下载 embedding 模型 `bge-small-zh-v1.5`(约 90MB)。

---

## 2. 代码 → 文档(`gen-docs`)

把一个代码仓库生成成一组 Markdown 文档,产物落在 **`<repo>/.knlg/`**(隐藏目录,绝不碰项目自有的 `docs/`)。

```bash
# ② 规划:看会生成哪些文档(单元树,3 级:系统总览 → 子系统 → 模块)
knlg gen-docs plan   ~/code/myrepo --config ~/agent-projs/knlg/config.yaml

# ③④ 生成:逐单元 + 综合(调 claude;模型从 config / plan 继承)
knlg gen-docs run    ~/code/myrepo --backend claude

# 增量刷新:只重生成改动单元(叶=patch、总览=全量),删除会清理
knlg gen-docs refresh ~/code/myrepo --backend claude

# ⑤ 校验:覆盖 / 悬空链接 / 符号(查幻觉) / 模块化 / 时效
knlg gen-docs lint   ~/code/myrepo

# ⑤ LLM 审校:把发现分成 doc(文档错→修)/ code(代码自身问题→标识)→ findings.md
knlg gen-docs critic ~/code/myrepo --unit trading.state

# 查看单元树与状态
knlg gen-docs status ~/code/myrepo
```

常用选项:`--out <dir>`(改输出根,默认 `<repo>/.knlg`)· `--unit <id>`(只处理某单元)· `--force`(强制重生成)· `--backend mock|claude`(mock 不烧 token,用于测管线)。

> **模型怎么定**:在 `config.yaml` 里写 `gen_model`(见 §5)。`plan` 时定下、写进 `doc_plan.yaml`,`run`/`refresh` 默认**沿用**——不用每次都带 `--model`。

### 两种生成入口(并存)

| 入口 | 谁出 LLM | 适合 |
|---|---|---|
| **子进程**:`knlg gen-docs run <repo> --backend claude` | knlg 调本机 `claude -p` | 无人值守 / 批量(需 claude CLI) |
| **MCP**:`knlg gen-docs serve` | **连进来的 agent 用自己的模型** | 任意 agent(Claude Code / Codex …)驱动,**不锁 claude** |

MCP 方式:agent 连上后循环 `gendocs_plan → gendocs_next(取上下文)→〔自己生成正文〕→ gendocs_submit`,knlg 只出确定性那半(规划/组装/注入 frontmatter/写/校验)。注册:

```bash
claude mcp add knlg-gendocs -- ~/agent-projs/knlg/.venv/bin/knlg gen-docs serve
# Codex: [mcp_servers.knlg-gendocs] command=".../knlg" args=["gen-docs","serve"]
```

---

## 3. 检索(`index` / `query`)

把一个或多个项目的 `.knlg/docs/` 索引进**中央索引** `~/.knlg/index`,然后检索。

```bash
# 建/重建索引(吃多个根;每篇带 project 来源)
knlg index ~/code/myrepo/.knlg/docs ~/code/other/.knlg/docs

# 检索(默认 hybrid = 关键词 + 语义,RRF 融合)
knlg query "下单前的风险检查" -k 5
knlg query "成本基础怎么算" --mode semantic        # 纯语义
knlg query "RiskGate" --mode keyword               # 纯关键词
knlg query "现金约束" --project myrepo             # 只搜某项目

# 索引统计(文档/块数,按 project / source / tier 分布)
knlg stats
```

选项:`--db <dir>`(索引位置,默认 `~/.knlg/index`)· `--mode hybrid|keyword|semantic` · `--project` · `--source note|generated|interaction` · `-k`。

> 索引目前是**全量重建**(`index` 每次重来);文档量大之后会做增量。当前规模重建只要几秒。

---

## 4. 接入 agent(MCP)

knlg 有**两个** stdio MCP server,都 provider-neutral(任何兼容 MCP 的 agent 都能用):
- **检索**:`knlg serve` —— 本节;
- **生成**:`knlg gen-docs serve` —— 见 §2「两种生成入口」(`gendocs_plan/next/submit/lint`)。

`knlg serve` 暴露 4 个检索工具:
`recall`(取概括卡片)· `get_note`(读全文)· `relate`(顺双链找关联)· `list_projects`(统计)。

**Claude Code**:
```bash
claude mcp add knlg -- $HOME/agent-projs/knlg/.venv/bin/knlg serve --db $HOME/.knlg/index
```

**Codex**(`~/.codex/config.toml`):
```toml
[mcp_servers.knlg]
command = "/home/ygguo/agent-projs/knlg/.venv/bin/knlg"
args = ["serve", "--db", "/home/ygguo/.knlg/index"]
```

接好后,agent 里直接让它 “recall 一下 xxx” 即可;它会先取概括卡片,再按需 `get_note` 读全文。

---

## 5. 配置(`config.yaml`)

```yaml
gen_model: claude-haiku-4-5-20251001   # 生成/审校用的模型(质量优先可换 opus)
doc_language: 中文                      # 生成文档语言
min_children_for_overview: 2           # 子系统成"子总览"的最小子项数
max_unit_files: 25                     # 单元文件数超此 → 过大告警
```

`gen-docs` 各命令用 `--config <path>` 指定;不传则用内置默认。

---

## 6. 文件布局

```
<repo>/.knlg/                 ← 每个项目的 knlg 产物(隐藏,可 gitignore)
├── docs/generated/*.md       生成的知识文档(machine-owned,可被 refresh 覆盖)
└── state/                    doc_plan.yaml(单元树/manifest)、findings.md(critic)

~/.knlg/index/                ← 中央检索索引(LanceDB:全文 + 向量)

~/agent-projs/knlg/
├── DESIGN.md                 设计方案(也是一篇 interaction 文档)
├── docs-gen/*.md             生成/审校的提示契约模板
└── knlg/                     源码(gendocs + retrieval)
```

四类知识来源(frontmatter `source`,影响检索信任权重):
`note`(手写 1.0)> `interaction`(人机协作 0.9)> `generated`(代码生成 0.7)> `agent-synthesized`(L2 巩固 0.4)。

---

## 7. 注意事项 / 已知限制

- **生成是离线、偶发的**:代码变了跑 `refresh`,不必每次提交都跑。
- **过大单元**:`operations.apps` 这类几十文件的目录会被标 ⚠️过大,文档可能只覆盖部分——信号是"该拆模块"。
- **悬空链接**:生成的总览可能链到比文档更细的代码符号(如 `[[core.duckdb_repo]]`),lint 会报;`lint --fix`(规划中)会把它们降级成行内代码。
- **中文检索**靠 jieba 分词;**语义检索**靠本地 bge-small-zh,纯 CPU、无需联网(除首次下模型)。
- **生成文档机器独占**:别手改 `generated/` 里的文档(refresh 会覆盖);要更正/补充,**另建笔记**链过去。
- 安装走 `./install.sh`(`pip install -e .`),`knlg` 是命令。**发布成 PyPI wheel** 还需把 `docs-gen/` 模板移进包内、用 `importlib.resources` 定位(现按源码路径,editable 安装下有效)。

---

## 8. 离线 / 内网部署

**一键打包**:联网机上跑

```bash
./bundle.sh        # → dist/knlg-offline-<版本>.tar.gz(含 代码 + 提示模板 + 模型)
```

内网机:`tar xzf …tar.gz && cd knlg && ./install.sh`(走内部 pip 镜像,模型已随包)→ `knlg index …` 重建索引。下面是其中各依赖的细节:

`pip install` 走内部镜像即可,但有**两个非 pip 的网络依赖**要单独处理:

**① Embedding 模型**(`./install.sh` 已自动处理):安装时把 `bge-small-zh-v1.5`(~90MB)抓进 **`<knlg>/.models/`**,**模型成为安装树的一部分**。内网部署只需:
- 联网机 `./install.sh`(或单跑 `knlg fetch-model`)→ 模型进 `.models/`;
- 把整个 knlg 目录(含 `.models/`)拷到内网机 → **开箱离线可用**,无需再下载、无需设环境变量;
- 可选:共享/自定义位置设 `KNLG_MODEL_CACHE`;有内部 HF 镜像设 `HF_ENDPOINT`;
- 纯关键词检索(`--mode keyword`)本就不需要模型(jieba 随包);recall 在模型缺失时会自动降级为关键词(建索引仍需模型)。

**② `claude` CLI**(仅生成侧 `gen-docs` 需要,要能访问 Anthropic API):
- 封闭内网就**先在联网机把文档生成好再迁移**(文档是纯 Markdown);检索 / MCP 这边不需要 claude。

(模型在 `.models/` 默认位置,MCP 注册无需再带模型路径环境变量。)

---

## 9. 开发 / 测试

```bash
.venv/bin/pip install -e ".[dev]"   # 装 pytest
.venv/bin/pytest -q                 # 全套 ~2 秒,无网络 / 无 claude / 无模型下载
```

测试(`tests/`,~48 个)全部用临时合成夹具,覆盖 plan 分解、refresh 增量(patch/传播/删除)、lint 校验、loader/chunker、recall(关键词 + 信任加权 + 去重)、**agent 驱动生成(session)** 等核心逻辑;生成侧用 MockBackend、检索向量用假 embedder,确定且快。
