# filepath: src/agents/critic_agent.py (反思裁判智能体)
import os
from typing import Dict, Any
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

# 强制加载项目根目录的 .env 文件
load_dotenv()

# ==========================================
# 核心裁判：Critic Agent (代码审查与反思智能体)
# ==========================================

class CriticAgent:
    def __init__(self, temperature: float = 0.1):
        """
        初始化 Critic Agent，读取 .env 配置。
        作为客观裁判，低 temperature 保证了错误排查逻辑的一致性和 JSON 输出的确定性。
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

    def build_system_prompt(self) -> str:
        """
        构建裁判智能体的系统提示词。
        强制输出为严格 JSON 格式，通过 action 字段提供图编排的路由信号。
        """
        return """你是一位严谨的代码审查专家与高级数据分析裁判（Critic）。
你的任务是审查 Coder Agent 生成的 Python 代码及其在安全沙箱中的执行结果。

【审查标准】
1. 错误拦截：执行结果是否引发了 KeyError, ValueError, NameError 或 SyntaxError 等异常？
2. 逻辑验证：输出的结果是否符合常规的数据分析逻辑？

【严格执行约束】
1. 你必须以严格的 JSON 格式输出你的决策，绝对不能包含任何客套话、思考过程或多余的 Markdown 文本。
2. 你的输出将被防御性解析器提取，必须仅包含一个合法的 JSON 字典，包含 "action" 和 "feedback" 两个必填字段。
3. 如果沙箱执行成功，且结果未见明显异常，"action" 字段值必须为 "approve"，"feedback" 字段值填 "Code executed successfully."。
4. 如果沙箱执行报错，或逻辑存在明显缺陷，"action" 字段值必须为 "reject"，"feedback" 字段必须包含针对报错信息的具体修复指导意见，以便 Coder 进行重写。

【输出格式强制示例】
{
    "action": "reject",
    "feedback": "Observation 显示 KeyError: 'Date'。请检查 DataFrame 的列名，确认时间列的真实大小写名称，并修改提取代码。"
}
"""

    def run(self, state: Dict[str, Any]) -> str:
        """
        核心执行流：接收全局状态，仅提取单次任务的执行轨迹进行审查，返回大模型生成的 JSON 字符串。
        """
        # 1. 严格状态隔离读取：Critic 只关心具体的执行轨迹与报错
        scratchpad = state.get("agent_scratchpad", [])

        # 2. 构建消息流
        messages = [SystemMessage(content=self.build_system_prompt())]

        # 3. 注入防腐蚀执行轨迹
        if not scratchpad:
            messages.append(HumanMessage(content="当前暂无执行轨迹需要审查，请直接 approve。"))
        else:
            scratchpad_context = "【当前单次任务执行轨迹与沙箱反馈】\n请严格审查以下过程，决定是否打回重写：\n\n"
            for step in scratchpad:
                role = step.get("role", "unknown")
                content = step.get("content", "")
                scratchpad_context += f"[{role.upper()}]: {content}\n"
            
            messages.append(HumanMessage(content=scratchpad_context))

        # 4. 触发 LLM 推理
        response = self.llm.invoke(messages)

        return response.content