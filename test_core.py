"""Regression tests exercise production entry points without model billing."""
import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from src.core.graph import build_graph, task_config, task_dir
from src.core.mcp_gateway import mcp_gateway
from src.memory.context_trim import trim_output
from src.tools.data_loader import get_dataset_schema
from src.tools.python_repl import execute_python_code
from src.utils.json_parser import DefensiveParsingException, parse_defensive_json
from src.utils.sql_policy import MCPError, ReadOnlyViolation, validate_read_only


class CoreTests(unittest.TestCase):
    def test_json_contract(self):
        self.assertEqual(parse_defensive_json('```json\n{"code":"print({})"}\n```')["code"], "print({})")
        for response in ('[]', '{}{}', ''):
            with self.assertRaises(DefensiveParsingException):
                parse_defensive_json(response)

    def test_context_retains_exception_at_tail(self):
        output = trim_output("start" + "x" * 5000 + "KeyError: Age")
        self.assertTrue(output.startswith("start"))
        self.assertTrue(output.endswith("KeyError: Age"))
        self.assertLess(len(output), 2100)

    def test_select_contract(self):
        validate_read_only("WITH test AS (SELECT 1) SELECT * FROM test")
        with self.assertRaises(ReadOnlyViolation):
            validate_read_only("UPDATE company_staff SET salary = 0")
        with self.assertRaises(ReadOnlyViolation):
            validate_read_only("SELECT 1; SELECT 2")


@unittest.skipUnless(os.getenv("DATAAGENT_INTEGRATION"), "requires local Docker and PostgreSQL")
class ServiceTests(unittest.TestCase):
    def test_mcp_returns_real_rows_and_raises_real_query_error(self):
        tables = mcp_gateway.get_available_tables()
        self.assertIn("company_staff", tables)
        self.assertEqual(int(mcp_gateway.execute_query("SELECT count(*) FROM company_staff")[0]["count"]), 100)
        with self.assertRaises(MCPError):
            mcp_gateway.execute_query("SELECT no_such_column FROM company_staff")

    def test_python_container_uses_real_csv_and_has_timeout(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "input.csv").write_text("column\n5\n7\n", encoding="utf-8")
            result = execute_python_code(
                "import pandas as pd\nprint(pd.read_csv('data/input.csv').column.sum())", data,
            )
            self.assertEqual((result["status"], result["output"]), ("success", "12"))
            self.assertEqual(execute_python_code("import os", data)["status"], "blocked")
            self.assertEqual(execute_python_code("while True: pass", data, timeout=3)["status"], "timeout")

    def test_real_executor_and_graph_repair_resume(self):
        thread = uuid4().hex
        config = task_config(thread)
        directory = task_dir(thread)
        data = directory / "data"
        data.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, directory)
        (data / "input.csv").write_text("value\n5\n7\n", encoding="utf-8")
        graph = build_graph(InMemorySaver())
        from json import dumps

        decisions = [
            {"action": "python_repl", "code": "import os"},
            {"action": "python_repl", "code": "import pandas as pd\nprint(pd.read_csv('data/input.csv')['wrong'].sum())"},
            {"action": "python_repl", "code": "import pandas as pd\nprint(pd.read_csv('data/input.csv')['value'].sum())"},
        ]
        with patch("src.core.graph.PlannerAgent") as planner, patch("src.core.graph.CoderAgent") as coder, \
                patch("src.core.graph.CriticAgent") as critic, patch("src.core.graph.ReporterAgent") as reporter:
            planner.return_value.run.return_value = '{"action":"plan_created","plan":["对 value 求和"]}'
            coder.return_value.run.side_effect = [dumps(item) for item in decisions]
            # A successful model verdict must not override the failed Python exit status.
            critic.return_value.run.return_value = '{"action":"approve","feedback":"检查 value 列。","task_complete":true}'
            reporter.return_value.run.return_value = "# 总和\n12"
            graph.invoke({
                "user_query": "对 value 求和",
                "dataset_schema": get_dataset_schema(data / "input.csv"),
                "data_source": "file",
            }, config)
            self.assertTrue(graph.get_state(config).interrupts)
            self.assertEqual(coder.return_value.run.call_count, 1)
            result = graph.invoke(Command(resume="使用 pandas 与 value 列。"), config)
        self.assertEqual(result["task_status"], "completed")
        self.assertEqual(result["correction_count"], 1)
        self.assertEqual(result["execution_result"], "12")
        self.assertTrue(Path(result["file_artifacts"][-1]).is_file())


