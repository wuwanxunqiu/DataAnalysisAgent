# filepath: app.py (全量 Streamlit 前端交互舱入口) 运行 Streamlit run app.py
import streamlit as st
import pandas as pd
import os
import re
import uuid  # <--- 新增这行，用于生成唯一任务ID

from src.core.graph import app as agent_app
from src.tools.data_loader import get_dataset_schema

st.set_page_config(
    page_title="DataAnalysisAgent | 智能分析中枢",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

DATA_DIR = "data"
if not os.path.exists(DATA_DIR):
    os.makedirs(DATA_DIR)

# ==========================================
# 0. 核心公共组件：行内图像智能双列解析算法
# ==========================================
def render_academic_markdown_with_inline_assets(md_text: str, file_artifacts: list):
    """
    智能流式拦截解析器：自动检测连续图片并实施【一行两图】双列排版。
    附带严格居中的中英双语图注 (图 X: fig X)。
    """
    img_pattern = r"\!\[(.*?)\]\((.*?)\)"
    parts = re.split(img_pattern, md_text)
    
    cursor = 0
    img_counter = 1
    
    # 双列排版状态控制器
    current_row_cols = None
    col_idx = 0
    
    while cursor < len(parts):
        text_block = parts[cursor]
        
        # 1. 渲染文字块
        if text_block.strip():
            # 如果遇到正常的文字分析段落，打断当前的双列布局，恢复全宽文本
            current_row_cols = None
            col_idx = 0
            st.markdown(text_block)
            
        # 2. 渲染截获的图片
        if cursor + 1 < len(parts):
            alt_text = parts[cursor + 1]
            filename = parts[cursor + 2]
            
            matched_physical_path = None
            for artifact_path in file_artifacts:
                if os.path.basename(artifact_path) == filename:
                    matched_physical_path = artifact_path
                    break
            
            if matched_physical_path and os.path.exists(matched_physical_path):
                # 如果没有激活的列布局，创建新的一行 (包含两列)
                if current_row_cols is None:
                    current_row_cols = st.columns(2)
                    col_idx = 0
                    
                with current_row_cols[col_idx]:
                    with open(matched_physical_path, "rb") as img_file:
                        img_bytes = img_file.read()
                    
                    # 渲染图片
                    st.image(img_bytes, use_column_width=True)
                    
                    # 1. 动态获取当前报告选择的语言环境
                    current_lang = "中文"
                    if st.session_state.get("final_state") is not None:
                        current_lang = st.session_state.final_state.get("report_language", "中文")
                    
                    # 2. 核心判定：中文模式用“图 X”，英文模式用“Fig X”，绝对不同时出现
                    caption_label = f"图 {img_counter}" if current_lang == "中文" else f"Fig {img_counter}"
                    caption_content = alt_text if alt_text.strip() else filename
                    
                    # 3. 居中渲染纯正的单语图注
                    caption_html = f"<div style='text-align: center; color: #555; font-size: 15px; margin-top: -5px; margin-bottom: 20px; font-family: \"Times New Roman\", SimHei, sans-serif;'><b>{caption_label}: {caption_content}</b></div>"
                    st.markdown(caption_html, unsafe_allow_html=True)
                
                img_counter += 1
                col_idx += 1
                
                # 如果这行两列都排满了，清空状态，下一张图将换行
                if col_idx >= 2:
                    current_row_cols = None
            else:
                st.caption(f"🖼️ *[Plot Asset Intact but rendering delayed: {filename}]*")
                
            cursor += 3
        else:
            cursor += 1
        
        
# ==========================================
# 1. 初始化 Session State 状态锁
# ==========================================
if "current_file_path" not in st.session_state:
    st.session_state.current_file_path = None
if "agent_run_complete" not in st.session_state:
    st.session_state.agent_run_complete = False
if "final_state" not in st.session_state:
    st.session_state.final_state = None
if "show_balloons" not in st.session_state:
    st.session_state.show_balloons = False
if "active_tab_index" not in st.session_state:
    st.session_state.active_tab_index = 0
if "is_running" not in st.session_state:
    st.session_state.is_running = False
# 🎯 架构级修复 1：新增指令快照锁
if "frozen_user_query" not in st.session_state:
    st.session_state.frozen_user_query = ""

# ==========================================
# 2. 侧边栏：控制流参数注入
# ==========================================
with st.sidebar:
    st.title("🧠 DataAnalysisAgent")
    st.markdown("基于 LangGraph 的全栈多智能体数据分析系统")
    st.markdown("---")
    
    st.subheader("1. 📁 数据源上传")
    uploaded_file = st.file_uploader("支持 CSV 或 Excel 格式", type=["csv", "xlsx"])
    
    st.subheader("2. 🌐 报告语言选择")
    selected_language = st.radio("最终学术报告输出语言：", ["中文", "English"], index=0)
    
    st.subheader("3. 🎯 分析指令")
    user_query = st.text_area(
        "请输入您的自然语言分析需求：", 
        height=150,
        key="user_query_input", # 🎯 架构级修复 2：绑定组件状态锁，确保字眼永久保留在框内 
        placeholder="例如：\n1. 检查数据的缺失值。\n2. 分析不同类别的生存率并绘制柱状图。\n3. 生成详细的数据洞察报告。"
    )
    
    start_btn = st.button("🚀 启动智能分析", type="primary", use_container_width=True)

# ==========================================
# 3. 拦截式动态动画渲染器
# ==========================================
if st.session_state.show_balloons:
    st.balloons()
    st.session_state.show_balloons = False

# ==========================================
# 4. 主页面：程序控制型动态导航栏
# ==========================================
st.markdown("### 📊 分析工作台")

c1, c2, c3 = st.columns(3)
with c1:
    if st.button("📋 数据概览", use_container_width=True, type="primary" if st.session_state.active_tab_index == 0 else "secondary"):
        if not st.session_state.is_running:
            st.session_state.active_tab_index = 0
            st.rerun()
with c2:
    if st.button("🕵️ 智能体运行轨迹", use_container_width=True, type="primary" if st.session_state.active_tab_index == 1 else "secondary"):
        if not st.session_state.is_running:
            st.session_state.active_tab_index = 1
            st.rerun()
with c3:
    if st.button("📄 最终学术报告", use_container_width=True, type="primary" if st.session_state.active_tab_index == 2 else "secondary"):
        if not st.session_state.is_running:
            st.session_state.active_tab_index = 2
            st.rerun()

st.markdown("---")

# ==========================================
# 5. 触发 Agent 按钮逻辑
# ==========================================
if start_btn:
    if not user_query.strip():
        st.sidebar.error("⚠️ 请输入分析指令！")
    else:
        # 🛡️ 架构级防线 1：意图与资源匹配校验 (Intent-Resource Matching)
        has_local_file = st.session_state.current_file_path is not None
        
        # 定义 MCP 外部数据请求的显式授权触发词 (安全白名单)
        mcp_intent_keywords = ["数据库", "表", "MCP", "外部", "SQL", "查询", "连库", "拉取"]
        has_mcp_intent = any(keyword in user_query for keyword in mcp_intent_keywords)
        
        # 核心逻辑：没传文件，且没有授权连库意图 -> 坚决拦截！
        if not has_local_file and not has_mcp_intent:
            st.sidebar.error("🚨 未上传文件，且指令中未包含授权连库的关键词。")
        elif not has_local_file and has_mcp_intent:
            # 🛡️ 架构级防线升级：主动探查 + 强制意图澄清 (Active Clarification)
            from src.core.mcp_gateway import mcp_gateway
            available_tables = mcp_gateway.get_available_tables()
            
            # 校验用户指令中是否明确包含了企业库里真实存在的表名
            intent_is_clear = any(table in user_query for table in available_tables)
            
            if not intent_is_clear:
                tables_str = ", ".join(available_tables) if available_tables else "未检测到任何可用表"
                st.sidebar.warning(
                    f"💡 **指令不够明确 (已拦截)**\n\n"
                    f"为了防止 AI 凭空伪造数据，您必须在指令中明确指定要分析的表名。\n\n"
                    f"📂 **当前数据库包含以下真实表：**\n`{tables_str}`\n\n"
                    f"👉 请修改左侧指令（如：'请拉取 {available_tables[0] if available_tables else '某某'} 表的数据并进行分析'），然后再次点击启动。"
                )
            else:
                # 校验通过：意图清晰且明确指向了存在的表，允许启动！
                st.session_state.frozen_user_query = user_query # 🎯 架构级修复 3：快照锁定当前任务指令
                st.session_state.current_thread_id = f"mission_{uuid.uuid4().hex[:8]}"
                st.session_state.agent_run_complete = False
                st.session_state.final_state = None
                st.session_state.show_balloons = False
                st.session_state.active_tab_index = 1
                st.session_state.is_running = True
                st.session_state.resume_pending = False  
                st.rerun()
        else:
            # 校验通过：生成全链路 Thread ID，启动系统
            st.session_state.frozen_user_query = user_query # 🎯 架构级修复 3：快照锁定当前任务指令
            st.session_state.current_thread_id = f"mission_{uuid.uuid4().hex[:8]}"
            st.session_state.agent_run_complete = False
            st.session_state.final_state = None
            st.session_state.show_balloons = False
            st.session_state.active_tab_index = 1
            st.session_state.is_running = True
            st.session_state.resume_pending = False  
            st.rerun()

# ==========================================
# 6. 分流视图容器渲染逻辑
# ==========================================
if st.session_state.active_tab_index == 0:
    if uploaded_file is not None:
        try:
            save_path = os.path.join(DATA_DIR, uploaded_file.name)
            with open(save_path, "wb") as f:
                f.write(uploaded_file.getbuffer())
            st.session_state.current_file_path = save_path
            
            if uploaded_file.name.endswith('.csv'):
                df_preview = pd.read_csv(save_path, nrows=100)
            else:
                df_preview = pd.read_excel(save_path, nrows=100)
                
            st.success(f"✅ 数据源 `{uploaded_file.name}` 正常挂载。")
            st.dataframe(df_preview, use_container_width=True)
        except Exception as e:
            st.error(f"数据载入错误: {e}")
    else:
        st.info("👈 请在左侧控制中枢上传您需要分析的原始实验日志或 CSV 数据集。")

elif st.session_state.active_tab_index == 1:
    if st.session_state.is_running:
        log_container = st.container()
        # schema = get_dataset_schema(st.session_state.current_file_path)
        if st.session_state.current_file_path:
            schema = get_dataset_schema(st.session_state.current_file_path)
        else:
            # 🎯 架构升级：接入 Qdrant 向量记忆池进行精准 RAG 召回
            from src.core.vector_memory import vector_memory_pool

            # 🎯 架构级修复 4：使用【快照】去记忆池中进行语义检索
            retrieved_memory = vector_memory_pool.retrieve_schema(st.session_state.frozen_user_query)
            
            schema = (
                "⚠️ 【安全环境通知】：当前分析任务基于 MCP 企业数据库（未挂载本地文件）。\n"
                "🧠 【Qdrant 记忆池精准召回】：根据用户的意图，系统为您检索到了以下高度相关的真实表结构与历史经验：\n"
                "------------------------\n"
                f"{retrieved_memory}\n"
                "------------------------\n"
                "🎯 【强制纪律】：\n"
                "1. 你必须严格使用上述记忆池召回的表名和字段名，编写 SQL 以使用 `fetch_enterprise_data` 工具拉取数据。\n"
                "2. 严禁凭空伪造字段！如果用户需要的字段在上述 Schema 中不存在，请在你的代码规划中进行规避或处理。"
            )
        
        initial_state = {
            "chat_history": [{"role": "user", "content": st.session_state.frozen_user_query}],
            "agent_scratchpad": [],
            "user_query": st.session_state.frozen_user_query,
            "task_plan": [],
            "current_task_idx": 0,
            "dataset_schema": schema,
            "generated_code": "",
            "execution_result": "",
            "execution_status": "",
            "file_artifacts": [],
            "retry_count": 0,
            "max_iterations": 5, 
            "current_step": 0,
            "sender": "user",
            "current_action": "",
            "current_code": "",
            "report_language": selected_language
        }
        
        last_known_state = initial_state
        
        # 👇 架构级补丁 3：装配 LangGraph 必需的线程上下文配置
        thread_config = {"configurable": {"thread_id": st.session_state.current_thread_id}}
        
        # 👇👇👇 架构升级：动态判断是“全新启动”还是“从断点唤醒”
        # 如果是唤醒，必须传递 None 给 stream，让 LangGraph 从 Redis 自动读取最新快照往下跑
        stream_input = None if st.session_state.get("resume_pending", False) else initial_state

        try:
            with st.spinner("多智能体协同推理中，正在全自动解析、自愈并清洗数据..."):
                for output in agent_app.stream(stream_input, config=thread_config):
                    for node_name, node_state in output.items():
                        
                        # 🛡️ 架构级补丁 1：幽灵逗号陷阱防御 (Defensive Tuple Parser)
                        # 如果 node_state 被错误打包成 tuple，强制剥离提取第一个 dict 元素
                        if isinstance(node_state, tuple):
                            node_state = node_state[0] if (node_state and isinstance(node_state[0], dict)) else {}
                            
                        # 确保解析后确实是字典再进行 .items() 遍历
                        if not isinstance(node_state, dict):
                            continue

                        for key, value in node_state.items():
                            if key in ["agent_scratchpad", "file_artifacts"] and key in last_known_state:
                                last_known_state[key] = last_known_state[key] + value
                            else:
                                last_known_state[key] = value
                        
                        with log_container.expander(f"🟢 节点流转完成: {node_name}", expanded=True):
                            if "agent_scratchpad" in node_state and len(node_state["agent_scratchpad"]) > 0:
                                latest_log = node_state["agent_scratchpad"][-1]
                                role = latest_log.get("role", "system")
                                content = latest_log.get("content", "")
                                
                                if role == "system":
                                    st.info(content)
                                elif role == "llm":
                                    st.code(content, language="python")
                                elif role == "tool_output":
                                    st.warning(f"【沙箱返回】\n{content}")
                                elif role == "critic":
                                    st.error(f"【裁判审查】\n{content}")
                
                # ======= HOTL 前端拦截与指挥官控制台 =======
                state_snapshot = agent_app.get_state(thread_config)
                
                if state_snapshot.next and state_snapshot.next[0] == "human_intervention_node":
                    # 🚨 架构级修复 1：绝对不能在这里设为 False！必须保持 True，否则会吃掉按钮的点击事件
                    # st.session_state.is_running = False  <--- 【请删掉或注释掉这行】
                    
                    # 🚨 架构级修复 2：在这里提前宣告进入断点续传模式，防止输入框打字刷新时误传 initial_state 给引擎
                    st.session_state.resume_pending = True 
                    
                    st.markdown("---")
                    st.error("🚨 **系统已挂起：智能体触发高危红线或陷入认知死锁！**")
                    
                    current_memory = state_snapshot.values
                    last_obs = current_memory.get("agent_scratchpad", [{}])[-1].get("content", "")
                    
                    if "安全拦截" in last_obs:
                        st.warning("⚠️ **拦截原因**：检测到高危代码操作。\n\n详情：" + last_obs)
                    else:
                        st.warning("⚠️ **拦截原因**：错误重试次数已耗尽，AI 无法自行修复代码。")
                    
                    st.markdown("### 👨‍💻 人类干预控制台")
                    
                    # ---------------------------------------------------------
                    # 🎯 架构级修复：引入优先回调函数，打破 Streamlit 顺序执行陷阱
                    # ---------------------------------------------------------
                    def inject_command():
                        # 从 session_state 的 key 中安全提取用户的输入
                        user_cmd = st.session_state.get("intervention_input", "").strip()
                        if user_cmd:
                            # 提前向 LangGraph 注入真实指令
                            agent_app.update_state(
                                thread_config, 
                                {"human_directive": user_cmd}
                            )
                            st.session_state.resume_pending = True
                            st.session_state.is_running = True
                        else:
                            st.toast("指令不能为空", icon="❌")

                    def terminate_task():
                        # 安全优雅地退出
                        st.session_state.is_running = False
                        st.session_state.final_state = current_memory
                        st.session_state.agent_run_complete = True
                        st.session_state.active_tab_index = 2

                    # 1. 绑定带有 key 的输入框，不再直接获取返回值
                    st.text_area(
                        "请输入您的修复建议或强制指令：", 
                        key="intervention_input", # 绑定到内存墙
                        placeholder="例如：不要用 os，直接用 pandas 读取 data/ 目录即可。"
                    )
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        # 2. 使用 on_click 触发事件，强制其在页面渲染前最高优执行！
                        st.button("✅ 注入指令并唤醒智能体", type="primary", use_container_width=True, on_click=inject_command)
                                
                    with col2:
                        st.button("🛑 强行终止任务", type="secondary", use_container_width=True, on_click=terminate_task)
                
                # 👇👇👇 补丁 2 缺失的部分，请把它补在这里！(注意缩进对齐)
                elif not state_snapshot.next:
                    # 🛡️ 架构级补丁 2：抛弃残缺的 last_known_state，直接从 Redis 提取全量终态快照！
                    st.session_state.final_state = state_snapshot.values 
                    
                    st.session_state.agent_run_complete = True
                    st.session_state.show_balloons = True
                    st.session_state.is_running = False
                    st.session_state.active_tab_index = 2
                    st.session_state.resume_pending = False
                    st.rerun()
                
        except Exception as e:
            st.session_state.is_running = False
            st.error(f"❌ 图编排流转发生不可逆的进程级崩溃: {str(e)}")

    elif st.session_state.final_state is not None:
        st.info("ℹ️ 当前任务已执行完毕。以下是本次流转沉淀的完整多智能体自愈反思轨迹快照：")
        for step in st.session_state.final_state.get("agent_scratchpad", []):
            role = step.get("role", "system")
            content = step.get("content", "")
            with st.expander(f"📜 历史轨迹快照: [{role.upper()}]", expanded=False):
                if role == "llm":
                    st.code(content, language="python")
                else:
                    st.text(content)
    else:
        st.info("等待您在左侧配置指令并点击启动按钮。")


elif st.session_state.active_tab_index == 2:
    if st.session_state.agent_run_complete and st.session_state.final_state is not None:
        final_state = st.session_state.final_state
        artifacts = final_state.get("file_artifacts", [])
        
        target_md_report = None
        for artifact in artifacts:
            if artifact.endswith(".md") and os.path.exists(artifact):
                target_md_report = artifact
                break
                
        if target_md_report:
            with open(target_md_report, "r", encoding="utf-8") as f:
                report_raw_markdown = f.read()
                
            # 🎯 使用升级版的解析器，自动两列并排显示并带有居中图注！
            render_academic_markdown_with_inline_assets(report_raw_markdown, artifacts)
            
            # 【兜底方案】：如果有图片资产，但在 Markdown 中未被大模型调用内嵌，则追加渲染在末尾
            rendered_images = set(re.findall(r"\!\[.*?\]\((.*?)\)", report_raw_markdown))
            missed_images = [a for a in artifacts if a.endswith((".png", ".jpg", ".jpeg")) and os.path.basename(a) not in rendered_images]
            
            if missed_images:
                st.markdown("---")
                st.subheader("附录：额外生成的图表")
                # 同样的兜底双列布局
                cols = st.columns(2)
                for idx, img_path in enumerate(missed_images):
                    if os.path.exists(img_path):
                        with cols[idx % 2]:
                            with open(img_path, "rb") as img_file:
                                img_bytes = img_file.read()
                            st.image(img_bytes, use_column_width=True)
                            caption_text = f"附加图表 (Supp Fig): {os.path.basename(img_path)}"
                            st.markdown(f"<div style='text-align: center; color: #555; font-size: 14px; margin-top: -10px; margin-bottom: 20px;'><b>{caption_text}</b></div>", unsafe_allow_html=True)
                            
        else:
            st.warning("⚠️ 编排引擎报告落盘组件未成功建立，请检查 ReporterAgent 权限。")
    else:
        st.info("👈 整个分析中枢处于休眠状态。请在左侧指定需求并点击启动分析。")