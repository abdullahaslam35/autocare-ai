import { useCallback, useEffect, useState } from "react";
import { getToken, setToken } from "./api/client";
import { auth, owner } from "./api/diagnose";
import { Icon } from "./components/Icons";
import AuthScreen from "./screens/AuthScreen";
import { UnifiedOwnerDashboard } from "./screens/UnifiedOwnerDashboard";
import { GarageScreen, HistoryScreen } from "./screens/OwnerScreens";
import { MyAdviceScreen, ShareAdviceScreen } from "./screens/MechanicScreens";
import { DamageScreen } from "./screens/DamageScreen";
import { VerifyScreen } from "./screens/VerifyScreen";
import { HealthScreen } from "./screens/HealthScreen";
import { SimilarCasesScreen } from "./screens/SimilarCasesScreen";
import { AdminManuals, AdminNotes, AdminOverview, AdminUsers } from "./screens/AdminScreens";
import { GraphScreen } from "./screens/GraphScreen";
import { PricingScreen } from "./screens/PricingScreen";
import { ModelAnalyticsScreen } from "./screens/ModelAnalyticsScreen";
import { CorpusScreen } from "./screens/CorpusScreen";
import { SettingsScreen } from "./screens/SettingsScreen";

const BASE = import.meta.env?.BASE_URL ?? "/app/";

function buildNav(role, vehicleCount) {
  const carBadge = vehicleCount > 0 ? String(vehicleCount) : undefined;
  const map = {
    owner: [
      { section: "Diagnostics" },
      { href: "#/dashboard", label: "Diagnostic Copilot", short: "Copilot", icon: Icon.diagnostic },
      { href: "#/verify", label: "Repair Verifier", short: "Verify", icon: Icon.shieldCheck },
      { href: "#/damage", label: "Damage Check", short: "Damage", icon: Icon.camera },
      { section: "Vehicle & Market" },
      { href: "#/cars", label: "My Garage", short: "Garage", icon: Icon.car, badge: carBadge },
      { href: "#/health", label: "Health & Service", short: "Health", icon: Icon.gauge },
      { href: "#/pricing", label: "PKR Price Guide", short: "Prices", icon: Icon.tag },
      { section: "Records & Reasoning" },
      { href: "#/similar", label: "Similar Cases", short: "Cases", icon: Icon.list },
      { href: "#/graph", label: "Causal Graph", short: "Graph", icon: Icon.graph },
      { href: "#/history", label: "History & Reports", short: "History", icon: Icon.clock },
      { href: "#/analytics", label: "RAG & Benchmarks", short: "Metrics", icon: Icon.chart },
      { href: "#/corpus", label: "Knowledge Corpus", short: "Corpus", icon: Icon.layers },
      { section: "System" },
      { href: "#/settings", label: "Settings", short: "Settings", icon: Icon.settings },
    ],
    mechanic: [
      { section: "Workshop Desk" },
      { href: "#/advice/new", label: "Share Advice", short: "Share", icon: Icon.wrench },
      { href: "#/advice", label: "My Advice", short: "Advice", icon: Icon.list },
      { href: "#/pricing", label: "Parts & Quotes", short: "Prices", icon: Icon.tag },
      { section: "System" },
      { href: "#/settings", label: "Settings", short: "Settings", icon: Icon.settings },
    ],
    admin: [
      { section: "Governance" },
      { href: "#/admin", label: "System Overview", short: "Overview", icon: Icon.bento },
      { href: "#/admin/notes", label: "Mechanic Notes", short: "Notes", icon: Icon.checkDoc },
      { href: "#/admin/manuals", label: "Manuals & Sources", short: "Manuals", icon: Icon.book },
      { href: "#/admin/users", label: "Users & Roles", short: "Users", icon: Icon.users },
      { section: "AI & Telemetry" },
      { href: "#/dashboard", label: "Diagnostic Copilot", short: "Copilot", icon: Icon.diagnostic },
      { href: "#/graph", label: "Causal Graph", short: "Graph", icon: Icon.graph },
      { href: "#/analytics", label: "Model Analytics", short: "Metrics", icon: Icon.chart },
      { href: "#/corpus", label: "Manuals Corpus", short: "Corpus", icon: Icon.layers },
      { href: "#/pricing", label: "PKR Price Guide", short: "Prices", icon: Icon.tag },
      { section: "System" },
      { href: "#/settings", label: "Settings", short: "Settings", icon: Icon.settings },
    ],
  };
  return map[role] || map.owner;
}

const MOBILE_CORE_HREFS = {
  owner: ["#/dashboard", "#/verify", "#/damage", "#/pricing", "#/cars"],
  mechanic: ["#/advice/new", "#/advice", "#/pricing", "#/settings"],
  admin: ["#/admin", "#/admin/notes", "#/analytics", "#/dashboard", "#/settings"],
};

