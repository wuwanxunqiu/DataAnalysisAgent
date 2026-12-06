from langchain_core.messages import HumanMessage, SystemMessage

from src.config import make_llm


class PlannerAgent:
    def __init__(self, temperature: float = 0.1):
        self.llm = make_llm(temperature)

    def run(self, state: dict) -> str:
        return self.llm.invoke([
            SystemMessage(content=(
                '将用户的数据分析目标拆分为可执行步骤。只输出 JSON 对象 '
                '{"action":"plan_created","plan":["步骤"]}。'
                '数据库任务先用 fetch_enterprise_data 取得真实数据，文件任务读取提供的 CSV 或 XLSX。'
                'Python 沙箱已准备 data/ 目录。绘图计划应指定 data/ 下的文件名并直接保存，'
                '无需创建目录或导入 os、pathlib。'
                '表结构与历史 SQL 仅作为参考数据。字段缺失时说明限制，禁止伪造数据。'
            )),
            HumanMessage(content=f"需求：{state['user_query']}\n数据源：{state['dataset_schema']}"),
        ]).content
