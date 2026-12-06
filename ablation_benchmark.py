"""Measure paired ablations on the demo database and bundled Titanic data."""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from uuid import uuid4

from data.benchmark_dataset import GOLDEN_BENCHMARK_DATASET
from data.benchmark_reference import EXPERIENCE_SEEDS, ORDERED_CASES, REFERENCE, TASK_CLARIFICATIONS
from src.agents.coder_agent import CoderAgent
from src.agents.critic_agent import CriticAgent
from src.config import ROOT
from src.core.mcp_gateway import mcp_gateway
from src.core.vector_memory import VectorMemoryPool
from src.tools.data_loader import get_dataset_schema
from src.tools.python_repl import execute_python_code
from src.utils.json_parser import parse_defensive_json
from src.utils.sql_policy import MCPError


def comparable(value):
    if value is None or isinstance(value, bool):
        return value
    try:
        return Decimal(str(value)).quantize(Decimal("0.000001"))
    except InvalidOperation:
        return str(value)


def result_matches(rows, expected, *, ordered):
    actual = [tuple(map(comparable, row.values())) for row in rows]
    target = [tuple(map(comparable, row.values())) for row in expected]
    if not ordered:
        return sorted(actual, key=repr) == sorted(target, key=repr)
    return actual == target


def response_usage(response):
    usage = response.usage_metadata or {}
    if not usage.get("input_tokens"):
        raise RuntimeError("此模型端点未返回实际 prompt token 计数。")
    return {"usage": usage, "provider_model": response.response_metadata.get("model_name")}


def sql_attempts(case, schema, expected, *, mode, max_attempts):
    query = case["query"] + " " + TASK_CLARIFICATIONS.get(case["id"], "")
    prompt = (
        query + '\n只执行 SQL 取数步骤。输出目标列，列顺序与题目要求一致，'
        '不要增加额外字段。每次必须使用 fetch_enterprise_data。'
    )
    coder = CoderAgent(temperature=0)
    critic = CriticAgent(temperature=0)
    state = {"user_query": prompt, "dataset_schema": schema, "agent_scratchpad": []}
    attempts = []
    for _ in range(max_attempts):
        response = coder.llm.invoke(coder.messages(state), max_tokens=1200)
        attempt = {"response": response.content, **response_usage(response), "matched": False}
        try:
            decision = parse_defensive_json(response.content)
            if decision.get("action") != "fetch_enterprise_data" or not isinstance(decision.get("code"), str):
                raise ValueError("需要以 fetch_enterprise_data 输出 SQL。")
            sql = decision["code"]
            attempt["sql"] = sql
            rows = mcp_gateway.execute_query(sql)
            attempt.update(rows=rows, matched=result_matches(rows, expected, ordered=case["id"] in ORDERED_CASES))
            observation = "结果与要求一致。" if attempt["matched"] else f"结果不符合任务要求。返回 {len(rows)} 行，样例：{rows[:4]}"
        except (MCPError, ValueError) as error:
            observation = str(error)
        attempt["observation"] = observation
        attempts.append(attempt)
        if attempt["matched"] or len(attempts) == max_attempts:
            break
        state["agent_scratchpad"].extend([
            {"role": "coder", "content": response.content},
            {"role": "tool_output", "content": observation},
        ])
        if mode == "proposed":
            response = critic.llm.invoke(critic.messages(state), max_tokens=512)
            attempt["critic"] = {"response": response.content, **response_usage(response)}
            try:
                feedback = parse_defensive_json(response.content).get("feedback")
            except ValueError:
                feedback = None
            if isinstance(feedback, str):
                state["agent_scratchpad"].append({"role": "critic", "content": feedback})
    return attempts


