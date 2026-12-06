import atexit
import logging
import os
import re
import shutil
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from src.agents.coder_agent import CoderAgent
from src.agents.critic_agent import CriticAgent
from src.agents.planner_agent import PlannerAgent
from src.agents.reporter_agent import ReporterAgent
from src.config import ROOT
from src.core.mcp_gateway import mcp_gateway
from src.core.state import AgentState
from src.memory.context_trim import compact_observation
from src.tools.mcp_tools import fetch_enterprise_data
from src.tools.python_repl import execute_python_code
from src.utils.json_parser import parse_defensive_json
from src.utils.sql_policy import MCPError, ReadOnlyViolation

LOG = logging.getLogger(__name__)
_resources = ExitStack()
atexit.register(_resources.close)


def task_dir(thread_id: str) -> Path:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", thread_id):
        raise ValueError("无效的任务 ID。")
    return ROOT / ".runs" / thread_id


def task_config(thread_id: str) -> dict:
    task_dir(thread_id)
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 150}


def _directory(config: RunnableConfig) -> Path:
    return task_dir(config["configurable"]["thread_id"])


def _trace(role: str, content: str) -> list:
    return [{"role": role, "content": content}]


def planner_node(state: AgentState) -> dict:
    query = state.get("user_query") or next(
        (entry["content"] for entry in reversed(state.get("chat_history", [])) if entry["role"] == "user"), ""
    )
    maximum = state.get("max_iterations", 5)
    if not query.strip() or not 1 <= maximum <= 25:
        raise ValueError("请提供分析需求，并设置 1 到 25 的执行轮数。")
    schema = state.get("dataset_schema", "")
    if state.get("data_source") == "database":
        from src.core.vector_memory import vector_memory_pool

        raw_schema = mcp_gateway.get_full_schema_text() if not schema else "[]"
        live_documents = vector_memory_pool.schema_documents(raw_schema)
        try:
            if not schema:
                hits = vector_memory_pool.search_schema(query, top_k=5)
                tables = vector_memory_pool.resolve_related_tables(raw_schema, [hit["table_name"] for hit in hits])
                schema = "\n".join(live_documents[table] for table in tables)
            if state.get("use_experience", True):
                experience = vector_memory_pool.retrieve_experience(query)
            else:
                experience = ""
        except Exception:
            LOG.warning("Qdrant 检索不可用。")
            experience = ""
        if not schema:
            schema = "\n".join(live_documents.values())
        if not schema:
            raise ValueError("数据库未提供可访问的表。")
        if experience:
            schema += f"\n历史 SQL（请核对当前表结构）：\n{experience}"

    plan = parse_defensive_json(PlannerAgent().run({"user_query": query, "dataset_schema": schema}))
    steps = plan.get("plan")
    if (plan.get("action") != "plan_created" or not isinstance(steps, list) or not steps
            or not all(isinstance(step, str) and step.strip() for step in steps)):
        raise ValueError("Planner 未返回合法的任务计划。")
    return {
        "user_query": query, "dataset_schema": schema, "task_plan": steps,
        "max_iterations": maximum, "task_status": "running",
        "agent_scratchpad": _trace("plan", "\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1))),
    }


def coder_node(state: AgentState) -> dict:
    try:
        decision = parse_defensive_json(CoderAgent().run(state))
        action, code = decision.get("action"), decision.get("code")
        if action not in ("python_repl", "fetch_enterprise_data", "final_answer", "cannot_complete"):
            raise ValueError("未知动作。")
        if not isinstance(code, str) or (action != "final_answer" and not code.strip()):
            raise ValueError("动作缺少有效的 code 字段。")
        if action == "final_answer" and not state.get("analysis_complete"):
            raise ValueError("需先取得通过审核的 Python 分析结果。")
        if action == "fetch_enterprise_data" and state.get("data_source") != "database":
            raise ValueError("当前任务未选择 PostgreSQL 数据源。")
    except ValueError as error:
        action, code = "invalid", str(error)

    return {
        "current_action": action, "current_code": code,
        "current_step": state.get("current_step", 0) + 1,
        "steps_in_window": state.get("steps_in_window", 0) + 1,
        "agent_scratchpad": _trace("coder", f"{action}\n{code}"),
    }


def sandbox_node(state: AgentState, config: RunnableConfig) -> dict:
    if state["current_action"] == "invalid":
        result = {"status": "error", "output": state["current_code"]}
    else:
        data = _directory(config) / "data"
        data.mkdir(parents=True, exist_ok=True)
        result = execute_python_code(state["current_code"], data)
    return _execution(state, result["status"], result["output"], result.get("images", []))


def mcp_node(state: AgentState, config: RunnableConfig) -> dict:
    data = _directory(config) / "data"
    data.mkdir(parents=True, exist_ok=True)
    try:
        observation = fetch_enterprise_data(state["current_code"], data, f"query_{state['current_step']}.csv")
    except ReadOnlyViolation as error:
        return _execution(state, "blocked", str(error), [])
    except MCPError as error:
        return _execution(state, "error", str(error), [])
    return _execution(state, "success", observation, [])


def _execution(state: AgentState, status: str, output: str, images: list) -> dict:
    observation = compact_observation(output, failed=status != "success") if state.get("compact_context", True) else output
    return {
        "execution_status": status, "execution_result": observation, "pending_images": images,
        "agent_scratchpad": _trace("tool_output", f"[{status}] {observation}"),
        "intervention_reason": observation if status in {"blocked", "unavailable"} else "",
    }


def critic_node(state: AgentState, config: RunnableConfig) -> dict:
    complete = False
    try:
        review = parse_defensive_json(CriticAgent().run(state))
        verdict, feedback = review.get("action"), review.get("feedback")
        if verdict not in ("approve", "reject") or not isinstance(feedback, str) or not feedback.strip():
            raise ValueError
        complete = review.get("task_complete") is True
    except ValueError:
        verdict, feedback = "reject", "审核响应格式无效，请重新检查最新执行结果。"
    if state["execution_status"] != "success":
        verdict = "reject"
    result = {
        "critic_verdict": verdict,
        "analysis_complete": verdict == "approve" and state["current_action"] == "python_repl" and complete,
        "agent_scratchpad": _trace("critic", f"[{verdict}] {feedback if state.get('use_critic_feedback', True) else ''}"),
    }
    if verdict == "reject":
        result["correction_count"] = state.get("correction_count", 0) + 1
        result["intervention_reason"] = feedback
        return result

    evidence = state["agent_scratchpad"][-2:]
    result["accepted_evidence"] = evidence
    if state["current_action"] == "python_repl":
        directory = _directory(config) / "artifacts"
        directory.mkdir(parents=True, exist_ok=True)
        images = []
        for image in state.get("pending_images", []):
            source = Path(image)
            destination = directory / f"{state['current_step']}_{source.name}"
            shutil.copyfile(source, destination)
            images.append(str(destination))
        result["file_artifacts"] = images
    elif state.get("learn_experience", True) and (_directory(config) / "data" / f"query_{state['current_step']}.csv").exists():
        from src.core.vector_memory import vector_memory_pool

        try:
            schema = state["dataset_schema"].split("\n历史 SQL（", 1)[0]
            vector_memory_pool.memorize_successful_trajectory(state["user_query"], state["current_code"], schema)
        except Exception:
            LOG.warning("已通过审核的 SQL 未能写入 Qdrant。")
    return result


def human_intervention_node(state: AgentState) -> dict:
    reason = state.get("intervention_reason") or "已达到当前执行轮数上限。"
    directive = interrupt({"reason": reason, "step": state.get("current_step", 0)})
    if not isinstance(directive, str) or not directive.strip():
        return {"task_status": "cancelled"}
    return {"steps_in_window": 0, "task_status": "running",
            "agent_scratchpad": _trace("human", directive.strip())}


def incomplete_node(state: AgentState) -> dict:
    return {"task_status": "incomplete", "intervention_reason": state["current_code"]}


def reporter_node(state: AgentState, config: RunnableConfig) -> dict:
    report = ReporterAgent().run(state)
    if not isinstance(report, str) or not report.strip():
        raise ValueError("Reporter 未返回有效的报告。")
    directory = _directory(config) / "artifacts"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "analysis_report.md"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(report, encoding="utf-8")
    temporary.replace(path)
    return {"task_status": "completed", "file_artifacts": [str(path)],
            "agent_scratchpad": _trace("reporter", f"已生成 {path.name}。")}


def route_coder(state: AgentState) -> str:
    return {
        "final_answer": "reporter_node",
        "cannot_complete": "incomplete_node",
        "fetch_enterprise_data": "mcp_node",
    }.get(state["current_action"], "sandbox_node")


def route_execution(state: AgentState) -> str:
    return "human_intervention_node" if state["execution_status"] in {"blocked", "unavailable"} else "critic_node"


def route_critic(state: AgentState) -> str:
    if state.get("analysis_complete"):
        return "reporter_node"
    if state["steps_in_window"] >= state["max_iterations"]:
        return "human_intervention_node"
    return "coder_node"


def build_graph(checkpointer):
    graph = StateGraph(AgentState)
    for node in (planner_node, coder_node, sandbox_node, mcp_node, critic_node,
                 human_intervention_node, incomplete_node, reporter_node):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "planner_node")
    graph.add_edge("planner_node", "coder_node")
    graph.add_conditional_edges("coder_node", route_coder,
                                ["reporter_node", "incomplete_node", "mcp_node", "sandbox_node"])
    for node in ("sandbox_node", "mcp_node"):
        graph.add_conditional_edges(node, route_execution, ["human_intervention_node", "critic_node"])
    graph.add_conditional_edges("critic_node", route_critic, ["human_intervention_node", "coder_node", "reporter_node"])
    graph.add_conditional_edges("human_intervention_node",
                                lambda state: END if state["task_status"] == "cancelled" else "coder_node",
                                [END, "coder_node"])
    graph.add_edge("reporter_node", END)
    graph.add_edge("incomplete_node", END)
    return graph.compile(checkpointer=checkpointer)


@lru_cache(maxsize=1)
def get_app():
    url = os.getenv("REDIS_URL")
    if url:
        from langgraph.checkpoint.redis import RedisSaver

        with ExitStack() as setup:
            saver = setup.enter_context(RedisSaver.from_conn_string(url))
            saver.setup()
            _resources.enter_context(setup.pop_all())
        return build_graph(saver)
    return build_graph(InMemorySaver())
