from langchain_core.messages import HumanMessage, SystemMessage

from src.config import make_llm
from src.memory.context_trim import format_trace


class CriticAgent:
    def __init__(self, temperature: float = 0.1):
        self.llm = make_llm(temperature)

    def messages(self, state: dict):
        trace = format_trace(state["agent_scratchpad"][-3:], compact=state.get("compact_context", True))
        return [
            SystemMessage(content=(
                '核对最新步骤是否成功且符合需求。SQL 取数只审核取数步骤。'
                '检查聚合、筛选、图表和虚构结果。失败时提供具体修订建议。'
                '若本次为 Python 分析且用户要求都已完成，设置 task_complete 为 true。'
                'SQL 取数、部分完成或失败时，task_complete 为 false。'
                '只输出 JSON 对象 {"action":"approve 或 reject","feedback":"审查意见","task_complete":false}。'
            )),
            HumanMessage(content=f"需求：{state['user_query']}\n数据源：{state['dataset_schema']}\n{trace}"),
        ]

    def run(self, state: dict) -> str:
        return self.llm.invoke(self.messages(state)).content
