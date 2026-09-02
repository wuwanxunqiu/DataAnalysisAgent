# filepath: src/core/vector_memory.py
import os
import re
import json
import uuid
import jieba
import zlib
import logging
from typing import List, Dict, Any, Tuple
from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams, SparseVectorParams, PointStruct, SparseVector

# 🎯 架构级安全补丁：屏蔽 jieba 初始化时的默认终端输出，防止污染 MCP Stdio JSON-RPC 管道！
jieba.setLogLevel(logging.ERROR)

class LocalChineseSparseEncoder:
    """
    🛡️ 本地中文 BM25 稀疏向量编码器 (Local BM25 Sparse Encoder)
    引入 BM25 词频饱和度 (TF Saturation) 与业务停用词黑洞，
    彻底根除“请帮我/查询/一下”等高频噪音词对 SQL 关键词检索的污染！
    """
    def __init__(self, vocab_size: int = 100000, k1: float = 1.2):
        self.vocab_size = vocab_size
        self.k1 = k1  # BM25 词频饱和度控制参数 (标准的工业界默认值为 1.2 ~ 1.5)
        
        # 1. 🎯 建立 SQL 与业务核心词库 (赋予高分保护)
        for kw in ["SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "MAX", "MIN", "AVG", "COUNT", "SUM", "JOIN", "LEFT JOIN", "RIGHT JOIN"]:
            if JIEBA_AVAILABLE:
                jieba.add_word(kw, freq=1000, tag='sql')
                
        # 2. 🛡️ 建立“停用词黑洞” (相当于强制把这些词的 IDF 降为 0，彻底剔除噪音)
        self.stopwords = {
            "请", "帮我", "帮", "查询", "查一下", "找一下", "看一下", "一下",
            "的", "了", "呢", "是", "在", "用", "个", "各", "分别", "多少",
            "哪", "所有", "给出", "获取", "显示", "列出", "以及", "和", "与"
        }

    def _bm25_tf(self, raw_tf: float) -> float:
        """
        📐 计算 BM25 的词频饱和度 (TF Saturation)
        公式: (TF * (k1 + 1)) / (TF + k1)
        效果: 当出现 1 次时得分~1.0；当疯狂重复出现 10 次时，得分最多缓慢向 2.2 靠拢，绝不无限爆炸！
        """
        return (raw_tf * (self.k1 + 1.0)) / (raw_tf + self.k1)

    def encode(self, text: str):
        if not text:
            return SparseVector(indices=[], values=[])
        
        if JIEBA_AVAILABLE:
            tokens = jieba.lcut(text.upper())
        else:
            tokens = text.upper().split()
            
        freq_map = {}
        for token in tokens:
            token_clean = token.strip()
            # 过滤单字符标点，以及触发停用词黑洞的无用动词/语气词
            if len(token_clean) < 2 and not token_clean.isalnum():
                continue
            if token_clean.lower() in self.stopwords or token_clean in self.stopwords:
                continue
                
            idx = zlib.crc32(token_clean.encode('utf-8')) % self.vocab_size
            freq_map[idx] = freq_map.get(idx, 0.0) + 1.0

        if not freq_map:
            return SparseVector(indices=[0], values=[0.0])

        # 3. 🎯 核心改造：将原始词频映射为 BM25 饱和词频！
        sorted_indices = sorted(freq_map.keys())
        sorted_values = [self._bm25_tf(freq_map[idx]) for idx in sorted_indices]

        return SparseVector(indices=sorted_indices, values=sorted_values)

def extract_sql_metadata(sql_code: str, schema_context: str) -> Dict[str, Any]:
    """🔬 SQL 诊断标签提取器：抓取 SQL 里的关键聚合函数和表名，沉淀为 Payload 元数据"""
    sql_upper = sql_code.upper()
    funcs = [kw for kw in ["MAX", "MIN", "AVG", "COUNT", "SUM", "GROUP BY", "ORDER BY", "JOIN", "DISTINCT", "LIKE"] if kw in sql_upper]
            
    tables = []
    from_matches = re.findall(r'FROM\s+([a-zA-Z0-9_]+)', sql_code, re.IGNORECASE)
    join_matches = re.findall(r'JOIN\s+([a-zA-Z0-9_]+)', sql_code, re.IGNORECASE)
    tables.extend([m.lower() for m in from_matches + join_matches])
    
    return {
        "sql_keywords": list(set(funcs)),
        "target_tables": list(set(tables))
    }


class VectorMemoryPool:
    """
    🚀 零信任本地化向量记忆中枢 (Singleton - 延迟懒加载演进版)
    采用 Lazy Loading 架构，确保 import 时耗时为 0ms，彻底杜绝主线程同步阻塞与异步 Event Loop 饥饿！
    """
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(VectorMemoryPool, cls).__new__(cls)
            # 🎯 核心改造：实例化时绝不立即加载 PyTorch/Jieba，仅做标记！
            cls._instance._initialized = False
        return cls._instance

    def _ensure_initialized(self):
        """
        🛡️ 延迟懒加载执行器：只有在真正第一次调用召回或写入时，才触发模型加载
        """
        if self._initialized:
            return

        print("\n[Memory Infra] ⏳ 首次触发向量记忆交互，正在启动后台记忆中枢 (懒加载)...")
        self.qdrant_url = os.getenv("QDRANT_URL", "http://localhost:6333")
        self.schema_collection_name = "enterprise_schema_pool"
        self.sql_experience_collection_name = "sql_experience_pool"
        
        try:
            from langchain_huggingface import HuggingFaceEmbeddings
            self.client = QdrantClient(url=self.qdrant_url)
            
            print("[Memory Infra] 正在挂载密集语义模型 (BAAI/bge-large-zh-v1.5)...")
            self.embeddings = HuggingFaceEmbeddings(
                model_name="BAAI/bge-large-zh-v1.5",
                model_kwargs={'device': 'cpu'}, 
                encode_kwargs={'normalize_embeddings': True}
            )
            self.dense_vector_size = 1024 
            
            print("[Memory Infra] 正在挂载本地中文稀疏关键词编码器 (Jieba Sparse)...")
            self.sparse_encoder = LocalChineseSparseEncoder()
            
            self._ensure_collections()
            self._initialized = True
            print("[Memory Infra] ✅ Qdrant 混合检索记忆中枢加载成功！\n")
            
        except Exception as e:
            print(f"[Memory Infra] ⚠️ 记忆中枢懒加载失败，将降级为无记忆模式。异常: {e}")
            self.client = None
            self._initialized = True # 标记为已尝试，避免反复执行出错

    def _ensure_collections(self):
        if not self.client:
            return
            
        collections = [col.name for col in self.client.get_collections().collections]
        
        if self.schema_collection_name not in collections:
            self.client.create_collection(
                collection_name=self.schema_collection_name,
                vectors_config=VectorParams(size=self.dense_vector_size, distance=Distance.COSINE)
            )
            
        if self.sql_experience_collection_name not in collections:
            self.client.create_collection(
                collection_name=self.sql_experience_collection_name,
                vectors_config={
                    "dense": VectorParams(size=self.dense_vector_size, distance=Distance.COSINE)
                },
                sparse_vectors_config={
                    "sparse": SparseVectorParams()
                }
            )
            print(f"[Memory Infra] 🎉 已成功创建支持双轨混合检索的集合: {self.sql_experience_collection_name}")

    def sync_database_schema(self, raw_schema_text: str):
        self._ensure_initialized() # 🎯 调用前确保完成懒加载
        if not self.client:
            return

        print("[Memory Infra] 正在解析并向量化企业数据库 Schema...")
        try:
            tables_info = {}
            try:
                records = json.loads(raw_schema_text)
                if isinstance(records, list):
                    for row in records:
                        t_name = row.get("table_name", "unknown")
                        c_name = row.get("column_name", "")
                        d_type = row.get("data_type", "")
                        if t_name not in tables_info:
                            tables_info[t_name] = []
                        tables_info[t_name].append(f"{c_name} ({d_type})")
            except json.JSONDecodeError:
                pass

            points = []
            if tables_info:
                for t_name, cols in tables_info.items():
                    doc_text = f"表名: {t_name}\n包含字段: {', '.join(cols)}"
                    vector = self.embeddings.embed_query(doc_text)
                    point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, t_name))
                    points.append(PointStruct(
                        id=point_id, 
                        vector=vector,
                        payload={"table_name": t_name, "content": doc_text, "type": "schema"}
                    ))
            else:
                doc_text = raw_schema_text[:2000]
                vector = self.embeddings.embed_query(doc_text)
                points.append(PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vector,
                    payload={"content": doc_text, "type": "schema_fallback"}
                ))

            if points:
                self.client.upsert(
                    collection_name=self.schema_collection_name,
                    points=points
                )
                print(f"[Memory Infra] 🎉 成功同步 {len(points)} 个物理表结构至 Qdrant！")
        except Exception as e:
            print(f"[Memory Infra] ❌ Schema 向量化崩溃: {str(e)}")

    def retrieve_schema(self, query: str, top_k: int = 3) -> str:
        self._ensure_initialized() # 🎯 调用前确保完成懒加载
        if not self.client:
            return "⚠️ 向量记忆中枢未连接，当前处于无记忆盲搜模式。"

        try:
            query_vector = self.embeddings.embed_query(query)
            search_result = self.client.query_points(
                collection_name=self.schema_collection_name,
                query=query_vector,
                limit=top_k
            ).points

            if not search_result:
                return "记忆池中未检索到相关的物理表结构。"

            retrieved_contexts = []
            for hit in search_result:
                payload = hit.payload or {}
                content = payload.get("content", "")
                score = getattr(hit, 'score', 0.0)
                if score > 0.4:
                    retrieved_contexts.append(f"📌 {content} (语义匹配度: {score:.2f})")

            return "\n".join(retrieved_contexts) if retrieved_contexts else "未检索到高置信度的物理表结构。"
        except Exception as e:
            return f"⚠️ Schema 召回异常: {str(e)}"
    

    def memorize_successful_trajectory(self, user_query: str, sql_code: str, schema_context: str):
        self._ensure_initialized() # 🎯 调用前确保完成懒加载
        if not self.client:
            return

        print("[Memory Infra] 🧠 正在执行双轨记忆蒸馏（Dense + Sparse 混合沉淀）...")
        try:
            experience_text = f"用户真实需求: {user_query}\n使用的表结构: {schema_context}\n最终成功执行的SQL: {sql_code}"
            dense_vec = self.embeddings.embed_query(experience_text)
            sparse_vec = self.sparse_encoder.encode(f"{user_query} {sql_code}")
            meta_tags = extract_sql_metadata(sql_code, schema_context)
            
            point_id = str(uuid.uuid4())
            self.client.upsert(
                collection_name=self.sql_experience_collection_name,
                points=[PointStruct(
                    id=point_id,
                    vector={"dense": dense_vec, "sparse": sparse_vec},
                    payload={"query": user_query, "sql": sql_code, "type": "experience", "tags": meta_tags}
                )]
            )
            print(f"[Memory Infra] 🎉 双轨混合经验固化成功！抓取到元数据标签: {meta_tags}")
        except Exception as e:
            print(f"[Memory Infra] ⚠️ 经验沉淀旁路异常 (已忽略): {str(e)}")


    def retrieve_experience(self, query: str, top_k: int = 1) -> str:
        self._ensure_initialized() # 🎯 调用前确保完成懒加载
        if not self.client:
            return ""
            
        try:
            query_dense = self.embeddings.embed_query(query)
            query_sparse = self.sparse_encoder.encode(query)
            
            response = self.client.query_points(
                collection_name=self.sql_experience_collection_name,
                prefetch=[
                    models.Prefetch(query=query_dense, using="dense", limit=5),
                    models.Prefetch(query=query_sparse, using="sparse", limit=5),
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=top_k
            )
            
            search_result = response.points
            if search_result:
                best_hit = search_result[0]
                score = getattr(best_hit, 'score', 0.0)
                if score > 0.45:
                    payload = best_hit.payload or {}
                    sql = payload.get("sql", "")
                    tags = payload.get("tags", {})
                    keywords = ", ".join(tags.get("sql_keywords", []))
                    
                    return (
                        f"💡 【高分作业参考】历史成功 SQL 混合召回范式 (RRF综合评分: {score:.2f} | 匹配关键字: [{keywords}]):\n"
                        f"{sql}\n"
                        f"(注: 该记忆经由语义与关键词双重验证。请结合当前具体需求和表结构灵活微调，不要生搬硬套。)"
                    )
            return ""
        except Exception as e:
            print(f"[Memory Infra] ⚠️ 混合经验召回旁路异常 (已忽略): {str(e)}")
            return ""

# 暴露全局单例 (此时实例化耗时为 0ms！)
vector_memory_pool = VectorMemoryPool()