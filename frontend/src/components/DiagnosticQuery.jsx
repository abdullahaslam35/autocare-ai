// User Story 2 — Ask a Diagnostic Question in English, Urdu or Roman Urdu.
// User Story 3 — type a fault code or read it from a scanner photo.
// User Story 4 — fault category + urgency, Critical shown first.
import { useEffect, useRef, useState } from "react";
import { askDiagnosticQuestion, DiagnoseApiError, downloadReportPdf, readCodeFromPhoto, synthesizeVoiceTts, transcribeVoiceAudio } from "../api/diagnose";
import { Icon as SharedIcon } from "./Icons";
import LiveMechanicDispatch from "./LiveMechanicDispatch";
import "./DiagnosticQuery.css";

const LANG_LABEL = { en: "English", ur: "Urdu", roman_ur: "Roman Urdu" };
const isRtl = (lang) => lang === "ur";
const langAttr = (lang) => (lang === "roman_ur" ? "ur-Latn" : lang);

const SUGGESTIONS = [
  "What should I do if the engine overheats?",
  "gaari garam ho rahi hai kya karoon",
  "بریک لگاتے وقت آواز آتی ہے",
  "P0301",
];

const STEPS = ["Searching your manual", "Ranking the evidence", "Checking every line"];

function evidenceBand(score) {
  if (score != null && score >= 0.7) return { label: "Strong match", tone: "ok" };
  return { label: "Enough to answer", tone: "ok" };
}
const isMechanic = (c) => c?.document_type === "mechanic_note";
const isCommunity = (c) => ["youtube_transcript", "youtube_community", "screenshot_ocr", "stackexchange_qa", "nhtsa_recall", "web_research"].includes(c?.document_type);
const plural = (n, word) => `${word}${n === 1 ? "" : "s"}`;

const QIcon = {
  send: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h12M13 7l5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>,
  car: SharedIcon.car,
  check: SharedIcon.checkDoc,
  gauge: SharedIcon.gauge,
  alert: SharedIcon.alertTriangle,
  wrench: SharedIcon.wrench,
  page: SharedIcon.book,
  camera: SharedIcon.camera,
  mic: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z" fill="none" stroke="currentColor" strokeWidth="1.9" /><path d="M19 10v2a7 7 0 0 1-14 0v-2M12 19v3M8 22h8" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" /></svg>,
  speaker: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 5L6 9H3v6h3l5 4V5Z" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round" /><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" /></svg>,
  stop: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.2 3h7.6L21 8.2v7.6L15.8 21H8.2L3 15.8V8.2z" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round" /><path d="M12 7.5v6M12 16.6v.3" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" /></svg>,
};

const URGENCY_ORDER = ["low", "moderate", "high", "critical"];
const pct = (p) => `${Math.round((p || 0) * 100)}%`;

function UrgencyScale({ level }) {
  const i = URGENCY_ORDER.indexOf(level);
  return (
    <span className="urgency-scale" aria-hidden="true">
      {URGENCY_ORDER.map((u, j) => <span key={u} className={j <= i ? `on u-${level}` : ""} />)}
    </span>
  );
}

