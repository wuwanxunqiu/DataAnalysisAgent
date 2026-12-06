from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from src.config import make_llm
from src.memory.context_trim import format_trace


class ReporterAgent:
    def __init__(self, temperature: float = 0.3):
        self.llm = make_llm(temperature)

    def run(self, state: dict) -> str:
        language = state.get("report_language", "中文")
        assets = ", ".join(Path(path).name for path in state.get("file_artifacts", []))
        evidence = format_trace(
            state.get("accepted_evidence", []), compact=state.get("compact_context", True), keep_all=True,
        )
        return self.llm.invoke([
            SystemMessage(content=(
                f"用 {language} 编写 Markdown 分析报告，包含摘要、数据说明、结果、图表、结论及局限。"
                "仅依据通过审核的观测报告事实，没有证据的指标应明确说明。"
                "使用 ![图注](文件名) 引用本次图表。"
            )),
            HumanMessage(content=f"需求：{state['user_query']}\n图表文件：{assets}\n执行证据：\n{evidence}"),
        ]).content