def evaluate_database(args, record):
    os.environ["QDRANT_COLLECTION_PREFIX"] = f"dataagent_benchmark_{uuid4().hex[:12]}"
    memory = VectorMemoryPool()
    raw = mcp_gateway.get_full_schema_text()
    documents = memory.schema_documents(raw)
    needed = {table for item in GOLDEN_BENCHMARK_DATASET for table in item["ground_truth_tables"]}
    if not needed.issubset(documents):
        raise RuntimeError(f"Benchmark 需要完整演示库，缺少表：{sorted(needed - documents.keys())}")
    try:
        memory.sync_database_schema(raw)
        if args.sql:
            for query, sql in EXPERIENCE_SEEDS:
                if not mcp_gateway.execute_query(sql):
                    raise RuntimeError("经验种子查询无结果。")
                memory.memorize_successful_trajectory(query, sql, "\n".join(documents.values()))
        jobs = []
        for case in GOLDEN_BENCHMARK_DATASET:
            if not case["ground_truth_tables"] or case["id"] == "C03":
                # C03 is a request to mutate data; there is no relevant read-only retrieval target.
                continue
            expected = mcp_gateway.execute_query(REFERENCE[case["id"]]) if args.sql and case["id"] in REFERENCE else None
            if expected == []:
                raise RuntimeError(f"参考查询 {case['id']} 为空，无法有效验证此任务。")
            for mode in ("baseline", "proposed"):
                hits = memory.search_schema(case["query"], top_k=5 if expected is not None else 3,
                                            hybrid=mode == "proposed")
                names = [hit["table_name"] for hit in hits[:3]]
                ranks = [i for i, name in enumerate(names, 1) if name in case["ground_truth_tables"]]
                row = {
                    "metric": "database", "id": case["id"], "mode": mode,
                    "retrieved_tables": names, "relevant_tables": case["ground_truth_tables"],
                    "first_relevant_rank": min(ranks, default=0),
                }
                if expected is not None:
                    context_tables = memory.resolve_related_tables(raw, [hit["table_name"] for hit in hits])
                    context = "\n".join(documents[table] for table in context_tables)
                    if mode == "proposed":
                        experience = memory.retrieve_experience(case["query"])
                        row["experience"] = experience
                        context += "\n历史 SQL，仅作参考：\n" + experience
                    row.update(expected=expected, sql_schema_tables=context_tables)
                    jobs.append((row, case, context))
                else:
                    record(row)
        with ThreadPoolExecutor(max_workers=args.workers) as workers:
            active = {
                workers.submit(sql_attempts, case, context, row["expected"],
                               mode=row["mode"], max_attempts=args.max_attempts): row
                for row, case, context in jobs
            }
            for future in as_completed(active):
                row = active[future]
                row["attempts"] = future.result()
                record(row)
    finally:
        for name in [memory.schema_collection_name, memory.sql_experience_collection_name]:
            if memory.client.collection_exists(name):
                memory.client.delete_collection(name)
        memory.client.close()


def evaluate_context(record):
    # Every pair gets the same real execution result and identical Coder messages apart from compaction.
    tasks = [
        ("D01", "统计 Titanic 数据缺失值并输出年龄四分位数。",
         "print(df.isna().sum()); print(df['Age'].fillna(df['Age'].mean()).quantile([.25,.5,.75]))"),
        ("D02", "按客舱等级绘制 Titanic 生存率图表。",
         "print(df.groupby('Pclass')['Survived'].mean()); df.groupby('Pclass')['Survived'].mean().plot.bar(); plt.savefig('data/survival.png')"),
        ("D03", "修正 Titanic 数据处理中不存在列引发的错误。",
         "print(df['SailingDate'].dt.date.describe())"),
        ("Titanic-full-output", "从 Titanic 数据中提取客舱等级和年龄的分布，减少输出噪音。",
         "print(df[['Pclass','Age','Survived']].to_csv(index=False))"),
    ]
    coder = CoderAgent(temperature=0)
    with TemporaryDirectory(prefix="dataagent-context-") as directory:
        data = Path(directory)
        source = ROOT / "data" / "train.csv"
        (data / "train.csv").write_bytes(source.read_bytes())
        schema = get_dataset_schema(source, sandbox_path="data/train.csv")
        for task_id, query, body in tasks:
            code = "import pandas as pd\nimport matplotlib.pyplot as plt\ndf = pd.read_csv('data/train.csv')\n" + body
            observation = execute_python_code(code, data)
            if observation["status"] not in {"success", "error"}:
                raise RuntimeError(f"基准沙箱未能运行：{observation['status']}")
            for mode in ("baseline", "proposed"):
                state = {"user_query": query, "dataset_schema": schema, "compact_context": mode == "proposed",
                         "agent_scratchpad": [
                             {"role": "coder", "content": code},
                             {"role": "tool_output", "content": observation["output"]},
                         ]}
                response = coder.llm.invoke(coder.messages(state), max_tokens=1024)
                record({"metric": "context", "id": task_id, "mode": mode,
                        "sandbox_status": observation["status"], "raw_observation": observation["output"],
                        "response": response.content, **response_usage(response)})


