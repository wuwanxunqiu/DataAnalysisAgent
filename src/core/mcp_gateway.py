# filepath: src/core/mcp_gateway.py
import asyncio
import os
import sys
import shutil
import json
from typing import Any, Dict
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

class SyncMCPGateway:
    def __init__(self):
        self.db_url = os.getenv("MCP_POSTGRES_URL", "postgresql://admin:adminpassword@localhost:5432/enterprise_db")
        
        if sys.platform == "win32":
            self.command = "npx.cmd"
        else:
            self.command = "npx"
            
        self.args = ["-y", "@modelcontextprotocol/server-postgres", self.db_url]
            
        self.server_params = StdioServerParameters(
            command=self.command,
            args=self.args,
            env=os.environ.copy()
        )

    async def _async_call_tool(self, tool_name: str, arguments: dict) -> str:
        # 🛡️ 架构级补丁 2：物理环境探测，防止静默挂起
        if not shutil.which("npx"):
            return "[MCP 网关层异常] 严重错误：未检测到 Node.js 环境 (npx 命令丢失)！请先安装 Node.js。"

        try:
            # 加入超时保险丝，防止僵尸进程挂起 Streamlit
            async with asyncio.timeout(15.0):
                async with stdio_client(self.server_params) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        result = await session.call_tool(tool_name, arguments)
                        
                        if result and hasattr(result, 'content') and len(result.content) > 0:
                            return result.content[0].text
                        return str(result)
        except asyncio.TimeoutError:
            return "[MCP 网关层异常] 连接 MCP Server 超时 (15s)。底层可能仍在下载依赖，请稍后重试。"
        except Exception as e:
            import traceback
            return f"[MCP 网关层异常] 底层通信异常: {str(e)}\n{traceback.format_exc()}"

    def execute_query(self, sql_query: str) -> str:
        # 🛡️ 架构级修正：官方 Postgres MCP 要求的入参键名是 'sql'
        return asyncio.run(self._async_call_tool("query", {"sql": sql_query}))
    
    def get_available_tables(self) -> list:
        sql = "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';"
        raw_result = self.execute_query(sql)
        
        if "[MCP 网关层异常]" in raw_result or "error" in raw_result.lower() or "exception" in raw_result.lower():
            print(f"\n[Gateway Error] 无法拉取表结构，底层报错详情:\n{raw_result}\n")
            if "未检测到 Node.js" in raw_result:
                return ["⚠️ 宿主机未安装Node.js"]
            elif "超时" in raw_result:
                return ["⚠️ MCP底层下载依赖超时_请重试"]
            else:
                return ["⚠️ MCP底层通信崩溃_请查看终端日志"]

        # 🎯 架构级升维：既然底层返回的是 JSON 字符串，直接反序列化！
        try:
            parsed_data = json.loads(raw_result)
            tables = []
            if isinstance(parsed_data, list):
                for row in parsed_data:
                    # 提取字典中的 table_name 字段
                    if isinstance(row, dict) and 'table_name' in row:
                        tables.append(str(row['table_name']))
            return tables
        except json.JSONDecodeError:
            # 🛡️ 兜底方案：如果未来 MCP 变更为返回纯文本，使用正则精准捕获合法单词
            import re
            table_pattern = re.compile(r'\b[a-z_][a-z0-9_]*\b')
            found_tables = table_pattern.findall(raw_result.lower())
            excluded = {'table_name', 'information_schema', 'public', 'column_name', 'data_type'}
            return [t for t in set(found_tables) if t not in excluded]

    def get_full_schema_text(self) -> str:
        sql = "SELECT table_name, column_name, data_type FROM information_schema.columns WHERE table_schema = 'public';"
        raw_result = self.execute_query(sql)
        if "[MCP 网关层异常]" in raw_result or "error" in raw_result.lower() or "exception" in raw_result.lower():
            return f"⚠️ 获取真实 Schema 失败。\n{raw_result}"
        return raw_result

# 全局单例网关
mcp_gateway = SyncMCPGateway()