import { useState } from "react";
import { auth } from "../api/diagnose";
import { Icon } from "../components/Icons";
import { Alert } from "./ui";

const BASE = import.meta.env?.BASE_URL ?? "/app/";

const DEMO_CREDENTIALS = {
  owner: {
    email: "owner@autocare.pk",
    name: "Tariq Mehmood",
    password: "password123",
    roleLabel: "Owner",
    title: "Car Owner",
    subtitle: "Altis Grande 1.8L",
  },
  mechanic: {
    email: "mechanic@autocare.pk",
    name: "Ustad Rafiq",
    password: "password123",
    roleLabel: "Mechanic",
    title: "Mechanic",
    subtitle: "Workshop Advisor",
  },
  admin: {
    email: "admin@autocare.pk",
    name: "System Administrator",
    password: "password123",
    roleLabel: "Admin",
    title: "System Admin",
    subtitle: "Fleet Governance",
  },
};

const GoogleLogo = (
  <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
    <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.66-5.17 3.66-9.17z" />
    <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.1-6.72-4.93H1.25v3.15C3.26 21.36 7.34 24 12 24z" />
    <path fill="#FBBC05" d="M5.28 14.27c-.25-.72-.38-1.49-.38-2.27s.13-1.55.38-2.27V6.58H1.25C.45 8.18 0 9.98 0 12s.45 3.82 1.25 5.42l4.03-3.15z" />
    <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.34 0 3.26 2.64 1.25 6.58l4.03 3.15c.95-2.83 3.6-4.98 6.72-4.98z" />
  </svg>
);

