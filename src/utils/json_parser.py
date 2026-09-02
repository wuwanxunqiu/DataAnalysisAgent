# filepath: src/utils/json_parser.py (防御性 JSON 解析器与测试)
import os
import json
import tempfile
from typing import Any, Dict

class DefensiveParsingException(Exception):
    """自定义异常：当防御性解析器无法从大模型输出中提取有效 JSON 时抛出"""
    pass

class LoopFuseException(Exception):
    """自定义异常：Agent 超过最大执行循环上限"""
    pass

# ==========================================
# 1. 核心工具方法：防御性解析 (供 graph.py 调用)
# ==========================================
def parse_defensive_json(llm_output: str) -> Dict[str, Any]:
    """
    底层防御性提取 JSON，完美过滤多行字符串、思考过程与 Markdown 标记。
    废弃了容易出错的正则表达式，采用最稳健的绝对边界寻址法。
    """
    # 寻找大括号的绝对边界，剔除所有的外部噪音与 Markdown 标记
    start_idx = llm_output.find('{')
    end_idx = llm_output.rfind('}')
    
    if start_idx != -1 and end_idx != -1 and start_idx < end_idx:
        # 切片提取核心的 JSON 字符串
        json_str = llm_output[start_idx:end_idx+1]
        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            raise DefensiveParsingException(f"JSON 解码失败: {str(e)}\n清洗后的片段: {json_str[:50]}...")
    else:
        raise DefensiveParsingException(f"无法找到合法的 JSON 大括号边界。模型原始输出: {llm_output[:50]}...")


# ==========================================
# 2. 测试模块：仅在直接运行该文件时触发
# ==========================================
def mock_agent_execution_loop(initial_state: dict) -> dict:
    """
    核心执行循环模拟：验证保险丝机制、防御性解析与沙箱。
    """
    # 动态导入，避免循环引用影响上层应用
    from src.tools.python_repl import execute_python_code
    
    state = initial_state
    print(f"🚀 开始 Agent 循环 (保险丝设定: max_iterations = {state['max_iterations']})")
    
    while state["retry_count"] < state["max_iterations"]:
        print(f"\n--- 第 {state['retry_count'] + 1} 次尝试 ---")
        
        # 模拟大模型夹带废话的输出
        mock_llm_output = (
            "这里是我的思考过程：我需要调用代码读取数据。\n"
            "```json\n"
            "{\n"
            '    "action": "python_repl",\n'
            '    "code": "print(\'Hello Agent! 1+1=\', 1+1)"\n'
            "}\n"
            "```\n"
            "这是最终代码。"
        )
        
        # 2. 防御性解析测试
        try:
            parsed_command = parse_defensive_json(mock_llm_output)
            print(f"[解析成功] 解析出动作: {parsed_command['action']}")
        except DefensiveParsingException as e:
            print(f"[解析失败] {e}")
            state["retry_count"] += 1
            continue

        # 3. 工具执行测试
        if parsed_command["action"] == "python_repl":
            code = parsed_command["code"]
            print(f"[沙箱执行] 代码内容: {code}")
            
            # 注入危险代码测试保险丝
            if state["retry_count"] == 2:
                code = "import os; os.system('echo Hacked')"
                print(f"[恶意注入] 测试危险代码: {code}")

            exec_result = execute_python_code(code)
            print(f"[沙箱返回] 状态: {exec_result['status']} | 结果: {exec_result['output']}")
            
            state["agent_scratchpad"].append({"role": "tool_output", "content": f"Observation: {exec_result['output']}"})
            state["execution_status"] = exec_result["status"]
            state["execution_result"] = exec_result["output"]
            
            state["retry_count"] += 1

    raise LoopFuseException(
        f"🚨 严重警告：Agent 执行超过最大循环阈值 ({state['max_iterations']}次)。"
        f"已强行终止以防止死循环。当前遗留状态：{state['execution_status']}"
    )

if __name__ == "__main__":
    from src.tools.data_loader import get_dataset_schema
    
    with tempfile.NamedTemporaryFile(mode="w+", delete=False, suffix=".csv") as f:
        f.write("id,name,value\n1,Alice,10.5\n2,Bob,20.1\n")
        temp_csv_path = f.name

    try:
        print("=== 测试 DataLoader ===")
        schema = get_dataset_schema(temp_csv_path)
        print(schema)
        
        print("\n=== 测试 Agent Execution Loop & 防御机制 ===")
        mock_state = {
            "chat_history": [],
            "agent_scratchpad": [],
            "user_query": "读取测试数据",
            "task_plan": ["分析数据"],
            "current_task_idx": 0,
            "dataset_schema": schema,
            "generated_code": "",
            "execution_result": "",
            "execution_status": "pending",
            "retry_count": 0,
            "max_iterations": 4,
            "current_step": 0,
            "current_action": "",
            "current_code": "",
            "sender": "user"
        }
        
        final_state = mock_agent_execution_loop(mock_state)

    except LoopFuseException as e:
        print(f"\n[保险丝触发成功] {e}")
    finally:
        os.remove(temp_csv_path)