const ROLE_LABEL = { owner: "Car Owner", mechanic: "Certified Mechanic", admin: "System Admin" };

function useHash() {
  const [hash, setHash] = useState(() => window.location.hash || "");
  useEffect(() => {
    const on = () => setHash(window.location.hash || "");
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = useCallback((h) => { window.location.hash = h; }, []);
  return [hash, go];
}

const vehicleKey = (u) => `autocare.vehicle.${u.user_id}`;
const readActive = (u) => {
  try { return localStorage.getItem(vehicleKey(u)) || ""; } catch { return ""; }
};

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(Boolean(getToken()));
  const [hash, go] = useHash();
  const [vehicles, setVehicles] = useState([]);
  const [activeId, setActiveId] = useState("");
  const [askTrigger, setAskTrigger] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem("autocare_theme") || "dark"; } catch { return "dark"; }
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#090d16" : "#f6f8fb");
    try { localStorage.setItem("autocare_theme", theme); } catch {}
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((t) => (t === "dark" ? "light" : "dark"));
  }, []);

  useEffect(() => {
    if (!getToken()) return;
    auth.me().then(setUser).catch(() => setToken(null)).finally(() => setChecking(false));
  }, []);

  useEffect(() => {
    const out = () => { setToken(null); setUser(null); };
    window.addEventListener("autocare:signed-out", out);
    return () => window.removeEventListener("autocare:signed-out", out);
  }, []);

  const canOwn = Boolean(user && (user.role === "owner" || user.role === "admin"));
  const reloadVehicles = useCallback(async () => {
    if (!canOwn) return [];
    const list = await owner.vehicles();
    setVehicles(list);
    setActiveId((cur) => {
      const keep = list.some((v) => v.user_vehicle_id === cur) ? cur : readActive(user);
      return list.some((v) => v.user_vehicle_id === keep) ? keep : list[0]?.user_vehicle_id || "";
    });
    return list;
  }, [canOwn, user]);

  useEffect(() => { reloadVehicles().catch(() => {}); }, [reloadVehicles]);

  function pickVehicle(id) {
    setActiveId(id);
    if (user) {
      try { localStorage.setItem(vehicleKey(user), id); } catch {}
    }
  }

  function signedIn({ token, user: u }) {
    setToken(token);
    setUser(u);
    const first = buildNav(u.role, 0).find((n) => n.href);
    go(first?.href || "#/dashboard");
  }

  function signOut() {
    setToken(null);
    setUser(null);
    setVehicles([]);
    setMobileMenuOpen(false);
    go("#/");
  }

  function triggerQuery(text) {
    setAskTrigger({ text, seq: Date.now() });
    go("#/dashboard");
  }

  function handleQuickSearch(e) {
    if (e.key === "Enter" && searchQuery.trim()) {
      triggerQuery(searchQuery.trim());
      setSearchQuery("");
    }
  }

  if (checking) {
    return (
      <div className="boot">
        <div className="boot-spinner" />
        <img src={`${BASE}emblem-256.jpg`} alt="AutoCare AI" width="44" height="44" style={{ borderRadius: "10px" }} />
        <span>Loading AutoCare AI workspace...</span>
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onSignedIn={signedIn} theme={theme} onToggleTheme={toggleTheme} />;
  }

  const nav = buildNav(user.role, vehicles.length);
  const links = nav.filter((n) => n.href);
  const allowed = links.map((n) => n.href);
  const defaultRoute = links[0]?.href || "#/dashboard";
  const allAccessible = [...allowed, "#/ask", "#/settings", "#/graph", "#/pricing", "#/analytics", "#/corpus", "#/verify", "#/similar", "#/damage", "#/health"];
  const route = allAccessible.includes(hash) ? hash : defaultRoute;
  const currentNav = links.find((n) => n.href === route);
  const activeVehicle = vehicles.find((v) => v.user_vehicle_id === activeId);

  const mobileTabs = (MOBILE_CORE_HREFS[user.role] || MOBILE_CORE_HREFS.owner)
    .map((h) => links.find((n) => n.href === h))
    .filter(Boolean);

  let screen;
  switch (route) {
    case "#/dashboard":
    case "#/ask":
      screen = (
        <UnifiedOwnerDashboard
          vehicles={vehicles}
          activeId={activeId}
          onPickVehicle={pickVehicle}
          go={go}
          askTrigger={askTrigger}
        />
      );
      break;
    case "#/cars":
      screen = <GarageScreen vehicles={vehicles} reloadVehicles={reloadVehicles} activeId={activeId} onPickVehicle={pickVehicle} go={go} />;
      break;
    case "#/health":
      screen = <HealthScreen vehicles={vehicles} activeId={activeId} onPickVehicle={pickVehicle} go={go} />;
      break;
    case "#/pricing":
      screen = <PricingScreen />;
      break;
    case "#/history":
      screen = (
        <HistoryScreen
          vehicles={vehicles}
          onAskAgain={(c) => {
            pickVehicle(c.user_vehicle_id);
            if (c.kind === "damage") {
              go("#/damage");
              return;
            }
            triggerQuery(c.question);
          }}
        />
      );
      break;
    case "#/settings":
      screen = <SettingsScreen user={user} theme={theme} onToggleTheme={toggleTheme} />;
      break;
    case "#/verify":
      screen = <VerifyScreen vehicles={vehicles} activeId={activeId} onPickVehicle={pickVehicle} go={go} />;
      break;
    case "#/similar":
      screen = <SimilarCasesScreen vehicles={vehicles} activeId={activeId} onPickVehicle={pickVehicle} go={go} />;
      break;
    case "#/damage":
      screen = <DamageScreen vehicles={vehicles} activeId={activeId} onPickVehicle={pickVehicle} go={go} />;
      break;
    case "#/graph":
      screen = <GraphScreen />;
      break;
    case "#/analytics":
      screen = <ModelAnalyticsScreen />;
      break;
    case "#/corpus":
      screen = <CorpusScreen />;
      break;
    case "#/advice/new":
      screen = <ShareAdviceScreen user={user} go={go} />;
      break;
    case "#/advice":
      screen = <MyAdviceScreen go={go} />;
      break;
    case "#/admin":
      screen = <AdminOverview go={go} />;
      break;
    case "#/admin/notes":
      screen = <AdminNotes />;
      break;
    case "#/admin/manuals":
      screen = <AdminManuals />;
      break;
    case "#/admin/users":
      screen = <AdminUsers me={user} />;
      break;
    default:
      screen = (
        <UnifiedOwnerDashboard
          vehicles={vehicles}
          activeId={activeId}
          onPickVehicle={pickVehicle}
          go={go}
          askTrigger={askTrigger}
        />
      );
  }

  return (
    <div className="shell">
      <aside className="rail">
        <a className="brand" href={defaultRoute}>
          <div className="brand-logo-frame">
            <img src={`${BASE}emblem-256.jpg`} alt="AutoCare AI" width="36" height="36" />
          </div>
          <div>
            <b>AutoCare AI</b>
            <small>Diagnostics Platform</small>
          </div>
        </a>

        <div className="workspace-badge">
          <span className="live-dot" />
          <span>Ground-Truth RAG Active</span>
        </div>

        <nav className="rail-nav" aria-label="Main Navigation">
          {nav.map((n, i) => (
            n.section ? (
              <p key={`sec-${i}`} className="nav-heading">{n.section}</p>
            ) : (
              <a
                key={n.href}
                href={n.href}
                className={`nav-item ${route === n.href ? "is-active" : ""}`}
                aria-current={route === n.href ? "page" : undefined}
              >
                {n.icon}
                <span style={{ flex: 1 }}>{n.label}</span>
                {n.badge && <span className="nav-badge">{n.badge}</span>}
              </a>
            )
          ))}
        </nav>

        <div className="account">
          <span className="avatar" aria-hidden="true">
            {user.full_name.slice(0, 1).toUpperCase()}
          </span>
          <div className="account-who">
            <b>{user.full_name}</b>
            <small>{ROLE_LABEL[user.role] || user.role}</small>
          </div>
          <button type="button" className="icon-btn" onClick={signOut} title="Sign out" aria-label="Sign out">
            {Icon.out}
          </button>
        </div>
      </aside>

      <div className="content-shell">
        <header className="desktop-topbar">
          <div className="topbar-left">
            <div className="breadcrumb">
              <span className="breadcrumb-root">AutoCare AI</span>
              <span className="breadcrumb-sep">/</span>
              <span className="breadcrumb-current">{currentNav?.label || "Diagnostic Copilot"}</span>
            </div>

            {canOwn && (
              activeVehicle ? (
                <button
                  type="button"
                  className="active-car-pill"
                  onClick={() => go("#/cars")}
                  title="Switch or edit active vehicle"
                >
                  <span className="car-pulse-dot" />
                  <span className="car-pill-label"><b>{activeVehicle.label}</b></span>
                  {activeVehicle.current_mileage != null && (
                    <>
                      <span className="pill-divider">&bull;</span>
                      <span className="car-pill-km muted">{activeVehicle.current_mileage.toLocaleString()} km</span>
                    </>
                  )}
                </button>
              ) : (
                <button
                  type="button"
                  className="active-car-pill"
                  onClick={() => go("#/cars")}
                >
                  <span>+ Select Vehicle</span>
                </button>
              )
            )}
          </div>

          <div className="topbar-right">
            {canOwn && (
              <div className="topbar-search">
                <span className="topbar-search-icon" aria-hidden="true">
                  {Icon.search}
                </span>
                <input
                  type="text"
                  aria-label="Quick diagnostic search"
                  placeholder="Search symptom or P0..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={handleQuickSearch}
                />
                <span className="search-shortcut">Enter</span>
              </div>
            )}

            <button
              type="button"
              className="topbar-theme-btn"
              onClick={toggleTheme}
              title={`Switch to ${theme === "dark" ? "Light" : "Dark"} mode`}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            >
              {theme === "dark" ? Icon.sun : Icon.moon}
            </button>

            <button type="button" className="topbar-user" onClick={() => go("#/settings")}>
              <span className="topbar-avatar">{user.full_name.slice(0, 1).toUpperCase()}</span>
              <span className="topbar-username">{user.full_name}</span>
            </button>
          </div>
        </header>

        <header className="mobile-topbar">
          <div className="mobile-topbar-left">
            <button
              type="button"
              className="mobile-menu-trigger"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
            >
              {Icon.menu}
            </button>
            <a className="mobile-brand" href={defaultRoute}>
              <img src={`${BASE}emblem-256.jpg`} alt="AutoCare AI" width="26" height="26" />
              <span>AutoCare AI</span>
            </a>
          </div>

          <div className="mobile-topbar-right">
            {canOwn && activeVehicle && (
              <button
                type="button"
                className="mobile-active-car"
                onClick={() => go("#/cars")}
                title={activeVehicle.label}
              >
                <span className="car-pulse-dot" />
                <span>{activeVehicle.manufacturer} {activeVehicle.model}</span>
              </button>
            )}
            <button
              type="button"
              className="mobile-theme-btn"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            >
              {theme === "dark" ? Icon.sun : Icon.moon}
            </button>
          </div>
        </header>

        <main className="main" key={route}>{screen}</main>
      </div>

      <nav className="mobile-bottom-bar" aria-label="Mobile Navigation">
        {mobileTabs.map((n) => (
          <a
            key={n.href}
            href={n.href}
            className={`mobile-tab-item ${route === n.href ? "is-active" : ""}`}
            aria-current={route === n.href ? "page" : undefined}
          >
            <span className="mobile-tab-icon">{n.icon}</span>
            <span className="mobile-tab-label">{n.short || n.label.split(" ")[0]}</span>
            {route === n.href && <span className="mobile-tab-indicator" />}
          </a>
        ))}
      </nav>

      {mobileMenuOpen && (
        <div className="mobile-drawer-overlay" onClick={() => setMobileMenuOpen(false)}>
          <div className="mobile-drawer-sheet" onClick={(e) => e.stopPropagation()}>
            <div className="mobile-drawer-header">
              <div className="mobile-drawer-brand">
                <img src={`${BASE}emblem-256.jpg`} alt="AutoCare AI" width="28" height="28" />
                <div>
                  <b>AutoCare AI</b>
                  <small>Diagnostics Platform</small>
                </div>
              </div>
              <button
                type="button"
                className="mobile-drawer-close"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
              >
                {Icon.close}
              </button>
            </div>

            <div className="mobile-drawer-user">
              <span className="avatar">{user.full_name.slice(0, 1).toUpperCase()}</span>
              <div className="user-details">
                <b>{user.full_name}</b>
                <small>{ROLE_LABEL[user.role] || user.role}</small>
              </div>
            </div>

            <nav className="mobile-drawer-nav" aria-label="Mobile Drawer Navigation">
              {nav.map((n, i) => (
                n.section ? (
                  <p key={`msec-${i}`} className="nav-heading">{n.section}</p>
                ) : (
                  <a
                    key={n.href}
                    href={n.href}
                    onClick={() => setMobileMenuOpen(false)}
                    className={`mobile-drawer-item ${route === n.href ? "is-active" : ""}`}
                  >
                    <span className="drawer-icon">{n.icon}</span>
                    <span style={{ flex: 1 }}>{n.label}</span>
                    {n.badge && <span className="nav-badge">{n.badge}</span>}
                  </a>
                )
              ))}
            </nav>

            <div className="mobile-drawer-share">
              <small>
                <span className="svg-inline" style={{ width: "13px", height: "13px" }}>{Icon.wifi}</span>
                <span>LAN Mobile Companion</span>
              </small>
              <p>Responsive touch UI synchronized with local workshop server.</p>
            </div>

            <div className="mobile-drawer-footer">
              <button type="button" className="drawer-theme-toggle" onClick={toggleTheme}>
                {theme === "dark" ? Icon.sun : Icon.moon}
                <span>{theme === "dark" ? "Light Mode" : "Dark Mode"}</span>
              </button>
              <button type="button" className="drawer-logout-btn" onClick={signOut}>
                {Icon.out}
                <span>Sign Out</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
