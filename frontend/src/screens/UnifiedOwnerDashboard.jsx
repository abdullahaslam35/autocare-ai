import { useState, useEffect } from "react";
import DiagnosticQuery from "../components/DiagnosticQuery";
import LiveMechanicDispatch from "../components/LiveMechanicDispatch";
import { Icon } from "../components/Icons";
import { get } from "../api/client";
import { fetchVehicleHealth } from "../api/diagnose";

const DIAGNOSTIC_SCENARIOS = [
  {
    title: "Engine Misfire & CEL Blinking",
    subtitle: "Toyota Corolla Altis 1.8L (2ZR-FE)",
    urdu: "انجن مسنگ اور چیک لائٹ بلنک",
    query: "Toyota Corolla start nahi ho rahi aur check engine light blink kar rahi hai with missing issue",
    code: "P0301",
    severity: "Critical",
    pillClass: "pill-urgency u-critical",
    icon: Icon.bolt,
  },
  {
    title: "Overheating in City Traffic",
    subtitle: "Honda Civic 1.8L i-VTEC",
    urdu: "ٹریفک میں انجن گرم ہو رہا ہے",
    query: "Honda Civic overheating in traffic needle near red line radiator fan not turning on",
    code: "P0217",
    severity: "High",
    pillClass: "pill-urgency u-high",
    icon: Icon.thermometer,
  },
  {
    title: "Hard Starting & Long Cranking",
    subtitle: "Fuel & Ignition Subsystem",
    urdu: "گاڑی دیر سے سٹارٹ ہو رہی ہے",
    query: "gari start hone me issue kar rahi hai self le rahi hai lekin start nahi hoti fuel pump",
    code: "Fuel",
    severity: "Moderate",
    pillClass: "pill-warn",
    icon: Icon.key,
  },
  {
    title: "AC Trip & Poor Idle Cooling",
    subtitle: "Suzuki Cultus / Swift / City",
    urdu: "اے سی کولنگ چھوڑ دیتا ہے",
    query: "AC cooling trip kar raha hai aur engine par load le raha hai compressor awaz",
    code: "HVAC",
    severity: "Moderate",
    pillClass: "pill-warn",
    icon: Icon.snowflake,
  },
  {
    title: "Brake Grinding & Hard Pedal",
    subtitle: "Toyota Corolla / Yaris",
    urdu: "بریک سے رگڑ کی آواز اور سختی",
    query: "Brake press karne par grinding awaz aa rahi hai brake pads wear and rotor damage",
    code: "Brakes",
    severity: "Safety",
    pillClass: "pill-urgency u-high",
    icon: Icon.alertTriangle,
  },
  {
    title: "CVT / AGS Shift Shudder",
    subtitle: "Automatic & AGS Drivetrain",
    urdu: "گیئر شفٹنگ میں جھٹکا اور تاخیر",
    query: "transmission gear shifting me jerk le rahi hai clutch actuator ya fluid issue",
    code: "P0730",
    severity: "Drivetrain",
    pillClass: "badge-accent",
    icon: Icon.wrench,
  },
];

const CITY_MARKETS = [
  { name: "Lahore", market: "Bilal Gunj & Montgomery Road" },
  { name: "Karachi", market: "Plaza, Tariq Rd & Shershah" },
  { name: "Rawalpindi", market: "Sultan Ka Khoo & Saddar" },
  { name: "Islamabad", market: "Sector I-9 & G-10 Cluster" },
];

