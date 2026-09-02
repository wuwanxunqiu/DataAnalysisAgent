import json
from typing import Dict, Any
from src.agents.planner_agent import PlannerAgent

def extract_json_for_test(llm_output: str) -> Dict[str, Any]:
    """简易版防御性解析器，仅供测试校验格式使用"""
    start_idx = llm_output.find('{')
    end_idx = llm_output.rfind('}')
    
    if start_idx != -1 and end_idx != -1:
        json_str = llm_output[start_idx:end_idx+1]
        return json.loads(json_str)
    else:
        raise ValueError("模型输出未能包含合法的大括号 JSON 边界。")

def run_planner_test():
    print("=== 启动 PlannerAgent 规划器独立测试 ===\n")

    # 1. 强状态隔离：伪造用户的宏观需求与数据 Schema
    mock_state = {
        "chat_history": [
            {"role": "user", "content": "帮我清洗一下这份数据，把里面缺失的年龄（age）用平均值填补，然后再帮我画一个年龄分布的直方图并保存。"}
        ],
        "dataset_schema": "表名: data/users.csv\n字段: ['id', 'name', 'age', 'salary']\n格式: CSV (存在少许缺失值)"
    }

    print("-> 1. 正在初始化 PlannerAgent (读取 .env 配置)...")
    try:
        agent = PlannerAgent(temperature=0.1)
        print("[PASS] 成功初始化，已连接底层 LLM 配置。")
    except Exception as e:
        print(f"[FAIL] 初始化失败，错误信息: {e}")
        return

    print("\n-> 2. 正在触发规划器拆解任务需求...")
    try:
        raw_response = agent.run(mock_state)
        print("【规划器大模型原始输出结果】:")
        print("-" * 40)
        print(raw_response)
        print("-" * 40)
        print("[PASS] 模型成功返回任务规划。")
    except Exception as e:
        print(f"[FAIL] LLM 请求失败，错误信息: {e}")
        return

    print("\n-> 3. 正在进行防御性 JSON 格式与规划结构校验...")
    try:
        parsed_action = extract_json_for_test(raw_response)
        
        assert "action" in parsed_action, "缺少 'action' 字段"
        assert "plan" in parsed_action, "缺少 'plan' 字段"
        assert isinstance(parsed_action["plan"], list), "'plan' 字段必须是 List 类型"
        assert parsed_action["action"] == "plan_created", "'action' 值必须为 'plan_created'"
        
        print("[PASS] 格式校验完美通过！")
        print(f"  - 路由动作 (Action): {parsed_action['action']}")
        print("  - 任务步骤 (Plan):")
        for i, step in enumerate(parsed_action['plan'], 1):
            print(f"    步骤 {i}: {step}")
            
    except Exception as e:
        print(f"[FAIL] 格式校验失败！错误信息: {e}")

    print("\n=== PlannerAgent 测试结束 ===")

if __name__ == "__main__":
    run_planner_test()