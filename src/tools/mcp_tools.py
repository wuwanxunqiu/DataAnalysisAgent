from pathlib import Path

import pandas as pd

from src.core.mcp_gateway import mcp_gateway


def fetch_enterprise_data(sql_query: str, data_dir: Path, filename: str) -> str:
    """Run a read-only query through MCP and publish a task-local CSV."""
    if Path(filename).name != filename or not filename.endswith(".csv"):
        raise ValueError("查询结果文件名必须为 CSV 文件名。")
    rows = mcp_gateway.execute_query(sql_query)
    if not rows:
        return "查询成功但返回 0 行。没有生成 CSV。"
    target = data_dir / filename
    temporary = target.with_suffix(".tmp")
    try:
        frame = pd.DataFrame.from_records(rows)
        frame.to_csv(temporary, index=False)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return f"已取回 {len(rows)} 行，保存为 data/{filename}。字段：{list(frame.columns)}"