function Triage({ t, lang }) {
  if (!t) return null;
  const rtl = isRtl(lang);
  if (t.withheld) {
    if (!t.safety_flags.length || t.urgency !== "critical") return null;
    return (
      <div className="triage triage-critical" role="alert">
        <div className="triage-head">{QIcon.stop}<b lang={langAttr(lang)} dir={rtl ? "rtl" : "ltr"}>{t.action}</b></div>
        <p className="triage-note">
          What you describe ({t.safety_flags.join(", ")}) can be dangerous, even though the manual gave no confirmed answer.
        </p>
      </div>
    );
  }
  if (!t.is_fault) return null;
  const critical = t.urgency === "critical";
  return (
    <div className={`triage triage-${t.urgency}`} role={critical ? "alert" : undefined}>
      {critical && (
        <div className="triage-head">{QIcon.stop}<b lang={langAttr(lang)} dir={rtl ? "rtl" : "ltr"}>{t.action}</b></div>
      )}
      <div className="triage-row">
        <div className="triage-cell">
          <small>Urgency</small>
          <span className="triage-urgency"><UrgencyScale level={t.urgency} /><b>{t.urgency_label}</b></span>
        </div>
        <div className="triage-cell">
          <small>Fault area</small>
          <b>{t.category_label}</b>
        </div>
        <div className="triage-cell">
          <small>Classifier confidence</small>
          <b className={t.uncertain ? "is-uncertain" : ""}>{pct(t.category_probability)}{t.uncertain ? " · unsure" : ""}</b>
        </div>
      </div>
      {!critical && <p className="triage-action" lang={langAttr(lang)} dir={rtl ? "rtl" : "ltr"}>{t.action}</p>}
      {t.uncertain && t.alternatives.length > 0 && (
        <p className="triage-note">
          Could also be {t.alternatives.map((a) => `${a.label} (${pct(a.probability)})`).join(" or ")}. A mechanic&apos;s check will tell which.
        </p>
      )}
    </div>
  );
}

export async function photoToDataUrl(file, maxSide = 1600) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((ok, bad) => {
      const i = new Image();
      i.onload = () => ok(i);
      i.onerror = bad;
      i.src = url;
    });
    const f = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(img.naturalWidth * f);
    c.height = Math.round(img.naturalHeight * f);
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.88);
  } finally {
    URL.revokeObjectURL(url);
  }
}

function ScanResult({ scan, onUse, onDismiss, onOpenDamage }) {
  if (scan.busy) {
    return (
      <div className="scan scan-busy" aria-live="polite">
        {scan.preview && <img src={scan.preview} alt="" />}
        <span>Reading fault codes from your scanner photo...</span>
      </div>
    );
  }
  const ok = scan.status === "read";
  return (
    <div className={`scan ${ok ? "scan-ok" : "scan-warn"}`} role={ok ? "status" : "alert"}>
      {scan.preview && <img src={scan.preview} alt="Your scanner photo" />}
      <div className="scan-body">
        {ok && (
          <ul className="scan-codes">
            {scan.codes.map((c) => (
              <li key={c.code}>
                <code>{c.code}</code>
                <span>{c.known ? c.description : "Not in the code reference — it will be reported as not recognised"}</span>
              </li>
            ))}
          </ul>
        )}
        <p dir="auto">{scan.message}</p>
        <div className="scan-actions">
          {scan.status === "not_scanner" && onOpenDamage && (
            <button type="button" className="btn" onClick={onOpenDamage}>Open Damage Check</button>
          )}
          {ok && (
            <button type="button" className="ask" onClick={onUse}>
              Look up {scan.codes.length > 1 ? "these codes" : scan.codes[0].code}
            </button>
          )}
          <button type="button" className="link" onClick={onDismiss}>
            {ok ? "Not right? Type it instead" : "Close"}
          </button>
        </div>
      </div>
    </div>
  );
}

function Lamp({ tone, icon, title, detail }) {
  return (
    <div className={`lamp lamp-${tone}`}>
      <span className="lamp-light">{icon}</span>
      <span className="lamp-text"><b>{title}</b><small>{detail}</small></span>
    </div>
  );
}

function Searching() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 2400);
    return () => clearInterval(t);
  }, []);
  return (
    <section className="readout is-searching" aria-live="polite" aria-busy="true">
      <div className="lamps">
        {STEPS.map((s, i) => (
          <div key={s} className={`lamp ${i < step ? "lamp-ok" : i === step ? "lamp-warming" : "lamp-off"}`}>
            <span className="lamp-light">{[QIcon.page, QIcon.gauge, QIcon.check][i]}</span>
            <span className="lamp-text"><b>{s}</b><small>{i < step ? "Done" : i === step ? "Working..." : "Waiting"}</small></span>
          </div>
        ))}
      </div>
    </section>
  );
}

