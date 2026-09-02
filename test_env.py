import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# 1. 加载 .env 环境变量
load_dotenv()

# 2. 初始化 DeepSeek 模型 (利用 langchain_openai 适配器)
llm = ChatOpenAI(
    model=os.environ.get("LLM_MODEL_ID"),
    api_key=os.environ.get("LLM_API_KEY"),
    base_url=os.environ.get("LLM_BASE_URL"),
    max_tokens=2048,
    temperature=0.1  # 数据分析需要严谨逻辑，建议调低温度
)

# 3. 测试调用
try:
    print("⏳ 正在连接 DeepSeek API...")
    response = llm.invoke("请写一段用 Pandas 读取 CSV 并打印前五行的 Python 代码。")
    print("\n✅ 连接成功！模型回复如下：\n")
    print(response.content)
except Exception as e:
    print(f"\n❌ 连接失败，请检查 .env 配置。错误信息：\n{e}")