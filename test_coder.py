import json
import re
from typing import Dict, Any

# 动态引入你已经写好的 CoderAgent
# 假设你的目录结构是 src/agents/coder_agent.py
from src.agents.coder_agent import CoderAgent

def extract_json_for_test(llm_output: str) -> Dict[str, Any]:
    """
    简易版的防御性解析器，仅用于测试 CoderAgent 的输出格式是否达标。
    模拟下游 test_core.py 中 DefensiveParser 的行为。
    """
    start_idx = llm_output.find('{')
    end_idx = llm_output.rfind('}')
    
    if start_idx != -1 and end_idx != -1:
        json_str = llm_output[start_idx:end_idx+1]
        return json.loads(json_str)
    else:
        raise ValueError("模型输出未能包含合法的大括号 JSON 边界。")

def run_coder_test():
    print("=== 启动 CoderAgent 核心大脑独立测试 ===\n")

    # 1. 强状态隔离：伪造一个完整的单次节点执行状态 (Mock State)
    mock_state = {
        "chat_history": [
            {"role": "user", "content": "请帮我读取 data/sample_data.csv，查看前5行数据，并打印出数据的基本统计信息(describe)。"}
        ],
        "agent_scratchpad": [], # 第一次生成代码，没有历史报错
        "dataset_schema": "表名: data/sample_data.csv\n字段: ['id', 'age', 'income', 'purchase_date']\n格式: CSV",
        "current_step": 0
    }

    print("-> 1. 正在初始化 CoderAgent (读取 .env 配置)...")
    try:
        agent = CoderAgent(temperature=0.1)
        print("[PASS] 成功初始化，已连接底层 LLM 配置。")
    except Exception as e:
        print(f"[FAIL] 初始化失败，请检查 .env 文件是否配置正确。错误信息: {e}")
        return

    print("\n-> 2. 正在触发 LLM 推理生成代码 (请求 DeepSeek，请稍候)...")
    try:
        # 调用 run 方法，传入 mock 状态
        raw_response = agent.run(mock_state)
        print("【大模型原始输出结果】:")
        print("-" * 40)
        print(raw_response)
        print("-" * 40)
        print("[PASS] 模型成功返回响应。")
    except Exception as e:
        print(f"[FAIL] LLM 请求失败，请检查网络或 API_KEY 余额。错误信息: {e}")
        return

    print("\n-> 3. 正在进行防御性 JSON 格式校验...")
    try:
        parsed_action = extract_json_for_test(raw_response)
        
        # 校验必备字段是否存在
        assert "action" in parsed_action, "缺少 'action' 字段"
        assert "code" in parsed_action, "缺少 'code' 字段"
        
        print("[PASS] 格式校验完美通过！输出完全符合下游引擎要求。")
        print(f"  - 路由动作 (Action): {parsed_action['action']}")
        print(f"  - 生成代码片段 (Code):\n{parsed_action['code']}")
        
    except Exception as e:
        print(f"[FAIL] 格式校验失败！模型没有严格遵守 JSON 约束。错误信息: {e}")

    print("\n=== CoderAgent 测试结束 ===")

if __name__ == "__main__":
    run_coder_test()