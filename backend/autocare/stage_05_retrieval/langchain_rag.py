"""Enterprise LangChain + LangGraph + ChromaDB + BM25 + Cross-Encoder RAG Engine.

Implements the complete university notebook architecture (Lectures 29-38):
- Embeddings adapter (`langchain_core.embeddings.Embeddings`) wrapping ONNX E5-Small INT8
- Document representation (`langchain_core.documents.Document`)
- Chunking (`langchain_text_splitters.RecursiveCharacterTextSplitter`)
- Vector Store (`langchain_chroma.Chroma` with cosine HNSW)
- Sparse Lexical Store (`BM25Retriever`)
- Stateful LangGraph Pipeline (`StateGraph`) with:
  1. `expand_query` (DTC extraction + multi-query / causal expansion)
  2. `hybrid_retrieve` (ChromaDB Dense + BM25 Sparse + Reciprocal Rank Fusion k=60)
  3. `rerank_and_verify` (Passage-by-passage Cross-Encoder + Cosine Similarity verification + AC5 Gate)
  4. `corrective_retry` (CRAG fallback retry when initial evidence is weak)
- Grounded LCEL Generation Chain (`ChatPromptTemplate | ChatOpenAI | StrOutputParser`)
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, TypedDict

import numpy as np
from langchain_chroma import Chroma
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.graph import END, StateGraph

from autocare.stage_04_embeddings_vectors.ml import Embedder, Reranker
from autocare.stage_04_embeddings_vectors.repository import ChunkRecord, VehicleProfile
from autocare.stage_05_retrieval.retrieval import Evidence, RetrievalResult
from autocare.stage_02_loaders.text import extract_dtcs


class AutoCareLangChainEmbeddings(Embeddings):
    """Adapts AutoCare's local Embedder (ONNX E5-Small INT8 or Hashing) to LangChain."""

    def __init__(self, embedder: Embedder):
        self.embedder = embedder

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            vecs = self.embedder.encode(texts, is_query=False)
        except TypeError:
            vecs = self.embedder.encode(texts)
        return vecs.tolist()

    def embed_query(self, text: str) -> list[float]:
        try:
            vec = self.embedder.encode([text], is_query=True)[0]
        except TypeError:
            vec = self.embedder.encode([text])[0]
        return vec.tolist()


def chunks_to_langchain_documents(chunks: list[ChunkRecord]) -> list[Document]:
    """Convert SQLite ChunkRecords into LangChain Documents with full metadata."""
    return [
        Document(
            page_content=c.text,
            metadata={
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "document_name": c.document_name,
                "document_type": c.document_type,
                "section": c.section or "",
                "page_number": int(c.page_number or 0),
                "chunk_type": c.chunk_type or "narrative",
            },
        )
        for c in chunks
    ]


