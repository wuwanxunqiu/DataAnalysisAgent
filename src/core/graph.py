# filepath: src/core/graph.py (全量核心图编排模块)
import os
from typing import Dict, Any, Literal
from langgraph.graph import StateGraph, START, END
from redis import Redis
from langgraph.checkpoint.redis import RedisSaver

# 引入项目定义的核心多智能体大脑
from src.core.state import AgentState                        
from src.utils.json_parser import parse_defensive_json       
from src.tools.python_repl import execute_python_code        

from src.agents.planner_agent import PlannerAgent
from src.agents.coder_agent import CoderAgent
from src.agents.critic_agent import CriticAgent
from src.agents.reporter_agent import ReporterAgent  # 新增导入

from src.tools.mcp_tools import fetch_enterprise_data

# ==========================================
# 🎯 架构升级：接入 Redis 工业级状态总线 (自适应兼容版)
# ==========================================
REDIS_URI = os.getenv("REDIS_URL", "redis://localhost:6379/0")

try:
    # 1. 创建 Redis 客户端并测试物理联通性
    redis_client = Redis.from_url(REDIS_URI)
    redis_client.ping() 
    
    # 2. 动态自适应 LangGraph 检查点 API
    try:
        # 策略 A：尝试新版规范（传入 Redis 实例对象）
        memory = RedisSaver(redis_client)
        # 👇 架构级补丁：强制初始化 RediSearch 向量/哈希索引！
        memory.setup() 
    except AttributeError as inner_e:
        if "startswith" in str(inner_e):
            # 策略 B：捕获到版本断裂！降级兼容旧版规范
            memory_ctx = RedisSaver.from_conn_string(REDIS_URI)
            
            # 👇 架构级补丁：如果返回的是上下文管理器，强行手动进入并提取真实实例
            if hasattr(memory_ctx, "__enter__"):
                memory = memory_ctx.__enter__()
            else:
                memory = memory_ctx
                
            # 现在可以安全地建立 RediSearch 索引了
            memory.setup() 
        else:
            raise inner_e
            
    print(f"[Infra] ✅ 成功连接到分布式状态总线 Redis: {REDIS_URI}")
except Exception as e:
    print(f"[Infra] ❌ Redis 连接失败，自动降级为单机内存。错误: {e}")
    # 兜底降级方案
    from langgraph.checkpoint.memory import MemorySaver
    memory = MemorySaver()

# ==========================================
# 图状态机节点定义 (Nodes Implementation)
# ==========================================

def planner_node(state: AgentState) -> Dict[str, Any]:
    print("\n[Node] Planner: 正在分析用户需求，结合 Schema 制定子任务计划...")
    
    user_query = state.get("user_query", "")
    dataset_schema = state.get("dataset_schema", "")
    exp_context = "" # 初始化经验上下文
    
    try:
        from src.core.vector_memory import vector_memory_pool
        exp_context = vector_memory_pool.retrieve_experience(user_query)
        # 防重复注入
        if exp_context and "高分作业参考" in exp_context and "🧠 【动态经验库召回】" not in dataset_schema:
            dataset_schema += f"\n\n------------------------\n🧠 【动态经验库召回】\n{exp_context}"
            state["dataset_schema"] = dataset_schema # 临时更新给 Planner 内部使用
    except Exception as mem_e:
        pass

    agent = PlannerAgent()
    try:
        response_text = agent.run(state)
        parsed_json = parse_defensive_json(response_text)
        steps_list = parsed_json.get("plan", [])
        
        # ==========================================
        # 🎯 补丁 2：将召回的经验显式写进 plan_content 中，让前端 UI 能够抓取并渲染！
        # ==========================================
        plan_content = ""
        if exp_context:
            plan_content += f"🧠 【系统动态记忆】已从 Qdrant 唤醒相关 SQL 经验，并注入 Coder 大脑：\n{exp_context}\n\n------------------------\n"
            
        plan_content += "【任务分解计划】\n"
        for index, step_desc in enumerate(steps_list, 1):
            plan_content += f"{index}. {step_desc}\n"
            
        return {
            "agent_scratchpad": [{"role": "system", "content": plan_content}],
            "dataset_schema": dataset_schema  # 🎯 核心：将增强的 Schema 写入全局状态，让下方的 Coder 也能看到经验！
        }
    except Exception as e:
        print(f"  -> [Error] Planner 解析异常: {str(e)}")
        fallback_plan = f"【任务分解计划】\n(警告: 规划器解析失败，错误: {str(e)}。转入全自动单步试探模式。)"
        return {
            "agent_scratchpad": [{"role": "system", "content": fallback_plan}],
            "dataset_schema": dataset_schema
        }
    
