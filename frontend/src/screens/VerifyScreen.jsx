import { useState } from "react";
import { verifyRepair } from "../api/diagnose";
import { Page, VehiclePicker } from "./ui";

export function VerifyScreen({ vehicles, activeId, onPickVehicle, go }) {
  const [proposedRepair, setProposedRepair] = useState("");
  const [symptoms, setSymptoms] = useState("");
  const [code, setCode] = useState("");
  const [damageLocation, setDamageLocation] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const handleVerify = async (e) => {
    e.preventDefault();
    if (!activeId) {
      setError("Please select a vehicle profile first.");
      return;
    }
    if (!proposedRepair.trim() || !symptoms.trim()) {
      setError("Please enter both the workshop's proposed repair and your symptoms.");
      return;
    }
    setError("");
    setLoading(true);
    setResult(null);

    try {
      const data = await verifyRepair({
        userVehicleId: activeId,
        proposedRepair: proposedRepair.trim(),
        symptoms: symptoms.trim(),
        code: code.trim() || null,
        damageLocation: damageLocation.trim() || null,
      });
      setResult(data);
    } catch (err) {
      setError(err?.message || "Verification request failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Page
      title="Workshop Repair-Claim Verification"
      intro="Independent, evidence-grounded verification of a workshop's proposed repair against your reported symptoms, fault codes, and factory manuals."
      actions={<VehiclePicker vehicles={vehicles} activeId={activeId} onPick={onPickVehicle} go={go} />}
    >
      <form className="card form-card" onSubmit={handleVerify}>
        <div className="form-group">
          <label className="field-label" htmlFor="proposed-repair">Workshop&apos;s Proposed Repair or Quoted Part</label>
          <input
            id="proposed-repair"
            type="text"
            className="input"
            placeholder="e.g. Replace Brake Master Cylinder, New Alternator, Engine Overhaul"
            value={proposedRepair}
            onChange={(e) => setProposedRepair(e.target.value)}
            required
          />
        </div>

        <div className="form-group">
          <label className="field-label" htmlFor="symptoms-input">Observed Vehicle Symptoms</label>
          <textarea
            id="symptoms-input"
            className="input textarea"
            rows={3}
            placeholder="Describe the noise, warning light, or symptom in English, Urdu, or Roman Urdu..."
            value={symptoms}
            onChange={(e) => setSymptoms(e.target.value)}
            required
          />
        </div>

        <div className="form-row">
          <div className="form-group">
            <label className="field-label" htmlFor="code-input">Diagnostic Trouble Code (Optional)</label>
            <input
              id="code-input"
              type="text"
              className="input"
              placeholder="e.g. P0301, P0562, C0035"
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="field-label" htmlFor="damage-loc">Visible Damage Location (Optional)</label>
            <input
              id="damage-loc"
              type="text"
              className="input"
              placeholder="e.g. Front Bumper, Rear Quarter Panel"
              value={damageLocation}
              onChange={(e) => setDamageLocation(e.target.value)}
            />
          </div>
        </div>

        {error && <div className="alert alert-warn">{error}</div>}

        <div className="form-actions">
          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Checking Documentation & Knowledge Graph..." : "Verify Proposed Repair"}
          </button>
        </div>
      </form>

      {result && (
        <section className={`card result-card verdict-${result.verdict}`}>
          <div className="verdict-banner">
            <span className={`pill badge-${result.verdict}`}>
              VERDICT: {result.verdict.replace(/_/g, " ").toUpperCase()}
            </span>
            <span className="verdict-conf">
              Confidence: <b className="mono">{Math.round(result.confidence * 100)}%</b>
            </span>
          </div>

          <p style={{ margin: 0, lineHeight: 1.6 }}><b>Assessment:</b> {result.explanation}</p>

          {result.causal_path && result.causal_path.length > 0 && (
            <div>
              <b className="small">Knowledge Graph Causal Path</b>
              <div className="path-trace">{result.causal_path.join(" -> ")}</div>
            </div>
          )}

          {result.indicated_alternatives && result.indicated_alternatives.length > 0 && (
            <div className="verdict-alternatives">
              <b className="small">Direct Alternatives Indicated by Evidence</b>
              <ul>
                {result.indicated_alternatives.map((alt, idx) => (
                  <li key={idx}>{alt}</li>
                ))}
              </ul>
            </div>
          )}

          {result.supporting_evidence && result.supporting_evidence.length > 0 && (
            <div className="verdict-evidence">
              <b className="small">Manual Citations &amp; Supporting Passages</b>
              <ul>
                {result.supporting_evidence.map((ev, idx) => (
                  <li key={idx}><small>{ev}</small></li>
                ))}
              </ul>
            </div>
          )}

          <div className="verdict-disclaimer">
            <small>{result.physical_inspection_disclaimer}</small>
          </div>
        </section>
      )}
    </Page>
  );
}
