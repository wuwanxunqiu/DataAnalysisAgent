"""Run generated code in a short-lived Docker container."""
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from src.utils.ast_checker import check_ast_security

IMAGE = "dataanalysisagent-sandbox:local"
FILE_TYPES = {".csv", ".xlsx", ".png", ".jpeg", ".jpg"}
IMAGE_TYPES = {".png", ".jpeg", ".jpg"}
MAX_ARTIFACT_BYTES = 32 * 1024 * 1024


def _files(directory: Path) -> dict:
    return {
        path.name: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in directory.iterdir()
        if not path.is_symlink() and path.is_file() and path.suffix.lower() in FILE_TYPES
    }


def execute_python_code(code: str, data_dir: Path, *, timeout: float = 35) -> dict:
    safe, reason = check_ast_security(code)
    if not safe:
        status = "error" if reason.startswith("代码存在语法错误") else "blocked"
        return {"status": status, "output": reason}
    if not shutil.which("docker"):
        return {"status": "unavailable", "output": "请启动 Docker 并构建沙箱镜像。"}

    name = f"dataagent-run-{uuid.uuid4().hex}"
    with tempfile.TemporaryDirectory(prefix="dataagent-sandbox-") as temp:
        staging = Path(temp, "data").resolve()
        staging.mkdir(mode=0o777)
        staging.chmod(0o777)
        for filename in _files(data_dir):
            shutil.copyfile(data_dir / filename, staging / filename)
        before = _files(staging)
        command = [
            "docker", "run", "--rm", "--name", name, "--pull", "never", "-i",
            "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", "65534:65534",
            "--memory", "768m", "--memory-swap", "768m", "--cpus", "1",
            "--pids-limit", "64", "--log-driver", "none",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777",
            "--mount", f"type=bind,source={staging},target=/work/data",
            IMAGE,
        ]
        try:
            result = subprocess.run(
                command, input=code, capture_output=True, encoding="utf-8",
                errors="replace", timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            try:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15, check=False)
            except (OSError, subprocess.TimeoutExpired):
                return {"status": "unavailable", "output": "执行已超时，Docker 未响应容器清理请求。"}
            return {"status": "timeout", "output": f"Python 执行超过 {timeout:g} 秒。"}
        except OSError:
            return {"status": "unavailable", "output": "无法启动 Docker 沙箱。"}
        output = "\n".join(filter(None, [result.stdout.strip(), result.stderr.strip()]))
        if result.returncode:
            status = "unavailable" if result.returncode == 125 else "error"
            if result.returncode == 137:
                output = "沙箱进程被终止，可能耗尽容器内存。"
            return {"status": status, "output": output or f"Python 退出码 {result.returncode}。"}

        after = _files(staging)
        changed = [
            filename for filename, meta in after.items()
            if before.get(filename) != meta
            and filename not in {"input.csv", "input.xlsx"}
            and not re.fullmatch(r"query_\d+\.csv", filename)
        ]
        if sum(after[filename][0] for filename in changed) > MAX_ARTIFACT_BYTES:
            return {"status": "error", "output": "生成文件超过 32 MiB 上限。"}
        for filename in changed:
            temporary = data_dir / f".artifact-{uuid.uuid4().hex}"
            try:
                shutil.copyfile(staging / filename, temporary)
                os.replace(temporary, data_dir / filename)
            finally:
                temporary.unlink(missing_ok=True)
        return {
            "status": "success",
            "output": output or "Python 执行成功，未产生文本输出。",
            "images": [str(data_dir / filename) for filename in sorted(changed)
                       if Path(filename).suffix.lower() in IMAGE_TYPES],
        }