function Trace({ result }) {
  const s = result.signals || {};
  const total = result.claims.length + result.dropped_claim_count;
  return (
    <details className="trace">
      <summary>How this answer was checked</summary>
      <dl>
        <div><dt>Question language</dt><dd>{LANG_LABEL[result.query_language]}</dd></div>
        {s.retrieval_query && <div><dt>Searched for</dt><dd dir="ltr">&ldquo;{s.retrieval_query}&rdquo;</dd></div>}
        <div><dt>Searched within</dt><dd>{s.n_in_scope ?? 0} passages ({s.dense_backend || "hybrid"} · {s.latency_ms != null ? `${s.latency_ms} ms` : "in-scope"})</dd></div>
        <div><dt>Best evidence score</dt><dd>{s.top_rerank_score ?? "—"} <small>(reranker relevance, 0–1)</small></dd></div>
        {total > 0 && <div><dt>Lines verified</dt><dd>{result.claims.length} of {total} kept; {result.dropped_claim_count} removed for lacking support</dd></div>}
        {result.detected_codes.length > 0 && (
          <div><dt>Fault codes</dt><dd>{result.detected_codes.map((c) => `${c} ${result.codes_found[c] ? "found" : "not in reference"}`).join(", ")}</dd></div>
        )}
        {result.detected_codes.length > 0 && s.code_source === "photo" && <div><dt>Code entered from</dt><dd>Scanner photo</dd></div>}
        {result.triage && (
          <div><dt>Urgency decided by</dt><dd>{result.triage.basis.join("; ")}</dd></div>
        )}
        {result.case_id && <div><dt>Case reference</dt><dd dir="ltr" className="mono">{result.case_id.slice(0, 8)}</dd></div>}
      </dl>
    </details>
  );
}

