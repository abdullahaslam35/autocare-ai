import { useState } from "react";
import { Icon } from "../components/Icons";
import { Page } from "./ui";

export function SettingsScreen({ user, theme, onToggleTheme }) {
  const [lang, setLang] = useState(() => {
    try { return localStorage.getItem("autocare_lang") || "en"; } catch { return "en"; }
  });
  const [units, setUnits] = useState(() => {
    try { return localStorage.getItem("autocare_units") || "km"; } catch { return "km"; }
  });
  const [notifications, setNotifications] = useState(true);
  const [safetyAlerts, setSafetyAlerts] = useState(true);
  const [savedMsg, setSavedMsg] = useState(false);

  function handleSave() {
    try {
      localStorage.setItem("autocare_lang", lang);
      localStorage.setItem("autocare_units", units);
      setSavedMsg(true);
      setTimeout(() => setSavedMsg(false), 3000);
    } catch {}
  }

  return (
    <Page
      title="Settings & Workspace Preferences"
      intro="Configure visual theme, diagnostic language defaults, telemetry units, and active account security."
      actions={
        savedMsg && (
          <span className="pill pill-ok">
            <span className="svg-inline" style={{ width: "13px", height: "13px" }}>{Icon.check}</span>
            <span>Preferences saved</span>
          </span>
        )
      }
    >
      <div className="panel" style={{ display: "grid", gap: "16px", maxWidth: "880px" }}>
        <h2 style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <span className="svg-inline">{Icon.sun}</span>
          <span>Interface Appearance</span>
        </h2>

        <div className="grid-2">
          <button
            type="button"
            onClick={() => theme !== "dark" && onToggleTheme && onToggleTheme()}
            style={{
              textAlign: "left",
              padding: "16px",
              borderRadius: "12px",
              border: `2px solid ${theme === "dark" ? "var(--primary)" : "var(--border)"}`,
              background: theme === "dark" ? "var(--primary-dim)" : "var(--surface-2)",
              cursor: "pointer",
              color: "var(--text-primary)",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontWeight: "700", fontSize: "14px" }}>
                <span className="svg-inline">{Icon.moon}</span>
                <span>Dark Slate Mode</span>
              </span>
              {theme === "dark" && <span className="pill badge-accent">Active</span>}
            </div>
            <p className="small muted" style={{ margin: 0 }}>
              Low-glare high-contrast carbon canvas suited for workshop bays and night diagnostics.
            </p>
          </button>

          <button
            type="button"
            onClick={() => theme !== "light" && onToggleTheme && onToggleTheme()}
            style={{
              textAlign: "left",
              padding: "16px",
              borderRadius: "12px",
              border: `2px solid ${theme === "light" ? "var(--primary)" : "var(--border)"}`,
              background: theme === "light" ? "var(--primary-dim)" : "var(--surface-2)",
              cursor: "pointer",
              color: "var(--text-primary)",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontWeight: "700", fontSize: "14px" }}>
                <span className="svg-inline">{Icon.sun}</span>
                <span>Crisp Light Mode</span>
              </span>
              {theme === "light" && <span className="pill badge-accent">Active</span>}
            </div>
            <p className="small muted" style={{ margin: 0 }}>
              Daylight-readable bright surface optimized for outdoor inspections and documentation.
            </p>
          </button>
        </div>
      </div>

      <div className="panel" style={{ display: "grid", gap: "16px", maxWidth: "880px" }}>
        <h2 style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <span className="svg-inline">{Icon.diagnostic}</span>
          <span>Diagnostic Engine &amp; Localization</span>
        </h2>

        <div className="grid-2">
          <div className="field">
            <label className="field-label" htmlFor="set-lang">Preferred Query Language</label>
            <select id="set-lang" value={lang} onChange={(e) => { setLang(e.target.value); handleSave(); }}>
              <option value="en">English (Official OEM Service Manuals)</option>
              <option value="roman_ur">Roman Urdu (Colloquial Mechanic Terms)</option>
              <option value="ur">Urdu (Right-to-Left Technical Responses)</option>
            </select>
          </div>

          <div className="field">
            <label className="field-label" htmlFor="set-units">Telemetry Units &amp; Currency</label>
            <select id="set-units" value={units} onChange={(e) => { setUnits(e.target.value); handleSave(); }}>
              <option value="km">Kilometers (km) &bull; Celsius &bull; PKR</option>
              <option value="mi">Miles (mi) &bull; Fahrenheit &bull; USD</option>
            </select>
          </div>
        </div>

        <label className="check" style={{ paddingTop: "10px", borderTop: "1px solid var(--border)", justifyContent: "space-between" }}>
          <span>
            <b className="block" style={{ color: "var(--text-primary)" }}>Critical Safety Override Alerts</b>
            <small className="muted">Always highlight stop-driving warnings on severe braking, overheating, or fuel faults.</small>
          </span>
          <input type="checkbox" checked={safetyAlerts} onChange={(e) => setSafetyAlerts(e.target.checked)} />
        </label>

        <label className="check" style={{ paddingTop: "10px", borderTop: "1px solid var(--border)", justifyContent: "space-between" }}>
          <span>
            <b className="block" style={{ color: "var(--text-primary)" }}>Maintenance &amp; Wear Forecasts</b>
            <small className="muted">Track service mileage intervals across braking, engine oil, and cooling components.</small>
          </span>
          <input type="checkbox" checked={notifications} onChange={(e) => setNotifications(e.target.checked)} />
        </label>
      </div>

      <div className="panel" style={{ display: "grid", gap: "12px", maxWidth: "880px" }}>
        <h2 style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <span className="svg-inline">{Icon.shieldCheck}</span>
          <span>Account &amp; Security Profile</span>
        </h2>

        <ul className="kv" style={{ marginTop: 0 }}>
          <li><span className="muted">Account Holder</span><b>{user?.full_name || "Vehicle Owner"}</b></li>
          <li><span className="muted">Email Address</span><b className="mono">{user?.email || "—"}</b></li>
          <li><span className="muted">Workspace Role</span><span className="pill badge-accent cap">{user?.role || "owner"}</span></li>
          <li><span className="muted">Session Security</span><span className="pill pill-ok">Active Token Verified</span></li>
        </ul>
      </div>
    </Page>
  );
}
