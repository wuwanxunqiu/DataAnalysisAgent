# filepath: src/tools/mcp_tools.py
import os
import json
import pandas as pd
from langchain_core.tools import tool
from src.core.mcp_gateway import mcp_gateway

# 🎯 工程规范 1：将魔法字符串提取为全局常量，便于统一维护
SAFE_DATA_DIR = "data"

@tool
def fetch_enterprise_data(sql_query: str, target_filename: str) -> str:
    """
    当你需要从企业数据库中获取数据时，调用此工具。
    输入参数：
    - sql_query: 你需要执行的标准的 SQL 语句 (例如: SELECT * FROM users LIMIT 10)
    - target_filename: 数据保存的文件名 (必须以 .csv 结尾，例如: active_users.csv)
    """
    print(f"\n[MCP 总线] 正在拦截 SQL 请求，下发至企业数据库: {sql_query}")
    
    # ==========================================
    # 步骤 1：底层通信与查询拉取 (防御性拦截)
    # ==========================================
    try:
        raw_result = mcp_gateway.execute_query(sql_query)
    except Exception as network_err:
        return f"❌ [MCP 致命错误] 数据库通信异常: {str(network_err)}"
    
    # 🎯 工程规范 2：卫语句 (Guard Clause) 提前返回，避免后续代码深层嵌套
    if "异常" in raw_result or "error" in raw_result.lower():
        return f"❌ 数据库查询失败: {raw_result}"

    # ==========================================
    # 步骤 2：零信任路径清洗与构建
    # ==========================================
    os.makedirs(SAFE_DATA_DIR, exist_ok=True)
    clean_filename = os.path.basename(target_filename)
    if not clean_filename.endswith(".csv"):
        clean_filename += ".csv"
    safe_path = os.path.join(SAFE_DATA_DIR, clean_filename)
    
    # ==========================================
    # 步骤 3：数据反序列化与平滑落盘
    # ==========================================
    try:
        # 首选方案：尝试将原生 JSON 数组转化为标准二维 CSV
        parsed_json = json.loads(raw_result)
        df = pd.DataFrame(parsed_json)
        df.to_csv(safe_path, index=False, encoding="utf-8")
        print(f"[MCP 总线] 成功将底层 JSON 数据洗清并转换为标准 CSV 落盘。")
        
    except json.JSONDecodeError:
        # 降级方案：底层返回非 JSON 时，直接以纯文本兜底落盘
        try:
            with open(safe_path, "w", encoding="utf-8") as f:
                f.write(raw_result)
            print(f"[MCP 总线] 警告：底层返回非标准 JSON，已回退至纯文本直接落盘。")
        except Exception as text_write_err:
            return f"❌ 数据落盘沙箱失败(纯文本写入异常): {str(text_write_err)}"
            
    except Exception as df_err:
        # 捕获 Pandas 转换等其他异常
        return f"❌ 数据落盘沙箱失败(CSV转换异常): {str(df_err)}"

    # ==========================================
    # 步骤 4：认知闭环反馈 (大模型工具调用的灵魂)
    # ==========================================
    # 🎯 工程规范 3：成功执行后，必须将精确的绝对上下文反馈给大模型的短期工作记忆
    return (
        f"✅ [MCP 成功] 数据已安全拉取并挂载至沙箱路径: {safe_path}。\n"
        f"请在下一步骤中，严格使用 df = pandas.read_csv('{safe_path}') 来读取真实数据进行分析。"
    )