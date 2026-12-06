<h1 align="center">DataAnalysisAgent</h1>

<p align="center"><strong>用自然语言分析表格和数据库，生成图表与报告。</strong></p>

<p align="center">
  <a href="#核心能力">核心能力</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#示例任务">示例任务</a>
</p>

<p align="center">
  <img src="docs/demo.png" alt="DataAnalysisAgent 展示示例数据的部门薪资分析报告与柱状图" width="100%">
</p>

## 核心能力

- **多智能体分析**　使用 LangGraph 编排规划、执行、审核和报告生成，支持 CSV、Excel 与 PostgreSQL。
- **数据库检索与取数**　使用 Qdrant 召回相关表结构和历史 SQL，通过 MCP 执行只读查询。
- **隔离执行与续跑**　生成的 Python 代码经 AST 检查后在 Docker 容器内执行，Redis 保存任务检查点。

## 快速开始

需要 **Python 3.12**、**Docker**（Linux 容器）和 **Docker Compose v2**。

```bash
git clone https://github.com/wuwanxunqiu/DataAnalysisAgent.git
cd DataAnalysisAgent
python -m venv .venv
# Bash: source .venv/bin/activate
# PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
docker compose up -d --wait
docker build -t dataanalysisagent-sandbox:local sandbox
```

将 [`.env.example`](.env.example) 复制为 `.env` 并填写 `LLM_API_KEY`。使用其他 OpenAI 兼容模型时，同时调整 `LLM_MODEL_ID` 和 `LLM_BASE_URL`。

```bash
python -m streamlit run app.py --server.address 127.0.0.1
```

打开浏览器访问 [127.0.0.1:8501](http://127.0.0.1:8501)。如需启用 PostgreSQL 的 Schema 检索，先运行 `python init_schema_pool.py`，首次运行会下载 BGE 模型。

## 示例任务

上传 [`data/company_staff.csv`](data/company_staff.csv)，输入：

> 按部门统计人数与平均薪资，绘制柱状图并生成报告。

在「运行轨迹」查看分析过程。任务完成后，页面自动打开报告。
