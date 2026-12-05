import { useEffect, useState } from "react";
import { get } from "../api/client";
import { Empty, Page } from "./ui";

const SOURCE_LABELS = {
  owner_manual: "OEM Owner Manuals",
  dtc_reference: "SAE J2012 OBD-II DTCs",
  youtube_transcript: "YouTube Spoken Transcripts",
  youtube_community: "YouTube Mechanic Discussions",
  screenshot_ocr: "Screenshot OCR (RapidOCR)",
  stackexchange_qa: "StackExchange Mechanics (CC BY-SA)",
  nhtsa_recall: "NHTSA Safety Recalls & Complaints",
  web_research: "Open Web Technical Guides",
  mechanic_note: "Approved Mechanic Notes",
};

export function CorpusScreen() {
  const [data, setData] = useState(null);
  const [filterVehicle, setFilterVehicle] = useState("all");
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedManual, setSelectedManual] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    get("/api/v1/corpus/overview")
      .then((res) => {
        setData(res);
        if (res?.manuals?.length > 0) {
          setSelectedManual(res.manuals[0]);
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <Page title="Technical Manuals & Multi-Source RAG Corpus" intro="Indexed manuals, YouTube transcripts, OCR screenshots, and open Q&A powering hybrid FAISS + BM25 retrieval.">
        <div className="panel muted" style={{ textAlign: "center", padding: "36px" }}>Loading corpus index...</div>
      </Page>
    );
  }

  const manuals = data?.manuals || [];
  const sources = data?.source_breakdown || [];
  const lakehouse = data?.lakehouse_breakdown || [];
  const runtime = data?.runtime || {};

  const filtered = manuals.filter((m) => {
    const matchesVehicle = filterVehicle === "all" || m.vehicle === filterVehicle;
    const matchesSearch = !searchTerm || m.title.toLowerCase().includes(searchTerm.toLowerCase()) || String(m.year).includes(searchTerm);
    return matchesVehicle && matchesSearch;
  });

  const totalLakehouseRecords = lakehouse.reduce((acc, r) => acc + (r.records || 0), 0);

  return (
    <Page
      title="Technical Manuals & Multi-Source RAG Corpus"
      intro={`Hybrid FAISS + BM25 vector store spanning ${data?.year_span || "2015–2025"} manuals, YouTube transcripts, screenshot OCR captures, and verified public fault references.`}
      actions={
        <div className="badge-group">
          <span className="pill badge-accent mono">{data?.total_manuals ?? manuals.length} Manuals</span>
          <span className="pill pill-ok mono">{(data?.total_chunks ?? 0).toLocaleString()} Indexed Chunks</span>
          {totalLakehouseRecords > 0 && (
            <span className="pill mono">{totalLakehouseRecords.toLocaleString()} Lakehouse Records</span>
          )}
        </div>
      }
    >
      <div className="tiles">
        <div className="tile">
          <b className="text-primary-accent">{runtime.embedder_model || "AutoCare-E5 ONNX"}</b>
          <span>{(runtime.embedder_precision || "int8").toUpperCase()} {runtime.embedder_dim || 384}-d Neural Retriever</span>
        </div>
        <div className="tile">
          <b className="text-success">FAISS + BM25 + RRF</b>
          <span>Dense IP/HNSW + Lexical Sparse Fusion</span>
        </div>
        <div className="tile">
          <b>{sources.length || 2} Indexed Tiers</b>
          <span>OEM Manuals prioritized above Community</span>
        </div>
        <div className="tile">
          <b>Strict NLI &amp; DTC Gate</b>
          <span>Uncited claims dropped pre-display</span>
        </div>
      </div>

      {sources.length > 0 && (
        <div className="panel" style={{ display: "grid", gap: "12px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
            <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700" }}>Live Vector Corpus Provenance Breakdown</h3>
            <span className="small muted mono">{(data?.total_chunks ?? 0).toLocaleString()} vectors in SQLite / FAISS</span>
          </div>
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Corpus Source Tier</th>
                  <th className="num">Documents</th>
                  <th className="num">Indexed Vectors / Chunks</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => (
                  <tr key={s.source_type}>
                    <td>
                      <b>{SOURCE_LABELS[s.source_type] || s.source_type}</b>{" "}
                      <span className="pill mono">{s.source_type}</span>
                    </td>
                    <td className="num mono">{(s.docs ?? 0).toLocaleString()}</td>
                    <td className="num mono text-primary-accent"><b>{(s.chunks ?? 0).toLocaleString()}</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="panel" style={{ display: "grid", gap: "16px" }}>
        <div style={{ display: "flex", gap: "12px", alignItems: "center", flexWrap: "wrap" }}>
          <input
            type="search"
            placeholder="Search manuals by year, trim, or title..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            style={{ flex: "1 1 240px" }}
          />

          <div className="dispatch-filter-chips" style={{ marginTop: 0 }}>
            {[
              { id: "all", label: `All (${manuals.length})` },
              { id: "toyota_corolla", label: "Corolla" },
              { id: "honda_civic", label: "Civic" },
              { id: "suzuki_swift", label: "Swift" },
            ].map((v) => (
              <button
                key={v.id}
                type="button"
                className={`dispatch-chip ${filterVehicle === v.id ? "is-active" : ""}`}
                onClick={() => setFilterVehicle(v.id)}
              >
                {v.label}
              </button>
            ))}
          </div>
        </div>

        {manuals.length === 0 ? (
          <Empty title="No manual index entries found">Add manuals under backend/data/manuals/ to browse corpus metadata.</Empty>
        ) : (
          <div className="corpus-layout">
            <div style={{ maxHeight: "480px", overflowY: "auto", border: "1px solid var(--border)", borderRadius: "12px", padding: "10px", background: "var(--surface-2)" }}>
              <div className="small muted" style={{ marginBottom: "8px", padding: "0 4px" }}>
                Showing {filtered.length} of {manuals.length} indexed manuals
              </div>
              <div style={{ display: "grid", gap: "8px" }}>
                {filtered.map((m, idx) => {
                  const isSelected = selectedManual?.title === m.title;
                  return (
                    <div
                      key={idx}
                      onClick={() => setSelectedManual(m)}
                      style={{
                        padding: "10px 12px",
                        borderRadius: "9px",
                        cursor: "pointer",
                        border: `1px solid ${isSelected ? "var(--primary)" : "var(--border)"}`,
                        background: isSelected ? "var(--primary-dim)" : "var(--surface-1)",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                        <b style={{ fontSize: "13.5px", color: isSelected ? "var(--primary)" : "var(--text-primary)" }}>
                          {m.title}
                        </b>
                        <span className="pill mono">{m.year}</span>
                      </div>
                      <div className="small muted" style={{ marginTop: "4px" }}>
                        {m.vehicle.replace(/_/g, " ").toUpperCase()} &bull; PDF + {runtime.embedder_dim || 384}-d Chunks
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div style={{ background: "var(--surface-2)", border: "1px solid var(--border)", borderRadius: "12px", padding: "18px" }}>
              {selectedManual ? (
                <div style={{ display: "grid", gap: "14px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "8px" }}>
                    <div>
                      <h3 style={{ margin: "0 0 4px", fontSize: "16px", fontWeight: "700" }}>{selectedManual.title}</h3>
                      <span className="small muted">
                        Platform: <b>{selectedManual.vehicle.replace(/_/g, " ").toUpperCase()}</b> ({selectedManual.year})
                      </span>
                    </div>
                    <span className="pill pill-ok">Indexed</span>
                  </div>

                  <div>
                    <span className="eyebrow">Processed Text Chunks</span>
                    <code className="block" style={{ overflowWrap: "anywhere" }}>backend/{selectedManual.txt_path}</code>
                  </div>

                  <div>
                    <span className="eyebrow">PDF Archive Path</span>
                    <code className="block" style={{ overflowWrap: "anywhere" }}>backend/{selectedManual.pdf_path}</code>
                  </div>

                  <div>
                    <span className="eyebrow">Reference URL</span>
                    <a href={selectedManual.url} target="_blank" rel="noreferrer" className="link" style={{ wordBreak: "break-all", fontSize: "12.5px" }}>
                      {selectedManual.url}
                    </a>
                  </div>

                  <div style={{ padding: "12px", borderRadius: "10px", background: "var(--primary-dim)", border: "1px solid var(--primary-border)" }}>
                    <h4 style={{ margin: "0 0 6px", fontSize: "13px", color: "var(--primary)" }}>Trained Hybrid RAG Pipeline</h4>
                    <ul style={{ margin: 0, paddingLeft: "18px", color: "var(--text-secondary)", fontSize: "12.5px", lineHeight: 1.55 }}>
                      <li>Section-aware PDF chunking + YouTube captions + RapidOCR screenshot ingestion.</li>
                      <li>FAISS vector search ({runtime.embedder_precision?.toUpperCase() || "INT8"}) + BM25 sparse + Exact-DTC guard.</li>
                      <li>Reciprocal Rank Fusion: <code>RRF(d) = Sum(1 / (60 + rank_k(d)))</code> + ONNX Cross-Encoder reranking.</li>
                    </ul>
                  </div>
                </div>
              ) : (
                <div className="muted" style={{ textAlign: "center", padding: "48px 16px" }}>
                  Select a manual from the list to inspect file paths and indexing details.
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </Page>
  );
}
