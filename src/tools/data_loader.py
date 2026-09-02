# filepath: src/tools/data_loader.py 数据防腐蚀读取器
import pandas as pd

def get_dataset_schema(file_path: str) -> str:
    """
    仅读取数据的骨架 (Schema)，绝不返回全量数据，防止上下文爆炸。
    """
    try:
        # 针对大规模日志，仅读取前 10 行用于推断类型即可
        df = pd.read_csv(file_path, nrows=10)
        
        columns = df.columns.tolist()
        dtypes = df.dtypes.astype(str).to_dict()
        
        sample_markdown = df.head(3).to_markdown()
        
        schema = (
            f"📊 数据集概览 (路径: {file_path}):\n"
            f"- 字段与类型: {dtypes}\n"
            f"- 前三行样例:\n{sample_markdown}\n"
            f"⚠️ 注意: 编写代码时请严格使用以上列名。"
        )
        return schema
    except Exception as e:
        return f"数据加载失败: {str(e)}"