@unittest.skipUnless(os.getenv("DATAAGENT_LIVE_TEST"), "requires local services and real LLM requests")
class LiveWorkflowTests(unittest.TestCase):
    def test_real_critic_repairs_failed_python(self):
        from src.core.graph import get_app

        thread = f"live-repair-{uuid4().hex}"
        config = task_config(thread)
        data = task_dir(thread) / "data"
        data.mkdir(parents=True)
        source = data / "input.csv"
        source.write_text("value\n5\n7\n", encoding="utf-8")
        first_code = "import pandas as pd\nprint(pd.read_csv('data/input.csv')['incorrect'].sum())"
        graph = get_app()
        graph.update_state(config, {
            "user_query": "读取 input.csv，打印 value 列的总和。",
            "dataset_schema": get_dataset_schema(source, sandbox_path="data/input.csv"),
            "data_source": "file",
            "current_action": "python_repl", "current_code": first_code,
            "current_step": 1, "steps_in_window": 1, "max_iterations": 4,
            "agent_scratchpad": [{"role": "coder", "content": first_code}],
        }, as_node="coder_node")
        result = graph.invoke(None, config)
        self.assertEqual(result.get("task_status"), "completed")
        self.assertGreaterEqual(result.get("correction_count", 0), 1)
        self.assertTrue(any("KeyError" in step["content"] for step in result["agent_scratchpad"]))
        self.assertRegex(result["execution_result"], r"\b12\b")
        print(f"Critic repair/checkpoint: {thread}")

    def test_uploaded_excel_to_chart_and_report(self):
        import pandas as pd

        from src.config import ROOT
        from src.core.graph import get_app

        thread = f"live-excel-{uuid4().hex}"
        data = task_dir(thread) / "data"
        data.mkdir(parents=True)
        source = data / "input.xlsx"
        pd.read_csv(ROOT / "data/company_staff.csv").to_excel(source, index=False)
        state = get_app().invoke({
            "user_query": "读取 Excel，按 department 统计人数与平均 salary，打印统计结果并保存平均薪资柱状图。",
            "dataset_schema": get_dataset_schema(source, sandbox_path="data/input.xlsx"),
            "data_source": "file",
        }, task_config(thread))
        self.assertEqual(state.get("task_status"), "completed")
        self.assertTrue(any(Path(file).suffix == ".png" for file in state["file_artifacts"]))
        self.assertTrue(any(Path(file).suffix == ".md" for file in state["file_artifacts"]))
        print(f"Excel/checkpoint: {thread}")

    def test_postgres_pause_resume_and_report(self):
        from langgraph.checkpoint.redis import RedisSaver

        from src.core.graph import get_app
        from src.core.vector_memory import vector_memory_pool

        vector_memory_pool.sync_database_schema(mcp_gateway.get_full_schema_text())
        self.assertIn("company_staff", vector_memory_pool.retrieve_schema("company_staff 部门薪资"))
        thread = f"live-db-{uuid4().hex}"
        config = task_config(thread)
        query = "从 company_staff 查询各部门人数和平均 salary，用 Python 打印结果并绘制平均薪资柱状图。"
        get_app().invoke({"user_query": query, "data_source": "database", "max_iterations": 1}, config)
        with RedisSaver.from_conn_string(os.environ["REDIS_URL"]) as fresh_saver:
            fresh_saver.setup()
            graph = build_graph(fresh_saver)
            paused = graph.get_state(config)
            self.assertTrue(paused.interrupts)
            self.assertEqual(paused.values["current_action"], "fetch_enterprise_data")
            self.assertEqual(paused.values["execution_status"], "success")
            self.assertEqual(paused.values["critic_verdict"], "approve")
            directive = (
                "数据已经拉取。请直接用 pandas.read_csv('data/query_1.csv')，"
                "只导入 pandas 和 matplotlib.pyplot，打印部门统计并用 plt.savefig('data/chart.png') 保存图表。"
            )
            state = graph.invoke(Command(resume=directive, update={"max_iterations": 5}), config)
        self.assertEqual(state.get("task_status"), "completed")
        self.assertTrue(any(Path(file).suffix == ".png" for file in state["file_artifacts"]))
        self.assertTrue(any(Path(file).suffix == ".md" for file in state["file_artifacts"]))
        self.assertIn("company_staff", vector_memory_pool.retrieve_experience(query))
        print(f"PostgreSQL/checkpoint: {thread}")


if __name__ == "__main__":
    unittest.main()
