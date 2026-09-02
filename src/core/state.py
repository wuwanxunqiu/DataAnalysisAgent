# filepath: src/core/state.py (智能体状态管理模块)
import operator
from typing import TypedDict, Annotated, List, Dict, Any

class AgentState(TypedDict):
    # 状态隔离 1: 长期/多轮用户对话历史
    chat_history: List[Dict[str, str]]
    
    # 状态隔离 2: 当前单次任务的执行轨迹 (Thought/Action/Observation)
    agent_scratchpad: Annotated[List[Dict[str, str]], operator.add]
    
    # 任务输入与规划
    user_query: str
    task_plan: List[str]
    current_task_idx: int
    
    # 数据与沙箱上下文
    dataset_schema: str
    generated_code: str
    execution_result: str
    execution_status: str
    
    # 资产追踪：动态捕获并留存系统运行中产生的图片 (.png) 和报告 (.md) 物理路径
    file_artifacts: Annotated[List[str], operator.add]
    
    # 防御性控制流参数 (保险丝)
    retry_count: int
    max_iterations: int
    current_step: int    # 用于 graph.py 中的 Router 判断当前图流转步数
    sender: str

    current_action: str  # 用于 Router 判断流向 (如 python_repl, final_answer)
    current_code: str    # 用于在 Coder 和 Sandbox 之间传递待执行代码
    
    # 🎯 核心升级：多语言多模态控制流参数
    report_language: str # 控制最终报告语言选择 ("中文" 或 "English")

    # 🚨 新增：异常驱动协同 (HITL) 专用字段
    needs_human_intervention: bool      # 是否触发了高危红线锁
    intervention_reason: str            # 向上报给人类的具体异常原因（用于前端展示）
    human_directive: str                # 人类下达的最高指令（用于注入下一轮 Prompt）