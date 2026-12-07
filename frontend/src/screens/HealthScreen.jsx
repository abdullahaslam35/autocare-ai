import { useEffect, useState } from "react";
import { fetchMaintenancePrediction, fetchVehicleHealth } from "../api/diagnose";
import { Icon } from "../components/Icons";
import { Empty, Page, VehiclePicker } from "./ui";

export function HealthScreen({ vehicles, activeId, onPickVehicle, go }) {
  const [health, setHealth] = useState(null);
  const [prediction, setPrediction] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!activeId) return;
    setLoading(true);
    setError("");
    Promise.all([
      fetchVehicleHealth(activeId),
      fetchMaintenancePrediction(activeId),
    ])
      .then(([hData, pData]) => {
        setHealth(hData);
        setPrediction(pData);
      })
      .catch((err) => setError(err?.message || "Could not load health metrics."))
      .finally(() => setLoading(false));
  }, [activeId]);

  return (
    <Page
      title="Vehicle Health Index & Maintenance Predictor"
      intro="Structured condition summary across 6 component groups alongside a personalized forecast of your next required service."
      actions={<VehiclePicker vehicles={vehicles} activeId={activeId} onPick={onPickVehicle} go={go} />}
    >
      {!activeId && (
        <Empty
          title="No active vehicle selected"
          action={<button type="button" className="btn primary" onClick={() => go("#/cars")}>Select or Add Car</button>}
        >
          Choose one of your registered cars to evaluate component wear and maintenance schedule.
        </Empty>
      )}

      {loading && <div className="panel muted" style={{ textAlign: "center", padding: "32px" }}>Analyzing service records and maintenance intervals...</div>}
      {error && <div className="alert alert-warn">{error}</div>}

      {prediction && !loading && (
        <div className="card prediction-card">
          <div className="pred-header">
            <span className="pred-label">FORECASTED NEXT SERVICE</span>
            <span className={`pill badge-urgency-${prediction.urgency}`}>
              {prediction.urgency.toUpperCase()}
            </span>
          </div>
          <h3 className="pred-item">{prediction.next_item}</h3>
          <p className="pred-details">
            Target Mileage: <b className="mono">{prediction.target_mileage.toLocaleString()} km</b>{" "}
            <span className="muted">(Window: {prediction.mileage_window[0].toLocaleString()} – {prediction.mileage_window[1].toLocaleString()} km)</span>
          </p>
          <p className="pred-date">
            Estimated Due Date: <b>{new Date(prediction.estimated_due_date).toLocaleDateString()}</b> ({prediction.days_remaining} days remaining)
          </p>
          <small className="pred-rationale">{prediction.rationale}</small>
        </div>
      )}

      {health && !loading && (
        <div className="card">
          <div className="composite-header">
            <div>
              <h3>Overall Vehicle Health Index</h3>
              <p className="composite-status">Condition Status: <b>{health.status.toUpperCase()}</b></p>
            </div>
            <span className="composite-score">{health.composite_score}%</span>
          </div>

          <div className="groups-grid">
            {Object.entries(health.groups).map(([groupKey, g]) => {
              const barColor = g.score > 75 ? "var(--success)" : g.score > 50 ? "var(--warning)" : "var(--danger)";
              return (
                <div key={groupKey} className="group-item">
                  <div className="group-title-row">
                    <b style={{ textTransform: "uppercase", letterSpacing: "0.03em" }}>{g.group}</b>
                    <span className="mono" style={{ color: barColor }}>{g.score}%</span>
                  </div>
                  <div className="progress-bar">
                    <div className="progress-fill" style={{ width: `${g.score}%`, backgroundColor: barColor }} />
                  </div>
                  <div className="group-meta">
                    <span className="mono">Since service: {g.mileage_since_service.toLocaleString()} km</span>
                    {g.open_faults_count > 0 && (
                      <span className="text-danger" style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontWeight: "600" }}>
                        <span className="svg-inline" style={{ width: "13px", height: "13px" }}>{Icon.alertTriangle}</span>
                        <span>{g.open_faults_count} open fault</span>
                      </span>
                    )}
                  </div>
                  <p className="group-rec">{g.recommendation}</p>
                </div>
              );
            })}
          </div>

          <div className="health-disclaimer">
            <small>{health.disclaimer}</small>
          </div>
        </div>
      )}
    </Page>
  );
}
