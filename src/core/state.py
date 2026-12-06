import operator
from typing import Annotated, TypedDict


class AgentState(TypedDict, total=False):
    chat_history: list[dict[str, str]]
    user_query: str
    dataset_schema: str
    data_source: str
    report_language: str
    max_iterations: int
    compact_context: bool
    use_experience: bool
    learn_experience: bool
    use_critic_feedback: bool
    current_step: int
    steps_in_window: int
    correction_count: int
    task_status: str
    task_plan: list[str]
    current_action: str
    current_code: str
    execution_status: str
    execution_result: str
    pending_images: list[str]
    critic_verdict: str
    intervention_reason: str
    analysis_complete: bool
    file_artifacts: Annotated[list[str], operator.add]
    agent_scratchpad: Annotated[list[dict[str, str]], operator.add]
    accepted_evidence: Annotated[list[dict[str, str]], operator.add]
