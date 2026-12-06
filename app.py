import re
from pathlib import Path
from uuid import uuid4

import streamlit as st
from langgraph.types import Command

from src.core.graph import get_app, task_config, task_dir
from src.tools.data_loader import get_dataset_schema, read_preview
from src.tools.python_repl import IMAGE_TYPES

TABS = ("数据预览", "运行轨迹", "分析报告")

st.set_page_config(page_title="DataAnalysisAgent", layout="wide")
st.title("DataAnalysisAgent")


def render_report(report: Path, artifacts: list[str]):
    images = {Path(path).name: path for path in artifacts if Path(path).suffix.lower() in IMAGE_TYPES}
    parts = re.split(r"!\[([^\]]*)\]\(([^)]*)\)", report.read_text(encoding="utf-8"))
    columns = None
    column_index = 0
    for index in range(0, len(parts), 3):
        if parts[index].strip():
            st.markdown(parts[index])
            columns = None
        if index + 2 < len(parts):
            image = images.pop(parts[index + 2], None)
            if image and Path(image).is_file():
                if columns is None:
                    columns = st.columns(2)
                    column_index = 0
                columns[column_index].image(image, caption=parts[index + 1], use_container_width=True)
                column_index += 1
                if column_index == 2:
                    columns = None
    if images:
        st.subheader("图表")
        cols = st.columns(2)
        for index, image in enumerate(images.values()):
            if Path(image).is_file():
                cols[index % 2].image(image, use_container_width=True)


def report_file(state) -> Path | None:
    return next((Path(path) for path in state.get("file_artifacts", [])
                 if path.endswith(".md") and Path(path).is_file()), None)


def stream_task(graph, config, value, target):
    with target:
        with st.spinner("正在执行分析…"):
            for updates in graph.stream(value, config=config):
                for node, delta in updates.items():
                    if isinstance(delta, dict):
                        for step in delta.get("agent_scratchpad", []):
                            with st.expander(node):
                                st.text(step["content"])
    state = graph.get_state(config).values
    if state.get("task_status") == "completed" and report_file(state):
        st.session_state["completed_task"] = config["configurable"]["thread_id"]
        st.rerun()


with st.sidebar:
    source = st.radio("数据源", ["上传文件", "PostgreSQL"])
    upload = st.file_uploader("CSV 或 Excel", type=["csv", "xlsx"]) if source == "上传文件" else None
    language = st.radio("报告语言", ["中文", "English"])
    query = st.text_area("分析需求")
    start = st.button("启动分析", type="primary")

thread_id = st.query_params.get("task")
failure = None
entry = None

if start:
    try:
        if not query.strip() or (source == "上传文件" and upload is None):
            raise ValueError("请输入分析需求，并为文件分析上传数据。")
        thread_id = uuid4().hex
        task_input = {"user_query": query.strip(), "report_language": language,
                      "data_source": "file" if upload else "database"}
        if upload:
            suffix = Path(upload.name).suffix.lower()
            if suffix not in {".csv", ".xlsx"}:
                raise ValueError("请上传 CSV 或 XLSX 文件。")
            data = task_dir(thread_id) / "data"
            data.mkdir(parents=True)
            path = data / f"input{suffix}"
            path.write_bytes(upload.getvalue())
            task_input["dataset_schema"] = get_dataset_schema(path, sandbox_path=f"data/{path.name}")
        st.query_params["task"] = thread_id
        entry = task_input
    except Exception as error:
        failure = error

completed_here = st.session_state.pop("completed_task", None)
celebrate = completed_here is not None and completed_here == thread_id and entry is None
if celebrate:
    st.session_state["analysis_tab"] = TABS[2]
elif entry is not None:
    st.session_state["analysis_tab"] = TABS[1]
overview, trace, report_tab = st.tabs(TABS, key="analysis_tab", on_change="rerun")

if upload is not None and not thread_id:
    with overview:
        try:
            upload.seek(0)
            st.dataframe(read_preview(upload, nrows=100), use_container_width=True)
        except Exception:
            st.warning("无法预览此文件。请检查文件格式和内容。")

if entry is not None:
    try:
        stream_task(get_app(), task_config(thread_id), entry, trace)
    except Exception as error:
        failure = error

if thread_id:
    try:
        config = task_config(thread_id)
        graph = get_app()
        snapshot = graph.get_state(config)
        state = snapshot.values
        with overview:
            for path in (task_dir(thread_id) / "data").glob("input.*"):
                try:
                    st.dataframe(read_preview(path, nrows=100), use_container_width=True)
                except Exception:
                    st.warning("暂时无法显示文件预览。")
            if state.get("data_source") == "database":
                st.text(state.get("dataset_schema", ""))
        if snapshot.interrupts:
            with trace:
                st.warning(snapshot.interrupts[0].value["reason"])
                with st.form("resume"):
                    directive = st.text_area("修复指令")
                    resume = st.form_submit_button("继续任务")
                    cancel = st.form_submit_button("终止任务")
                if resume or cancel:
                    if resume and not directive.strip():
                        st.error("请输入修复指令。")
                    else:
                        stream_task(graph, config, Command(resume=directive if resume else ""), trace)
                        st.rerun()
        elif snapshot.next and not start:
            with trace:
                if st.button("从上次检查点重试"):
                    stream_task(graph, config, None, trace)
                    st.rerun()
        with trace:
            if not start:
                for step in state.get("agent_scratchpad", []):
                    with st.expander(step["role"]):
                        st.text(step["content"])
        with report_tab:
            artifacts = state.get("file_artifacts", [])
            report = report_file(state)
            if report:
                render_report(report, artifacts)
                if celebrate:
                    st.balloons()
            elif state.get("task_status") in {"incomplete", "cancelled"}:
                st.warning(state.get("intervention_reason") or "任务已终止。")
            elif not state:
                st.info("未找到该任务的检查点。")
            else:
                st.info("报告将在分析完成后显示。")
    except Exception as error:
        failure = failure or error

if failure:
    st.error(f"任务失败（{type(failure).__name__}）。" + (f" {failure}" if isinstance(failure, ValueError) else " 请检查模型及本地服务配置。"))
