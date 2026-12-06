"""Early policy checks before code is sent to the execution container."""
import ast

BLOCKED_MODULES = {
    "os", "sys", "subprocess", "shutil", "socket", "requests", "urllib",
    "pathlib", "ctypes", "pty", "importlib", "builtins", "multiprocessing",
    "httpx", "psycopg", "psycopg2", "pymysql", "sqlite3", "sqlalchemy",
}
BLOCKED_CALLS = {
    "exec", "eval", "open", "compile", "globals", "locals", "input",
    "getattr", "setattr", "delattr", "read_pickle", "to_pickle", "read_sql", "to_sql",
}


def check_ast_security(code: str) -> tuple[bool, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        return False, f"代码存在语法错误（第 {error.lineno} 行）：{error.msg}"
    except (ValueError, RecursionError):
        return False, "无法解析生成代码。"

    for node in ast.walk(tree):
        modules = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        for module in modules:
            if module.split(".")[0] in BLOCKED_MODULES:
                return False, f"禁止导入模块 {module}。"
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return False, f"禁止访问内部属性 {node.attr}。"
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            return False, f"禁止访问内部名称 {node.id}。"
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            if name in BLOCKED_CALLS:
                return False, f"禁止调用 {name}。"
    return True, ""
