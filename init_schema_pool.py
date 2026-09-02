# filepath: init_schema_pool.py 连接 Postgres 和 Qdrant  验证 RAG 模块是否工作正常
import sys
import os

# 确保能找到 src 目录
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.core.mcp_gateway import mcp_gateway
from src.core.vector_memory import vector_memory_pool

def run_initialization():
    print("🚀 [Step 1] 正在通过 MCP 网关抽取底层 Postgres 真实 Schema...")
    raw_schema = mcp_gateway.get_full_schema_text()
    
    if "⚠️" in raw_schema or "error" in raw_schema.lower():
        print("❌ MCP 抽取失败，请检查数据库连通性。")
        print(raw_schema)
        return
        
    print("✅ [Step 1] MCP 抽取成功！获取到 Schema 数据。")
    print("🧠 [Step 2] 正在唤醒 Qdrant 记忆池，执行特征降维与向量化入库 (首次运行需下载 BGE 模型，请耐心等待)...")
    
    vector_memory_pool.sync_database_schema(raw_schema)
    
    print("\n🔍 [Step 3] 执行 RAG 召回链路测试...")
    test_query = "我想查询员工的薪水和入职日期"
    print(f"   💬 测试意图: '{test_query}'")
    
    retrieved_data = vector_memory_pool.retrieve_schema(test_query)
    print("   🎯 记忆池返回结果:")
    print("-" * 50)
    print(retrieved_data)
    print("-" * 50)
    print("\n🎉 系统 RAG 记忆中枢初始化与验收测试全部完成！")

if __name__ == "__main__":
    run_initialization()