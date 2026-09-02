# filepath: src/agents/reporter_agent.py (学术报告生成智能体)
import os
from datetime import datetime
from typing import Dict, Any
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

load_dotenv()

class ReporterAgent:
    def __init__(self, temperature: float = 0.3):
        """
        初始化报告智能体。需要稍高的 temperature (0.3) 以提升学术文本的表达丰富度。
        """
        model_name = os.getenv("LLM_MODEL_ID", "deepseek-chat")
        api_key = os.getenv("LLM_API_KEY")
        base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
        
        if not api_key:
            raise ValueError("Environment variable LLM_API_KEY is not set.")

        self.llm = ChatOpenAI(
            model=model_name,
            temperature=temperature,
            api_key=api_key,
            base_url=base_url
        )

    def build_system_prompt(self, current_date: str, image_files: list, target_lang: str) -> str:
        """
        动态构建系统提示词，注入物理资产(图片)、时间戳，并严丝合缝控制语言输出。
        """
        # 将传入的绝对路径转换为纯粹的相对文件名
        image_list_str = "\n".join([f"- {os.path.basename(img)}" for img in image_files])
        if not image_list_str.strip():
            image_list_str = "No plots were generated in this run. / 本次执行未生成任何可视化图表。"

        # 🎯 【架构升级修复点】：根据目标语言动态决定落款文本标签，坚决杜绝双语同时出现
        timestamp_label = "报告自动生成时间：" if target_lang == "中文" else "Report Generated At: "

        return f"""You are a world-renowned Deep Learning scientist and a senior reviewer for top-tier AI conferences (e.g., NeurIPS, ICML).
Your task is to compile a highly rigorous, academically formatted experimental analysis report based on the entire agent execution trajectory and sandbox observations.

【🎯 LANGUAGE ENFORCEMENT / 语言强制约束】
- You MUST write the entire report in: **{target_lang}**
- All headings, paragraphs, tables, and captions MUST strictly use **{target_lang}**. Do not mix languages.

【DYNAMIC PHYSICAL ASSETS & CONTEXT INJECTION】
- Report Generation Timestamp: {current_date}
- Successfully generated chart filenames currently available in the sandbox data volume:
{image_list_str}

【REPORT STRUCTURE & CONTENT SPECIFICATION】
The report MUST strictly follow this structure (translated completely to your target language **{target_lang}**):

1. Abstract (实验摘要): Summarize the core data insights and discoveries in a dense, scholarly tone.
2. Dataset Characteristics (数据集特性描述): Describe the feature schema, sample distribution, data volume, and missing value cleaning operations performed by the Coder.
3. Core Indicators Analysis (核心指标分析): Use standard Markdown Three-Line Tables to present quantitative analytical discoveries.
4. Visualizations (可视化图表收录): [CRITICAL REQUIREMENT] If there are filenames listed in the chart section above, you MUST inline them exactly inside this section using standard Markdown image syntax: `![Caption Text](filename.png)`. Use ONLY the filename, do not prepend any directory paths. Do NOT put this at the end of the report. It belongs right here under Section 4.
5. Conclusion & Insights (审稿人结论与建议): Provide advanced, deep technical insights or potential future experimental improvement directions.
6. Timestamp (报告落款): At the very last line of the report, output exactly: "*{timestamp_label}{current_date}*"

【STRICT CONSTRAINTS】
- Output raw Markdown text directly. Do NOT wrap your output in a JSON dictionary, and do NOT use any outer markdown code blocks like ```markdown.
"""

    def run(self, state: Dict[str, Any]) -> str:
        """
        接收全局状态，汇总整场战斗的执行轨迹，一键生成高维学术报告。
        """
        scratchpad = state.get("agent_scratchpad", [])
        user_query = state.get("user_query", "未指定核心需求")
        
        # 1. 动态提取全局状态机中被 Sandbox 真实截获的物理文件资产
        file_artifacts = state.get("file_artifacts", [])
        image_files = [f for f in file_artifacts if f.endswith(('.png', '.jpg', '.jpeg'))]
        
        # 2. 动态捕获当前的目标语言 (默认中文)
        target_lang = state.get("report_language", "中文")
        
        # 3. 获取系统精确当前时间
        current_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        messages = [SystemMessage(content=self.build_system_prompt(current_date, image_files, target_lang))]
        
        # 组装完整的执行轨迹上下文
        context_history = f"User Analysis Request: {user_query}\n\n【Complete Agent Trajectory】\n"
        for step in scratchpad:
            role = step.get("role", "unknown")
            content = step.get("content", "")
            context_history += f"[{role.upper()}]: {content}\n"
            
        messages.append(HumanMessage(content=context_history))
        response = self.llm.invoke(messages)
        
        return response.content