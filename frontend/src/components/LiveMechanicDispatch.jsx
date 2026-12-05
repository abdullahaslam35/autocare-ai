import { useState, useEffect } from "react";
import { post } from "../api/client";
import { Icon } from "./Icons";

const CITY_COORDS = {
  Lahore: { lat: 31.5204, lon: 74.3587 },
  Karachi: { lat: 24.8607, lon: 67.0011 },
  Islamabad: { lat: 33.6844, lon: 73.0479 },
  Rawalpindi: { lat: 33.5651, lon: 73.0169 },
};

const SPECIALTY_PILLS = [
  { key: "all", label: "Auto-Matched", icon: Icon.diagnostic },
  { key: "engine_cooling", label: "Engine & Cooling", icon: Icon.thermometer },
  { key: "brakes_hydraulics", label: "Brakes & Chassis", icon: Icon.alertTriangle },
  { key: "hvac_air_conditioning", label: "AC & Climate", icon: Icon.snowflake },
  { key: "bodywork_denting", label: "Body & Denting", icon: Icon.shield },
  { key: "efi_electrical", label: "General & EFI", icon: Icon.bolt },
];

export default function LiveMechanicDispatch({
  dtcCode = null,
  symptomQuery = "",
  initialCity = "Lahore",
  vehicleMake = "Toyota",
}) {
  const [loading, setLoading] = useState(false);
  const [city, setCity] = useState(initialCity);
  const [userCoords, setUserCoords] = useState(CITY_COORDS[initialCity] || CITY_COORDS.Lahore);
  const [isLiveGps, setIsLiveGps] = useState(false);
  const [locationStatus, setLocationStatus] = useState(`Preset Hub (${initialCity})`);
  const [dispatchData, setDispatchData] = useState(null);
  const [selectedWorkshop, setSelectedWorkshop] = useState(null);
  const [error, setError] = useState(null);

  const [isExpanded, setIsExpanded] = useState(true);
  const [viewMode, setViewMode] = useState("compact"); // "compact" | "list" | "map"
  const [selectedSpecialtyFilter, setSelectedSpecialtyFilter] = useState("all");

  async function fetchRecommendations(lat = userCoords.lat, lon = userCoords.lon, targetCity = city) {
    setLoading(true);
    setError(null);
    try {
      const payload = {
        user_lat: lat,
        user_lon: lon,
        city: targetCity,
        dtc_code: dtcCode || null,
        symptom_text: symptomQuery || "radiator overheating issue",
        vehicle_make: vehicleMake,
      };
      const res = await post("/api/v1/dispatch/recommend", payload);
      setDispatchData(res);
      if (res.recommendations && res.recommendations.length > 0) {
        setSelectedWorkshop(res.recommendations[0]);
      }
    } catch (err) {
      setError(err.message || "Failed to contact dispatch engine.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchRecommendations();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dtcCode, symptomQuery, vehicleMake]);

  function requestLiveLocation() {
    if (!navigator.geolocation) {
      setLocationStatus("Browser geolocation unavailable");
      return;
    }
    setLocationStatus("Acquiring GPS coordinates...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const coords = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        setUserCoords(coords);
        setIsLiveGps(true);
        setLocationStatus(`Live GPS Active (±${Math.round(pos.coords.accuracy)}m)`);
        fetchRecommendations(coords.lat, coords.lon, city);
      },
      (err) => {
        setIsLiveGps(false);
        setLocationStatus(`GPS unavailable (${err.message})`);
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  }

  function handleCityChange(newCity) {
    setCity(newCity);
    const coords = CITY_COORDS[newCity];
    if (coords) {
      setUserCoords(coords);
      setIsLiveGps(false);
      setLocationStatus(`Preset Hub (${newCity})`);
      fetchRecommendations(coords.lat, coords.lon, newCity);
    }
  }

  const displayedWorkshops = (dispatchData?.recommendations || []).filter((w) => {
    if (selectedSpecialtyFilter === "all") return true;
    if (selectedSpecialtyFilter === "brakes_hydraulics") {
      return w.matched_specialty === "brakes_hydraulics" || w.matched_specialty === "suspension_steering" || w.name.includes("Brake");
    }
    if (selectedSpecialtyFilter === "engine_cooling") {
      return w.matched_specialty === "engine_cooling" || w.matched_specialty === "transmission_gearbox" || w.name.includes("Engine");
    }
    return w.matched_specialty === selectedSpecialtyFilter || w.name.toLowerCase().includes(selectedSpecialtyFilter.slice(0, 4));
  });

  const activeWorkshop = selectedWorkshop || (displayedWorkshops.length > 0 ? displayedWorkshops[0] : null);

  return (
    <div className="dispatch-card">
      <div className={`dispatch-header ${isExpanded ? "is-open" : ""}`}>
        <div className="dispatch-title-row">
          <div className="dispatch-icon-box">{Icon.wrench}</div>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
              <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700", color: "var(--text-primary)" }}>
                Specialist Workshop Dispatch
              </h3>
              <span className={`pill ${isLiveGps ? "pill-ok" : "badge-accent"}`}>
                <span className="car-pulse-dot" />
                <span>{locationStatus}</span>
              </span>
            </div>
            {!isExpanded && activeWorkshop && (
              <p style={{ margin: "3px 0 0", fontSize: "12.5px", color: "var(--text-secondary)" }}>
                Best Match: <b>{activeWorkshop.name}</b> ({activeWorkshop.distance_km} km) &bull; {activeWorkshop.contact}
              </p>
            )}
          </div>
        </div>

        <div className="dispatch-controls">
          {isExpanded && (
            <>
              <button type="button" className="btn btn-primary" onClick={requestLiveLocation} style={{ padding: "6px 12px", fontSize: "12px" }}>
                <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.mapPin}</span>
                <span>Use GPS</span>
              </button>
              <select
                value={city}
                onChange={(e) => handleCityChange(e.target.value)}
                className="dispatch-select"
                aria-label="Workshop city"
              >
                {Object.keys(CITY_COORDS).map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </>
          )}

          <button
            type="button"
            className="btn"
            onClick={() => setIsExpanded(!isExpanded)}
            style={{ padding: "6px 12px", fontSize: "12px" }}
          >
            <span className="svg-inline" style={{ width: "14px", height: "14px" }}>
              {isExpanded ? Icon.chevronUp : Icon.chevronDown}
            </span>
            <span>{isExpanded ? "Collapse" : "Choose Specialist"}</span>
          </button>
        </div>
      </div>

      {isExpanded && (
        <div style={{ marginTop: "14px", display: "grid", gap: "14px" }}>
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
              <span className="eyebrow" style={{ marginBottom: 0 }}>Automotive Subsystem Filter</span>
              <div className="dispatch-tabs">
                {[
                  { id: "compact", label: "Recommended" },
                  { id: "list", label: "Compare All 5" },
                  { id: "map", label: "Map View" },
                ].map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setViewMode(m.id)}
                    className={`dispatch-tab-btn ${viewMode === m.id ? "is-active" : ""}`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="dispatch-filter-chips">
              {SPECIALTY_PILLS.map((pill) => {
                const active = selectedSpecialtyFilter === pill.key;
                return (
                  <button
                    key={pill.key}
                    type="button"
                    className={`dispatch-chip ${active ? "is-active" : ""}`}
                    onClick={() => {
                      setSelectedSpecialtyFilter(pill.key);
                      const found = (dispatchData?.recommendations || []).find((w) => {
                        if (pill.key === "all") return true;
                        return w.matched_specialty === pill.key || w.name.toLowerCase().includes(pill.key.slice(0, 4));
                      });
                      if (found) setSelectedWorkshop(found);
                    }}
                  >
                    <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{pill.icon}</span>
                    <span>{pill.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {loading && (
            <div className="notice" style={{ textAlign: "center" }}>
              Calculating distance and capability scores...
            </div>
          )}

          {error && <div className="alert alert-warn">{error}</div>}

          {dispatchData && !loading && (
            <>
              {viewMode === "compact" && activeWorkshop && (
                <div className="dispatch-featured">
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <span className="pill badge-accent">TOP MATCH</span>
                      <span className="pill pill-ok">{Math.round(activeWorkshop.composite_score * 100)}% Fit</span>
                      <span className="small muted">{activeWorkshop.distance_km} km away</span>
                    </div>

                    <h4 style={{ margin: "8px 0 4px", fontSize: "16px", fontWeight: "700", color: "var(--text-primary)" }}>
                      {activeWorkshop.name}
                    </h4>

                    <p style={{ margin: "0 0 8px", fontSize: "12.5px", color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                      <span>{activeWorkshop.area}, {activeWorkshop.city}</span>
                      <span>&bull;</span>
                      <span className="svg-inline" style={{ width: "13px", height: "13px", color: "var(--warning)" }}>{Icon.star}</span>
                      <span>{activeWorkshop.rating} ({activeWorkshop.review_count} reviews)</span>
                    </p>

                    <div style={{ fontSize: "12.5px", color: "var(--primary)", fontWeight: "600" }}>
                      Estimated Benchmark: <span className="mono">Rs. {activeWorkshop.estimated_pkr_low?.toLocaleString()} – {activeWorkshop.estimated_pkr_high?.toLocaleString()}</span>
                    </div>
                  </div>

                  <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                    <div className="dispatch-cta-row">
                      <a
                        href={`tel:${activeWorkshop.contact.split(" ")[0]}`}
                        className="btn"
                        style={{ flex: 1, background: "var(--success)", borderColor: "var(--success)", color: "#ffffff" }}
                      >
                        <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.phone}</span>
                        <span>Call Workshop</span>
                      </a>

                      <a
                        href={`https://www.google.com/maps/dir/?api=1&origin=${userCoords.lat},${userCoords.lon}&destination=${activeWorkshop.lat},${activeWorkshop.lon}`}
                        target="_blank"
                        rel="noreferrer"
                        className="btn primary"
                        style={{ flex: 1 }}
                      >
                        <span className="svg-inline" style={{ width: "14px", height: "14px" }}>{Icon.navigation}</span>
                        <span>Directions</span>
                      </a>
                    </div>

                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11.5px", color: "var(--text-muted)", flexWrap: "wrap", gap: "6px" }}>
                      <span>OEM Focus: {activeWorkshop.verified_oem?.join(", ")}</span>
                      <button type="button" className="link" onClick={() => setViewMode("list")}>
                        Compare all 5 &rarr;
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {viewMode === "list" && (
                <div className="dispatch-list">
                  {displayedWorkshops.map((w, idx) => {
                    const isSelected = activeWorkshop && activeWorkshop.workshop_id === w.workshop_id;
                    return (
                      <div
                        key={w.workshop_id}
                        className={`dispatch-row ${isSelected ? "is-selected" : ""}`}
                        onClick={() => setSelectedWorkshop(w)}
                      >
                        <div>
                          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                            <span className="ref-num">{idx + 1}</span>
                            <b style={{ fontSize: "13.5px", color: "var(--text-primary)" }}>{w.name}</b>
                            <span className="pill pill-ok">{Math.round(w.composite_score * 100)}% Fit</span>
                          </div>
                          <div className="small muted" style={{ marginTop: "4px" }}>
                            {w.area} &bull; {w.distance_km} km away &bull; Rating {w.rating}
                          </div>
                        </div>

                        <div className="dispatch-cta-row">
                          <a
                            href={`tel:${w.contact.split(" ")[0]}`}
                            className="btn"
                            style={{ padding: "5px 10px", fontSize: "11.5px" }}
                            onClick={(e) => e.stopPropagation()}
                          >
                            {w.contact}
                          </a>
                          <a
                            href={`https://www.google.com/maps/dir/?api=1&origin=${userCoords.lat},${userCoords.lon}&destination=${w.lat},${w.lon}`}
                            target="_blank"
                            rel="noreferrer"
                            className="btn primary"
                            style={{ padding: "5px 10px", fontSize: "11.5px" }}
                            onClick={(e) => e.stopPropagation()}
                          >
                            Route
                          </a>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {viewMode === "map" && activeWorkshop && (
                <div style={{ background: "var(--surface-2)", border: "1px solid var(--border)", borderRadius: "12px", padding: "12px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px", flexWrap: "wrap", gap: "8px" }}>
                    <span style={{ fontSize: "12.5px", fontWeight: "600", color: "var(--text-primary)" }}>
                      {activeWorkshop.name} ({activeWorkshop.distance_km} km)
                    </span>
                    <a
                      href={`https://www.google.com/maps/dir/?api=1&origin=${userCoords.lat},${userCoords.lon}&destination=${activeWorkshop.lat},${activeWorkshop.lon}`}
                      target="_blank"
                      rel="noreferrer"
                      className="link"
                      style={{ fontSize: "12px" }}
                    >
                      Open Google Maps &rarr;
                    </a>
                  </div>
                  <div style={{ height: "210px", borderRadius: "8px", overflow: "hidden", border: "1px solid var(--border)" }}>
                    <iframe
                      title="OpenStreetMap Dispatch Preview"
                      width="100%"
                      height="100%"
                      frameBorder="0"
                      scrolling="no"
                      src={`https://www.openstreetmap.org/export/embed.html?bbox=${Math.min(userCoords.lon, activeWorkshop.lon) - 0.04}%2C${Math.min(userCoords.lat, activeWorkshop.lat) - 0.04}%2C${Math.max(userCoords.lon, activeWorkshop.lon) + 0.04}%2C${Math.max(userCoords.lat, activeWorkshop.lat) + 0.04}&layer=mapnik&marker=${activeWorkshop.lat}%2C${activeWorkshop.lon}`}
                      style={{ border: 0 }}
                    />
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
