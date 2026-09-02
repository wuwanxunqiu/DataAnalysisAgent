# filepath: src/tools/python_repl.py (零信任安全沙箱与环境劫持模块)
import sys
import io
import traceback
from typing import Dict, Any

from src.utils.ast_checker import check_ast_security

# ==========================================
# 🎯 架构级核心：沙箱隐式预热与环境劫持注入脚本
# ==========================================
SANDBOX_PRELOAD_SCRIPT = """
import matplotlib
# 强制使用无头后端，防止 GUI 弹出导致后台线程假死
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import warnings
warnings.filterwarnings('ignore')

# 1. 🎯 终极字体排版基建 (Times New Roman 优先，中文完美回退)
plt.rcParams['font.family'] = ['Times New Roman', 'SimHei', 'PingFang SC', 'Microsoft YaHei', 'sans-serif']
plt.rcParams['axes.unicode_minus'] = False  # 正常显示负号

# 2. 🎯 清晰度优化：适中物理尺寸 + 超高分辨率，完美适配前端的 50% 宽度列
plt.rcParams['figure.figsize'] = (8, 5)     
plt.rcParams['figure.dpi'] = 400            

# 3. 注入高级学术风主题
try:
    plt.style.use('ggplot') 
except:
    pass 

# 4. 终极防御 Hook (Monkey Patching)
_original_show = plt.show
def _hooked_show(*args, **kwargs):
    import time
    import os
    os.makedirs("data", exist_ok=True)
    fallback_filename = f"data/auto_captured_plot_{int(time.time())}.png"
    plt.savefig(fallback_filename, bbox_inches='tight', dpi=400)
    print(f"\\n[Sandbox Intercept] 检测到非法的 plt.show() 调用，系统已强行将图表保存至: {fallback_filename}")
    plt.close()
plt.show = _hooked_show
"""

def execute_python_code(code: str) -> Dict[str, Any]:
    """
    零信任沙箱执行器。
    接收大模型生成的 Python 代码，先进行静态安全校验，再将其丢入隔离环境执行。
    """
    is_safe, security_msg = check_ast_security(code)
    if not is_safe:
        return {
            "status": "error",
            "output": f"安全拦截: {security_msg}"
        }

    old_stdout = sys.stdout
    redirected_output = io.StringIO()
    sys.stdout = redirected_output

    exec_globals = {}
    exec_locals = {}

    status = "success"
    try:
        exec(SANDBOX_PRELOAD_SCRIPT, exec_globals, exec_locals)
        exec(code, exec_globals, exec_locals)
    except Exception as e:
        status = "error"
        tb_str = traceback.format_exc()
        tb_lines = tb_str.strip().split('\n')
        if len(tb_lines) > 5:
            tb_lines = tb_lines[-5:]
        print(f"代码执行报错: {type(e).__name__}: {e}\nTraceback:\n" + "\n".join(tb_lines))
    finally:
        sys.stdout = old_stdout

    raw_output = redirected_output.getvalue()
    MAX_OUTPUT_LENGTH = 2000
    if len(raw_output) > MAX_OUTPUT_LENGTH:
        truncated_output = raw_output[:MAX_OUTPUT_LENGTH] + f"\n... [输出已截断，隐藏了 {len(raw_output) - MAX_OUTPUT_LENGTH} 个字符]"
    else:
        truncated_output = raw_output

    if not truncated_output.strip() and status == "success":
         truncated_output = "代码执行成功，但没有产生任何标准输出 (stdout)。请使用 print() 打印你需要观测的变量或数据框架预览。"

    return {
        "status": "success" if status == "success" else "error",
        "output": truncated_output
    }