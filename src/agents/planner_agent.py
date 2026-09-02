# filepath: src/agents/planner_agent.py (任务规划器智能体)
import os
from typing import Dict, Any
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

# 👇 新增工具导入

from src.tools.mcp_tools import fetch_enterprise_data

# 强制加载项目根目录的 .env 文件
load_dotenv()

# ==========================================
# 任务规划器：Planner Agent (需求拆解与任务编排智能体)
# ==========================================

class PlannerAgent:
    def __init__(self, temperature: float = 0.1):
        """
        初始化 Planner Agent。
        使用低 temperature 保证任务拆解的逻辑性和 JSON 格式的稳定性。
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
        
        # 👇 注入 MCP 工具配置
        self.tools = [fetch_enterprise_data]
        # 🛡️ 架构级补丁：原生提取工具名称与描述，彻底免疫 LangChain 版本断裂
        self.tool_descriptions = "\n".join([f"{t.name}: {t.description}" for t in self.tools])

    def build_system_prompt(self, dataset_schema: str) -> str:
        """
        构建规划器的系统提示词。
        强制规范输出为严格的 JSON 格式，提供清晰的任务步骤。
        """
        # 👇 扩充 Prompt，明确告知大模型它现在具备连接企业数据库的能力
        return f"""你是一位资深的数据科学项目经理与任务规划架构师。
你的任务是阅读用户的自然语言需求，将其拆解为一个清晰、线性的任务步骤列表，供下游的 Coder Agent 执行。

【当前系统能力扩展：MCP 企业数据总线】
你现在接入了系统底层数据库。如果用户的需求涉及查询外部数据，你必须先规划一步：调用工具将数据拉取到沙箱。
可用的底层工具说明：
{self.tool_descriptions}

【当前已挂载的文件数据集 Schema 摘要】
(如果用户直接上传了文件，请参考这里)：
{dataset_schema}

【严格执行约束】
1. 任务步骤应该具体、可执行。如果涉及数据库取数，请在计划中明确写出“使用 fetch_enterprise_data 工具执行 SQL 取数并存为 xxx.csv”。
2. 你必须以严格的 JSON 格式输出，绝对不能包含多余的 Markdown 文本。
3. 输出包含 "action" (固定为 "plan_created") 和 "plan" (List[str] 类型的步骤列表) 两个字段。
"""

    def run(self, state: Dict[str, Any]) -> str:
        """
        核心执行流：接收全局状态，重点读取用户对话历史与数据结构，生成任务规划 JSON。
        """
        # 1. 严格状态隔离读取 (Planner 重点关注宏观需求与数据骨架)
        chat_history = state.get("chat_history", [])
        dataset_schema = state.get("dataset_schema", "未提供具体的数据结构。")

        # 2. 构建消息流 (Message History)
        messages = [SystemMessage(content=self.build_system_prompt(dataset_schema))]

        # 载入长期对话历史
        if not chat_history:
            messages.append(HumanMessage(content="请提供你需要进行的数据分析需求。"))
        else:
            for msg in chat_history:
                if msg.get("role") == "user":
                    messages.append(HumanMessage(content=msg.get("content", "")))
                elif msg.get("role") == "agent":
                    messages.append(AIMessage(content=msg.get("content", "")))

        # 4. 触发 LLM 推理
        response = self.llm.invoke(messages)

        # 直接返回 LLM 原始文本内容，交由外层引擎的 DefensiveParser 进行安全校验与提取
        return response.content