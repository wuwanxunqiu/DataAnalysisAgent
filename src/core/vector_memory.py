import json
import logging
import os
import re
import uuid
import zlib
from collections import Counter
from functools import cached_property
from threading import Lock

from qdrant_client import QdrantClient, models

from src.config import ROOT

LOG = logging.getLogger(__name__)


class LocalChineseSparseEncoder:
    STOPWORDS = set("请 帮我 帮 查询 查一下 找一下 看一下 一下 的 了 呢 是 在 用 个 各 分别 多少 哪 所有 给出 获取 显示 列出 以及 和 与".split())

    @staticmethod
    def tokens(text: str) -> list[str]:
        import jieba

        terms = []
        for word in re.findall(r"[a-zA-Z0-9_]+|[\u3400-\u9fff]+", text.lower()):
            terms.extend(jieba.lcut(word) if word[0] >= "\u3400" else [word])
            if "_" in word:
                terms.extend(word.split("_"))
        return [term for term in terms if term and term not in LocalChineseSparseEncoder.STOPWORDS]

    def encode(self, text: str, *, average_length: float | None = None) -> models.SparseVector:
        tokens = self.tokens(text)
        lengths = Counter(zlib.crc32(token.encode()) for token in tokens)
        k1, b = 1.2, 0.75
        norm = k1 * (1 - b + b * len(tokens) / average_length) if average_length else k1
        indices = sorted(lengths)
        return models.SparseVector(
            indices=indices,
            values=[lengths[i] * (k1 + 1) / (lengths[i] + norm) if average_length else 1.0 for i in indices],
        )


class VectorMemoryPool:
    def __init__(self):
        self._lock = Lock()
        self.sparse = LocalChineseSparseEncoder()

    @cached_property
    def schema_collection_name(self) -> str:
        return os.getenv("QDRANT_COLLECTION_PREFIX", "dataagent_v2") + "_schema"

    @cached_property
    def sql_experience_collection_name(self) -> str:
        return os.getenv("QDRANT_COLLECTION_PREFIX", "dataagent_v2") + "_experience"

    @cached_property
    def client(self) -> QdrantClient:
        url = os.getenv("QDRANT_URL", "http://localhost:6333")
        client = QdrantClient(url=url, timeout=5)
        try:
            for name in (self.schema_collection_name, self.sql_experience_collection_name):
                if not client.collection_exists(name):
                    try:
                        client.create_collection(
                            name,
                            vectors_config={"dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)},
                            sparse_vectors_config={"sparse": models.SparseVectorParams(modifier=models.Modifier.IDF)},
                        )
                    except Exception:
                        if not client.collection_exists(name):
                            raise
        except Exception:
            client.close()
            raise
        return client

    @cached_property
    def embeddings(self):
        from langchain_huggingface import HuggingFaceEmbeddings

        return HuggingFaceEmbeddings(
            model_name=os.getenv("BGE_MODEL_PATH", "BAAI/bge-large-zh-v1.5"),
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )

    def _embed(self, texts: list[str]) -> list:
        with self._lock:
            return self.embeddings.embed_documents(texts)

    @staticmethod
    def schema_documents(raw_schema: str) -> dict[str, str]:
        tables = {}
        descriptions = {}
        for row in json.loads(raw_schema):
            table = row["table_name"]
            tables.setdefault(table, []).append(f"{row['column_name']} ({row['data_type']})")
            if row.get("table_description"):
                descriptions[table] = row["table_description"]
        return {
            table: f"表名: {table}\n" + (
                f"说明: {descriptions[table]}\n" if table in descriptions else ""
            ) + f"字段: {', '.join(columns)}"
            for table, columns in tables.items()
        }

    @staticmethod
    def resolve_related_tables(raw_schema: str, names: list[str]) -> list[str]:
        records = json.loads(raw_schema)
        references = {row["table_name"]: row.get("referenced_tables") or [] for row in records}
        selected = [name for name in names if name in references]
        links = Counter(target for name in selected for target in references[name]
                        if target in references and target not in selected)
        # A table referenced by multiple selected tables is often the join key.
        related = [target for target, count in links.most_common(2) if count >= 2]
        return selected + related

    def sync_database_schema(self, raw_schema: str) -> int:
        documents = self.schema_documents(raw_schema)
        collection = self.schema_collection_name
        if not documents:
            raise ValueError("数据库未返回可索引的表结构。")
        client = self.client
        average_length = max(1, sum(len(self.sparse.tokens(doc)) for doc in documents.values()) / len(documents))
        vectors = self._embed(list(documents.values()))
        points = [
            models.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, table)),
                vector={"dense": vector, "sparse": self.sparse.encode(content, average_length=average_length)},
                payload={"table_name": table, "content": content},
            )
            for (table, content), vector in zip(documents.items(), vectors, strict=True)
        ]
        with self._lock:
            client.upsert(collection, points, wait=True)
            client.delete(collection, models.Filter(
                must_not=[models.HasIdCondition(has_id=[point.id for point in points])]
            ), wait=True)
        return len(points)

    def _search(self, collection: str, query: str, top_k: int, *, hybrid: bool) -> list[dict]:
        client = self.client
        if not query.strip() or not client.count(collection, exact=False).count:
            return []
        [vector] = self._embed([f"为这个句子生成表示以用于检索相关文章：{query}"])
        sparse = self.sparse.encode(query)
        if hybrid and sparse.indices:
            candidate_limit = max(10, top_k)
            points = client.query_points(
                collection, limit=top_k, with_payload=True,
                prefetch=[
                    models.Prefetch(query=vector, using="dense", limit=candidate_limit),
                    models.Prefetch(query=sparse, using="sparse", limit=candidate_limit),
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
            ).points
        else:
            points = client.query_points(collection, query=vector, using="dense", limit=top_k).points
        return [point.payload for point in points if point.payload]

    def search_schema(self, query: str, top_k: int = 3, *, hybrid: bool = True) -> list[dict]:
        return self._search(self.schema_collection_name, query, top_k, hybrid=hybrid)

    def retrieve_schema(self, query: str, top_k: int = 3) -> str:
        return "\n\n".join(hit["content"] for hit in self.search_schema(query, top_k))

    def memorize_successful_trajectory(self, user_query: str, sql_code: str, schema_context: str):
        client = self.client
        text = f"需求: {user_query}\nSQL: {sql_code}"
        [vector] = self._embed([text + f"\nSchema: {schema_context[:3000]}"])
        point = models.PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{user_query}\n{sql_code}")),
            vector={"dense": vector, "sparse": self.sparse.encode(text, average_length=64)},
            payload={"query": user_query, "sql": sql_code},
        )
        client.upsert(self.sql_experience_collection_name, [point], wait=True)

    def retrieve_experience(self, query: str, top_k: int = 1) -> str:
        hits = self._search(self.sql_experience_collection_name, query, top_k, hybrid=True)
        return "\n\n".join(f"历史需求: {hit['query']}\n历史 SQL: {hit['sql']}" for hit in hits)


vector_memory_pool = VectorMemoryPool()
