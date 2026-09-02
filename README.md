# wuwanxunqiu-DataAnalysisAgent

> 📊 智能实验数据分析与可视化助手 —— 基于 LangGraph 与安全沙箱的企业级全栈多智能体系统

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![LangGraph](https://img.shields.io/badge/LangGraph-State_Machine-orange)](https://python.langchain.com/docs/langgraph)
[![DeepSeek](https://img.shields.io/badge/LLM-DeepSeek_V4-brightgreen)](https://deepseek.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 📖 项目简介

`wuwanxunqiu-DataAnalysisAgent` 是一个专为深度学习科研与复杂数据挖掘场景设计的自动化分析全栈智能体系统。它能够自动解析海量实验日志、提取核心指标、安全执行数据清洗代码，并最终生成具备严谨学术格式的 Markdown 分析报告与交互式可视化图表。

本系统彻底摒弃了传统的单线 ReAct 循环，采用 **LangGraph 状态机架构** 实现 Planner、Coder 与 Critic 多智能体的协同流转。结合 Redis 持久化记忆与零信任代码沙箱，有效解决了大模型在复杂长流程分析中容易产生的逻辑失控、死循环以及宿主机越权风险。


## ✨ 核心工程亮点

- **⚙️ DAG 状态机编排与异常熔断 (LangGraph & HOTL)**：将分析任务拆解为高维执行图，支持 `Planner -> Coder -> Critic -> Reporter` 的闭环多步推理与成果编译。内置 `exception_gateway_router` 智能异常断点网关，实时感知安全拦截、死循环或毁灭性数据操作（如 Drop/Delete）并触发物理挂起。通过引入 Redis Checkpointer 实现毫秒级断点续传与“异常驱动型人机协同（Exception-Driven HOTL）”，响应工业 AI 正式从 Copilot 副驾驶时代迈入 Autopilot 自主驾驶时代。
- **🧬 混合检索与无监督自进化 (Hybrid RAG & RRF Fusion)**：突破传统纯语义检索对关键字不敏感的盲区，首创 **Dense (BGE离线语义) + Sparse (本地 BM25 稀疏词频) 双通道混合记忆池**。内置“业务停用词黑洞”与 $TF_{saturated}$ 词频饱和度函数，依托 Qdrant 原生 Prefetch 预查询与 **RRF (Reciprocal Rank Fusion 倒数排序融合)** 引擎，彻底根除 SQL 关键字混淆（如 MAX/MIN/COUNT 排他）与表别名失真。在 Critic 审批通过时静默沉淀 SQL 黄金三元组，实现 Zero-Shot 到 Few-Shot 的自主进化，系统“越用越聪明”。
- **⚡ 懒加载管线与异步零冲突 (Lazy Loading & Pipe Isolation)**：针对多进程通信与高维模型加载的系统级竞态冲突，重构向量中枢为延迟懒加载单例（Lazy Loading Singleton）。实现模块导入 0ms 耗时，彻底杜绝主线程同步阻塞与 Python Asyncio 事件循环饥饿，保障 MCP 底层 Stdio 标准流管道在复杂数据库穿透任务中的毫秒级稳定通信。
- **🛡️ 零信任安全沙箱 (Zero-Trust Sandbox)**：内置 `AST_Checker` 与 `python_repl` 工具，在执行 Python 代码前进行前置语法树校验（拦截 `os.system` 等高危网络/文件指令），并在运行时强制引入 Timeout 与 OOM 熔断机制。同时具备基于精确物理时间戳的图表资产自动探测捕获能力。
- **🧠 记忆防腐蚀机制 (Context Anti-Corrosion)**：针对超长 DataFrame 输出与数千行报错 Traceback，独创记忆动态截断算法，将无效噪音过滤 90%，有效防止大模型上下文溢出（OOM）。
- **👁️ 全链路可观测性 (AgentOps)**：原生集成 `LangSmith`，提供毫秒级的 Token 消耗监控与 Thought-Action 轨迹可视化追踪，为大模型 Prompt 调优提供底层数据支撑。
- **🔌 企业级数据总线 (MCP Integration)**：基于 Anthropic 提出的标准化 Model Context Protocol 构建了意图驱动的数据网关。系统严格遵循“最小权限与数据隔离”原则，大模型仅能通过预定义的工具发起数据拉取请求，拉取后的数据被强制挂载至零信任沙箱目录再进行 Python 清洗，彻底杜绝了 SQL 注入与沙箱逃逸风险。

## 🛠️ 全栈技术架构 (Tech Stack)

本项目采用了现代化企业级 AI 应用标准架构，涵盖模型编排、RAG 检索增强、安全执行与交互前端：

- **🧠 核心大脑与推理引擎**: 
  - `DeepSeek-V4-Flash` (提供超高性价比的逻辑推理与代码生成能力)
  - `LangGraph` (基于 DAG 状态机的可控多智能体工作流编排)
- **🧬 混合 RAG 检索与记忆中枢 (Hybrid Memory & RAG)**: 
  - `Qdrant (v1.8+)` (高性能向量数据库，深度应用 Prefetch 预检索与原生 RRF 倒数排序融合引擎)
  - `HuggingFace (BAAI/bge-large-zh-v1.5)` (提供完全本地化的 1024 维高精度文本密集语义向量特征提取)
  - `Jieba (Local BM25 Encoder)` (零依赖的本地中文稀疏关键词词频编码器，集成词频饱和度公式与停用词黑洞)
  - `Redis / MemorySaver` (基于 LangGraph Checkpointer 实现断点续传与 HOTL 状态总线，支持版本断裂自适应兼容降级)
- **⚙️ 数据总线与安全沙箱**: 
  - `Model Context Protocol (MCP)` (标准化数据总线，实现 PostgreSQL 等企业库的安全隔离穿透)
  - `Pandas` / `Matplotlib` (结构化数据处理与学术级图表渲染)
  - `Python AST` (抽象语法树前置拦截) + `Local Sandbox` (防越权安全隔离执行自研沙箱)
- **🚀 交互展示与全链路观测**:
  - `Streamlit` (构建现代化 Data Agent 交互型前端 UI，支持流式 Markdown 与双列图文渲染)
  - `LangSmith` (全链路 AgentOps 轨迹追踪与 Token 消耗监控)
  - `Docker Compose` (基础基建微服务一键容器化部署)

## 🚀 快速开始

### 1. 前置环境要求
- Python 3.10+ (强烈推荐使用 Conda 虚拟环境)
- **Node.js (npm/npx)**: 必装项，用于底层启动官方 MCP 协议服务器。
- **Docker & Docker Compose**: 必装项，用于一键拉起 Redis 状态总线、Qdrant 记忆中枢与 PostgreSQL 测试靶场。

### 2. 获取代码与依赖安装
```bash
# 克隆仓库并进入目录
git clone [https://github.com/你的用户名/wuwanxunqiu-DataAnalysisAgent.git](https://github.com/你的用户名/wuwanxunqiu-DataAnalysisAgent.git)
cd wuwanxunqiu-DataAnalysisAgent

# 创建并激活独立的虚拟环境
conda create -n data_agent python=3.10 -y
conda activate data_agent

# 安装核心依赖
pip install -r requirements.txt

# 配置环境变量 (请在 .env 中填入必需的 API Key)
cp .env.example .env

### 3. 基础设施启动 (状态总线与记忆中枢)
本项目依赖 Redis 作为状态机的持久化 Checkpointer，并依托 Qdrant 构建长效 RAG 记忆。
```bash
# 在项目根目录首次拉起所有底层基础设施
docker-compose up -d

# 注：日常开发中，若容器未被销毁，仅需执行 `docker-compose start` 唤醒即可保留所有数据。
# 执行记忆预热脚本首次运行或表结构变更时执行
python init_schema_pool.py

# 启动基于 Streamlit 的 AgentOps 控制台
streamlit run app.py