function Readout({ result, vehicleLabel }) {
  const [open, setOpen] = useState(null);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [pdfError, setPdfError] = useState("");
  const [ttsState, setTtsState] = useState("idle"); // idle | loading | playing | paused
  const [ttsSpeed, setTtsSpeed] = useState(1.0);
  const [ttsError, setTtsError] = useState("");
  const audioRef = useRef(null);
  const audioUrlRef = useRef(null);
  const lang = result.answer_language;
  const answered = result.status === "answered";
  const total = result.claims.length + result.dropped_claim_count;
  const band = evidenceBand(result.signals?.top_rerank_score);
  const toggle = (n) => setOpen((cur) => (cur === n ? null : n));
  const spokenText = result.conversational_explanation
    || (answered ? result.claims.map((c) => c.text).join(" ") : result.abstention?.message || "");

  useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
      if (audioUrlRef.current) {
        URL.revokeObjectURL(audioUrlRef.current);
        audioUrlRef.current = null;
      }
      window.speechSynthesis?.cancel();
    };
  }, [result]);

  async function startPlayback(replay = false) {
    if (!spokenText) return;
    setTtsError("");
    if (!replay && audioRef.current && ttsState === "paused") {
      audioRef.current.playbackRate = ttsSpeed;
      await audioRef.current.play();
      setTtsState("playing");
      return;
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
    }
    if (replay && audioUrlRef.current && audioRef.current) {
      audioRef.current.playbackRate = ttsSpeed;
      await audioRef.current.play();
      setTtsState("playing");
      return;
    }
    setTtsState("loading");
    try {
      const { blob } = await synthesizeVoiceTts({ text: spokenText, language: lang, speed: ttsSpeed });
      if (audioUrlRef.current) URL.revokeObjectURL(audioUrlRef.current);
      const url = URL.createObjectURL(blob);
      audioUrlRef.current = url;
      const audio = new Audio(url);
      audio.playbackRate = ttsSpeed;
      audio.onended = () => setTtsState("idle");
      audio.onerror = () => {
        setTtsState("idle");
        setTtsError("Audio playback failed.");
      };
      audioRef.current = audio;
      await audio.play();
      setTtsState("playing");
    } catch {
      // Graceful browser speechSynthesis fallback
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const utt = new SpeechSynthesisUtterance(spokenText);
        utt.lang = lang === "ur" ? "ur-PK" : "en-US";
        utt.rate = ttsSpeed;
        utt.onend = () => setTtsState("idle");
        window.speechSynthesis.speak(utt);
        setTtsState("playing");
      } else {
        setTtsState("idle");
        setTtsError("Voice playback unavailable.");
      }
    }
  }

  function pausePlayback() {
    if (audioRef.current && !audioRef.current.paused) {
      audioRef.current.pause();
      setTtsState("paused");
    } else if (window.speechSynthesis?.speaking) {
      window.speechSynthesis.pause();
      setTtsState("paused");
    }
  }

  function stopPlayback() {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
    }
    window.speechSynthesis?.cancel();
    setTtsState("idle");
  }

  function changeSpeed(nextSpeed) {
    setTtsSpeed(nextSpeed);
    if (audioRef.current) audioRef.current.playbackRate = nextSpeed;
  }

  async function onDownloadPdf() {
    setPdfBusy(true);
    setPdfError("");
    try {
      await downloadReportPdf({
        userVehicleId: result.vehicle?.user_vehicle_id,
        query: result.signals?.retrieval_query || "Diagnostic Query",
        diagnosis: result,
      });
    } catch (err) {
      setPdfError(err?.message || "Could not generate PDF report.");
    } finally {
      setPdfBusy(false);
    }
  }

  return (
    <section className={`readout ${answered ? "is-answered" : "is-abstained"}`} aria-live="polite">
      <Triage t={result.triage} lang={result.query_language} />
      <div className="lamps">
        <Lamp tone="ok" icon={QIcon.car} title="Your car only" detail={vehicleLabel ? `${vehicleLabel} manual` : "Your car's manual"} />
        {answered
          ? <Lamp tone="ok" icon={QIcon.check} title={`${result.claims.length} of ${total} ${plural(total, "line")} verified`}
              detail={result.citations.some(isMechanic) ? "Cited from the manual and mechanics" : "Each one cites a page"} />
          : <Lamp tone="off" icon={QIcon.check} title="Nothing to verify" detail="No answer was written" />}
        {answered
          ? <Lamp tone={band.tone} icon={QIcon.gauge} title={band.label} detail="Between question and manual" />
          : <Lamp tone="warn" icon={QIcon.alert} title="Not enough evidence" detail="So it won't guess" />}
      </div>

      {result.notices.map((n, i) => (
        <p key={i} className="notice" dir="auto">{QIcon.alert}<span>{n}</span></p>
      ))}

      {spokenText && (
        <div className="conversational-readout">
          <div className="voice-player">
            <span className="voice-player-label">{QIcon.speaker}<span>Specialist explanation</span></span>
            <div className="voice-player-controls">
              {ttsState === "playing" ? (
                <button type="button" className="tool-btn" onClick={pausePlayback}>Pause</button>
              ) : (
                <button type="button" className="tool-btn" onClick={() => startPlayback(false)} disabled={ttsState === "loading"}>
                  {ttsState === "loading" ? "Preparing audio..." : ttsState === "paused" ? "Resume" : "Listen"}
                </button>
              )}
              {(ttsState === "playing" || ttsState === "paused") && (
                <button type="button" className="tool-btn" onClick={stopPlayback}>Stop</button>
              )}
              {audioRef.current && ttsState !== "loading" && (
                <button type="button" className="tool-btn" onClick={() => startPlayback(true)}>Replay</button>
              )}
              <label className="voice-speed">
                <span>Speed</span>
                <select value={ttsSpeed} onChange={(e) => changeSpeed(Number(e.target.value))}>
                  <option value={0.75}>0.75x</option>
                  <option value={1.0}>1.0x</option>
                  <option value={1.25}>1.25x</option>
                  <option value={1.5}>1.5x</option>
                </select>
              </label>
            </div>
            {ttsError && <small className="text-danger">{ttsError}</small>}
          </div>
          <p className="conversational-prose" lang={langAttr(lang)} dir={isRtl(lang) ? "rtl" : "ltr"}>
            {spokenText}
          </p>
        </div>
      )}

      {answered ? (
        <div className="answer-grid">
          <ol className="claims" lang={langAttr(lang)} dir={isRtl(lang) ? "rtl" : "ltr"}>
            {result.claims.map((claim, i) => (
              <li key={i}>
                <span>{claim.text}</span>{" "}
                <span className="refs" dir="ltr">
                  {claim.citations.map((n) => (
                    <button key={n} type="button"
                      className={`ref ${open === n ? "is-on" : ""} ${isMechanic(result.citations.find((c) => c.number === n)) ? "is-mechanic" : isCommunity(result.citations.find((c) => c.number === n)) ? "is-community" : ""}`}
                      aria-label={`Show source ${n}`} onClick={() => toggle(n)}>{n}</button>
                  ))}
                </span>
              </li>
            ))}
          </ol>

          <aside className="sources" dir="ltr" aria-label="Sources">
            {[
              { title: "From your manual & OBD-II", icon: QIcon.page, items: result.citations.filter((c) => !isMechanic(c) && !isCommunity(c)) },
              { title: "From mechanics", icon: QIcon.wrench, items: result.citations.filter(isMechanic) },
              { title: "YouTube, OCR & Open Web", icon: SharedIcon.layers, items: result.citations.filter(isCommunity) },
            ].filter((g) => g.items.length).map((g) => (
              <div key={g.title} className="source-group">
                <h3>{g.icon} {g.title}</h3>
                <ol>
                  {g.items.map((c) => (
                    <li key={c.number} className={`${open === c.number ? "is-open" : ""} ${isMechanic(c) ? "is-mechanic" : isCommunity(c) ? "is-community" : ""}`}>
                      <button type="button" onClick={() => toggle(c.number)} aria-expanded={open === c.number}>
                        <span className="ref-num">{c.number}</span>
                        <span className="src-where">
                          <b>{c.section || "Untitled section"}</b>
                          <small>{isMechanic(c) ? c.document_name.replace(/^Mechanic interview:\s*/, "") : c.document_name}</small>
                        </span>
                        <span className="src-page">{c.page_number != null ? (isCommunity(c) ? `Ref ${c.page_number}` : <>p.&nbsp;{c.page_number}</>) : "Note"}</span>
                      </button>
                      {open === c.number && <blockquote>{c.excerpt}</blockquote>}
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </aside>
        </div>
      ) : (
        <div className="abstain">
          <p lang={langAttr(lang)} dir={isRtl(lang) ? "rtl" : "ltr"}>{result.abstention.message}</p>
          {result.retrieved_but_insufficient.length > 0 && (
            <div className="near-misses" dir="ltr">
              <h3>Closest passages found (too weak to answer from)</h3>
              <ul>
                {result.retrieved_but_insufficient.map((p, i) => (
                  <li key={i}>
                    <b>{p.section || p.document_name}{p.page_number != null ? `, p. ${p.page_number}` : ""}</b>
                    <span>{p.excerpt}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      <Trace result={result} />

      <LiveMechanicDispatch
        dtcCode={result.detected_codes?.[0] || result.triage?.category_label || null}
        symptomQuery={result.signals?.retrieval_query || ""}
        initialCity="Lahore"
        vehicleMake={result.vehicle?.manufacturer || "Toyota"}
      />

      <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
        <button
          type="button"
          className="btn btn-outline"
          disabled={pdfBusy}
          onClick={onDownloadPdf}
        >
          <span className="svg-inline">{SharedIcon.download}</span>
          <span>{pdfBusy ? "Generating PDF Report..." : "Download PDF Service Report"}</span>
        </button>
        {pdfError && <span className="small text-danger">{pdfError}</span>}
      </div>

      <p className="disclaimer" lang={langAttr(result.query_language)} dir={isRtl(result.query_language) ? "rtl" : "ltr"}>
        {result.disclaimer}
      </p>
    </section>
  );
}

export default function DiagnosticQuery({ userVehicleId, vehicleLabel, onRegisterVehicle, onOpenDamage, askTrigger = null, initialQuery = "" }) {
  const [query, setQuery] = useState(initialQuery);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [scan, setScan] = useState(null);
  const [photoText, setPhotoText] = useState(null);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [voiceLang, setVoiceLang] = useState("auto");
  const [voiceNotice, setVoiceNotice] = useState("");
  const [voiceSourceText, setVoiceSourceText] = useState(null);
  const [recordSecs, setRecordSecs] = useState(0);
  const mediaRecRef = useRef(null);
  const chunksRef = useRef([]);
  const recTimerRef = useRef(null);
  const abortRef = useRef(null);
  const inputRef = useRef(null);
  const fileRef = useRef(null);

  useEffect(() => () => {
    abortRef.current?.abort();
    clearInterval(recTimerRef.current);
  }, []);
  useEffect(() => {
    if (initialQuery) setQuery(initialQuery);
  }, [initialQuery]);
  useEffect(() => {
    if (askTrigger?.text) {
      setQuery(askTrigger.text);
      inputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      inputRef.current?.focus();
      if (askTrigger.autoSubmit) {
        submit(null, askTrigger.text, "typed");
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [askTrigger]);

  async function submit(e, override, sourceOverride) {
    e?.preventDefault();
    const q = (override ?? query).trim();
    if (!q || loading) return;
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const codeSource = sourceOverride || (voiceSourceText && q ? "voice" : (photoText && q === photoText ? "photo" : "typed"));
      setResult(await askDiagnosticQuestion({ userVehicleId, query: q, codeSource, signal: ctrl.signal }));
      setVoiceNotice("");
    } catch (err) {
      if (err.name === "AbortError") return;
      setError(err instanceof DiagnoseApiError ? err
        : new DiagnoseApiError(0, { message: "The AutoCare server didn't respond. Check that it is running, then ask again." }));
    } finally {
      if (abortRef.current === ctrl) setLoading(false);
    }
  }

  function suggest(text) {
    setQuery(text);
    inputRef.current?.focus();
  }

  async function onPhoto(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    let preview = null;
    try {
      preview = await photoToDataUrl(file);
      setScan({ busy: true, preview });
      const lang = /[\u0600-\u06FF]/.test(query) ? "ur" : "en";
      const out = await readCodeFromPhoto(preview, lang);
      setScan({ ...out, preview });
    } catch (err) {
      setScan({ status: "error", preview, message: err.message || "The photo could not be read. Type the code instead." });
    }
  }

  function usePhotoCodes() {
    const text = scan.codes.map((c) => c.code).join(" ");
    setQuery(text);
    setPhotoText(text);
    setScan(null);
    submit(null, text, "photo");
  }

  async function toggleVoiceRecording() {
    if (recording) {
      mediaRecRef.current?.stop();
      clearInterval(recTimerRef.current);
      setRecording(false);
      return;
    }
    setVoiceNotice("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setVoiceNotice("Microphone recording is not supported in this browser. Type your problem below.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: rec.mimeType || "audio/webm" });
        setTranscribing(true);
        try {
          const buf = await blob.arrayBuffer();
          const bytes = new Uint8Array(buf);
          let bin = "";
          for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
          const b64 = btoa(bin);
          const out = await transcribeVoiceAudio({
            audioBase64: b64,
            filename: "voice-query.webm",
            languageHint: voiceLang,
            consentForStorage: false,
          });
          if (out.status === "ok" && out.text) {
            setQuery(out.text);
            setVoiceSourceText(out.text);
            setVoiceNotice("Voice transcribed — review and edit any car terms above before clicking Ask AutoCare.");
            inputRef.current?.focus();
          } else {
            setVoiceNotice(out.message || "Could not transcribe audio. Please type or try again.");
          }
        } catch (err) {
          setVoiceNotice(err?.message || "Transcription failed. You can type your problem directly.");
        } finally {
          setTranscribing(false);
        }
      };
      mediaRecRef.current = rec;
      setRecordSecs(0);
      rec.start();
      setRecording(true);
      recTimerRef.current = setInterval(() => setRecordSecs((s) => s + 1), 1000);
    } catch {
      setVoiceNotice("Microphone permission was denied or unavailable.");
    }
  }

  return (
    <div className="dq">
      <form onSubmit={submit} className="composer">
        <label htmlFor="dq-input" className="sr-only">Your question</label>
        <textarea
          id="dq-input"
          ref={inputRef}
          dir="auto"
          rows={3}
          maxLength={1000}
          value={query}
          placeholder="Describe a warning light, noise, or OBD-II code in English, Roman Urdu, or Urdu..."
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(e); }}
        />
        <div className="composer-foot">
          <span className="composer-tools">
            <button type="button" className="tool-btn" onClick={() => fileRef.current?.click()} disabled={loading || scan?.busy}>
              {QIcon.camera}<span>Scan code photo</span>
            </button>
            <button
              type="button"
              className={`tool-btn ${recording ? "is-recording" : ""}`}
              onClick={toggleVoiceRecording}
              disabled={loading || transcribing}
              aria-pressed={recording}
            >
              {QIcon.mic}
              <span>
                {recording ? `Stop recording (${recordSecs}s)` : transcribing ? "Transcribing..." : "Speak problem"}
              </span>
            </button>
            <select
              className="voice-lang-select"
              aria-label="Speech language"
              value={voiceLang}
              onChange={(e) => setVoiceLang(e.target.value)}
              disabled={recording || transcribing}
            >
              <option value="auto">Auto (EN / UR)</option>
              <option value="en">English</option>
              <option value="ur">Urdu</option>
            </select>
            <input ref={fileRef} type="file" accept="image/*" capture="environment" hidden onChange={onPhoto} />
            <span className="composer-hint">Ctrl + Enter</span>
          </span>
          <button type="submit" className="ask" disabled={loading || transcribing || !query.trim()}>
            {loading ? "Searching..." : <>Ask AutoCare {QIcon.send}</>}
          </button>
        </div>
        {voiceNotice && <p className="voice-review-banner" role="status">{voiceNotice}</p>}
      </form>

      {scan && (
        <ScanResult
          scan={scan}
          onUse={usePhotoCodes}
          onOpenDamage={onOpenDamage}
          onDismiss={() => { setScan(null); inputRef.current?.focus(); }}
        />
      )}

      <div className="suggestions">
        <span>Examples</span>
        {SUGGESTIONS.map((s) => (
          <button type="button" key={s} dir="auto" onClick={() => suggest(s)}>{s}</button>
        ))}
      </div>

      {loading && <Searching />}

      {error && (
        <section className="readout is-error" role="alert">
          <div className="lamps">
            <Lamp
              tone="warn"
              icon={error.code === "vehicle_profile_required" ? QIcon.car : QIcon.alert}
              title={error.code === "vehicle_profile_required" ? "Choose your car first" : "Couldn't get an answer"}
              detail={error.code === "vehicle_profile_required" ? "Answers come from your car's manual" : `Error ${error.status || "—"}`}
            />
          </div>
          <p className="error-text" dir={isRtl(error.language) ? "rtl" : "ltr"} lang={langAttr(error.language)}>
            {error.message}
          </p>
          {error.code === "vehicle_profile_required" && onRegisterVehicle && (
            <button type="button" className="ask" onClick={onRegisterVehicle}>Add or choose your car</button>
          )}
        </section>
      )}

      {result && <Readout result={result} vehicleLabel={vehicleLabel} />}
    </div>
  );
}
