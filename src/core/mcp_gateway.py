import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.config import ROOT
from src.utils.sql_policy import MCPError, validate_read_only


class SyncMCPGateway:
    async def _query(self, sql: str) -> list[dict]:
        url = os.getenv("MCP_POSTGRES_URL")
        if not url:
            raise MCPError("请配置 MCP_POSTGRES_URL。")
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "src.core.postgres_mcp"], cwd=ROOT,
            env={"MCP_POSTGRES_URL": url, "PYTHONIOENCODING": "utf-8"},
        )
        try:
            async with asyncio.timeout(30):
                async with stdio_client(params) as (reader, writer):
                    async with ClientSession(reader, writer) as session:
                        await session.initialize()
                        result = await session.call_tool("query", {"sql": sql})
        except Exception:
            raise MCPError("PostgreSQL MCP 连接失败或超时，请检查服务与配置。") from None
        if result.isError:
            detail = " ".join(block.text for block in result.content if block.type == "text")
            raise MCPError(detail[:1200] or "数据库查询失败。")
        try:
            rows = json.loads("".join(block.text for block in result.content if block.type == "text"))
        except json.JSONDecodeError:
            raise MCPError("MCP 返回了无效的 JSON 数据。") from None
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise MCPError("MCP 查询应返回行记录列表。")
        return rows

    def execute_query(self, sql: str) -> list[dict]:
        validate_read_only(sql)
        return asyncio.run(self._query(sql))

    def get_available_tables(self) -> list[str]:
        rows = self.execute_query(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' ORDER BY table_name"
        )
        return [row["table_name"] for row in rows]

    def get_full_schema_text(self) -> str:
        return json.dumps(self.execute_query(
            "SELECT c.table_name, c.column_name, c.data_type, "
            "obj_description(to_regclass(format('%I.%I', c.table_schema, c.table_name)), 'pg_class') AS table_description, "
            "ARRAY(SELECT DISTINCT target.relname FROM pg_constraint fk "
            "JOIN pg_class target ON target.oid=fk.confrelid "
            "JOIN pg_namespace ns ON ns.oid=target.relnamespace "
            "WHERE fk.contype='f' AND fk.conrelid=to_regclass(format('%I.%I', c.table_schema, c.table_name)) "
            "AND ns.nspname=c.table_schema ORDER BY target.relname) AS referenced_tables "
            "FROM information_schema.columns c "
            "WHERE c.table_schema = 'public' ORDER BY c.table_name, c.ordinal_position"
        ), ensure_ascii=False)


mcp_gateway = SyncMCPGateway()
