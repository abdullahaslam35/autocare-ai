import { useEffect, useState } from "react";
import { get, post } from "../api/client";
import { Icon } from "../components/Icons";

export function PricingScreen() {
  const [activeTab, setActiveTab] = useState("estimator"); // "estimator" | "catalog"

  const [estimateQuery, setEstimateQuery] = useState("Front brake pads set");
  const [estimateVehicle, setEstimateVehicle] = useState("Toyota Corolla");
  const [estimateCity, setEstimateCity] = useState("Lahore");
  const [estimateTier, setEstimateTier] = useState("genuine_oem");
  const [estimateResult, setEstimateResult] = useState(null);
  const [estimateLoading, setEstimateLoading] = useState(false);
  const [estimateError, setEstimateError] = useState(null);

  const [modelFilter, setModelFilter] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [catalogSearch, setCatalogSearch] = useState("");
  const [catalogParts, setCatalogParts] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(false);

  async function runEstimate(queryToUse) {
    const q = queryToUse || estimateQuery;
    if (!q.trim()) return;
    setEstimateLoading(true);
    setEstimateError(null);
    try {
      const res = await post("/api/v1/pricing/estimate", {
        query: q,
        vehicle_model: estimateVehicle,
        quality_tier: estimateTier,
        city: estimateCity,
      });
      setEstimateResult(res);
    } catch (err) {
      setEstimateError(err.message || "Failed to calculate exact price estimate.");
    } finally {
      setEstimateLoading(false);
    }
  }

  useEffect(() => {
    runEstimate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [estimateVehicle, estimateCity, estimateTier]);

  useEffect(() => {
    if (activeTab !== "catalog") return;
    setCatalogLoading(true);
    const params = new URLSearchParams();
    if (modelFilter !== "all") params.append("model", modelFilter);
    if (categoryFilter !== "all") params.append("category", categoryFilter);
    if (catalogSearch.trim()) params.append("search", catalogSearch.trim());

    get(`/api/v1/pricing/catalog?${params.toString()}`)
      .then((data) => setCatalogParts(data || []))
      .catch(() => {})
      .finally(() => setCatalogLoading(false));
  }, [activeTab, modelFilter, categoryFilter, catalogSearch]);

  function handleQuickEstimate(queryText, vehicle) {
    setEstimateQuery(queryText);
    if (vehicle) setEstimateVehicle(vehicle);
    runEstimate(queryText);
  }

  function downloadDataset(format) {
    if (catalogParts.length === 0) return;
    let dataStr = "";
    let filename = "";
    if (format === "json") {
      dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(catalogParts, null, 2));
      filename = "pakistan_automotive_parts_catalog.json";
    } else {
      const headers = Object.keys(catalogParts[0]).join(",");
      const rows = catalogParts.map((p) => Object.values(p).map((v) => `"${String(v).replace(/"/g, '""')}"`).join(","));
      dataStr = "data:text/csv;charset=utf-8," + encodeURIComponent([headers, ...rows].join("\n"));
      filename = "pakistan_automotive_parts_catalog.csv";
    }
    const a = document.createElement("a");
    a.setAttribute("href", dataStr);
    a.setAttribute("download", filename);
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Pakistan Parts &amp; Repair Price Engine</h1>
          <p>
            Itemized PKR quotations calibrated across Bilal Gunj, Montgomery Road, Plaza Karachi, and Rawalpindi auto markets.
          </p>
        </div>

        <div className="auth-mode-segmented" style={{ width: "auto", minWidth: "320px" }}>
          <button
            type="button"
            className={`segmented-tab ${activeTab === "estimator" ? "is-active" : ""}`}
            onClick={() => setActiveTab("estimator")}
            style={{ padding: "8px 14px" }}
          >
            Cost Estimator
          </button>
          <button
            type="button"
            className={`segmented-tab ${activeTab === "catalog" ? "is-active" : ""}`}
            onClick={() => setActiveTab("catalog")}
            style={{ padding: "8px 14px" }}
          >
            Parts Dataset Catalog
          </button>
        </div>
      </div>

      {activeTab === "estimator" && (
        <div style={{ display: "grid", gap: "20px" }}>
          <div className="panel form">
            <div className="form-row">
              <div className="field">
                <label className="field-label" htmlFor="est-vehicle">1. Vehicle Platform</label>
                <select id="est-vehicle" value={estimateVehicle} onChange={(e) => setEstimateVehicle(e.target.value)}>
                  <option value="Toyota Corolla">Toyota Corolla (Altis 1.6/1.8 / GLi)</option>
                  <option value="Honda Civic">Honda Civic (10th Gen Turbo / 1.8L)</option>
                  <option value="Suzuki Swift">Suzuki Swift (1.2L DualJet / 1.3L)</option>
                  <option value="Suzuki Alto / Cultus">Suzuki Alto (660cc) / Cultus (1.0L)</option>
                  <option value="Toyota Yaris">Toyota Yaris (1.3L / 1.5L ATIV X)</option>
                  <option value="Honda City">Honda City (1.3L / 1.5L Aspire)</option>
                </select>
              </div>

              <div className="field">
                <label className="field-label" htmlFor="est-city">2. Market Region (City)</label>
                <select id="est-city" value={estimateCity} onChange={(e) => setEstimateCity(e.target.value)}>
                  <option value="Lahore">Lahore (Bilal Gunj / Montgomery Rd)</option>
                  <option value="Karachi">Karachi (Plaza / Shershah Hub)</option>
                  <option value="Islamabad">Islamabad (Sector I-9 / G-10)</option>
                  <option value="Rawalpindi">Rawalpindi (Sultan Ka Khoo)</option>
                </select>
              </div>

              <div className="field">
                <label className="field-label" htmlFor="est-tier">3. Part Quality Tier</label>
                <select id="est-tier" value={estimateTier} onChange={(e) => setEstimateTier(e.target.value)}>
                  <option value="genuine_oem">Factory Genuine OEM (Advics / Denso / Aisin)</option>
                  <option value="aftermarket">Quality Aftermarket (MK / 555 / GMB Japan)</option>
                  <option value="kabli_refurbished">Tested Japanese Kabli (Salvage)</option>
                </select>
              </div>
            </div>

            <div className="field">
              <label className="field-label" htmlFor="est-query">4. Repair Item, Symptom, or OEM Part</label>
              <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
                <input
                  id="est-query"
                  type="text"
                  placeholder="e.g. Brake pads set, water pump leak, ignition coil misfire..."
                  value={estimateQuery}
                  onChange={(e) => setEstimateQuery(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && runEstimate()}
                  style={{ flex: "1 1 240px" }}
                />
                <button
                  type="button"
                  className="btn primary"
                  onClick={() => runEstimate()}
                  disabled={estimateLoading}
                >
                  {estimateLoading ? "Calculating..." : "Calculate Exact Price"}
                </button>
              </div>
            </div>

            <div className="suggestions">
              <span>Popular Items</span>
              {[
                { label: "Brake Pads", query: "Front ceramic brake pads", vehicle: "Toyota Corolla" },
                { label: "Water Pump", query: "Engine water pump assembly", vehicle: "Toyota Corolla" },
                { label: "AC Condenser", query: "AC Condenser assembly", vehicle: "Honda Civic" },
                { label: "CVT Fluid FE", query: "CVT Transmission Fluid", vehicle: "Toyota Corolla" },
                { label: "Ignition Coil", query: "Direct ignition coil", vehicle: "Toyota Corolla" },
                { label: "Fan Motor", query: "Radiator cooling fan motor", vehicle: "Suzuki Alto / Cultus" },
                { label: "Control Arm", query: "Front lower control arm", vehicle: "Honda City" },
              ].map((p) => (
                <button key={p.label} type="button" onClick={() => handleQuickEstimate(p.query, p.vehicle)}>
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          {estimateError && <div className="alert alert-warn">{estimateError}</div>}

          {estimateResult && !estimateError && (
            <div className="pricing-bill-grid">
              <div className="panel" style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
                <div>
                  <span className="pill badge-accent">ITEMIZED REPAIR QUOTATION</span>
                  <h3 style={{ margin: "10px 0 4px", fontSize: "18px", fontWeight: "800" }}>
                    {estimateResult.matched_part?.part_name}
                  </h3>
                  <span className="small muted">
                    OEM Part No: <code>{estimateResult.matched_part?.part_number_oem}</code> &bull; Subsystem: <b>{estimateResult.matched_part?.subsystem?.toUpperCase()}</b>
                  </span>
                </div>

                <div style={{
                  background: "linear-gradient(135deg, var(--primary-dim), var(--success-dim))",
                  border: "1px solid var(--primary-border)",
                  borderRadius: "12px",
                  padding: "16px 18px",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "10px",
                }}>
                  <div>
                    <span className="eyebrow" style={{ marginBottom: "2px" }}>Estimated Payable Bill</span>
                    <b className="mono" style={{ fontSize: "26px", fontWeight: "800", color: "var(--text-primary)" }}>
                      Rs. {estimateResult.pricing_breakdown?.exact_total_pkr?.toLocaleString()}
                    </b>
                  </div>
                  <div style={{ textAlign: "right" }}>
                    <span className="eyebrow" style={{ marginBottom: "2px" }}>Market Range</span>
                    <b className="mono text-primary-accent" style={{ fontSize: "13px" }}>
                      {estimateResult.pricing_breakdown?.total_range_pkr}
                    </b>
                  </div>
                </div>

                <ul className="kv" style={{ marginTop: 0 }}>
                  <li>
                    <div>
                      <b>1. Component Cost</b>
                      <small className="block muted">{estimateResult.matched_part?.tier_name}</small>
                    </div>
                    <b className="mono">Rs. {estimateResult.pricing_breakdown?.part_price_exact_pkr?.toLocaleString()}</b>
                  </li>
                  <li>
                    <div>
                      <b>2. Certified Workshop Labour</b>
                      <small className="block muted">
                        {estimateResult.pricing_breakdown?.labor_hours} Hours ({estimateResult.location?.city} Rate)
                      </small>
                    </div>
                    <b className="mono">Rs. {estimateResult.pricing_breakdown?.labor_cost_pkr?.toLocaleString()}</b>
                  </li>
                  <li>
                    <div>
                      <b>3. Consumables &amp; Lathe Tooling</b>
                      <small className="block muted">Cleaners, seals, fluids, or disc facing</small>
                    </div>
                    <b className="mono">Rs. {estimateResult.pricing_breakdown?.consumables_lathe_pkr?.toLocaleString()}</b>
                  </li>
                </ul>

                <div className="notice" style={{ display: "flex", alignItems: "center", gap: "8px", margin: 0 }}>
                  <span className="svg-inline" style={{ color: "var(--primary)" }}>{Icon.mapPin}</span>
                  <span><b>Verified Sourcing Hubs:</b> {estimateResult.location?.hubs}</span>
                </div>
              </div>

              <div className="panel" style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
                <span className="pill pill-ok" style={{ width: "fit-content" }}>ENGINEERING &amp; MARKET EXPLANATION</span>

                <div>
                  <h4 style={{ margin: "0 0 4px", fontSize: "13.5px", fontWeight: "700", display: "flex", alignItems: "center", gap: "6px" }}>
                    <span className="svg-inline" style={{ width: "14px", height: "14px", color: "var(--primary)" }}>{Icon.search}</span>
                    <span>Diagnostic Rationale &amp; Symptoms</span>
                  </h4>
                  <p style={{ margin: 0, fontSize: "13px", color: "var(--text-secondary)" }}>
                    {estimateResult.explanation?.diagnostic_rationale}
                  </p>
                </div>

                <div className="alert alert-warn" style={{ margin: 0 }}>
                  <b style={{ display: "block", marginBottom: "3px" }}>Risk of Delaying Replacement</b>
                  <span>{estimateResult.explanation?.failure_consequence}</span>
                </div>

                <div>
                  <h4 style={{ margin: "0 0 4px", fontSize: "13.5px", fontWeight: "700", display: "flex", alignItems: "center", gap: "6px", color: "var(--warning)" }}>
                    <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.shield}</span>
                    <span>Counterfeit Protection Advisory</span>
                  </h4>
                  <p style={{ margin: 0, fontSize: "12.5px", color: "var(--text-secondary)" }}>
                    {estimateResult.explanation?.counterfeit_prevention}
                  </p>
                </div>

                <div>
                  <h4 style={{ margin: "0 0 6px", fontSize: "13.5px", fontWeight: "700", display: "flex", alignItems: "center", gap: "6px", color: "var(--primary)" }}>
                    <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.checkDoc}</span>
                    <span>Workshop Negotiation Checklist</span>
                  </h4>
                  <ul style={{ margin: 0, paddingLeft: "18px", fontSize: "12.5px", color: "var(--text-secondary)", lineHeight: 1.55 }}>
                    {estimateResult.explanation?.workshop_negotiation_checklist?.map((tip, i) => (
                      <li key={i} style={{ marginBottom: "4px" }}>{tip}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === "catalog" && (
        <div style={{ display: "grid", gap: "18px" }}>
          <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px" }}>
            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", flex: 1 }}>
              <input
                type="text"
                placeholder="Search part name, OEM number, symptom..."
                value={catalogSearch}
                onChange={(e) => setCatalogSearch(e.target.value)}
                style={{ flex: "1 1 220px" }}
              />
              <select value={modelFilter} onChange={(e) => setModelFilter(e.target.value)} style={{ width: "auto", minWidth: "160px" }}>
                <option value="all">All Vehicles</option>
                <option value="Corolla">Toyota Corolla</option>
                <option value="Civic">Honda Civic</option>
                <option value="Swift">Suzuki Swift</option>
                <option value="Alto">Suzuki Alto / Cultus</option>
                <option value="Yaris">Toyota Yaris</option>
                <option value="City">Honda City</option>
              </select>
              <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} style={{ width: "auto", minWidth: "160px" }}>
                <option value="all">All Subsystems</option>
                <option value="braking">Braking</option>
                <option value="cooling">Cooling &amp; HVAC</option>
                <option value="engine">Engine &amp; Lubrication</option>
                <option value="transmission">Transmission</option>
                <option value="suspension">Suspension &amp; Steering</option>
                <option value="electrical">Electrical &amp; Ignition</option>
              </select>
            </div>

            <div style={{ display: "flex", gap: "8px" }}>
              <button type="button" className="btn" onClick={() => downloadDataset("json")}>
                <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.download}</span>
                <span>Export JSON</span>
              </button>
              <button type="button" className="btn" onClick={() => downloadDataset("csv")}>
                <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.download}</span>
                <span>Export CSV</span>
              </button>
            </div>
          </div>

          {catalogLoading ? (
            <div className="panel muted" style={{ textAlign: "center", padding: "36px" }}>Loading parts catalog...</div>
          ) : catalogParts.length === 0 ? (
            <div className="empty"><b>No matching parts</b><p>Try clearing your search or subsystem filter.</p></div>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))", gap: "16px" }}>
              {catalogParts.map((p) => (
                <div key={p.part_id} className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "12px" }}>
                  <div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                      <code style={{ color: "var(--primary)", borderColor: "var(--primary-border)", background: "var(--primary-dim)" }}>{p.part_id}</code>
                      <span className="pill" style={{ textTransform: "uppercase" }}>{p.subsystem}</span>
                    </div>

                    <h3 style={{ margin: "10px 0 4px", fontSize: "15.5px", fontWeight: "700" }}>{p.part_name}</h3>
                    <span className="small muted">OEM #{p.part_number_oem} &bull; {p.vehicle_model}</span>

                    <ul className="kv" style={{ marginTop: "10px" }}>
                      <li>
                        <span className="muted">OEM ({p.oem_brand?.split(" ")[0]})</span>
                        <b className="mono text-primary-accent">Rs. {p.oem_price_exact_pkr?.toLocaleString()}</b>
                      </li>
                      <li>
                        <span className="muted">Aftermarket ({p.aftermarket_brand?.split(" ")[0]})</span>
                        <b className="mono text-success">Rs. {p.aftermarket_price_exact_pkr?.toLocaleString()}</b>
                      </li>
                      <li>
                        <span className="muted">Tested Kabli</span>
                        <b className="mono">Rs. {p.kabli_refurbished_price_pkr?.toLocaleString()}</b>
                      </li>
                      <li>
                        <span className="muted">Labor ({p.standard_labor_hours} hrs)</span>
                        <span className="mono">Rs. {p.base_labor_rate_pkr?.toLocaleString()}</span>
                      </li>
                    </ul>
                  </div>

                  <button
                    type="button"
                    className="btn"
                    onClick={() => {
                      setActiveTab("estimator");
                      handleQuickEstimate(p.part_name, p.vehicle_model);
                    }}
                  >
                    Calculate Bill &amp; Explanation &rarr;
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
