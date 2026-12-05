import { useState } from "react";
import { fetchSimilarCases } from "../api/diagnose";
import { Empty, Page, VehiclePicker } from "./ui";

export function SimilarCasesScreen({ vehicles, activeId, onPickVehicle, go }) {
  const [symptom, setSymptom] = useState("");
  const [code, setCode] = useState("");
  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!activeId) {
      setError("Please pick a vehicle first.");
      return;
    }
    if (!symptom.trim() && !code.trim()) {
      setError("Please enter a symptom description or diagnostic trouble code.");
      return;
    }
    setError("");
    setLoading(true);
    setSearched(true);
    try {
      const data = await fetchSimilarCases({
        userVehicleId: activeId,
        symptom: symptom.trim(),
        code: code.trim() || null,
      });
      setCases(data.cases || []);
    } catch (err) {
      setError(err?.message || "Search failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Page
      title="Similar Diagnostic Case Bank"
      intro="Search prior verified cases matching your vehicle, symptom pattern, and trouble code to see real-world resolutions."
      actions={<VehiclePicker vehicles={vehicles} activeId={activeId} onPick={onPickVehicle} go={go} />}
    >
      <form className="card form-card" onSubmit={handleSearch}>
        <div className="form-row">
          <div className="form-group">
            <label className="field-label" htmlFor="sim-symptom">Symptom Description</label>
            <input
              id="sim-symptom"
              type="text"
              className="input"
              placeholder="e.g. grinding noise when braking, engine shaking at idle, overheating..."
              value={symptom}
              onChange={(e) => setSymptom(e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="field-label" htmlFor="sim-code">OBD-II Fault Code (Optional)</label>
            <input
              id="sim-code"
              type="text"
              className="input"
              placeholder="e.g. P0301, P0562, P0730"
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </div>
        </div>

        {error && <div className="alert alert-warn">{error}</div>}

        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Searching Case Bank..." : "Find Similar Prior Cases"}
          </button>
        </div>
      </form>

      {searched && !loading && cases.length === 0 && (
        <Empty title="No matching cases found">
          No closely matching resolved cases were found in the case bank for this symptom or fault code.
        </Empty>
      )}

      {cases.length > 0 && (
        <div className="cases-list">
          {cases.map((c) => (
            <div key={c.case_id} className="card case-card">
              <div className="case-header">
                <b>{c.vehicle_model} {c.vehicle_year || ""}</b>
                <div className="case-tags">
                  <span className={`pill badge-prov-${c.provenance}`}>
                    {c.provenance === "real" ? "VERIFIED USER OUTCOME" : "REFERENCE SEED CASE"}
                  </span>
                  <span className="pill badge-similarity mono">
                    {Math.round(c.similarity * 100)}% Match
                  </span>
                </div>
              </div>

              <p className="case-symptom">
                <b>Reported Issue:</b> {c.symptom_text} {c.code ? `(Code: ${c.code})` : ""}
              </p>

              <div className="case-outcome-box">
                <b>Verified Resolution</b>
                <p>{c.resolution}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </Page>
  );
}
