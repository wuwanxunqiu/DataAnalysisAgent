import json
from typing import Dict, Any
from src.agents.critic_agent import CriticAgent

def extract_json_for_test(llm_output: str) -> Dict[str, Any]:
    """简易版防御性解析器，仅供测试校验格式使用"""
    start_idx = llm_output.find('{')
    end_idx = llm_output.rfind('}')
    
    if start_idx != -1 and end_idx != -1:
        json_str = llm_output[start_idx:end_idx+1]
        return json.loads(json_str)
    else:
        raise ValueError("模型输出未能包含合法的大括号 JSON 边界。")

def run_critic_test():
    print("=== 启动 CriticAgent 反思裁判独立测试 ===\n")

    # 1. 强状态隔离：伪造一个“失败”的执行轨迹 (Mock State)
    # 模拟 Coder 写错了列名导致 KeyError
    mock_state = {
        "chat_history": [],
        "agent_scratchpad": [
            {"role": "llm", "content": "{\"action\": \"python_repl\", \"code\": \"import pandas as pd\\ndf = pd.DataFrame({'age': [20, 25]})\\nprint(df['Age'])\"}"},
            {"role": "tool_output", "content": "Traceback (most recent call last):\n  File \"<stdin>\", line 3, in <module>\n  File \"pandas/core/frame.py\", line 3805, in __getitem__\nKeyError: 'Age'"}
        ]
    }

    print("-> 1. 正在初始化 CriticAgent (读取 .env 配置)...")
    try:
        agent = CriticAgent(temperature=0.1)
        print("[PASS] 成功初始化，已连接底层 LLM 配置。")
    except Exception as e:
        print(f"[FAIL] 初始化失败，错误信息: {e}")
        return

    print("\n-> 2. 正在触发裁判审查报错轨迹...")
    try:
        raw_response = agent.run(mock_state)
        print("【裁判大模型原始输出结果】:")
        print("-" * 40)
        print(raw_response)
        print("-" * 40)
        print("[PASS] 模型成功返回审查结论。")
    except Exception as e:
        print(f"[FAIL] LLM 请求失败，错误信息: {e}")
        return

    print("\n-> 3. 正在进行防御性 JSON 格式与逻辑校验...")
    try:
        parsed_action = extract_json_for_test(raw_response)
        
        assert "action" in parsed_action, "缺少 'action' 字段"
        assert "feedback" in parsed_action, "缺少 'feedback' 字段"
        
        print("[PASS] 格式校验完美通过！")
        print(f"  - 路由动作 (Action): {parsed_action['action']}")
        print(f"  - 反思建议 (Feedback): {parsed_action['feedback']}")
        
        # 逻辑校验：看到 KeyError，裁判必须输出 reject
        if parsed_action['action'] == 'reject':
            print("\n[SUCCESS] 裁判逻辑正确：成功识别到 KeyError 并给出了 Reject 动作！")
        else:
            print("\n[WARNING] 裁判逻辑异常：发生了 KeyError 但裁判依然放行 (approve)。")
            
    except Exception as e:
        print(f"[FAIL] 格式校验失败！错误信息: {e}")

    print("\n=== CriticAgent 测试结束 ===")

if __name__ == "__main__":
    run_critic_test()