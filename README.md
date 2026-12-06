# DataAnalysisAgent

面向科研和数据分析的本地 Streamlit 应用。上传 CSV、XLSX，或选择 PostgreSQL 数据源，用自然语言发起任务。LangGraph 依次组织规划、SQL 取数或 Python 执行、Critic 审核及 Markdown 报告生成。图表和报告保存在本地任务目录。

## 主工作流

```mermaid
flowchart LR
    Planner --> Coder
    Coder --> MCP["PostgreSQL MCP 取数"]
    Coder --> Sandbox["Python 容器执行"]
    MCP --> Critic
    Sandbox --> Critic
    Critic -->|修正或继续分析| Coder
    Critic -->|分析完成| Reporter["生成 Markdown 报告"]
```

Redis 保存 LangGraph 检查点。达到执行轮数上限或触发安全拦截时，图暂停执行，用户可以提交修复指令后继续。Qdrant 提供数据库 Schema 与已审核 SQL 经验的检索。

## 本地启动

准备 Git、Python 3.12、Docker Engine 或 Docker Desktop（Linux 容器），以及 Docker Compose v2。PostgreSQL、Redis Stack 与 Qdrant 由 Compose 启动，Python 分析使用单独构建的容器镜像。

```bash
git clone https://github.com/wuwanxunqiu/DataAnalysisAgent.git
cd DataAnalysisAgent
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
docker compose up -d --wait
docker build -t dataanalysisagent-sandbox:local sandbox
```

将 `.env.example` 复制为 `.env`。PowerShell 使用 `Copy-Item .env.example .env`，Bash 使用 `cp .env.example .env`。填写 `LLM_API_KEY`，并根据供应商设置 `LLM_MODEL_ID` 和 OpenAI 兼容的 `LLM_BASE_URL`。模板使用 DeepSeek Flash，包含 Compose 演示库和本地服务地址。

```bash
python init_schema_pool.py
python -m streamlit run app.py --server.address 127.0.0.1
```

Schema 初始化通过真实 MCP 查询获取表与列定义，再将 Schema 写入 Qdrant。首次需要下载约 1.3 GB 的 `BAAI/bge-large-zh-v1.5` 模型。离线环境可设置 `BGE_MODEL_PATH` 指向完整模型目录。仅做文件分析时可以跳过 Schema 初始化。数据库结构变化后重新运行初始化脚本。

## 完成一次分析

1. 打开 Streamlit 显示的本地地址，选择 **上传文件**，上传 `data/company_staff.csv`。
2. 输入“按 department 统计人数、平均 salary，打印统计表并绘制平均薪资柱状图”，选择报告语言，点击 **启动分析**。
3. 在 **运行轨迹** 查看规划、Python 执行与审核。报告生成后，页面自动切到 **分析报告**，显示 Markdown 和图表。

验证数据库路径时，选择 **PostgreSQL** 并输入“从 company_staff 查询各部门人数和平均薪资，用 Python 打印结果并绘制柱状图”。MCP 取数保存为任务目录内的 CSV，后续 Python 步骤读取该文件。

任务链接中的 `task` 参数对应检查点。暂停时，在 **运行轨迹** 提交修复指令或终止。应用重启后，只要 Redis 和 `.runs/` 中的文件还在，就可以重新打开任务地址。一次性本地运行可以从 `.env` 移除 `REDIS_URL`，并清除同名环境变量，使用进程内检查点。

## 升级与排错

- 从初始版本升级时，在现有 `.env` 中核对 PostgreSQL 连接账号和数据库，并重新运行 `python init_schema_pool.py`。旧 PostgreSQL 卷会保留已有数据，演示表只在空卷初始化时导入。需要保留旧库时，可以为新版使用独立的 Compose 项目和卷。两套环境使用相同端口时，先停止当前占用端口的服务。
- 如果 Streamlit 报告沙箱镜像不可用，检查 Docker 是否正在运行，并重新执行上面的镜像构建命令。如果数据库查询或 Schema 初始化失败，先用 `docker compose ps` 检查服务状态，再核对 `MCP_POSTGRES_URL` 和数据库权限。
- 运行 `docker compose stop` 可停止相关服务并保留数据。保留 `.runs/` 可继续使用现有报告和任务文件。

## 执行与存储

- Python 代码先经过 AST 检查，再在无网络、受 CPU、内存、进程数量和执行时间限制的非 root 容器中运行。容器只挂载当次任务文件的临时副本，工作空间和运行记录位于忽略提交的 `.runs/`。
- PostgreSQL 工具只接收单条只读 SELECT，经本地 stdio MCP 服务的只读事务执行。单次最多返回 10,000 行。连接自有数据库时请使用独立只读账号，仅授予所需表或视图的查询权限。演示账号只用于本地 Compose。
- Schema 和 SQL 经验分别保存在 Qdrant 中。Dense 使用 BGE，稀疏召回使用 Jieba、BM25 词频和 Qdrant IDF，Qdrant 通过 Prefetch 和 RRF 融合。SQL 取数执行成功、有结果且通过 Critic 后才写入经验库。数据库切换时设置独立的 `QDRANT_COLLECTION_PREFIX`。
- 模型服务会收到任务指令、相关 Schema、样例和分析观测。只把有权限发送的数据交给配置的模型服务。LangSmith 追踪可通过 `LANGSMITH_TRACING` 自行启用。
- 应用面向本机和可信使用环境。Streamlit 和示例数据库服务绑定回环地址。对外提供服务前，需要单独设计身份认证、访问授权与多用户隔离。

## 验证与评测

`python -m unittest -v` 运行基础测试。服务启动后可以启用集成测试。真实模型闭环还需要已配置的模型服务、Redis 和 Qdrant，并会发起模型请求。

```bash
# Bash
DATAAGENT_INTEGRATION=1 python -m unittest -v
DATAAGENT_INTEGRATION=1 DATAAGENT_LIVE_TEST=1 python -m unittest -v
```

```powershell
$env:DATAAGENT_INTEGRATION = "1"
python -m unittest -v
$env:DATAAGENT_LIVE_TEST = "1"
python -m unittest -v
```

运行消融评测并保留逐题记录。

```bash
python ablation_benchmark.py --retrieval --out .runs/retrieval.jsonl
python ablation_benchmark.py --sql --out .runs/sql.jsonl
python ablation_benchmark.py --context --out .runs/context.jsonl
```

`--sql` 和 `--context` 使用真实模型请求。每次提供新的输出路径，脚本保留题目级结果、模型返回及可用的实际 Token 用量。指标口径、验证结果和已知限制见 [优化记录](OPTIMIZATION.md)。

| 评测指标 | 对照组 | 实验组 |
| --- | ---: | ---: |
| Schema Top-3 至少命中一张相关表 | 13/14 | 14/14 |
| Text-to-SQL 首轮执行结果正确 | 9/10 | 9/10 |
| 4 个配对任务的平均单轮 Prompt Token | 2,249.5 | 587.75（下降 73.9%） |
