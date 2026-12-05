import { useEffect, useState } from "react";
import { get } from "../api/client";
import { Empty, Page } from "./ui";

const NODE_STYLE = {
  root_cause: { bg: "var(--danger-dim)", border: "var(--danger-border)", color: "var(--danger)" },
  component: { bg: "var(--primary-dim)", border: "var(--primary-border)", color: "var(--primary)" },
  failure_mode: { bg: "var(--primary-dim)", border: "var(--primary-border)", color: "var(--primary)" },
  symptom: { bg: "var(--warning-dim)", border: "var(--warning-border)", color: "var(--warning)" },
  action: { bg: "var(--success-dim)", border: "var(--success-border)", color: "var(--success)" },
  fluid: { bg: "var(--violet-dim)", border: "var(--violet-border)", color: "var(--violet)" },
  dtc: { bg: "var(--danger-dim)", border: "var(--danger-border)", color: "var(--danger)" },
};

export function GraphScreen() {
  const [graphData, setGraphData] = useState(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const [filterType, setFilterType] = useState("all");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    get("/api/v1/diagnose/graph/export")
      .then((data) => {
        setGraphData(data);
        if (data?.nodes?.length > 0) {
          const init = data.nodes.find((n) => n.id.includes("overheating")) || data.nodes[0];
          setSelectedNode(init);
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <Page title="Causal Knowledge Graph" intro="Multi-hop inference traversing faults, symptoms, components, and corrective actions.">
        <div className="panel muted" style={{ textAlign: "center", padding: "36px" }}>Loading causal knowledge graph...</div>
      </Page>
    );
  }

  const nodes = graphData?.nodes || [];
  const edges = graphData?.edges || [];
  const stats = graphData?.stats || { total_nodes: 0, total_edges: 0 };
  const availableTypes = ["all", ...Array.from(new Set(nodes.map((n) => n.type).filter(Boolean)))];

  const filteredNodes = filterType === "all" ? nodes : nodes.filter((n) => n.type === filterType);
  const outgoing = edges.filter((e) => e.source === selectedNode?.id);
  const incoming = edges.filter((e) => e.target === selectedNode?.id);

  return (
    <Page
      title="Automotive Causal Knowledge Graph"
      intro="Directed causal inference graph connecting components, fluids, OBD-II codes, symptoms, and verified workshop repairs."
      actions={
        <div className="badge-group">
          <span className="pill badge-accent mono">{stats.total_nodes} Nodes</span>
          <span className="pill pill-ok mono">{stats.total_edges} Causal Edges</span>
        </div>
      }
    >
      {nodes.length === 0 ? (
        <Empty title="No causal graph nodes loaded">Run the database seed script to populate vehicle components and causal fault relationships.</Empty>
      ) : (
        <div className="panel" style={{ display: "grid", gap: "18px" }}>
          <div className="dispatch-filter-chips" style={{ marginTop: 0 }}>
            {availableTypes.map((type) => (
              <button
                key={type}
                type="button"
                className={`dispatch-chip ${filterType === type ? "is-active" : ""}`}
                onClick={() => setFilterType(type)}
                style={{ textTransform: "capitalize" }}
              >
                {type.replace(/_/g, " ")}
              </button>
            ))}
          </div>

          <div className="graph-layout">
            <div style={{
              background: "var(--surface-2)",
              border: "1px solid var(--border)",
              borderRadius: "12px",
              padding: "16px",
              maxHeight: "480px",
              overflowY: "auto",
            }}>
              <span className="eyebrow">Select Node to Inspect Causal Chains ({filteredNodes.length})</span>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "8px" }}>
                {filteredNodes.map((n) => {
                  const isSelected = n.id === selectedNode?.id;
                  const palette = NODE_STYLE[n.type] || { bg: "var(--surface-1)", border: "var(--border)", color: "var(--text-primary)" };
                  return (
                    <button
                      key={n.id}
                      type="button"
                      onClick={() => setSelectedNode(n)}
                      style={{
                        background: isSelected ? "var(--primary)" : palette.bg,
                        color: isSelected ? "#ffffff" : palette.color,
                        border: `1px solid ${isSelected ? "var(--primary)" : palette.border}`,
                        borderRadius: "8px",
                        padding: "7px 11px",
                        cursor: "pointer",
                        fontSize: "12.5px",
                        fontWeight: isSelected ? "700" : "600",
                        transition: "all 0.14s ease",
                      }}
                    >
                      {n.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div style={{
              background: "var(--surface-2)",
              border: "1px solid var(--border)",
              borderRadius: "12px",
              padding: "18px",
              display: "grid",
              gap: "16px",
            }}>
              {selectedNode ? (
                <>
                  <div>
                    <span className="eyebrow">Type: {selectedNode.type.replace(/_/g, " ")}</span>
                    <h3 style={{ margin: "2px 0 6px", fontSize: "17px", fontWeight: "700", color: "var(--text-primary)" }}>
                      {selectedNode.label}
                    </h3>
                    <code>node_id: {selectedNode.id}</code>
                  </div>

                  <div>
                    <h4 style={{ fontSize: "13px", fontWeight: "700", color: "var(--primary)", margin: "0 0 8px" }}>
                      Downstream Consequences ({outgoing.length})
                    </h4>
                    {outgoing.length > 0 ? (
                      <ul style={{ paddingLeft: "18px", margin: 0, fontSize: "13px", lineHeight: 1.65, color: "var(--text-primary)" }}>
                        {outgoing.map((e, idx) => (
                          <li key={idx}>
                            Leads to <b>{nodes.find((n) => n.id === e.target)?.label || e.target}</b>{" "}
                            <span className="small muted">({e.relation}, weight {e.weight})</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="small muted" style={{ margin: 0 }}>Terminal leaf node (observable symptom or resolution action).</p>
                    )}
                  </div>

                  <div>
                    <h4 style={{ fontSize: "13px", fontWeight: "700", color: "var(--danger)", margin: "0 0 8px" }}>
                      Upstream Causes &amp; Dependencies ({incoming.length})
                    </h4>
                    {incoming.length > 0 ? (
                      <ul style={{ paddingLeft: "18px", margin: 0, fontSize: "13px", lineHeight: 1.65, color: "var(--text-primary)" }}>
                        {incoming.map((e, idx) => (
                          <li key={idx}>
                            Triggered by <b>{nodes.find((n) => n.id === e.source)?.label || e.source}</b>{" "}
                            <span className="small muted">({e.relation}, weight {e.weight})</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="small muted" style={{ margin: 0 }}>Root causal node (primary hardware fault or condition).</p>
                    )}
                  </div>
                </>
              ) : (
                <p className="muted" style={{ margin: 0 }}>Click a node to inspect incoming and outgoing causal links.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </Page>
  );
}