def coder_node(state: AgentState) -> Dict[str, Any]:
    step_count = state.get("current_step", 0)
    print(f"\n[Node] Coder: 正在分析当前上下文并编写 Python 代码 (第 {step_count + 1} 轮迭代)...")
    agent = CoderAgent()
    
    try:
        response_text = agent.run(state)
        parsed_json = parse_defensive_json(response_text)
        action = parsed_json.get("action", "unknown")
        code_snippet = parsed_json.get("code", "")
        
        return {
            "current_step": step_count + 1,
            "current_action": action,
            "current_code": code_snippet,
            "agent_scratchpad": [{"role": "llm", "content": f"Action: {action}\nCode:\n{code_snippet}"}]
        }
    except Exception as e:
        print(f"  -> [Error] Coder 格式异常: {str(e)}")
        error_feedback = f"Action: error\nObservation: JSON解析失败 -> {str(e)}。请严格输出纯JSON字典。"
        return {
            "current_step": step_count + 1,
            "current_action": "error",
            "current_code": "",
            "agent_scratchpad": [{"role": "llm", "content": error_feedback}]
        }

import time

def sandbox_node(state: AgentState) -> Dict[str, Any]:
    print("\n[Node] Sandbox: 正在进入零信任沙箱环境进行前置静态扫描与安全执行...")
    code_to_run = state.get("current_code", "")
    
    if not code_to_run.strip():
        observation = "[SANDBOX ERROR] 接收到的待执行代码段为空。"
        return {"agent_scratchpad": [{"role": "tool_output", "content": observation}]}
        
    data_dir = "data"
    
    # 🎯【核心架构修复】：记录沙箱代码开始执行的精确物理时间戳
    execution_start_time = time.time()
    
    # 触发安全沙箱执行
    execution_report = execute_python_code(code_to_run)
    execution_status = execution_report.get("status", "error")
    execution_output = execution_report.get("output", "")
    observation = f"[{execution_status.upper()}] {execution_output}"
    
    # 🎯【核心架构修复】：基于时间戳扫描。无论是新建还是覆写，只要修改时间在执行时间之后，一律捕获！
    captured_images = []
    if os.path.exists(data_dir):
        for f in os.listdir(data_dir):
            if f.lower().endswith(('.png', '.jpg', '.jpeg')):
                f_path = os.path.join(data_dir, f)
                # 对比文件最后修改时间与执行时间 (允许 0.5 秒的极微小系统时钟容差)
                if os.path.getmtime(f_path) >= (execution_start_time - 0.5):
                    captured_images.append(f_path)
    
    if captured_images:
        print(f"  -> 🎯 沙箱时间戳探测器成功捕获到最新资产: {captured_images}")
        
    print(f"  -> 沙箱执行完毕。状态: {execution_status.upper()}")
    
    return {
        "agent_scratchpad": [{"role": "tool_output", "content": observation}],
        "file_artifacts": captured_images  # 将最新捕获的图片强制追加进全局状态
    }

def mcp_node(state: AgentState) -> Dict[str, Any]:
    print("\n[Node] MCP 总线: 正在执行外部数据拉取...")
    sql_query = state.get("current_code", "")
    
    try:
        # 调用 MCP 工具，将结果保存为固定的 temp_mcp_data.csv 供后续 Python 读取
        result_msg = fetch_enterprise_data.invoke({"sql_query": sql_query, "target_filename": "temp_mcp_data.csv"})
        observation = f"[MCP SUCCESS] {result_msg}"
        status = "success"
    except Exception as e:
        observation = f"[MCP ERROR] {str(e)}"
        status = "error"
        
    return {
        "agent_scratchpad": [{"role": "tool_output", "content": observation}],
        "execution_status": status
    }


def critic_node(state: AgentState) -> Dict[str, Any]:
    print("\n[Node] Critic: 审查官正在对沙箱反馈进行深度归因...")
    agent = CriticAgent()
    
    try:
        response_text = agent.run(state)
        parsed_json = parse_defensive_json(response_text)
        action_verdict = parsed_json.get("action", "reject")
        feedback_detail = parsed_json.get("feedback", "未提供具体的反思反馈。")
        
        print(f"  -> 审查裁决完成: [{action_verdict.upper()}]")
        
        # ==========================================
        # 🎯 架构级补丁：动态经验沉淀 (触发系统进化)
        # 仅当裁判 Approve，且刚刚执行的是 MCP SQL 取数时，触发记忆固化！
        # ==========================================
        if action_verdict == "approve" and state.get("current_action") == "fetch_enterprise_data":
            try:
                from src.core.vector_memory import vector_memory_pool
                vector_memory_pool.memorize_successful_trajectory(
                    user_query=state.get("user_query", ""),
                    sql_code=state.get("current_code", ""),
                    schema_context=state.get("dataset_schema", "")
                )
            except Exception as mem_e:
                print(f"  -> [Warning] 后台经验沉淀失败: {mem_e}")
                
        return {"agent_scratchpad": [{"role": "critic", "content": f"[{action_verdict.upper()}] {feedback_detail}"}]}
    except Exception as e:
        print(f"  -> [Error] Critic 解析崩溃: {str(e)}")
        return {"agent_scratchpad": [{"role": "critic", "content": f"[REJECT] 审查组件内部异常({str(e)})。"}]}

