import json
import re


class DefensiveParsingException(ValueError):
    pass


def parse_defensive_json(output: str) -> dict:
    if not isinstance(output, str):
        raise DefensiveParsingException("模型响应必须为文本。")
    content = output.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", content, re.IGNORECASE | re.DOTALL)
    try:
        result = json.loads(fenced[1] if fenced else content)
    except json.JSONDecodeError as exc:
        raise DefensiveParsingException("模型响应必须包含一个合法 JSON 对象。") from exc
    if not isinstance(result, dict):
        raise DefensiveParsingException("模型响应必须为 JSON 对象。")
    return result
