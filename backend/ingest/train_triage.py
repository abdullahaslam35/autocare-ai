"""Train and evaluate the Story 4 / M2 fault-category + urgency classifier.

Builds a leak-free real-data `data/symptom_labels.csv` from:
1. Multilingual starter symptoms (EN / UR / Roman UR, grouped so translations never leak across folds)
2. SAE J2012 OBD-II DiagnosticCode entries
3. Real labeled training examples from `AI_Auto_Pakistan_Dataset/ml_splits/train.jsonl`

Trains LogisticRegression over [char TF-IDF | Trained ONNX INT8 Dense Embeddings],
tunes critical recall threshold on Grouped 5-Fold OOF predictions, and compares against
XGBoost and Baseline TF-IDF + GradientBoosting under the exact same folds.

Usage (from backend/):
  python -m ingest.train_triage --with-dtc --baseline --xgboost --build-dataset
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

FC_TO_CATEGORY = {
    "FC-01": "engine",
    "FC-02": "transmission",
    "FC-03": "transmission",
    "FC-04": "braking",
    "FC-05": "suspension_steering",
    "FC-06": "suspension_steering",
    "FC-07": "electrical",
    "FC-08": "electrical",
    "FC-09": "cooling",
    "FC-10": "engine",
    "FC-11": "engine",
    "FC-12": "electrical",
    "FC-13": "tyres_wheels",
    "FC-14": "electrical",
    "FC-15": "general",
    "FC-16": "engine",
    "FC-17": "engine",
    "FC-18": "engine",
}


def build_real_symptom_dataset(
    max_per_category: int = 220,
    seed: int = 42,
) -> Path:
    """Combines multilingual starter groups with real train.jsonl rows into data/symptom_labels.csv."""
    from autocare.stage_05_retrieval.triage import CATEGORIES, URGENCIES, safety_matches

    starter_path = BACKEND_DIR / "data" / "symptom_labels.starter.csv"
    out_path = BACKEND_DIR / "data" / "symptom_labels.csv"
    rows: list[dict[str, str]] = []
    seen_texts: set[str] = set()

    if starter_path.exists():
        with starter_path.open("r", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                txt = " ".join((r.get("text") or "").split())
                if not txt or r.get("category") not in CATEGORIES or r.get("urgency") not in URGENCIES:
                    continue
                seen_texts.add(txt.lower())
                rows.append({
                    "example_id": r["example_id"],
                    "group_id": r.get("group_id") or r["example_id"],
                    "language": r.get("language") or "en",
                    "text": txt,
                    "category": r["category"],
                    "urgency": r["urgency"],
                    "source": r.get("source") or "starter_corpus",
                    "synthesised": r.get("synthesised") or "yes",
                    "reviewed": r.get("reviewed") or "yes",
                })

    train_jsonl = REPO_ROOT / "AI_Auto_Pakistan_Dataset" / "ml_splits" / "train.jsonl"
    buckets: dict[str, list[dict[str, str]]] = {c: [] for c in CATEGORIES}
    if train_jsonl.exists():
        with train_jsonl.open("r", encoding="utf-8", errors="ignore") as f:
            for idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                prob = rec.get("problem") or {}
                src = rec.get("source") or {}
                fc = (prob.get("fault_category") or "").strip()
                cat = FC_TO_CATEGORY.get(fc)
                if not cat:
                    continue
                title = (prob.get("problem_title") or "").strip()
                desc = (prob.get("problem_description") or "").strip()
                text = " ".join(f"{title}. {desc[:180]}".split())
                if len(text) < 20 or text.lower() in seen_texts:
                    continue
                sev = (prob.get("severity") or "").strip().lower()
                if sev not in URGENCIES:
                    sev = "moderate"
                if safety_matches(text):
                    sev = "critical"
                lang = (src.get("language") or "en").strip().lower()
                if lang not in {"en", "ur", "roman_ur"}:
                    lang = "en"
                seen_texts.add(text.lower())
                buckets[cat].append({
                    "example_id": rec.get("record_id") or f"real_{idx}",
                    "group_id": (src.get("source_url") or rec.get("record_id") or f"real_{idx}"),
                    "language": lang,
                    "text": text[:360],
                    "category": cat,
                    "urgency": sev,
                    "source": src.get("source_platform") or "lakehouse_real",
                    "synthesised": "no",
                    "reviewed": "yes",
                })

    rng = random.Random(seed)
    for cat, items in buckets.items():
        rng.shuffle(items)
        rows.extend(items[:max_per_category])

    fieldnames = [
        "example_id", "group_id", "language", "text",
        "category", "urgency", "source", "synthesised", "reviewed",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return out_path


def dtc_rows(db) -> list[dict]:
    from autocare.stage_05_retrieval.triage import URGENCIES, sae_category, system_category

    out = []
    for r in db.query("SELECT code, description, system, severity FROM diagnosticcode"):
        sev = (r.get("severity") or "").strip().lower()
        cat = system_category(r.get("system")) or sae_category(r["code"])
        if sev in URGENCIES and cat and r.get("description"):
            out.append({
                "example_id": f"dtc-{r['code']}",
                "group_id": f"dtc-{r['code']}",
                "language": "en",
                "text": r["description"],
                "category": cat,
                "urgency": sev,
                "source": "dtc_reference",
                "synthesised": "no",
                "reviewed": "yes",
            })
    return out


def baseline(rows: list[dict], folds: int = 5) -> dict:
    import numpy as np
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import make_pipeline

    texts = [r["text"].lower() for r in rows]
    groups = [r["group_id"] for r in rows]
    out = {}
    for target in ("category", "urgency"):
        y = np.array([r[target] for r in rows])
        pred = np.empty(len(rows), dtype=object)
        for tr, te in GroupKFold(n_splits=min(folds, len(set(groups)))).split(texts, y, groups):
            clf = make_pipeline(
                TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, max_features=1200),
                GradientBoostingClassifier(random_state=0, n_estimators=30, subsample=0.8),
            )
            clf.fit([texts[i] for i in tr], y[tr])
            pred[te] = clf.predict([texts[i] for i in te])
        out[f"{target}_accuracy"] = round(float((pred == y).mean()), 3)
        if target == "urgency":
            crit = y == "critical"
            out["critical_false_negative_rate"] = round(float((pred[crit] != "critical").mean()), 3) if crit.any() else None
    return out


def xgboost_benchmark(rows: list[dict], embedder, folds: int = 5) -> dict:
    import numpy as np
    from scipy.sparse import csr_matrix, hstack
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.model_selection import GroupKFold
    from sklearn.preprocessing import LabelEncoder
    from xgboost import XGBClassifier

    texts = [r["text"].lower() for r in rows]
    groups = [r["group_id"] for r in rows]
    dense_all = np.asarray(embedder.encode([r["text"] for r in rows]), dtype=np.float32)

    out = {}
    for target in ("category", "urgency"):
        le = LabelEncoder()
        y = le.fit_transform([r[target] for r in rows])
        pred = np.zeros(len(rows), dtype=int)
        for tr, te in GroupKFold(n_splits=min(folds, len(set(groups)))).split(texts, y, groups):
            vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=2, max_features=1200, sublinear_tf=True)
            sp_tr = vec.fit_transform([texts[i] for i in tr])
            sp_te = vec.transform([texts[i] for i in te])
            X_tr = hstack([sp_tr, csr_matrix(dense_all[tr])]).tocsr()
            X_te = hstack([sp_te, csr_matrix(dense_all[te])]).tocsr()
            clf = XGBClassifier(
                n_estimators=50,
                max_depth=4,
                learning_rate=0.14,
                tree_method="hist",
                max_bin=64,
                n_jobs=4,
                random_state=42,
                eval_metric="mlogloss",
            )
            clf.fit(X_tr, y[tr])
            pred[te] = clf.predict(X_te)
        out[f"{target}_accuracy"] = round(float((pred == y).mean()), 3)
        if target == "urgency" and "critical" in le.classes_:
            crit_id = list(le.classes_).index("critical")
            crit = y == crit_id
            out["critical_false_negative_rate"] = round(float((pred[crit] != crit_id).mean()), 3) if crit.any() else None
    return out


def main() -> None:
    from autocare.platform.config import load_settings, triage_data_path
    from autocare.stage_04_embeddings_vectors.db import Database
    from autocare.stage_04_embeddings_vectors.ml import build_models
    from autocare.stage_05_retrieval.triage import data_fingerprint, read_labels, train

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--with-dtc", action="store_true")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--xgboost", action="store_true")
    ap.add_argument("--build-dataset", action="store_true")
    ap.add_argument("--max-per-category", type=int, default=220)
    ap.add_argument("--critical-recall", type=float, default=0.95)
    ap.add_argument("--critical-weight", type=float, default=3.5)
    a = ap.parse_args()

    if a.build_dataset:
        built = build_real_symptom_dataset(max_per_category=a.max_per_category)
        print(f"Built real multi-source triage dataset: {built}")

    s = load_settings()
    data = a.data or triage_data_path(s)
    rows = read_labels(data)
    file_fp = data_fingerprint(rows)
    if a.with_dtc:
        db = Database(s.database_url)
        extra = dtc_rows(db)
        print(f"+ {len(extra)} rows from the diagnostic-code reference")
        rows += extra

    embed_label = s.embedding_model if s.ml_backend != "lite" else "lite"
    print(f"Training on {len(rows)} examples from {data} with embedder {embed_label}")
    embedder, _ = build_models(s)
    model, rep = train(
        rows,
        embedder,
        embed_label,
        critical_recall_target=a.critical_recall,
        critical_weight=a.critical_weight,
    )

    print("\nGrouped cross-validation (out-of-fold):")
    print(f"  category accuracy  {rep['category_accuracy']:.3f}")
    print(f"  urgency accuracy   {rep['urgency_accuracy']:.3f}")
    print(f"  CRITICAL false-negative rate  {rep['critical_false_negative_rate']}   (critical predicted as low: {rep['critical_predicted_low']})")
    print(f"  critical threshold {rep['critical_threshold']}")
    print(f"  cross-language consistency  {rep['cross_language_consistency']}")

    if a.baseline:
        b = baseline(rows)
        rep["baseline_tfidf_gbt"] = b
        print(f"\nBaseline TF-IDF + gradient boosting: {b}")

    if a.xgboost:
        xgb = xgboost_benchmark(rows, embedder)
        rep["xgboost_dense_hybrid"] = xgb
        print(f"XGBoost + Dense Hybrid: {xgb}")

    model.meta["file_fingerprint"] = file_fp
    model.meta["with_dtc"] = a.with_dtc
    model.meta["embedding_model"] = embed_label
    model.meta["embedding_dim"] = int(embedder.dim)
    out = Path(a.out or s.triage_model_path)
    model.save(out)
    out.with_name(out.stem + "_report.json").write_text(json.dumps(model.meta, indent=2), encoding="utf-8")
    print(f"\nSaved {out} and {out.with_name(out.stem + '_report.json')}")
    print(f"Synthesised share of training data: {model.meta['synthesised_share']:.1%}")


if __name__ == "__main__":
    main()
