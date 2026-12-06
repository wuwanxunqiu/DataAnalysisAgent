from pathlib import Path

import pandas as pd


def read_preview(source, nrows: int = 10) -> pd.DataFrame:
    filename = getattr(source, "name", source)
    if Path(filename).suffix.lower() == ".xlsx":
        return pd.read_excel(source, nrows=nrows)
    return pd.read_csv(source, nrows=nrows)


def get_dataset_schema(file_path: str | Path, *, sandbox_path: str | None = None) -> str:
    frame = read_preview(file_path)
    location = sandbox_path or str(file_path)
    preview = frame.head(3).to_csv(index=False)[:1000]
    return f"文件：{location}\n字段与类型：{frame.dtypes.astype(str).to_dict()}\n前三行样例：\n{preview}"
