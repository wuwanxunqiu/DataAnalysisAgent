import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def make_llm(temperature: float) -> ChatOpenAI:
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise ValueError("请在 .env 中设置 LLM_API_KEY。")
    return ChatOpenAI(
        model=os.getenv("LLM_MODEL_ID", "deepseek-flash"),
        base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        api_key=key,
        timeout=float(os.getenv("LLM_TIMEOUT", "120")),
        max_retries=1,
        temperature=temperature,
    )
