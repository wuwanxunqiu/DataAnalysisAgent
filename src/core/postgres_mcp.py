"""Local PostgreSQL MCP server for the analysis gateway."""
import json
import os

import psycopg
from mcp.server.fastmcp import FastMCP
from psycopg.rows import dict_row

from src.utils.sql_policy import validate_read_only

server = FastMCP("DataAnalysisAgent PostgreSQL", log_level="WARNING")
MAX_ROWS = 10000


@server.tool()
def query(sql: str) -> str:
    """Execute a single read-only PostgreSQL SELECT and return JSON records."""
    validate_read_only(sql)
    try:
        with psycopg.connect(os.environ["MCP_POSTGRES_URL"], connect_timeout=5, row_factory=dict_row) as connection:
            with connection.transaction():
                connection.execute("SET TRANSACTION READ ONLY")
                connection.execute("SET LOCAL statement_timeout = '12s'")
                with connection.cursor(name="analysis_query") as cursor:
                    cursor.execute(sql)
                    rows = cursor.fetchmany(MAX_ROWS + 1)
    except psycopg.Error as error:
        message = error.diag.message_primary or "PostgreSQL 连接失败或查询异常。"
        raise ValueError(message) from None
    if len(rows) > MAX_ROWS:
        raise ValueError(f"查询超过 {MAX_ROWS} 行上限，请在 SQL 中聚合或筛选。")
    return json.dumps(rows, default=str, ensure_ascii=False)


if __name__ == "__main__":
    server.run(transport="stdio")
