# filepath: src/utils/ast_checker.py (零信任沙箱：AST 静态语法树安全拦截器 - 工业优化版)
import ast
from typing import Tuple

class SecurityNodeVisitor(ast.NodeVisitor):
    """
    AST 节点访问器：深度遍历抽象语法树，具备短路熔断与属性逃逸防御能力。
    """
    # 💡 优化 1：将黑名单提升为类属性，避免每次实例化时重复分配内存
    FORBIDDEN_IMPORTS = {
        'os', 'sys', 'subprocess', 'shutil', 'socket', 
        'requests', 'urllib', 'pathlib', 'ctypes', 'pty',
        'importlib', 'builtins'  # 新增：封杀动态导入与内置模块显式覆盖
    }
    
    FORBIDDEN_CALLS = {
        'exec', 'eval', 'open', '__import__', 'compile', 
        'globals', 'locals', 'input', 
        'getattr', 'setattr', 'delattr' # 新增：封杀反射机制，防止拼凑函数名逃逸
    }

    def __init__(self):
        self.is_safe = True
        self.reason = ""

    def generic_visit(self, node: ast.AST):
        """
        💡 优化 2：全局短路熔断 (Short-Circuit)
        一旦发现非法操作，立即停止向下遍历，节省 CPU 算力。
        """
        if not self.is_safe:
            return
        super().generic_visit(node)

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            base_module = alias.name.split('.')[0]
            if base_module in self.FORBIDDEN_IMPORTS:
                self.is_safe = False
                self.reason = f"禁止导入高危模块: '{alias.name}'"
                return # 熔断
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module:
            base_module = node.module.split('.')[0]
            if base_module in self.FORBIDDEN_IMPORTS:
                self.is_safe = False
                self.reason = f"禁止从高危模块导入: '{node.module}'"
                return # 熔断
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        # 1. 拦截基础函数调用 (如 open())
        if isinstance(node.func, ast.Name):
            if node.func.id in self.FORBIDDEN_CALLS:
                self.is_safe = False
                self.reason = f"禁止调用高危内置函数: '{node.func.id}()'"
                return
                
        # 💡 优化 3：拦截属性链调用逃逸 (如 builtins.open() 或 df.eval())
        elif isinstance(node.func, ast.Attribute):
            if node.func.attr in self.FORBIDDEN_CALLS:
                # 给 Pandas 的特例放行：允许 df.eval() 但不允许原生的 eval()
                # 真实工程中可根据需要决定是否放宽，这里选择严格拦截核心危险方法名
                self.is_safe = False
                self.reason = f"禁止通过属性访问调用高危方法: '.{node.func.attr}()'"
                return

        self.generic_visit(node)

    def visit_Name(self, node: ast.Name):
        """
        💡 优化 4：彻底封死底层的 __builtins__ 命名空间访问
        防止类似于 __builtins__['eval']('...') 的骚操作
        """
        if node.id == '__builtins__':
            self.is_safe = False
            self.reason = "禁止直接访问系统底层 __builtins__ 命名空间"
            return
        self.generic_visit(node)


def check_ast_security(code: str) -> Tuple[bool, str]:
    """
    核心暴露接口：对输入的 Python 代码字符串进行 AST 静态解析与安全校验。
    保持原有签名，无需修改外部调用代码。
    """
    if not code or not code.strip():
        return True, ""
        
    try:
        tree = ast.parse(code)
        visitor = SecurityNodeVisitor()
        visitor.visit(tree)
        return visitor.is_safe, visitor.reason
        
    except SyntaxError as e:
        return False, f"代码存在语法错误 (SyntaxError): {str(e)}"
    except Exception as e:
        return False, f"AST 解析异常: {str(e)}"