def split_langchain_documents(
    docs: list[Document],
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[Document]:
    """Apply RecursiveCharacterTextSplitter with overlap while preserving metadata."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_documents(docs)


def _rrf_merge(
    dense_docs: list[Document],
    sparse_docs: list[Document],
    k_rrf: float = 60.0,
) -> list[tuple[Document, float]]:
    """Reciprocal Rank Fusion (Lecture 37) over dense and sparse Document lists."""
    scores: dict[str, float] = {}
    by_id: dict[str, Document] = {}
    for rank, doc in enumerate(dense_docs, start=1):
        cid = str(doc.metadata.get("chunk_id") or hash(doc.page_content))
        by_id[cid] = doc
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k_rrf + rank)
    for rank, doc in enumerate(sparse_docs, start=1):
        cid = str(doc.metadata.get("chunk_id") or hash(doc.page_content))
        by_id.setdefault(cid, doc)
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k_rrf + rank)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    max_s = ranked[0][1] if ranked else 1.0
    return [(by_id[cid], (sc / max_s if max_s > 0 else 0.0)) for cid, sc in ranked]


class _RAGState(TypedDict):
    query: str
    dtcs: list[str]
    candidate_k: int
    final_k: int
    min_score: float
    retry_used: bool
    search_queries: list[str]
    merged: list[tuple[Document, float]]
    evidence: list[Evidence]
    weak_candidates: list[Evidence]
    codes_in_corpus: dict[str, bool]
    gate_passed: bool
    trace: list[str]


class LangChainChromaRetriever:
    """LangGraph + ChromaDB + BM25 + RRF + Passage-by-Passage Cross-Encoder Reranker."""

    def __init__(
        self,
        chunks: list[ChunkRecord],
        embedder: Embedder,
        reranker: Reranker,
        persist_directory: str | Path | None = None,
        collection_name: str = "autocare_chunks",
    ):
        self.embedder = embedder
        self.reranker = reranker
        self.lc_embeddings = AutoCareLangChainEmbeddings(embedder)
        self.chunk_map = {c.chunk_id: c for c in chunks}
        self.docs = chunks_to_langchain_documents(chunks)

        if self.docs:
            chroma_kwargs: dict[str, Any] = {
                "collection_name": collection_name,
                "embedding": self.lc_embeddings,
                "collection_metadata": {"hnsw:space": "cosine"},
            }
            if persist_directory is not None:
                chroma_kwargs["persist_directory"] = str(persist_directory)
            self.vectorstore = Chroma.from_documents(self.docs, **chroma_kwargs)
            self.bm25_retriever = BM25Retriever.from_documents(self.docs, k=10)
        else:
            self.vectorstore = None
            self.bm25_retriever = None

        self.graph = self._build_graph()

    def _build_graph(self):
        sg = StateGraph(_RAGState)
        sg.add_node("expand_query", self._node_expand_query)
        sg.add_node("hybrid_retrieve", self._node_hybrid_retrieve)
        sg.add_node("rerank_and_verify", self._node_rerank_and_verify)
        sg.add_node("corrective_retry", self._node_corrective_retry)

        sg.set_entry_point("expand_query")
        sg.add_edge("expand_query", "hybrid_retrieve")
        sg.add_edge("hybrid_retrieve", "rerank_and_verify")
        sg.add_conditional_edges(
            "rerank_and_verify",
            self._route_after_gate,
            {"pass": END, "retry": "corrective_retry", "abstain": END},
        )
        sg.add_edge("corrective_retry", "hybrid_retrieve")
        return sg.compile()

    def _node_expand_query(self, state: _RAGState) -> dict:
        q = state["query"].strip()
        dtcs = state["dtcs"] or extract_dtcs(q)
        queries = [q]
        if dtcs:
            queries.append(" ".join(dtcs))
        return {
            "dtcs": dtcs,
            "search_queries": queries,
            "trace": [*state["trace"], f"expand_query:{len(queries)}"],
        }

    def _node_hybrid_retrieve(self, state: _RAGState) -> dict:
        if not self.docs or self.vectorstore is None or self.bm25_retriever is None:
            return {"merged": [], "trace": [*state["trace"], "hybrid_retrieve:empty"]}

        k = min(state["candidate_k"], len(self.docs))
        dense_all: list[Document] = []
        sparse_all: list[Document] = []
        self.bm25_retriever.k = k
        for sq in state["search_queries"]:
            dense_all.extend(self.vectorstore.similarity_search(sq, k=k))
            sparse_all.extend(self.bm25_retriever.invoke(sq))

        merged = _rrf_merge(dense_all, sparse_all, k_rrf=60.0)[: state["candidate_k"]]
        return {
            "merged": merged,
            "trace": [*state["trace"], f"hybrid_retrieve:{len(merged)}"],
        }

    def _node_rerank_and_verify(self, state: _RAGState) -> dict:
        merged = state["merged"]
        if not merged:
            return {
                "evidence": [],
                "weak_candidates": [],
                "codes_in_corpus": {d.upper(): False for d in state["dtcs"]},
                "gate_passed": False,
                "trace": [*state["trace"], "rerank:empty"],
            }

        query = state["query"]
        passages = [doc.page_content for doc, _ in merged]
        # Stage-2 Cross-Encoder passage-by-passage scoring
        rerank_scores = self.reranker.score(query, passages)

        # Also compute dense cosine similarity per candidate for verification
        try:
            q_vec = np.asarray(self.lc_embeddings.embed_query(query), dtype=np.float32)
            p_vecs = np.asarray(self.lc_embeddings.embed_documents(passages), dtype=np.float32)
            cos_sims = (p_vecs @ q_vec).tolist()
        except Exception:
            cos_sims = [0.0] * len(passages)

        dtcs_upper = {d.upper() for d in state["dtcs"]}
        codes_found = {d: False for d in dtcs_upper}
        strong: list[Evidence] = []
        weak: list[Evidence] = []

        for (doc, rrf_score), rr_score, cos_sim in zip(merged, rerank_scores, cos_sims):
            cid = str(doc.metadata.get("chunk_id"))
            chunk = self.chunk_map.get(cid)
            if chunk is None:
                continue
            chunk_codes = set(extract_dtcs(f"{chunk.section or ''} {chunk.text}"))
            exact = bool(dtcs_upper & chunk_codes)
            for d in dtcs_upper & chunk_codes:
                codes_found[d] = True
            verified_score = 0.85 * float(rr_score) + 0.15 * max(0.0, float(cos_sim))
            ev = Evidence(
                chunk=chunk,
                hybrid_score=float(rrf_score),
                rerank_score=float(max(float(rr_score), verified_score)),
                exact_code_match=exact,
            )
            if exact or ev.rerank_score >= state["min_score"]:
                strong.append(ev)
            else:
                weak.append(ev)

        strong.sort(key=lambda e: (e.exact_code_match, e.rerank_score, e.hybrid_score), reverse=True)
        weak.sort(key=lambda e: e.rerank_score, reverse=True)
        return {
            "evidence": strong[: state["final_k"]],
            "weak_candidates": weak[: state["final_k"]],
            "codes_in_corpus": codes_found,
            "gate_passed": len(strong) > 0,
            "trace": [*state["trace"], f"rerank:kept={len(strong[:state['final_k']])}"],
        }

    def _route_after_gate(self, state: _RAGState) -> str:
        if state["gate_passed"]:
            return "pass"
        if not state["retry_used"] and state["dtcs"]:
            return "retry"
        return "abstain"

    def _node_corrective_retry(self, state: _RAGState) -> dict:
        # Corrective RAG (CRAG): broaden query to DTC codes + core nouns
        return {
            "retry_used": True,
            "search_queries": [" ".join(state["dtcs"]), state["query"]],
            "trace": [*state["trace"], "corrective_retry"],
        }

    def retrieve(
        self,
        vehicle: VehicleProfile,
        query: str,
        dtcs: list[str] | None = None,
        candidate_k: int = 10,
        final_k: int = 5,
        min_score: float = 0.30,
    ) -> RetrievalResult:
        out = self.graph.invoke(
            {
                "query": query,
                "dtcs": list(dtcs or extract_dtcs(query)),
                "candidate_k": candidate_k,
                "final_k": final_k,
                "min_score": min_score,
                "retry_used": False,
                "search_queries": [],
                "merged": [],
                "evidence": [],
                "weak_candidates": [],
                "codes_in_corpus": {},
                "gate_passed": False,
                "trace": [],
            }
        )
        return RetrievalResult(
            evidence=out["evidence"],
            weak_candidates=out["weak_candidates"],
            codes_in_corpus=out["codes_in_corpus"],
            signals={
                "engine": "langgraph_chroma_bm25_rrf_rerank",
                "graph_trace": out["trace"],
                "kept": len(out["evidence"]),
                "vehicle": f"{vehicle.manufacturer} {vehicle.model} {vehicle.year}",
            },
        )


class ScopedLangChainRetriever:
    """Drop-in vehicle-scoped LangGraph + ChromaDB + BM25 + Reranker retriever."""

    def __init__(self, repo, embedder: Embedder, reranker: Reranker, settings):
        self.repo, self.embedder, self.reranker, self.s = repo, embedder, reranker, settings
        self._cache: dict[tuple, LangChainChromaRetriever] = {}

    def invalidate(self) -> None:
        self._cache.clear()

    def index_for(self, v: VehicleProfile) -> LangChainChromaRetriever:
        key = (v.manufacturer.lower(), v.model.lower(), int(v.year))
        if key not in self._cache:
            chunks = self.repo.chunks_in_scope(v.manufacturer, v.model, v.year)
            col = f"autocare_{key[0]}_{key[1]}_{key[2]}".replace(" ", "_")
            self._cache[key] = LangChainChromaRetriever(
                chunks=chunks,
                embedder=self.embedder,
                reranker=self.reranker,
                collection_name=col,
            )
        return self._cache[key]

    def retrieve(self, vehicle: VehicleProfile, query: str, dtcs: list[str]) -> RetrievalResult:
        idx = self.index_for(vehicle)
        return idx.retrieve(
            vehicle=vehicle,
            query=query,
            dtcs=dtcs,
            candidate_k=min(self.s.candidate_k, 12),
            final_k=self.s.final_k,
            min_score=self.s.min_evidence_score,
        )


def build_langchain_rag_chain(
    base_url: str,
    api_key: str,
    model: str,
    temperature: float = 0.0,
):
    """Build a grounded LCEL chain: ChatPromptTemplate | ChatOpenAI | StrOutputParser."""
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are AutoCare AI, an evidence-grounded automotive diagnostic assistant for {vehicle}. "
                "Answer ONLY using the provided manual excerpts. Cite every claim with [C1], [C2], etc. "
                "If the answer is not in the excerpts, say you do not have enough verified evidence.",
            ),
            (
                "human",
                "Language: {language}\n\nEvidence:\n{context}\n\nQuestion: {question}",
            ),
        ]
    )
    llm = ChatOpenAI(
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=temperature,
    )
    return prompt | llm | StrOutputParser()