def reporter_node(state: AgentState) -> Dict[str, Any]:
    """
    🎯 新增报告节点：将全流零散的 Observation 数据整合并编译成物理学术文件落盘
    """
    print("\n[Node] Reporter: 正在汇总全链路实验轨迹，编译学术级 Markdown 分析报告...")
    agent = ReporterAgent()
    report_markdown = agent.run(state)
    
    # 将学术报告物理写入磁盘
    report_dir = "data"
    if not os.path.exists(report_dir):
        os.makedirs(report_dir)
    report_path = os.path.join(report_dir, "academic_experiment_report.md")
    
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_markdown)
        
    print(f"  -> 🎉 学术 Markdown 报告已成功落盘生成: {report_path}")
    return {
        "file_artifacts": [report_path],
        "agent_scratchpad": [{"role": "system", "content": f"学术分析报告已成功生成并保存在 {report_path}。"}]
    }

def exception_gateway_router(state: AgentState) -> Literal["human_intervention_node", "critic_node"]:
    """
    智能断点网关：实时感知沙箱执行结果，拦截高危操作。
    """
    scratchpad = state.get("agent_scratchpad", [])
    last_obs = scratchpad[-1].get("content", "") if scratchpad else ""
    retry_count = state.get("retry_count", 0)
    max_iter = state.get("max_iterations", 5)
    
    # 🔴 红线 A：检测到安全拦截
    if "安全拦截" in last_obs:
        return "human_intervention_node"
        
    # 🔴 红线 B：认知死锁 (重试超限)
    if retry_count >= max_iter:
        return "human_intervention_node"
        
    # 🔴 红线 C：毁灭性数据操作 (示例：检测到大量 Drop)
    if "Drop" in last_obs and "90%" in last_obs: 
        return "human_intervention_node"

    # 🟢 安全通过，交给 Critic
    return "critic_node"

def human_intervention_node(state: AgentState) -> Dict[str, Any]:
    """
    虚拟节点：作为物理断点。唤醒后将人类指令注入状态。
    """
    directive = state.get("human_directive", "跳过当前错误，继续执行")
    return {
        "agent_scratchpad": [{"role": "system", "content": f"【🚨 人类指挥官最高指令】: {directive}\n请深刻反思并严格遵循此指令重写代码。"}],
        "needs_human_intervention": False, 
        "retry_count": 0 # 赐予 Coder 新的生命周期
    }


# ==========================================
# 条件路由边逻辑 (Conditional Edges Routing)
# ==========================================

def router_after_coder(state: AgentState) -> Literal["sandbox_node", "reporter_node", "__end__"]:
    current_iteration = state.get("current_step", 0)
    allowed_max = state.get("max_iterations", 5)
    
    if current_iteration >= allowed_max:
        print(f"\n[Router] 🚨 保险丝强制熔断：迭代步数已达上限 ({allowed_max})。")
        return "reporter_node"  # 即使熔断，也把已有成果拿去出份报告，榨干最后价值
        
    target_action = state.get("current_action", "unknown")
    
    if target_action == "python_repl":
        return "sandbox_node"
    elif target_action == "fetch_enterprise_data":
        return "mcp_node"  # 🎯 识别到拉取数据意图，路由给专属 MCP 节点
    elif target_action == "final_answer":
        print(f"\n[Router] 🧭 Coder 宣布分析任务达成！路由切向 [reporter_node] 进行学术总装...")
        return "reporter_node"
    else:
        return "sandbox_node"

# ==========================================
# 构建图网络拓扑 (State Graph Assembly)
# ==========================================
workflow = StateGraph(AgentState)

# 注册所有核心节点（包含新增的报告总装节点）
workflow.add_node("planner_node", planner_node)
workflow.add_node("coder_node", coder_node)
workflow.add_node("sandbox_node", sandbox_node)
workflow.add_node("mcp_node", mcp_node) # 🎯 注册新节点
workflow.add_node("critic_node", critic_node)
workflow.add_node("reporter_node", reporter_node)  # 注册新节点
workflow.add_node("human_intervention_node", human_intervention_node) # 注册新节点

# 缝合拓扑有向边
workflow.add_edge(START, "planner_node")
workflow.add_edge("planner_node", "coder_node")

# Coder 条件路由边分发
workflow.add_conditional_edges(
    "coder_node",
    router_after_coder,
    {
        "sandbox_node": "sandbox_node",
        "mcp_node": "mcp_node",       # 🎯 注册路由目标
        "reporter_node": "reporter_node",
        "__end__": END
    }
)
# 🎯 把 MCP 节点接入现有的循环体系 (拉取完数据后，交给裁判看一眼是否成功)
workflow.add_edge("mcp_node", "critic_node")
# 🎯 架构替换：将沙箱的出口改为【智能网关条件路由】
workflow.add_conditional_edges(
    "sandbox_node", 
    exception_gateway_router,
    {
        "human_intervention_node": "human_intervention_node",
        "critic_node": "critic_node"
    }
)

workflow.add_edge("critic_node", "coder_node")
workflow.add_edge("human_intervention_node", "coder_node") # 人类干预后，打回给 Coder 重写
workflow.add_edge("reporter_node", END)

# 🎯 架构替换：编译时声明物理断点！
app = workflow.compile(
    checkpointer=memory,
    interrupt_before=["human_intervention_node"] # 只要准备进这个节点，立刻挂起并落盘 Redis！
)