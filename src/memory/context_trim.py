def trim_output(text: str, limit: int = 2000) -> str:
    if len(text) <= limit:
        return text
    head = limit // 2
    return text[:head] + f"\n... [省略 {len(text) - limit} 个字符] ...\n" + text[-(limit - head):]


def compact_observation(text: str, *, failed: bool = False) -> str:
    if failed and "Traceback (most recent call last):" in text:
        leading, _, trace = text.partition("Traceback (most recent call last):")
        lines = trace.splitlines()
        user_frames = [line.strip() for line in lines if 'File "<analysis>"' in line]
        tail = "\n".join(line for line in lines[-3:] if line.strip())
        text = "\n".join(part for part in (leading.strip(), *user_frames, tail) if part)
    lines = text.splitlines()
    if len(lines) > 25 and len(text) > 2000:
        header = lines[0]
        for delimiter in (",", "\t"):
            columns = header.count(delimiter)
            if columns and all(line.count(delimiter) == columns for line in lines[1:10]):
                omitted = len(lines) - 8
                return trim_output("\n".join(
                    [*lines[:5], f"... [省略 {omitted} 行表格输出] ...", *lines[-3:]]
                ))
    return trim_output(text)


def format_trace(steps: list[dict[str, str]], *, compact: bool = True, keep_all: bool = False) -> str:
    if compact and not keep_all and len(steps) > 10:
        steps = [steps[0], {"role": "system", "content": "已省略较早的执行轨迹。"}, *steps[-9:]]
    formatted = []
    for step in steps:
        role, content = step["role"], step["content"]
        if compact:
            content = compact_observation(content, failed=True) if role == "tool_output" else trim_output(content)
        formatted.append(f"[{role}] {content}")
    return "\n".join(formatted)
