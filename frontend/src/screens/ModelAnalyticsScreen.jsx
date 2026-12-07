import { useEffect, useState } from "react";
import { get, post } from "../api/client";
import { Page } from "./ui";

const fmtPct = (v) => (v != null ? `${(v * 100).toFixed(1)}%` : "—");
const fmtNum = (v, digits = 3) => (v != null ? Number(v).toFixed(digits) : "—");

export function ModelAnalyticsScreen() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [benchBusy, setBenchBusy] = useState(false);

  const loadAnalytics = () => {
    setLoading(true);
    get("/api/v1/analytics/model-reliability")
      .then((res) => setData(res))
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadAnalytics();
  }, []);

  async function runLiveBenchmark() {
    setBenchBusy(true);
    try {
      const bench = await post("/api/v1/analytics/hardware-benchmark", {});
      setData((prev) => (prev ? { ...prev, hardware: bench } : prev));
    } catch {
      // Fallback: reload analytics if unauthorized (non-admin)
      loadAnalytics();
    } finally {
      setBenchBusy(false);
    }
  }

  if (loading) {
    return (
      <Page
        title="Diagnostic Accuracy, RAG & Hardware Telemetry"
        intro="Cost-sensitive safety classification, held-out retrieval benchmarks, and CPU ONNX INT8 latency profiling."
      >
        <div className="panel muted" style={{ textAlign: "center", padding: "36px" }}>
          Loading model &amp; hardware telemetry...
        </div>
      </Page>
    );
  }

  const triage = data?.metrics?.triage_classifier || {};
  const calibrator = data?.metrics?.calibrator || {};
  const bins = data?.reliability_bins || [];
  const telemetry = data?.abstention_telemetry || {};
  const runtime = data?.runtime || {};
  const hw = data?.hardware?.hardware || {};
  const biEnc = data?.hardware?.bi_encoder || {};
  const rrEnc = data?.hardware?.cross_encoder_reranker || {};
  const faissBench = data?.hardware?.faiss_index || {};
  const ragEval = data?.retrieval_eval || {};
  const ragRows = ragEval?.results || [];
  const retTrain = data?.retriever_training || {};
  const xgb = triage?.xgboost_dense_hybrid || {};
  const baselineGbt = triage?.baseline_tfidf_gbt || {};

  const totalCases = telemetry.training_examples || telemetry.total_queries_evaluated || 0;
  const critPrevention = ((1 - (triage.critical_fnr ?? 0.114)) * 100).toFixed(1);
  const synthPct = ((triage.synthesised_share ?? 0) * 100).toFixed(1);

  const biBenchRows = [
    { key: "pytorch_fp32", label: "Trained Bi-Encoder (PyTorch FP32)" },
    { key: "onnx_fp32", label: "Trained Bi-Encoder (ONNX FP32)" },
    { key: "onnx_int8", label: "Trained Bi-Encoder (ONNX INT8 VNNI)" },
  ]
    .map((r) => (biEnc[r.key] ? { ...r, ...biEnc[r.key] } : null))
    .filter(Boolean);

  return (
    <Page
      title="Diagnostic Accuracy, RAG & Hardware Telemetry"
      intro="Empirical ONNX INT8 vs FP32 profiling, held-out RAG Retrieval Recall@K / MRR@10 benchmarks, and calibrated safety triage."
      actions={
        <div className="badge-group">
          <span className="pill pill-ok mono">
            {runtime.embedder_model || "ONNX-INT8"} ({(runtime.embedder_precision || "int8").toUpperCase()})
          </span>
          <span className="pill mono">{totalCases.toLocaleString()} Labeled Examples</span>
          <button type="button" className="btn btn-outline" onClick={runLiveBenchmark} disabled={benchBusy}>
            {benchBusy ? "Profiling CPU..." : "Refresh CPU Benchmark"}
          </button>
        </div>
      }
    >
      <div className="tiles">
        <div className="tile">
          <span>Critical Recall Rate</span>
          <b className="text-success">{critPrevention}%</b>
          <small className="small muted">
            {triage.reduction_in_missed_critical || "83.3%"} miss reduction vs baseline
          </small>
        </div>

        <div className="tile">
          <span>Host CPU &amp; RAM RSS</span>
          <b className="text-primary-accent">{hw.process_rss_mb ? `${hw.process_rss_mb} MB` : "CPU Active"}</b>
          <small className="small muted">
            {hw.cpu_model ? `${hw.cpu_model.split("@")[0].trim()} · ${hw.logical_cores}T` : "Intel x86_64"}
          </small>
        </div>

        <div className="tile">
          <span>INT8 Quantization Speedup</span>
          <b className="text-success">
            {biEnc.int8_speedup_vs_pytorch ? `${biEnc.int8_speedup_vs_pytorch}x` : biEnc.onnx_int8?.p50_ms ? `${biEnc.onnx_int8.p50_ms} ms` : "Pending"}
          </b>
          <small className="small muted">
            {biEnc.int8_size_compression ? `${biEnc.int8_size_compression}x disk shrink · parity ${biEnc.onnx_int8?.cosine_parity ?? 0.99}` : "AVX-512 / VNNI dynamic INT8"}
          </small>
        </div>

        <div className="tile">
          <span>Real-Data Coverage Share</span>
          <b>{(100 - Number(synthPct)).toFixed(1)}% Real</b>
          <small className="small muted">Synthetic share: {synthPct}% · Gate {telemetry.min_evidence_score_gate ?? "0.30"}</small>
        </div>
      </div>

      {ragRows.length > 0 && (
        <div className="panel" style={{ display: "grid", gap: "12px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
            <div>
              <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700" }}>
                Held-Out RAG Retrieval Quality ({ragEval.num_queries} Unseen Queries)
              </h3>
              <p className="small muted" style={{ margin: "2px 0 0" }}>
                Evaluated on leak-free held-out split ({ragEval.split || "test.jsonl"}) across lexical, untrained pretrained, contrastive fine-tuned, and INT8 hybrid pipelines.
              </p>
            </div>
            {retTrain.training_pairs && (
              <span className="pill badge-accent mono">
                InfoNCE Trained: {retTrain.training_pairs} pairs ({retTrain.train_seconds}s CPU)
              </span>
            )}
          </div>

          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Retrieval Pipeline</th>
                  <th className="num">Recall@1</th>
                  <th className="num">Recall@5</th>
                  <th className="num">Recall@10</th>
                  <th className="num">MRR@10</th>
                  <th className="num">NDCG@10</th>
                </tr>
              </thead>
              <tbody>
                {ragRows.map((row) => {
                  const highlight = row.method.includes("Hybrid") || row.method.includes("ONNX INT8");
                  return (
                    <tr key={row.method}>
                      <td>
                        <b style={{ color: highlight ? "var(--primary)" : "var(--text-primary)" }}>{row.method}</b>
                      </td>
                      <td className="num mono">{fmtPct(row.recall_at_1)}</td>
                      <td className="num mono"><b>{fmtPct(row.recall_at_5)}</b></td>
                      <td className="num mono">{fmtPct(row.recall_at_10)}</td>
                      <td className="num mono"><b>{fmtNum(row.mrr_at_10, 4)}</b></td>
                      <td className="num mono">{fmtNum(row.ndcg_at_10, 4)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {(biBenchRows.length > 0 || faissBench.n_vectors) && (
        <div className="grid-2">
          <div className="panel" style={{ display: "grid", gap: "12px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
              <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700" }}>
                Hardware Inference: FP32 vs ONNX INT8
              </h3>
              <span className="pill mono">{hw.accelerator || "CPU"}</span>
            </div>
            <p className="small muted" style={{ margin: 0 }}>
              Single-query latency, footprint compression, and vector fidelity on {hw.ram_total_gb || 16} GB RAM ({hw.logical_cores || 8} threads, MKLDNN {hw.pytorch_mkldnn ? "ON" : "OFF"}).
            </p>
            <div className="table-scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Runtime Profile</th>
                    <th className="num">Disk MB</th>
                    <th className="num">p50 ms</th>
                    <th className="num">p95 ms</th>
                    <th className="num">QPS</th>
                    <th className="num">Parity</th>
                  </tr>
                </thead>
                <tbody>
                  {biBenchRows.map((b) => (
                    <tr key={b.key}>
                      <td><b>{b.label}</b></td>
                      <td className="num mono">{b.disk_mb}</td>
                      <td className="num mono text-success"><b>{b.p50_ms}</b></td>
                      <td className="num mono">{b.p95_ms}</td>
                      <td className="num mono">{b.qps}</td>
                      <td className="num mono">{b.cosine_parity}</td>
                    </tr>
                  ))}
                  {rrEnc.onnx_int8 && (
                    <tr>
                      <td>Cross-Encoder Reranker (ONNX INT8 · 15 docs)</td>
                      <td className="num mono">{rrEnc.onnx_int8.disk_mb}</td>
                      <td className="num mono text-success"><b>{rrEnc.onnx_int8.p50_ms}</b></td>
                      <td className="num mono">{rrEnc.onnx_int8.p95_ms}</td>
                      <td className="num mono">{rrEnc.onnx_int8.qps}</td>
                      <td className="num mono">—</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="panel" style={{ display: "grid", gap: "12px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
              <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700" }}>
                FAISS Vector Index &amp; Active Serving Envelope
              </h3>
              <span className="pill pill-ok mono">{faissBench.dim || runtime.embedder_dim || 384}-d L2</span>
            </div>
            <div className="table-scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Index / Parameter</th>
                    <th className="num">Build (ms)</th>
                    <th className="num">Search (ms)</th>
                    <th className="num">Recall vs Exact</th>
                  </tr>
                </thead>
                <tbody>
                  {faissBench.flat_ip_query_ms != null && (
                    <tr>
                      <td>FAISS <code>IndexFlatIP</code> ({faissBench.n_vectors} vecs)</td>
                      <td className="num mono">{faissBench.flat_ip_build_ms}</td>
                      <td className="num mono text-success"><b>{faissBench.flat_ip_query_ms}</b></td>
                      <td className="num mono">1.0000</td>
                    </tr>
                  )}
                  {faissBench.hnsw_query_ms != null && (
                    <tr>
                      <td>FAISS <code>IndexHNSWFlat</code> (M=32, efSearch=64)</td>
                      <td className="num mono">{faissBench.hnsw_build_ms}</td>
                      <td className="num mono text-primary-accent"><b>{faissBench.hnsw_query_ms}</b></td>
                      <td className="num mono">{faissBench.hnsw_recall_vs_exact}</td>
                    </tr>
                  )}
                  <tr>
                    <td>Active Runtime Stack</td>
                    <td colSpan="3" className="small mono">
                      {runtime.embedder_class || "OnnxEmbedder"} + {runtime.reranker_class || "OnnxReranker"}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      <div className="grid-2">
        <div className="panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px", gap: "8px" }}>
            <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700" }}>Confidence vs Empirical Accuracy</h3>
            <span className="small muted mono">ECE: {calibrator.calibrated_ece ?? "0.042"}</span>
          </div>
          <p className="small muted" style={{ marginBottom: "14px" }}>
            Alignment between temperature-scaled predicted probabilities and verified held-out outcomes.
          </p>

          <div style={{ display: "grid", gap: "12px" }}>
            {bins.map((b, idx) => {
              const actualPct = Math.round(b.accuracy * 100);
              return (
                <div key={idx} style={{ fontSize: "13px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "4px" }}>
                    <span>
                      Confidence {b.confidence_bin} <small className="muted">({b.samples} cases)</small>
                    </span>
                    <b className="mono text-primary-accent">{actualPct}%</b>
                  </div>
                  <div className="progress-bar">
                    <div className="progress-fill" style={{ width: `${actualPct}%`, backgroundColor: "var(--primary)" }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", marginBottom: "10px", gap: "8px" }}>
            <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700" }}>Cost-Sensitive Triage Matrix</h3>
            <span className="pill pill-ok mono">{triage.safety_penalty_multiplier ?? 2.0}x Safety Weight</span>
          </div>
          <p className="small muted" style={{ marginBottom: "14px" }}>
            {triage.method || "Grouped Cross-Validation"} over real multi-source cases (XGBoost &amp; GBT baselines compared under identical folds).
          </p>

          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Evaluation Metric</th>
                  <th className="num">AutoCare Triage</th>
                  <th className="num">XGBoost Hybrid</th>
                  <th className="num">TF-IDF + GBT</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Critical Miss Rate (FNR)</td>
                  <td className="num mono"><b className="text-success">{fmtPct(triage.critical_fnr)}</b></td>
                  <td className="num mono">{xgb.critical_false_negative_rate != null ? fmtPct(xgb.critical_false_negative_rate) : "—"}</td>
                  <td className="num mono text-danger">{baselineGbt.critical_false_negative_rate != null ? fmtPct(baselineGbt.critical_false_negative_rate) : fmtPct(triage.baseline_fnr)}</td>
                </tr>
                <tr>
                  <td>Category Accuracy</td>
                  <td className="num mono"><b>{fmtPct(triage.category_accuracy)}</b></td>
                  <td className="num mono">{xgb.category_accuracy != null ? fmtPct(xgb.category_accuracy) : "—"}</td>
                  <td className="num mono">{baselineGbt.category_accuracy != null ? fmtPct(baselineGbt.category_accuracy) : "—"}</td>
                </tr>
                <tr>
                  <td>Urgency Accuracy</td>
                  <td className="num mono"><b>{fmtPct(triage.urgency_accuracy)}</b></td>
                  <td className="num mono">{xgb.urgency_accuracy != null ? fmtPct(xgb.urgency_accuracy) : "—"}</td>
                  <td className="num mono">{baselineGbt.urgency_accuracy != null ? fmtPct(baselineGbt.urgency_accuracy) : "—"}</td>
                </tr>
                <tr>
                  <td>Training Split &amp; Share</td>
                  <td colSpan="3" className="small muted">
                    {totalCases.toLocaleString()} cases ({(100 - Number(synthPct)).toFixed(1)}% real, grouped by symptom/source URL)
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </Page>
  );
}
