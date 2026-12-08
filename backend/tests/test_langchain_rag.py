"""Tests for the LangChain + ChromaDB + BM25 Hybrid RAG pipeline (Lectures 29-37)."""
from __future__ import annotations

from langchain_core.runnables import RunnableSequence

from autocare.stage_05_retrieval.langchain_rag import (
    AutoCareLangChainEmbeddings,
    LangChainChromaRetriever,
    build_langchain_rag_chain,
    chunks_to_langchain_documents,
    split_langchain_documents,
)
from autocare.stage_04_embeddings_vectors.ml import HashingEmbedder, OverlapReranker
from autocare.stage_04_embeddings_vectors.repository import ChunkRecord, VehicleProfile


def _sample_chunks() -> list[ChunkRecord]:
    return [
        ChunkRecord(
            chunk_id="c1",
            document_id="d1",
            document_name="Corolla 2020 Owner Manual",
            document_type="owner_manual",
            version="1.0",
            section="Cooling System",
            page_number=42,
            text="If the engine coolant temperature gauge rises in traffic, inspect the radiator fan, coolant level, and thermostat.",
            chunk_type="warning",
            embedding=None,
        ),
        ChunkRecord(
            chunk_id="c2",
            document_id="d1",
            document_name="Corolla 2020 Owner Manual",
            document_type="owner_manual",
            version="1.0",
            section="OBD-II Diagnostics",
            page_number=108,
            text="Diagnostic trouble code P0301 indicates a cylinder 1 misfire. Check ignition coil, spark plug, and fuel injector.",
            chunk_type="dtc_entry",
            embedding=None,
        ),
        ChunkRecord(
            chunk_id="c3",
            document_id="d1",
            document_name="Corolla 2020 Owner Manual",
            document_type="owner_manual",
            version="1.0",
            section="Tires",
            page_number=190,
            text="Recommended cold tire inflation pressure is 32 psi for front and rear tires.",
            chunk_type="table",
            embedding=None,
        ),
    ]


def test_langchain_embeddings_and_splitter():
    embedder = HashingEmbedder(dim=64)
    lc_emb = AutoCareLangChainEmbeddings(embedder)
    q_vec = lc_emb.embed_query("engine overheating")
    d_vecs = lc_emb.embed_documents(["coolant leak", "brake pad"])
    assert len(q_vec) == 64
    assert len(d_vecs) == 2 and len(d_vecs[0]) == 64

    docs = chunks_to_langchain_documents(_sample_chunks())
    assert len(docs) == 3
    assert docs[0].metadata["section"] == "Cooling System"

    split = split_langchain_documents(docs, chunk_size=70, chunk_overlap=15)
    assert len(split) > 3
    assert all(d.metadata.get("chunk_id") for d in split)


def test_langchain_chroma_bm25_hybrid_retriever(tmp_path):
    embedder = HashingEmbedder(dim=64)
    reranker = OverlapReranker()
    retriever = LangChainChromaRetriever(
        chunks=_sample_chunks(),
        embedder=embedder,
        reranker=reranker,
        persist_directory=tmp_path / "chroma_test",
        collection_name="test_corolla_chunks",
    )
    vehicle = VehicleProfile(
        user_vehicle_id="uv1",
        user_id="u1",
        vehicle_id="v1",
        manufacturer="Toyota",
        model="Corolla",
        variant=None,
        year=2020,
        engine=None,
        current_mileage=None,
    )

    res = retriever.retrieve(vehicle, "P0301 cylinder 1 misfire ignition", dtcs=["P0301"], min_score=0.05)
    assert res.signals["engine"] == "langgraph_chroma_bm25_rrf_rerank"
    assert any(t.startswith("expand_query:") for t in res.signals["graph_trace"])
    assert any(t.startswith("rerank:kept=") for t in res.signals["graph_trace"])
    assert res.codes_in_corpus.get("P0301") is True
    assert res.evidence and res.evidence[0].chunk.chunk_id == "c2"


def test_langchain_lcel_chain_constructs():
    chain = build_langchain_rag_chain(
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key",
        model="llama-3.3-70b-versatile",
    )
    assert isinstance(chain, RunnableSequence)