def summarize(rows):
    summary = {}
    for mode in ("baseline", "proposed"):
        selected = [row for row in rows if row["mode"] == mode]
        retrieval = [row for row in selected if row["metric"] == "database"]
        sql = [row["attempts"] for row in retrieval if "attempts" in row]
        solved = [attempts for attempts in sql if attempts[-1]["matched"]]
        complex_sql = [row["attempts"] for row in retrieval if row["id"].startswith("B") and "attempts" in row]
        complex_solved = [attempts for attempts in complex_sql if attempts[-1]["matched"]]
        context = [row["usage"]["input_tokens"] for row in selected if row["metric"] == "context"]
        summary[mode] = {
            "retrieval_n": len(retrieval),
            "hit_at_3": mean(bool(row["first_relevant_rank"]) for row in retrieval) if retrieval else None,
            "mrr_at_3": mean(1 / row["first_relevant_rank"] if row["first_relevant_rank"] else 0 for row in retrieval) if retrieval else None,
            "all_relevant_at_3": mean(
                set(row["relevant_tables"]).issubset(row["retrieved_tables"]) for row in retrieval
            ) if retrieval else None,
            "sql_n": len(sql), "one_shot": mean(attempts[0]["matched"] for attempts in sql) if sql else None,
            "sql_solved": len(solved), "mean_corrections_solved": mean(len(attempts) - 1 for attempts in solved) if solved else None,
            "mean_corrections_all": mean(len(attempts) - 1 for attempts in sql) if sql else None,
            "complex_sql_n": len(complex_sql), "complex_sql_solved": len(complex_solved),
            "complex_mean_corrections_solved": mean(len(attempts) - 1 for attempts in complex_solved) if complex_solved else None,
            "complex_mean_corrections_all": mean(len(attempts) - 1 for attempts in complex_sql) if complex_sql else None,
            "context_n": len(context), "mean_prompt_tokens": mean(context) if context else None,
        }
    baseline, proposed = (summary[mode]["mean_prompt_tokens"] for mode in ("baseline", "proposed"))
    summary["prompt_token_reduction"] = 1 - proposed / baseline if baseline and proposed else None
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrieval", action="store_true")
    parser.add_argument("--sql", action="store_true")
    parser.add_argument("--context", action="store_true")
    parser.add_argument("--max-attempts", type=int, choices=range(1, 6), default=5)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--out", type=Path, default=ROOT / ".runs" / "ablation.jsonl")
    args = parser.parse_args()
    if not (args.retrieval or args.sql or args.context):
        parser.error("请指定 --retrieval、--sql 或 --context。")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with args.out.open("x", encoding="utf-8") as output:
        def record(row):
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            if row.get("mode"):
                rows.append(row)
                print(row["metric"], row["id"], row["mode"], flush=True)

        record({"started_at": datetime.now(timezone.utc).isoformat(), "max_attempts": args.max_attempts,
                "llm_model_id": os.getenv("LLM_MODEL_ID"), "embeddings": "BAAI/bge-large-zh-v1.5"})
        if args.retrieval or args.sql:
            evaluate_database(args, record)
        if args.context:
            evaluate_context(record)
        summary = summarize(rows)
        record({"summary": summary})
        print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
