from src.core.mcp_gateway import mcp_gateway
from src.core.vector_memory import vector_memory_pool


def run_initialization():
    count = vector_memory_pool.sync_database_schema(mcp_gateway.get_full_schema_text())
    print(f"已通过 PostgreSQL MCP 同步 {count} 张表的 Schema 至 Qdrant。")


if __name__ == "__main__":
    run_initialization()
