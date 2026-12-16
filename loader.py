"""Load every Google Sheet tab into a cleaned pandas DataFrame.

Three modes:
  * "service_account" – private sheets, read with a Google service account (recommended)
  * "public"          – sheets shared as "Anyone with the link can view"
  * "demo"            – synthetic data, so the app runs with no credentials
"""
from __future__ import annotations

import io
import json
import os
import re
from dataclasses import dataclass, field

import pandas as pd

from .config import DATASETS, SPREADSHEETS


# ----------------------------------------------------------------- helpers
def _norm(s: str) -> str:
    return re.sub(r"[\s_\-\.]+", "", str(s).strip().lower())


def resolve_columns(columns, colmap: dict) -> dict:
    """Map canonical field -> real header using 3 passes: exact, startswith, contains."""
    normed = {c: _norm(c) for c in columns}
    found, used = {}, set()
    for mode in ("exact", "start", "contains"):
        for field_, keywords in colmap.items():
            if field_ in found:
                continue
            for kw in keywords:
                k = _norm(kw)
                if mode == "contains" and len(k) < 3:
                    continue
                for col, n in normed.items():
                    if col in used or not n:
                        continue
                    ok = (n == k) if mode == "exact" else n.startswith(k) if mode == "start" else k in n
                    if ok:
                        found[field_] = col
                        used.add(col)
                        break
                if field_ in found:
                    break
    return found


def to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(
        s.astype(str).str.replace(",", "", regex=False).str.strip().replace({"": None, "nan": None}),
        errors="coerce",
    )


def to_dt(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.astype(str).str.strip().replace({"": None, "nan": None}),
                          dayfirst=True, errors="coerce")


def machine_key(name) -> str | None:
    """'TM7', 'Tube Mill 7', 'tm 07' -> 'TM7'. Other machines are upper-cased as is."""
    if name is None or (isinstance(name, float) and pd.isna(name)):
        return None
    s = str(name).strip()
    if not s:
        return None
    m = re.match(r"^\s*(?:tm|tube\s*mill)\s*0*(\d+)\s*$", s, re.I)
    if m:
        return f"TM{int(m.group(1))}"
    return s.upper()


NUMERIC_FIELDS = {
    "order_qty", "qty_kg", "packed_kg", "packed_pcs", "thickness", "price", "production_qty",
    "total_out", "current_stock", "msl", "daily_consumption", "lead_time", "cost_price", "wip",
    "weight_per_piece", "one_time_stock", "total_in", "safety_factor", "required_qty", "out_qty",
    "input_kg", "hours", "output_kg", "pcs", "scrap_kg", "scrap_length", "repairs", "width",
    "length", "slits", "net_wt", "gross_wt", "frequency", "days_required", "days_taken",
    "quantity", "rate", "po_number",
}
DATE_FIELDS = {
    "timestamp", "po_date", "dispatch_date", "packing_date", "date", "start_time", "stop_time",
    "start", "follow_up",
}


@dataclass
class Dataset:
    key: str
    df: pd.DataFrame
    mapping: dict = field(default_factory=dict)
    missing: list = field(default_factory=list)
    error: str | None = None
    raw_rows: int = 0


def prepare(key: str, raw: pd.DataFrame) -> Dataset:
    _, _, colmap = DATASETS[key]
    raw = raw.copy()
    raw.columns = [str(c).strip() for c in raw.columns]
    # drop fully empty rows
    raw = raw.replace(r"^\s*$", pd.NA, regex=True).dropna(how="all")
    mapping = resolve_columns(raw.columns, colmap)
    df = raw.rename(columns={v: k for k, v in mapping.items()})
    for f in mapping:
        if f in NUMERIC_FIELDS:
            df[f] = to_num(df[f])
        elif f in DATE_FIELDS:
            df[f] = to_dt(df[f])
        else:
            df[f] = df[f].astype("string").str.strip()
    if "machine" in df.columns:
        df["machine_key"] = df["machine"].map(machine_key)
    missing = [f for f in colmap if f not in mapping]
    return Dataset(key, df.reset_index(drop=True), mapping, missing, None, len(raw))


def _frame_from_values(values: list[list[str]]) -> pd.DataFrame:
    if not values:
        return pd.DataFrame()
    header, seen = [], {}
    for i, h in enumerate(values[0]):
        h = (h or "").strip() or f"col_{i+1}"
        if h in seen:
            seen[h] += 1
            h = f"{h}_{seen[h]}"
        else:
            seen[h] = 0
        header.append(h)
    rows = [r + [""] * (len(header) - len(r)) for r in values[1:]]
    return pd.DataFrame([r[: len(header)] for r in rows], columns=header)


def _sheet_id(sheet_key: str, overrides: dict | None) -> str:
    spec = SPREADSHEETS[sheet_key]
    val = (overrides or {}).get(spec["env"]) or os.environ.get(spec["env"]) or spec["id"]
    m = re.search(r"/d/([a-zA-Z0-9\-_]+)", val)  # allow full URLs
    return m.group(1) if m else val


# ----------------------------------------------------------------- loaders
def load_all(mode: str = "demo", creds: dict | str | None = None,
             overrides: dict | None = None) -> dict[str, Dataset]:
    if mode == "demo":
        from .demo_data import make_demo
        return {k: prepare(k, v) for k, v in make_demo().items()}

    out: dict[str, Dataset] = {}
    client, books = None, {}
    if mode == "service_account":
        try:
            import gspread
            if isinstance(creds, str):
                creds = json.loads(creds)
            client = gspread.service_account_from_dict(dict(creds))
        except Exception as e:
            msg = f"Service-account login failed – {type(e).__name__}: {e}"
            return {k: Dataset(k, pd.DataFrame(), {}, [], msg) for k in DATASETS}

    for key, (sheet_key, tab, _) in DATASETS.items():
        try:
            sid = _sheet_id(sheet_key, overrides)
            if mode == "service_account":
                if sid not in books:
                    books[sid] = client.open_by_key(sid)
                raw = _frame_from_values(books[sid].worksheet(tab).get_all_values())
            else:  # public CSV export by tab name
                import requests
                url = f"https://docs.google.com/spreadsheets/d/{sid}/gviz/tq?tqx=out:csv&sheet={requests.utils.quote(tab)}"
                r = requests.get(url, timeout=60)
                r.raise_for_status()
                raw = pd.read_csv(io.StringIO(r.text), dtype=str, keep_default_na=False)
            out[key] = prepare(key, raw)
        except Exception as e:  # keep going – one broken tab must not kill the report
            out[key] = Dataset(key, pd.DataFrame(), {}, [], f"{type(e).__name__}: {e}")
    return out
