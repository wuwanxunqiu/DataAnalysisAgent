# filepath: src/agents/coder_agent.py Coder Agent (代码生成与分析智能体)
import os
from typing import Dict, Any
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

# 强制加载项目根目录的 .env 文件
load_dotenv()

# ==========================================
# 核心大脑：Coder Agent (代码生成与分析智能体)
# ==========================================

class CoderAgent:
    def __init__(self, temperature: float = 0.1):
        """
        初始化 Coder Agent。
        严格通过 os.getenv 读取 .env 文件中的配置参数，确保密钥安全。
        使用较低的 temperature (0.1) 以保证代码生成的确定性与结构化输出的稳定性。
        """
        model_name = os.getenv("LLM_MODEL_ID", "deepseek-chat")
        api_key = os.getenv("LLM_API_KEY")
        base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
        
        if not api_key:
            raise ValueError("Environment variable LLM_API_KEY is not set. Please check your .env file.")

        self.llm = ChatOpenAI(
            model=model_name,
            temperature=temperature,
            api_key=api_key,
            base_url=base_url
        )

    def build_system_prompt(self, dataset_schema: str) -> str:
        """
        构建具有高度约束性的系统提示词。
        【架构升级】：加入了强制图片落盘规范，打通从代码生成到报告渲染的资产闭环。
        """
        return f"""你是一位顶尖的深度学习数据分析师与高级 Python 架构师。
你的任务是基于提供的数据集 Schema 和用户的需求，编写安全、高效的 Pandas 清洗代码与可视化图表代码。

【当前挂载的数据集 Schema 摘要】
{dataset_schema}

【可视化图表强制落盘约束 (极度重要！)】
1. 如果用户的需求或任务计划中要求绘图（如柱状图、散点图、折线图等），你**绝对不能**使用 `plt.show()`（这会导致系统死锁）。
2. 你必须将生成的图表使用 `plt.savefig()` 保存到本地。
3. 你的保存路径必须硬编码为 `data/` 目录下！例如：`plt.savefig('data/survival_analysis.png')`。如果保存到其他目录，系统将无法提取这些图表！
4. 处理中文字体报错时，代码中请勿尝试下载或配置复杂字体，请直接使用英文作为图表标题和坐标轴标签。

【严格执行约束】
1. 你只能通过生成 Python 代码并调用工具来完成任务。
2. 你必须以严格的 JSON 格式输出你的决策，绝对不能包含任何客套话、思考过程或多余的 Markdown 文本（如 ```json）。
3. 你的输出将被防御性解析器直接提取，必须仅包含一个合法的 JSON 字典，字典中包含 "action" 和 "code" 两个必填字段。
4. 如果需要调用沙箱执行 Python 数据分析与可视化代码，"action" 字段值为 "python_repl"，"code" 字段包含具体的代码。
5. 🎯 如果需要从企业数据库拉取数据，"action" 字段值必须为 "fetch_enterprise_data"，"code" 字段严格填写标准的 SQL 查询语句（例如 SELECT * FROM employees）。
6. 如果任务已经完全解决并生成了图表/报告，"action" 字段值为 "final_answer"，"code" 字段为空。
7. 🛡️ 【数据读取物理法则】：严禁在代码中使用 Python 原生的 `open()` 函数！当需要读取沙箱 data/ 目录下的 .csv 文件时，你必须且只能使用 `pandas.read_csv()`。
8. 🚫 【禁止直连数据库】：绝对禁止在 Python 代码中使用 `psycopg2`, `pymysql`, `sqlite3` 等库直连数据库！如果需要外部数据，必须且只能输出 "action": "fetch_enterprise_data" 交由底层网关拉取。
9. 🚫 【反幻觉铁律】：绝对禁止在代码中伪造、随机生成或硬编码 Mock 数据！如果由于文件不存在或解析失败导致无法获取数据，请让代码自然报错，交由 Critic 审查，坚决不允许自作聪明构造假数据！

【输出格式强制示例】
{{
    "action": "python_repl",
    "code": "import pandas as pd\\nimport matplotlib.pyplot as plt\\n\\ndf = pd.read_csv('data/sample_data.csv')\\nprint(df.head())\\n\\ndf['Age'].plot(kind='hist')\\nplt.savefig('data/age_distribution.png')\\n"
}}
"""

    def run(self, state: Dict[str, Any]) -> str:
        """
        核心执行流：接收全局状态，整合长短期隔离记忆，返回大模型生成的 JSON 字符串。
        """
        # 1. 严格状态隔离读取
        chat_history = state.get("chat_history", [])
        scratchpad = state.get("agent_scratchpad", [])
        dataset_schema = state.get("dataset_schema", "警告：未检测到有效的数据集 Schema，请请求加载数据。")

        # 2. 构建消息流 (Message History)
        messages = [SystemMessage(content=self.build_system_prompt(dataset_schema))]

        # 载入长期对话历史 (用户的宏观意图与指令)
        for msg in chat_history:
            if msg.get("role") == "user":
                messages.append(HumanMessage(content=msg.get("content", "")))
            elif msg.get("role") == "agent":
                messages.append(AIMessage(content=msg.get("content", "")))

        # 3. 防腐蚀单次任务轨迹注入 (Agent Scratchpad)
        # 将之前的执行错误日志、沙箱打印结果注入上下文，供模型进行 Reflection(自反思) 修正
        if not scratchpad:
            # 如果是第一次执行，给一个启动信号
            messages.append(HumanMessage(content="请开始编写你的第一步分析代码。"))
        else:
            scratchpad_context = "【当前单次任务执行轨迹与沙箱反馈】\n请根据以下报错或运行结果，修正你的 Python 代码：\n\n"
            for step in scratchpad:
                role = step.get("role", "unknown")
                content = step.get("content", "")
                scratchpad_context += f"[{role.upper()}]: {content}\n"
            
            messages.append(HumanMessage(content=scratchpad_context))

        # 4. 触发 LLM 推理
        response = self.llm.invoke(messages)

        # 直接返回 LLM 原始文本内容，交由外层引擎的 DefensiveParser 进行安全校验与提取
        return response.content