export function UnifiedOwnerDashboard({
  vehicles = [],
  activeId,
  onPickVehicle,
  go,
  askTrigger = null,
}) {
  const currentVehicle = vehicles.find((v) => v.user_vehicle_id === activeId) || vehicles[0];

  const [activeCity, setActiveCity] = useState("Lahore");
  const [quickQuotes, setQuickQuotes] = useState([]);
  const [liveHealth, setLiveHealth] = useState(null);
  const [localTrigger, setLocalTrigger] = useState(askTrigger);

  useEffect(() => {
    if (askTrigger) setLocalTrigger(askTrigger);
  }, [askTrigger]);

  useEffect(() => {
    const modelParam = (currentVehicle?.model || "corolla").toLowerCase();
    get(`/api/v1/pricing/quotes?model=${encodeURIComponent(modelParam)}&category=all`)
      .then((data) => setQuickQuotes((data || []).slice(0, 4)))
      .catch(() => {});
  }, [currentVehicle?.model]);

  useEffect(() => {
    if (!currentVehicle?.user_vehicle_id) {
      setLiveHealth(null);
      return;
    }
    fetchVehicleHealth(currentVehicle.user_vehicle_id)
      .then(setLiveHealth)
      .catch(() => setLiveHealth(null));
  }, [currentVehicle?.user_vehicle_id]);

  function loadScenario(queryText, autoSubmit = true) {
    setLocalTrigger({ text: queryText, seq: Date.now(), autoSubmit });
  }

  const healthGroups = liveHealth?.groups ? Object.values(liveHealth.groups) : [];

  return (
    <div className="website-container">
      {/* Section 1: Workspace Header & Active Vehicle Control Ribbon */}
      <section className="website-hero">
        <div className="website-hero-badge">
          <span className="svg-inline" style={{ width: "13px", height: "13px" }}>{Icon.shieldCheck}</span>
          <span>Evidence-Grounded Automotive Copilot</span>
        </div>

        <h1 className="website-hero-title">
          Vehicle Diagnostics &amp; <span>Transparent Repair Verification</span>
        </h1>

        <p className="website-hero-desc">
          Describe warning lights, noises, or OBD-II codes in English, Urdu, or Roman Urdu. Answers are strictly filtered to your vehicle&apos;s manual and cited by page number.
        </p>

        <div className="active-vehicle-ribbon">
          <div className="active-vehicle-info">
            <div className="active-vehicle-icon">{Icon.car}</div>
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <span className="badge-active-car">
                  {currentVehicle ? "ACTIVE VEHICLE" : "NO VEHICLE SELECTED"}
                </span>
                {currentVehicle && (
                  <span className="badge-manual-status">
                    {currentVehicle.has_manual ? "Factory Manual Grounded" : "Manual Pending Ingestion"}
                  </span>
                )}
              </div>
              <b className="active-vehicle-title">
                {currentVehicle?.label || "Add a supported vehicle to begin scoped diagnostics"}
              </b>
            </div>
          </div>

          <div className="active-vehicle-meta">
            <div className="meta-stat">
              <span className="meta-stat-label">ODOMETER</span>
              <b className="meta-stat-value">
                {currentVehicle?.current_mileage != null
                  ? `${currentVehicle.current_mileage.toLocaleString()} km`
                  : "Not recorded"}
              </b>
            </div>

            <div className="meta-stat">
              <span className="meta-stat-label">HEALTH INDEX</span>
              <b className={`meta-stat-value ${liveHealth ? "text-success" : ""}`}>
                {liveHealth ? `${liveHealth.composite_score}% ${liveHealth.status}` : "—"}
              </b>
            </div>

            {vehicles.length > 1 ? (
              <select
                value={activeId || ""}
                onChange={(e) => onPickVehicle(e.target.value)}
                className="active-vehicle-select"
                aria-label="Select active vehicle"
              >
                {vehicles.map((v) => (
                  <option key={v.user_vehicle_id} value={v.user_vehicle_id}>{v.label}</option>
                ))}
              </select>
            ) : (
              <button type="button" className="btn" onClick={() => go("#/cars")}>
                {currentVehicle ? "Manage Garage" : "+ Add Car"}
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Section 2: Primary Multimodal Diagnostic Console */}
      <section className="website-section">
        <div className="website-console-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px", flexWrap: "wrap", gap: "10px" }}>
            <div>
              <h2 style={{ fontSize: "17px", fontWeight: "800", color: "var(--text-primary)", margin: 0 }}>
                Diagnostic Console
              </h2>
              <span style={{ fontSize: "13px", color: "var(--text-muted)" }}>
                Ask in plain text or upload a handheld OBD-II scanner photo
              </span>
            </div>

            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn"
                onClick={() => loadScenario("Toyota Corolla start nahi ho rahi aur check engine light blink kar rahi hai with missing issue")}
                style={{ fontSize: "12px", padding: "6px 12px" }}
              >
                Corolla Misfire Sample
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => loadScenario("P0301")}
                style={{ fontSize: "12px", padding: "6px 12px" }}
              >
                DTC P0301 Sample
              </button>
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => go("#/verify")}
                style={{ fontSize: "12px", padding: "6px 12px" }}
              >
                Verify Workshop Quote
              </button>
            </div>
          </div>

          <DiagnosticQuery
            userVehicleId={currentVehicle ? activeId : null}
            vehicleLabel={currentVehicle?.label}
            askTrigger={localTrigger}
            onRegisterVehicle={() => go("#/cars")}
            onOpenDamage={() => go("#/damage")}
          />
        </div>
      </section>

      {/* Section 3: Common Mechanical Fault Scenarios */}
      <section className="website-section">
        <div className="website-section-header">
          <div>
            <h2 className="website-section-title">
              <span className="svg-inline">{Icon.diagnostic}</span>
              <span>Common Symptom Templates</span>
            </h2>
            <div className="website-section-subtitle">
              Select a frequent Pakistani driving symptom to load its query directly into the console
            </div>
          </div>
          <button type="button" className="btn" onClick={() => go("#/damage")} style={{ fontSize: "12.5px" }}>
            <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.camera}</span>
            <span>Open Collision Damage Check</span>
          </button>
        </div>

        <div className="website-scenario-grid">
          {DIAGNOSTIC_SCENARIOS.map((sc) => (
            <button
              key={sc.code}
              type="button"
              className="website-scenario-card"
              onClick={() => loadScenario(sc.query)}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", width: "100%" }}>
                <div className="dispatch-icon-box" style={{ width: "32px", height: "32px" }}>{sc.icon}</div>
                <span className={`pill ${sc.pillClass}`}>{sc.severity}</span>
              </div>

              <div>
                <b style={{ fontSize: "14px", color: "var(--text-primary)", display: "block" }}>{sc.title}</b>
                <span style={{ fontSize: "11.5px", color: "var(--text-muted)", display: "block", marginTop: "2px" }}>
                  {sc.subtitle}
                </span>
              </div>

              <div style={{
                background: "var(--surface-2)",
                border: "1px solid var(--border)",
                padding: "7px 10px",
                borderRadius: "8px",
                fontSize: "12px",
                color: "var(--text-secondary)",
                width: "100%",
              }}>
                <code style={{ marginRight: "6px" }}>{sc.code}</code>
                <span lang="ur" dir="rtl">{sc.urdu}</span>
              </div>

              <span style={{ fontSize: "12px", color: "var(--primary)", fontWeight: "600", marginTop: "auto" }}>
                Load into Console &rarr;
              </span>
            </button>
          ))}
        </div>
      </section>

      {/* Section 4: Market Benchmark & Live Vehicle Subsystem Health */}
      <section className="website-section">
        <div className="website-section-header">
          <div>
            <h2 className="website-section-title">
              <span className="svg-inline">{Icon.tag}</span>
              <span>PKR Repair Benchmarks ({activeCity})</span>
            </h2>
            <div className="website-section-subtitle">
              Reference pricing across genuine OEM dealerships vs local aftermarket parts and workshop labor
            </div>
          </div>

          <div className="inline-select">
            <label htmlFor="dash-city-select">Market City</label>
            <select
              id="dash-city-select"
              value={activeCity}
              onChange={(e) => setActiveCity(e.target.value)}
            >
              {CITY_MARKETS.map((c) => (
                <option key={c.name} value={c.name}>{c.name} ({c.market})</option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid-split-wide">
          <div className="panel flush">
            <div className="table-scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Part / Service</th>
                    <th>OEM 3S Band</th>
                    <th>Aftermarket</th>
                    <th>Labour</th>
                  </tr>
                </thead>
                <tbody>
                  {quickQuotes.map((q, idx) => (
                    <tr key={idx}>
                      <td>
                        <b>{q.part_name}</b>
                        <small className="block muted">{q.category}</small>
                      </td>
                      <td className="mono text-primary-accent">{q.oem_price_range_pkr}</td>
                      <td className="mono text-success">{q.aftermarket_price_range_pkr}</td>
                      <td className="mono muted">{q.estimated_labour_pkr || q.labor_estimate_pkr}</td>
                    </tr>
                  ))}
                  {quickQuotes.length === 0 && (
                    <tr>
                      <td colSpan="4" className="muted">Loading verified price catalog...</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <div style={{
              background: "var(--primary-dim)",
              borderTop: "1px solid var(--border)",
              padding: "13px 16px",
              fontSize: "12.5px",
              color: "var(--text-secondary)",
              display: "flex",
              gap: "10px",
              alignItems: "flex-start",
            }}>
              <span className="svg-inline" style={{ color: "var(--primary)", marginTop: "2px" }}>{Icon.shieldCheck}</span>
              <div>
                <b style={{ color: "var(--text-primary)" }}>Market Consumer Notice ({activeCity}):</b>{" "}
                Cross-verify OEM part numbers and tamper seals before authorizing replacements in local markets.{" "}
                <button type="button" className="link" onClick={() => go("#/pricing")}>Open Exact Bill Calculator &rarr;</button>
              </div>
            </div>
          </div>

          <div className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "14px" }}>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "14px", gap: "8px" }}>
                <div>
                  <h3 style={{ fontSize: "15.5px", fontWeight: "700", color: "var(--text-primary)", margin: 0 }}>
                    Subsystem Health Status
                  </h3>
                  <span className="small muted">
                    {currentVehicle ? currentVehicle.label : "No active vehicle selected"}
                  </span>
                </div>
                {liveHealth && (
                  <span className="pill pill-ok mono">{liveHealth.composite_score}%</span>
                )}
              </div>

              {healthGroups.length > 0 ? (
                <div style={{ display: "grid", gap: "10px" }}>
                  {healthGroups.slice(0, 5).map((g) => (
                    <div
                      key={g.group}
                      style={{
                        padding: "10px 12px",
                        borderRadius: "10px",
                        background: "var(--surface-2)",
                        border: "1px solid var(--border)",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: "10px",
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <b style={{ fontSize: "13px", color: "var(--text-primary)", display: "block", textTransform: "capitalize" }}>
                          {g.group}
                        </b>
                        <small className="muted" style={{ fontSize: "11px" }}>{g.recommendation}</small>
                      </div>
                      <b className={`mono ${g.score >= 75 ? "text-success" : ""}`} style={{ fontSize: "13.5px", color: g.score < 75 ? "var(--warning)" : undefined }}>
                        {g.score}%
                      </b>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty" style={{ padding: "18px" }}>
                  <b>Health Radar Pending</b>
                  <p className="small">Register or select a car to calculate component wear scores from odometer and fault history.</p>
                </div>
              )}
            </div>

            <div style={{ borderTop: "1px solid var(--border)", paddingTop: "12px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px" }}>
              <span className="small muted">Full 6-group forecast</span>
              <button type="button" className="btn primary" onClick={() => go("#/health")} style={{ fontSize: "12px", padding: "6px 12px" }}>
                Health &amp; Schedule &rarr;
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Section 5: Workshop Dispatch */}
      <section className="website-section">
        <LiveMechanicDispatch
          dtcCode={null}
          symptomQuery="engine overheating radiator cooling problem"
          initialCity={activeCity}
          vehicleMake={currentVehicle?.manufacturer || "Toyota"}
        />
      </section>

      {/* Streamlined Workspace Footer */}
      <footer style={{
        borderTop: "1px solid var(--border)",
        paddingTop: "20px",
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        flexWrap: "wrap",
        gap: "12px",
        fontSize: "12px",
        color: "var(--text-muted)",
      }}>
        <span>AutoCare AI &bull; Evidence-Grounded Diagnostics &amp; Pakistani Repair Benchmarks</span>
        <div style={{ display: "flex", gap: "16px", flexWrap: "wrap" }}>
          <a href="tel:1122" style={{ color: "var(--danger)", textDecoration: "none", fontWeight: "700" }}>
            Motorway Emergency: 1122
          </a>
          <a href="#/verify" style={{ color: "var(--text-secondary)", textDecoration: "none" }}>Repair Verifier</a>
          <a href="#/pricing" style={{ color: "var(--text-secondary)", textDecoration: "none" }}>PKR Price Guide</a>
          <a href="#/cars" style={{ color: "var(--text-secondary)", textDecoration: "none" }}>My Garage</a>
        </div>
      </footer>
    </div>
  );
}
