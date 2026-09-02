from src.core.graph import app

def run_graph_test():
    print("=== 启动 LangGraph 全链路编排测试 ===\n")
    
    # 初始化完整的初始状态
    initial_state = {
        "chat_history": [{"role": "user", "content": "请读取 data/sample.csv，打印前3行，然后告诉我任务完成。"}],
        "agent_scratchpad": [],
        "dataset_schema": "表名: data/sample.csv\n字段: ['id', 'value']",
        "max_iterations": 3,  # 设置一个较小的保险丝，防止烧钱
        "current_step": 0,
        "current_action": "",
        "current_code": ""
    }
    
    print("-> 正在启动智能体图流转 (Graph Execution)...")
    
    try:
        # 使用 stream 可以看到每一个节点的流转过程
        for output in app.stream(initial_state):
            # output 的 key 是当前执行完毕的节点名称
            for node_name, node_state in output.items():
                print(f"\n--- {node_name} 执行完毕 ---")
                
        print("\n[PASS] 整个图编排流转结束！闭环系统运行成功。")
    except Exception as e:
        print(f"\n[FAIL] 图执行中发生崩溃: {e}")

if __name__ == "__main__":
    run_graph_test()