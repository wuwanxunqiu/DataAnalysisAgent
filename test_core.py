import ast
import json
import re
from typing import Dict, Any, List

# ==========================================
# 1. 状态管理与自定义异常定义 (State & Exceptions)
# ==========================================

class LoopFuseException(Exception):
    """
    保险丝异常：当 Agent 执行循环达到最大次数时抛出，强制熔断防止死循环。
    """
    def __init__(self, message: str, partial_state: Dict[str, Any]):
        super().__init__(message)
        self.partial_state = partial_state

def create_initial_state(max_iterations: int = 5) -> Dict[str, Any]:
    """
    强状态隔离设计：初始化 AgentState。
    完全解耦历史对话 (chat_history) 与当前单次任务思考轨迹 (agent_scratchpad)。
    """
    return {
        "chat_history": [],            
        "agent_scratchpad": [],        
        "max_iterations": max_iterations, 
        "current_step": 0              
    }

# ==========================================
# 2. 防御性解析层 (Defensive Parsing)
# ==========================================

class DefensiveParser:
    @staticmethod
    def extract_and_parse_json(llm_output: str) -> Dict[str, Any]:
        """
        防御性解析器：处理带有 Markdown 代码块及无用前后缀的大模型输出。
        """
        # 寻找大括号的绝对边界，剔除所有外部噪音与 Markdown 标记
        start_idx = llm_output.find('{')
        end_idx = llm_output.rfind('}')
        
        if start_idx != -1 and end_idx != -1:
            json_str = llm_output[start_idx:end_idx+1]
        else:
            raise ValueError("LLM Output does not contain valid JSON dictionary markers '{}'.")
            
        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"Failed to parse cleansed JSON string. Error: {str(e)}\nTarget string: {json_str}")

# ==========================================
# 3. 零信任安全沙箱层 (Zero-Trust Sandbox)
# ==========================================

class SecuritySandbox:
    BLACKLIST = {'os', 'sys', 'subprocess', 'eval', 'exec', 'open', 'shutil'}

    @classmethod
    def check_ast_safety(cls, code: str) -> bool:
        """
        利用 AST 静态语法树进行前置扫描，拦截高危指令。
        """
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            raise ValueError(f"Syntax Error in generated code: {str(e)}")

        for node in ast.walk(tree):
            if isinstance(node, ast.Import) or isinstance(node, ast.ImportFrom):
                names = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module]
                for name in names:
                    if name and any(name.startswith(b) for b in cls.BLACKLIST):
                        raise PermissionError(f"AST Interceptor: Blacklisted module import detected -> '{name}'")
            
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in cls.BLACKLIST:
                    raise PermissionError(f"AST Interceptor: Blacklisted function call detected -> '{node.func.id}'")
        
        return True

    @classmethod
    def execute(cls, code: str) -> str:
        """
        沙箱执行器。执行前强制调用 AST 校验。
        """
        cls.check_ast_safety(code)
        return "Execution Success."

# ==========================================
# 4. 核心执行引擎 (Core Agent Engine)
# ==========================================

class AgentCoreEngine:
    def __init__(self, state: Dict[str, Any]):
        self.state = state

    def run_agent_loop(self, mock_llm_outputs: List[str]) -> Dict[str, Any]:
        """
        核心执行循环，包含显式的 max_iterations 保险丝控制机制。
        """
        while True:
            # 检查保险丝阈值，若超出则抛出异常并返回当前已有轨迹，严禁无限循环
            if self.state["current_step"] >= self.state["max_iterations"]:
                raise LoopFuseException(
                    message=f"Agent Iteration Limit Reached ({self.state['max_iterations']}). Forcing safe shutdown.",
                    partial_state=self.state
                )

            if self.state["current_step"] < len(mock_llm_outputs):
                llm_response = mock_llm_outputs[self.state["current_step"]]
            else:
                break

            self.state["agent_scratchpad"].append({"role": "llm", "content": llm_response})

            try:
                parsed_action = DefensiveParser.extract_and_parse_json(llm_response)
                
                if parsed_action.get("action") == "python_repl":
                    code = parsed_action.get("code", "")
                    observation = SecuritySandbox.execute(code)
                    self.state["agent_scratchpad"].append({"role": "tool_output", "content": observation})
                else:
                    self.state["agent_scratchpad"].append({"role": "tool_output", "content": "Action completed."})

            except (ValueError, PermissionError) as e:
                error_trace = f"Observation: ERROR -> {str(e)}"
                self.state["agent_scratchpad"].append({"role": "tool_output", "content": error_trace})

            self.state["current_step"] += 1

        return self.state

# ==========================================
# 5. 测试验证模块 (Test Cases)
# ==========================================

def run_all_tests():
    print("--- 启动核心模块验证测试 (Test Core) ---\n")

    # [Test 1] 验证防御性 JSON 解析器 (已修复多行字符串渲染Bug)
    print("-> Test 1: Defensive JSON Parsing")
    dirty_json_str = (
        "这是我的思考过程...\n"
        "```json\n"
        "{\n"
        "    \"action\": \"python_repl\",\n"
        "    \"code\": \"print('Hello Data Analysis')\"\n"
        "}\n"
        "```\n"
        "希望这段代码对你有用！"
    )
    parsed = DefensiveParser.extract_and_parse_json(dirty_json_str)
    assert parsed["action"] == "python_repl", "JSON Parsing Failed!"
    print("[PASS] JSON Parser 成功剥离 Markdown 与无用前缀。\n")

    # [Test 2] 验证 AST 零信任沙箱拦截
    print("-> Test 2: AST Security Sandbox")
    dangerous_code = "import os\nos.system('rm -rf /')"
    try:
        SecuritySandbox.execute(dangerous_code)
        assert False, "AST Sandbox failed to intercept dangerous code!"
    except PermissionError as e:
        print(f"[PASS] AST Interceptor 成功拦截威胁: {str(e)}\n")

    # [Test 3] 验证 Loop Fuse 保险丝机制
    print("-> Test 3: Infinite Loop Fuse")
    state = create_initial_state(max_iterations=3)
    engine = AgentCoreEngine(state)
    
    mock_infinite_loop = [
        '{"action": "python_repl", "code": "x = 1"}',
        '{"action": "python_repl", "code": "y = 2"}',
        '{"action": "python_repl", "code": "z = 3"}',
        '{"action": "python_repl", "code": "a = 4"}',
        '{"action": "python_repl", "code": "b = 5"}'
    ]
    
    try:
        engine.run_agent_loop(mock_infinite_loop)
        assert False, "LoopFuseException was not triggered!"
    except LoopFuseException as e:
        print(f"[PASS] 保险丝已熔断: {str(e)}")
        print(f"       状态安全隔离确认，共执行步数: {e.partial_state['current_step']}")

    print("\n--- 所有核心架构测试已通过 (ALL TESTS PASSED) ---")

if __name__ == "__main__":
    run_all_tests()