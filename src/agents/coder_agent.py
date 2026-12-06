from langchain_core.messages import HumanMessage, SystemMessage

from src.config import make_llm
from src.memory.context_trim import format_trace


class CoderAgent:
    def __init__(self, temperature: float = 0.1):
        self.llm = make_llm(temperature)

    def messages(self, state: dict):
        trace = format_trace(state.get("agent_scratchpad", []), compact=state.get("compact_context", True))
        return [
            SystemMessage(content=(
                '执行数据分析计划。只输出 JSON 对象 {"action":"动作","code":"代码"}。'
                'python_repl 执行 Python，每次从文件重新读取所需变量。使用 pandas.read_csv 或 read_excel，'
                '用 print 输出关键结果，有绘图需求时用 plt.savefig("data/chart.png") 保存图表。'
                '数据库任务使用 fetch_enterprise_data，code 填写只读 PostgreSQL SELECT；再读取工具反馈给出的 CSV。'
                '有 Critic 修订意见时先修正对应问题。结果审核通过且任务完成后，用 final_answer 和空 code 结束。'
                '若数据源无法满足要求，用 cannot_complete 和一行原因结束。'
                '禁止伪造数据、直接连库或访问 data/ 以外的文件。'
            )),
            HumanMessage(content=f"需求：{state['user_query']}\n数据源：{state['dataset_schema']}\n执行轨迹：\n{trace}"),
        ]

    def run(self, state: dict) -> str:
        return self.llm.invoke(self.messages(state)).content