export default function AuthScreen({ onSignedIn, theme, onToggleTheme }) {
  const [mode, setMode] = useState("signin"); // "signin" | "signup"
  const [role, setRole] = useState("owner");
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [showForgotHint, setShowForgotHint] = useState(false);
  const [showGoogleModal, setShowGoogleModal] = useState(false);
  const [googleEmail, setGoogleEmail] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  function switchMode(nextMode) {
    setMode(nextMode);
    setError(null);
    setShowForgotHint(false);
    if (nextMode === "signup") {
      setRole("owner");
      setForm({ full_name: "", email: "", password: "" });
    }
  }

  function pickDemoProfile(r) {
    setMode("signin");
    setRole(r);
    const cred = DEMO_CREDENTIALS[r];
    setForm({
      email: cred.email,
      password: cred.password,
      full_name: cred.name,
    });
    setError(null);
  }

  async function directLoginRole(r) {
    const cred = DEMO_CREDENTIALS[r];
    setMode("signin");
    setRole(r);
    setForm({ email: cred.email, password: cred.password, full_name: cred.name });
    setBusy(true);
    setError(null);
    try {
      const session = await auth.login(cred.email, cred.password);
      onSignedIn(session);
    } catch {
      if (r === "owner") {
        try {
          const session = await auth.register(cred.name, cred.email, cred.password);
          onSignedIn(session);
          return;
        } catch (regErr) {
          setError(regErr.message || "Failed to initialize demo owner session.");
        }
      } else {
        setError(`Demo ${cred.roleLabel} account not seeded on this server. Sign in as Owner or contact your administrator.`);
      }
    } finally {
      setBusy(false);
    }
  }

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const session = mode === "signin"
        ? await auth.login(form.email, form.password)
        : await auth.register(form.full_name || form.email.split("@")[0], form.email, form.password);
      onSignedIn(session);
    } catch (err) {
      setError(err.message || "Authentication failed. Please check your credentials.");
    } finally {
      setBusy(false);
    }
  }

  async function handleGoogleAuth(emailToUse, nameToUse) {
    const targetEmail = (emailToUse || "abdullah262686@gmail.com").trim();
    const targetName = (nameToUse || "Abdullah").trim();
    setBusy(true);
    setError(null);
    try {
      const session = await auth.googleAuth({ email: targetEmail, full_name: targetName });
      setShowGoogleModal(false);
      onSignedIn(session);
    } catch (err) {
      setError(err.message || "Google sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  const signin = mode === "signin";

  return (
    <div className="auth-split-wrapper">
      <div className="auth-glow auth-glow-1" />
      <div className="auth-glow auth-glow-2" />

      <header className="auth-global-header">
        <div className="auth-brand-badge">
          <img src={`${BASE}emblem-256.jpg`} alt="AutoCare AI" width="28" height="28" />
          <div className="auth-brand-text">
            <b>AutoCare AI</b>
            <span className="auth-env-tag">Diagnostics Platform</span>
          </div>
        </div>

        <div className="auth-header-actions">
          {onToggleTheme && (
            <button
              type="button"
              className="theme-switch-btn"
              onClick={onToggleTheme}
              title={`Switch to ${theme === "dark" ? "Light" : "Dark"} mode`}
              aria-label="Toggle visual theme"
            >
              {theme === "dark" ? Icon.sun : Icon.moon}
            </button>
          )}
        </div>
      </header>

      <div className="auth-split-grid">
        <aside className="auth-hero-panel">
          <div className="hero-panel-content">
            <div className="hero-status-pill">
              <span className="live-pulse-dot" />
              <span>Evidence-Grounded Automotive AI</span>
            </div>

            <h1 className="hero-panel-title">
              Precision Diagnostics &amp; <span>Transparent Repair Verification</span>
            </h1>

            <p className="hero-panel-description">
              Cross-check symptoms and OBD-II fault codes against official factory service manuals with section and page citations, safety triage, and localized PKR spare-part benchmarks.
            </p>

            <div className="auth-hud-card">
              <div className="hud-card-header">
                <div className="hud-car-badge">
                  <span className="svg-inline">{Icon.car}</span>
                  <span>VEHICLE TELEMETRY PROFILE</span>
                </div>
                <span className="hud-status-tag">
                  <span className="live-pulse-dot" />
                  <span>Manual Scoped</span>
                </span>
              </div>

              <div className="hud-car-name">
                Toyota Corolla · Honda Civic · Suzuki Swift (2015–2025)
              </div>

              <div className="hud-metrics-row">
                <div className="hud-metric">
                  <small>LANGUAGES</small>
                  <b>EN / UR / Roman</b>
                </div>
                <div className="hud-metric">
                  <small>TRIAGE ENGINE</small>
                  <b className="text-emerald">Safety First</b>
                </div>
                <div className="hud-metric">
                  <small>GROUNDING</small>
                  <b className="text-cyan">Cited Chunks</b>
                </div>
              </div>

              <div className="hud-grounding-proof">
                <span className="svg-inline">{Icon.check}</span>
                <span>Strict abstention gate prevents unverified guesses</span>
              </div>
            </div>

            <div className="hero-features-list">
              <div className="hero-feature-item">
                <div className="feature-icon-box">{Icon.camera}</div>
                <div>
                  <b>Multimodal Scanner &amp; Damage Vision</b>
                  <p>Read OBD-II fault codes from scanner photos and assess exterior collision severity.</p>
                </div>
              </div>

              <div className="hero-feature-item">
                <div className="feature-icon-box">{Icon.book}</div>
                <div>
                  <b>Verified Manual &amp; Mechanic Citations</b>
                  <p>Every diagnostic line traces directly to manufacturer manual pages or approved notes.</p>
                </div>
              </div>

              <div className="hero-feature-item">
                <div className="feature-icon-box">{Icon.tag}</div>
                <div>
                  <b>Localized PKR Repair Cost Estimator</b>
                  <p>Compare genuine OEM dealership rates against aftermarket and Bilal Gunj benchmarks.</p>
                </div>
              </div>
            </div>

            <div className="hero-panel-trust">
              Engineered for Pakistan vehicle owners, independent workshops, and technical teams across Lahore, Karachi &amp; Islamabad.
            </div>
          </div>
        </aside>

        <main className="auth-form-panel">
          <div className="auth-terminal-card">
            <div className="auth-mobile-header">
              <img src={`${BASE}emblem-256.jpg`} alt="AutoCare AI" width="40" height="40" />
              <h2>AutoCare AI</h2>
              <p>Vehicle Diagnostics &amp; Repair Verification</p>
            </div>

            <div className="auth-mode-segmented">
              <button
                type="button"
                className={`segmented-tab ${signin ? "is-active" : ""}`}
                onClick={() => switchMode("signin")}
              >
                Sign In
              </button>
              <button
                type="button"
                className={`segmented-tab ${!signin ? "is-active" : ""}`}
                onClick={() => switchMode("signup")}
              >
                Create Owner Account
              </button>
            </div>

            <div className="auth-form-title-block">
              <h2>{signin ? "Welcome back" : "Create your owner account"}</h2>
              <p>
                {signin
                  ? "Sign in with your email, Google account, or choose a demo role below."
                  : "Register as a car owner to manage vehicles, run diagnostics, and verify repair quotes."}
              </p>
            </div>

            <button
              type="button"
              className="google-sso-button"
              onClick={() => setShowGoogleModal(true)}
              disabled={busy}
            >
              {GoogleLogo}
              <span>{signin ? "Continue with Google" : "Sign up with Google"}</span>
            </button>

            <div className="auth-divider-rule">
              <span className="rule-line" />
              <span className="rule-text">or with email &amp; password</span>
              <span className="rule-line" />
            </div>

            {signin && (
              <div className="role-selector-block">
                <span className="field-label">Prefill Workspace Credentials</span>
                <div className="role-pill-group">
                  {[
                    { id: "owner", label: "Owner", icon: Icon.car },
                    { id: "mechanic", label: "Mechanic", icon: Icon.wrench },
                    { id: "admin", label: "Admin", icon: Icon.shield },
                  ].map((r) => (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => pickDemoProfile(r.id)}
                      className={`role-pill ${role === r.id ? "is-selected" : ""}`}
                    >
                      {r.icon}
                      <span>{r.label}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            <form className="auth-input-form" onSubmit={submit}>
              {!signin && (
                <div className="input-group">
                  <label className="field-label" htmlFor="auth-name">Full Name</label>
                  <div className="input-field-wrapper">
                    <span className="input-icon">
                      <span className="svg-inline">{Icon.users}</span>
                    </span>
                    <input
                      id="auth-name"
                      type="text"
                      placeholder="e.g. Tariq Mehmood"
                      value={form.full_name}
                      onChange={set("full_name")}
                      required
                    />
                  </div>
                </div>
              )}

              <div className="input-group">
                <label className="field-label" htmlFor="auth-email">Email Address</label>
                <div className="input-field-wrapper">
                  <span className="input-icon">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                      <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z" />
                      <polyline points="22,6 12,13 2,6" />
                    </svg>
                  </span>
                  <input
                    id="auth-email"
                    type="email"
                    placeholder="name@autocare.pk"
                    value={form.email}
                    onChange={set("email")}
                    autoComplete="username"
                    required
                  />
                </div>
              </div>

              <div className="input-group">
                <div className="label-with-link">
                  <label className="field-label" htmlFor="auth-password">Password</label>
                  {signin && (
                    <button
                      type="button"
                      className="text-link"
                      onClick={() => setShowForgotHint((v) => !v)}
                    >
                      Forgot password?
                    </button>
                  )}
                </div>
                <div className="input-field-wrapper">
                  <span className="input-icon">
                    <span className="svg-inline">{Icon.lock}</span>
                  </span>
                  <input
                    id="auth-password"
                    type={showPassword ? "text" : "password"}
                    placeholder="Minimum 8 characters"
                    value={form.password}
                    onChange={set("password")}
                    autoComplete={signin ? "current-password" : "new-password"}
                    required
                  />
                  <button
                    type="button"
                    className="password-toggle-eye"
                    onClick={() => setShowPassword((v) => !v)}
                    tabIndex={-1}
                    aria-label="Toggle password visibility"
                  >
                    {showPassword ? (
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                        <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
                        <line x1="1" y1="1" x2="23" y2="23" />
                      </svg>
                    ) : (
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
                        <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                        <circle cx="12" cy="12" r="3" />
                      </svg>
                    )}
                  </button>
                </div>
              </div>

              {showForgotHint && (
                <Alert tone="info">
                  For local testing, select any 1-Click Quick Profile below (password: <code>password123</code>), or ask a fleet administrator to reset account roles.
                </Alert>
              )}

              <div className="remember-row">
                <label className="checkbox-container">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                  />
                  <span>Keep session active on this device</span>
                </label>
              </div>

              {error && <Alert tone="warn">{error}</Alert>}

              <button type="submit" className="auth-submit-btn" disabled={busy}>
                {busy ? (
                  <span className="btn-spinner-row">
                    <span className="mini-spin" />
                    <span>Authenticating session...</span>
                  </span>
                ) : (
                  <span>
                    {signin ? "Sign In to Workspace" : "Create Owner Account"} &rarr;
                  </span>
                )}
              </button>
            </form>

            <div className="auth-demo-section">
              <div className="demo-section-header">
                <span className="demo-pill-title">
                  <span className="svg-inline" style={{ width: "13px", height: "13px" }}>{Icon.bolt}</span>
                  <span>1-Click Fast Profiles</span>
                </span>
                <span className="demo-pill-sub">Instant role testing</span>
              </div>
              <div className="demo-actions-grid">
                {Object.entries(DEMO_CREDENTIALS).map(([key, item]) => (
                  <button
                    key={key}
                    type="button"
                    className={`demo-btn-card ${signin && role === key ? "is-selected" : ""}`}
                    onClick={() => directLoginRole(key)}
                    disabled={busy}
                  >
                    <span className="demo-role-badge">{item.roleLabel}</span>
                    <span className="demo-role-name">{item.name}</span>
                    <small>{item.subtitle}</small>
                  </button>
                ))}
              </div>
            </div>

            <div className="auth-security-footer">
              <div className="security-badges">
                <span>PBKDF2-SHA256 Auth</span>
                <span>&bull;</span>
                <span>Role-Verified Tokens</span>
                <span>&bull;</span>
                <span>Zero Photo Storage</span>
              </div>
            </div>
          </div>
        </main>
      </div>

      {showGoogleModal && (
        <div className="gis-modal-backdrop" onClick={() => setShowGoogleModal(false)}>
          <div className="gis-modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="gis-modal-header">
              <div className="gis-brand-title">
                {GoogleLogo}
                <div>
                  <h3 style={{ margin: 0, fontSize: "15.5px", fontWeight: "700", color: "var(--text-primary)" }}>
                    Sign in with Google
                  </h3>
                  <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>
                    Choose an account to continue to AutoCare AI
                  </span>
                </div>
              </div>
              <button
                type="button"
                className="gis-close-btn"
                onClick={() => setShowGoogleModal(false)}
                aria-label="Close Google sign in"
              >
                <span className="svg-inline">{Icon.close}</span>
              </button>
            </div>

            <div className="gis-accounts-list">
              <div
                className="gis-account-row"
                role="button"
                tabIndex={0}
                onClick={() => handleGoogleAuth("abdullah262686@gmail.com", "Abdullah")}
                onKeyDown={(e) => e.key === "Enter" && handleGoogleAuth("abdullah262686@gmail.com", "Abdullah")}
              >
                <div className="gis-avatar gis-avatar-primary">A</div>
                <div className="gis-account-details">
                  <b>Abdullah</b>
                  <span>abdullah262686@gmail.com</span>
                  <span className="gis-pill">Project Owner Account</span>
                </div>
                <span className="gis-arrow">&rarr;</span>
              </div>

              <div
                className="gis-account-row"
                role="button"
                tabIndex={0}
                onClick={() => handleGoogleAuth("admin@autocare.pk", "AutoCare System Administrator")}
                onKeyDown={(e) => e.key === "Enter" && handleGoogleAuth("admin@autocare.pk", "AutoCare System Administrator")}
              >
                <div className="gis-avatar gis-avatar-admin">AD</div>
                <div className="gis-account-details">
                  <b>AutoCare Fleet Administrator</b>
                  <span>admin@autocare.pk</span>
                  <span className="gis-pill">Fleet Admin Profile</span>
                </div>
                <span className="gis-arrow">&rarr;</span>
              </div>
            </div>

            <div className="gis-custom-input">
              <label className="gis-custom-label" htmlFor="gis-email-input">
                Or continue with another Google email:
              </label>
              <div className="gis-input-row">
                <input
                  id="gis-email-input"
                  type="email"
                  placeholder="your.name@gmail.com"
                  value={googleEmail}
                  onChange={(e) => setGoogleEmail(e.target.value)}
                />
                <button
                  type="button"
                  className="gis-continue-btn"
                  onClick={() => handleGoogleAuth(googleEmail, googleEmail.split("@")[0])}
                  disabled={!googleEmail.trim() || busy}
                >
                  Continue
                </button>
              </div>
            </div>

            <div className="gis-privacy-notice">
              AutoCare AI creates or links an owner session for the selected Google email. Existing mechanic or admin roles retain their permissions from the database.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
