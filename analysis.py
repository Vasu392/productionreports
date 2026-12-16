"""All analysis lives here. Each build_* function returns a Section that both the
Streamlit app and the static HTML report render the same way."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from .config import THRESHOLDS as T
from .loader import Dataset

BAD, GOOD, WARN, BLUE, GREY = "#c8463d", "#2f8f5b", "#d08a1e", "#2f5d9e", "#8a8f98"
PALETTE = [BLUE, "#e07b39", "#3aa17e", "#8c5bb5", "#c94f7c", "#5c9fd6", "#a3a046", "#7a7a7a"]
px.defaults.template = "plotly_white"
px.defaults.color_discrete_sequence = PALETTE


# ----------------------------------------------------------------- structures
@dataclass
class Insight:
    level: str          # "bad" | "warn" | "good" | "info"
    area: str
    text: str
    weight: float = 1.0  # used to rank the executive summary


@dataclass
class Section:
    key: str
    title: str
    subtitle: str = ""
    kpis: list = field(default_factory=list)      # (label, value, note)
    figures: list = field(default_factory=list)   # (title, plotly fig)
    tables: list = field(default_factory=list)    # (title, DataFrame)
    insights: list = field(default_factory=list)  # Insight


def _fig(fig: go.Figure, height=360) -> go.Figure:
    fig.update_layout(template="plotly_white", height=height, autosize=True, margin=dict(l=10, r=10, t=30, b=10),
                      colorway=PALETTE, legend=dict(orientation="h", y=-0.2), font=dict(size=12))
    return fig


def fmt(n, d=0, suffix=""):
    if n is None or (isinstance(n, float) and (np.isnan(n) or np.isinf(n))):
        return "–"
    return f"{n:,.{d}f}{suffix}"


def _has(df: pd.DataFrame, *cols) -> bool:
    return not df.empty and all(c in df.columns for c in cols)


def _today(dsets) -> pd.Timestamp:
    """'Today' = latest timestamp seen in any sheet (keeps demo + stale data sensible)."""
    stamps = []
    for ds in dsets.values():
        if "timestamp" in ds.df.columns:
            stamps.append(ds.df["timestamp"].max())
    stamps = [s for s in stamps if pd.notna(s)]
    real_now = pd.Timestamp.now().normalize()
    return min(max(stamps), real_now + pd.Timedelta(days=1)) if stamps else real_now


# =========================================================== 1. ORDERS / SALES
def build_orders(d: dict[str, Dataset], today) -> Section:
    s = Section("orders", "Orders & Dispatch", "Order_List – what customers want vs what got packed")
    o = d["orders"].df.copy()
    if o.empty:
        s.insights.append(Insight("warn", "Orders", "Order_List is empty or could not be read."))
        return s
    o["kg"] = o["qty_kg"] if "qty_kg" in o else o.get("order_qty")
    if "order_qty" in o and "unit" in o:
        o["kg"] = o["kg"].fillna(o.loc[o["unit"].str.lower().eq("kg"), "order_qty"])
    o["packed_kg"] = o.get("packed_kg", pd.Series(np.nan, index=o.index))
    o["po_key"] = o.get("party", "").astype(str) + "#" + o.get("po_number", "").astype(str)
    o["fill"] = (o["packed_kg"].fillna(0) / o["kg"]).clip(upper=1.0)
    o["is_packed"] = o["fill"] >= 0.95
    o["overdue"] = (~o["is_packed"]) & (o.get("dispatch_date") < today)

    total_kg, packed = o["kg"].sum(), o["packed_kg"].fillna(0).sum()
    fill_rate = packed / total_kg * 100 if total_kg else np.nan
    n_over = int(o["overdue"].sum())
    s.kpis = [("Purchase orders", fmt(o["po_key"].nunique()), f"{len(o):,} order lines"),
              ("Ordered", fmt(total_kg / 1000, 1, " t"), "total tonnes"),
              ("Packed", fmt(packed / 1000, 1, " t"), f"{fmt(fill_rate,1)}% of ordered kg"),
              ("Overdue lines", fmt(n_over), "dispatch date passed, not packed"),
              ("Customers", fmt(o["party"].nunique() if "party" in o else np.nan), "")]

    if "po_date" in o:
        w = o.groupby(pd.Grouper(key="po_date", freq="W-MON")).agg(ordered=("kg", "sum"),
                                                                    packed=("packed_kg", "sum")).reset_index()
        f = go.Figure([go.Bar(x=w["po_date"], y=w["ordered"], name="Ordered kg", marker_color=BLUE),
                       go.Bar(x=w["po_date"], y=w["packed"], name="Packed kg", marker_color=GOOD)])
        s.figures.append(("Weekly ordered vs packed (kg)", _fig(f.update_layout(barmode="group"))))
    if "party" in o:
        p = o.groupby("party").agg(kg=("kg", "sum"), packed=("packed_kg", "sum")).sort_values("kg").tail(12)
        f = go.Figure([go.Bar(y=p.index, x=p["kg"], orientation="h", name="Ordered", marker_color=BLUE),
                       go.Bar(y=p.index, x=p["packed"], orientation="h", name="Packed", marker_color=GOOD)])
        s.figures.append(("Top customers – ordered vs packed kg", _fig(f.update_layout(barmode="overlay"), 380)))
        share = p["kg"].max() / total_kg * 100 if total_kg else 0
        if share > T["customer_concentration"]:
            s.insights.append(Insight("warn", "Sales", f"Customer concentration risk: {p['kg'].idxmax()} "
                                      f"is {share:.0f}% of all ordered kg.", 2))
    if "item_name" in o:
        it = o.groupby("item_name")["kg"].sum().sort_values().tail(15)
        s.figures.append(("Most-ordered items (kg)", _fig(px.bar(x=it.values, y=it.index, orientation="h",
                                                                 labels={"x": "kg", "y": ""}), 420)))
    if "thickness" in o:
        th = o.groupby(o["thickness"].astype(str))["kg"].sum().reset_index()
        s.figures.append(("Demand by thickness", _fig(px.pie(th, names="thickness", values="kg", hole=.5))))

    # orders at risk: open lines whose item has no finished stock
    fg = d["finished_goods"].df
    if _has(fg, "code", "current_stock") and "item_code" in o:
        open_ = o[~o["is_packed"]].copy()
        open_ = open_.merge(fg[["code", "current_stock"]], left_on="item_code", right_on="code", how="left")
        need = open_.groupby("item_code").agg(item=("item_name", "first"), open_kg=("kg", "sum"),
                                              stock=("current_stock", "first")).reset_index()
        need["shortfall_kg"] = (need["open_kg"] - need["stock"].fillna(0)).clip(lower=0)
        short = need[need["shortfall_kg"] > 0].sort_values("shortfall_kg", ascending=False)
        if len(short):
            s.tables.append(("Open orders not covered by finished stock (plan production for these)",
                             short.head(30).round(0)))
            s.insights.append(Insight("bad", "Planning", f"{len(short)} ordered items have less finished "
                                      f"stock than open orders – shortfall {short['shortfall_kg'].sum()/1000:,.1f} t.", 3))

    if n_over:
        cols = [c for c in ["po_number", "party", "po_date", "dispatch_date", "item_name", "kg", "packed_kg"] if c in o]
        od = o[o["overdue"]].copy()
        od["days_late"] = (today - od["dispatch_date"]).dt.days
        s.tables.append(("Overdue order lines", od.sort_values("days_late", ascending=False)[cols + ["days_late"]].head(50)))
        s.insights.append(Insight("bad", "Dispatch", f"{n_over} order lines ({o.loc[o['overdue'],'kg'].sum()/1000:,.1f} t) "
                                  f"are past dispatch date and not fully packed.", 3))
    if fill_rate >= 85:
        s.insights.append(Insight("good", "Dispatch", f"Strong fulfilment – {fill_rate:.0f}% of ordered kg already packed.", 2))
    elif fill_rate < 50:
        s.insights.append(Insight("bad", "Dispatch", f"Only {fill_rate:.0f}% of ordered kg has been packed.", 2.5))
    if o["packed_kg"].isna().all():
        s.insights.append(Insight("warn", "Data", "Packed_qty columns are blank – fulfilment cannot be tracked "
                                  "until packing is entered against each order line.", 2))
    return s


# =========================================================== 2. PRODUCTION
def build_production(d, today) -> Section:
    s = Section("production", "Production (Tube Mills)", "Packing tab – output, speed and scrap per machine, shift and operator")
    p = d["production"].df.copy()
    if p.empty:
        s.insights.append(Insight("warn", "Production", "Production (Packing) sheet is empty or unreadable."))
        return s
    p["when"] = p.get("start_time", p.get("timestamp"))
    if "timestamp" in p:
        p["when"] = p["when"].fillna(p["timestamp"])
    done = p[p.get("output_kg").notna()].copy() if "output_kg" in p else p.iloc[0:0]
    done["scrap_kg"] = done.get("scrap_kg", 0).fillna(0)
    open_jobs = p[p.get("stop_time").isna()] if "stop_time" in p else p.iloc[0:0]

    out, scrap = done["output_kg"].sum(), done["scrap_kg"].sum()
    hrs = done.loc[done["hours"] > 0, "hours"].sum() if "hours" in done else np.nan
    scrap_pct = scrap / (out + scrap) * 100 if out + scrap else np.nan
    last30 = done[done["when"] >= today - pd.Timedelta(days=30)]["output_kg"].sum()
    prev30 = done[(done["when"] < today - pd.Timedelta(days=30)) & (done["when"] >= today - pd.Timedelta(days=60))]["output_kg"].sum()
    s.kpis = [("Output", fmt(out / 1000, 1, " t"), f"{len(done):,} completed runs"),
              ("Last 30 days", fmt(last30 / 1000, 1, " t"),
               f"{(last30/prev30-1)*100:+.0f}% vs previous 30d" if prev30 else ""),
              ("Speed", fmt(out / hrs if hrs else np.nan, 0, " kg/h"), f"{fmt(hrs)} run hours"),
              ("Scrap", fmt(scrap_pct, 2, "%"), f"{fmt(scrap/1000,1)} t scrap"),
              ("Open jobs", fmt(len(open_jobs)), "no stop time entered")]

    daily = done.groupby(done["when"].dt.normalize())["output_kg"].sum().asfreq("D", fill_value=0)
    if len(daily):
        f = go.Figure([go.Bar(x=daily.index, y=daily.values, name="Daily kg", marker_color="#b9c8de"),
                       go.Scatter(x=daily.index, y=daily.rolling(7).mean(), name="7-day avg", line=dict(color=BLUE, width=3))])
        s.figures.append(("Daily production output (kg)", _fig(f)))

    if "machine_key" in done:
        m = done.groupby("machine_key").agg(output_kg=("output_kg", "sum"), hours=("hours", "sum"),
                                            scrap_kg=("scrap_kg", "sum"), runs=("output_kg", "size"),
                                            repairs=("repairs", "sum") if "repairs" in done else ("output_kg", "size"))
        m["kg_per_hr"] = m["output_kg"] / m["hours"].replace(0, np.nan)
        m["scrap_pct"] = m["scrap_kg"] / (m["output_kg"] + m["scrap_kg"]) * 100
        m = m.sort_index(key=lambda x: x.str.extract(r"(\d+)")[0].astype(float).fillna(999))
        colors = [BAD if v < m["kg_per_hr"].median() * .8 else GOOD if v > m["kg_per_hr"].median() * 1.1 else BLUE
                  for v in m["kg_per_hr"].fillna(0)]
        s.figures.append(("Speed by machine (kg per running hour)",
                          _fig(go.Figure(go.Bar(x=m.index, y=m["kg_per_hr"], marker_color=colors)))))
        sc = [BAD if v > T["scrap_pct_bad"] else GOOD for v in m["scrap_pct"].fillna(0)]
        f = go.Figure(go.Bar(x=m.index, y=m["scrap_pct"], marker_color=sc))
        f.add_hline(y=T["scrap_pct_bad"], line_dash="dash", line_color=BAD, annotation_text="limit")
        s.figures.append(("Scrap % by machine", _fig(f)))
        s.tables.append(("Machine scorecard", m.round(2).reset_index()))
        best, worst = m["kg_per_hr"].idxmax(), m["kg_per_hr"].idxmin()
        s.insights.append(Insight("good", "Production", f"{best} is the fastest mill at {m.loc[best,'kg_per_hr']:.0f} kg/h "
                                  f"– use its settings/crew as the benchmark.", 1.5))
        if m.loc[worst, "kg_per_hr"] < m["kg_per_hr"].median() * .8:
            s.insights.append(Insight("bad", "Production", f"{worst} runs at only {m.loc[worst,'kg_per_hr']:.0f} kg/h "
                                      f"({m.loc[worst,'kg_per_hr']/m['kg_per_hr'].median()*100:.0f}% of the median mill).", 2.5))
        high = m[m["scrap_pct"] > T["scrap_pct_bad"]]
        if len(high):
            s.insights.append(Insight("bad", "Scrap", "High scrap on " + ", ".join(f"{i} ({v:.1f}%)" for i, v in high["scrap_pct"].items())
                                      + f" – limit is {T['scrap_pct_bad']}%.", 3))
    if not np.isnan(scrap_pct) and scrap_pct <= T["scrap_pct_bad"] / 1.5:
        s.insights.append(Insight("good", "Scrap", f"Plant-wide scrap is low at {scrap_pct:.2f}%.", 1.5))

    if "shift" in done:
        sh = done.groupby("shift").agg(output_kg=("output_kg", "sum"), hours=("hours", "sum"))
        sh["kg_per_hr"] = sh["output_kg"] / sh["hours"].replace(0, np.nan)
        s.figures.append(("Shift comparison (kg/h)", _fig(px.bar(sh.reset_index(), x="shift", y="kg_per_hr", text_auto=".0f"), 300)))
        if len(sh) >= 2 and sh["kg_per_hr"].min() < sh["kg_per_hr"].max() * .85:
            s.insights.append(Insight("warn", "Production", f"Shift {sh['kg_per_hr'].idxmin()} is "
                                      f"{(1-sh['kg_per_hr'].min()/sh['kg_per_hr'].max())*100:.0f}% slower than shift {sh['kg_per_hr'].idxmax()}.", 1.5))
    if "operator" in done:
        op = done.groupby("operator").agg(runs=("output_kg", "size"), output_kg=("output_kg", "sum"),
                                          hours=("hours", "sum"), scrap_kg=("scrap_kg", "sum"))
        op["kg_per_hr"] = op["output_kg"] / op["hours"].replace(0, np.nan)
        op["scrap_pct"] = op["scrap_kg"] / (op["output_kg"] + op["scrap_kg"]) * 100
        s.tables.append(("Operator performance", op.sort_values("output_kg", ascending=False).round(2).reset_index()))

    if len(open_jobs):
        oj = open_jobs.copy()
        oj["age_hours"] = ((today - oj["when"]).dt.total_seconds() / 3600).round(1)
        stale = oj[oj["age_hours"] > T["open_job_hours"]]
        cols = [c for c in ["when", "machine_key", "coil_id", "finished_item", "operator", "age_hours"] if c in oj]
        s.tables.append(("Jobs started but never closed (no stop time)", oj.sort_values("age_hours", ascending=False)[cols].head(40)))
        if len(stale):
            s.insights.append(Insight("bad", "Data", f"{len(stale)} production jobs have been open more than "
                                      f"{T['open_job_hours']} h without stop time/output – output is under-reported.", 2))
    return s


# =========================================================== 3. QUALITY
PASS_WORDS = {"pass", "ok", "okay", "yes"}
FAIL_WORDS = {"fail", "not ok", "no", "reject"}


def _check_columns(df: pd.DataFrame, mapped: set) -> list[str]:
    cols = []
    for c in df.columns:
        if c in mapped:
            continue
        v = df[c].dropna().astype(str).str.strip().str.lower()
        if len(v) and v.isin(PASS_WORDS | FAIL_WORDS).mean() >= .8:
            cols.append(c)
    return cols


def _secs(x):
    try:
        h, m, s_ = [int(float(i)) for i in str(x).split(":")]
        return h * 3600 + m * 60 + s_
    except Exception:
        return np.nan


def build_quality(d, today) -> Section:
    s = Section("quality", "Quality (QC on Tube Mill)", "Quality tab – which checks fail, on which thickness, coil supplier and machine")
    ds = d["quality"]
    q = ds.df.copy()
    if q.empty:
        s.insights.append(Insight("warn", "Quality", "Quality sheet is empty or unreadable."))
        return s
    checks = _check_columns(q, set(ds.mapping) | {"machine_key"})
    if not checks:
        s.insights.append(Insight("warn", "Quality", "No Pass/Fail columns detected in the Quality sheet."))
        return s
    fail = q[checks].apply(lambda c: c.astype(str).str.strip().str.lower().isin(FAIL_WORDS))
    q["any_fail"] = fail.any(axis=1)
    q["n_fail"] = fail.sum(axis=1)
    pass_rate = (1 - q["any_fail"].mean()) * 100
    fr = (fail.mean() * 100).sort_values(ascending=False)
    q["secs"] = q["check_time"].map(_secs) if "check_time" in q else np.nan
    when = q.get("timestamp", q.get("date"))

    s.kpis = [("Inspections", fmt(len(q)), f"{q['coil_id'].nunique() if 'coil_id' in q else '–'} coils/items"),
              ("First-pass OK", fmt(pass_rate, 1, "%"), "all checks passed"),
              ("Worst check", fr.index[0][:22], f"{fr.iloc[0]:.1f}% fail"),
              ("Avg check time", fmt(q["secs"].mean() / 60, 1, " min"), "per inspection")]

    s.figures.append(("Failure rate by check (%)", _fig(go.Figure(go.Bar(
        y=fr.index[::-1], x=fr.values[::-1], orientation="h",
        marker_color=[BAD if v > T["qc_check_fail_bad"] else GOOD for v in fr.values[::-1]])), 340)))
    if when is not None:
        w = q.groupby(pd.Grouper(key=when.name, freq="W-MON"))["any_fail"].agg(["mean", "size"]).reset_index()
        w["pass_pct"] = (1 - w["mean"]) * 100
        w = w[w["size"] > 0]
        f = px.line(w, x=when.name, y="pass_pct", markers=True, labels={"pass_pct": "first-pass OK %", when.name: ""})
        f.add_hline(y=T["qc_pass_good"], line_dash="dash", line_color=GOOD, annotation_text="target")
        s.figures.append(("Weekly first-pass OK %", _fig(f)))
    if "thickness" in q:
        t = q.groupby(q["thickness"].astype(str))["any_fail"].agg(["mean", "size"]).reset_index()
        t["fail_pct"] = t["mean"] * 100
        s.figures.append(("Fail % by thickness", _fig(px.bar(t, x="thickness", y="fail_pct", text_auto=".1f",
                                                             hover_data=["size"]), 300)))

    # supplier link: Quality.Item_id -> Item_Master_up.item_id
    rm = d["raw_material"].df
    if _has(rm, "coil_id", "supplier") and "coil_id" in q:
        qs = q.merge(rm[["coil_id", "supplier"]].drop_duplicates("coil_id"), on="coil_id", how="left")
        sup = qs.groupby(qs["supplier"].fillna("Unknown"))["any_fail"].agg(["mean", "size"])
        sup = sup[sup["size"] >= 5]
        sup["fail_pct"] = sup["mean"] * 100
        if len(sup) > 1:
            s.figures.append(("Fail % by coil supplier (linked via coil item_id)",
                              _fig(px.bar(sup.reset_index(), x="supplier", y="fail_pct", text_auto=".1f",
                                          hover_data=["size"]), 300)))
            known = sup.drop(index="Unknown", errors="ignore")
            if len(known) > 1 and known["fail_pct"].max() > known["fail_pct"].median() * 1.25 \
                    and known["fail_pct"].max() - known["fail_pct"].median() >= 10:
                ws = known["fail_pct"].idxmax()
                s.insights.append(Insight("bad", "Supplier", f"Coils from {ws} fail QC {known.loc[ws,'fail_pct']:.0f}% of the time "
                                          f"vs {known['fail_pct'].median():.0f}% median – raise with supplier / inspect at inward.", 3))
    # machine link: Quality.Item_id -> Packing.item_id
    p = d["production"].df
    if _has(p, "coil_id", "machine_key") and "coil_id" in q:
        cm = p.dropna(subset=["machine_key"]).groupby("coil_id")["machine_key"].agg(lambda x: x.mode().iat[0]).rename("machine")
        qm = q.merge(cm, left_on="coil_id", right_index=True, how="left")
        mm = qm.groupby("machine")["any_fail"].agg(["mean", "size"])
        mm = mm[mm["size"] >= 5]
        if len(mm) > 1:
            mm["fail_pct"] = mm["mean"] * 100
            s.figures.append(("Fail % by tube mill (linked via coil item_id)",
                              _fig(px.bar(mm.reset_index(), x="machine", y="fail_pct", text_auto=".1f"), 300)))

    if "remarks" in q:
        r = q["remarks"].str.strip().str.title()
        r = r[~r.str.lower().isin(["na", "okay", "ok", "", "nan", "none"])].value_counts().head(10)
        if len(r):
            s.tables.append(("Most common QC remarks", r.rename_axis("remark").reset_index(name="count")))

    for c, v in fr.items():
        if v > T["qc_check_fail_bad"]:
            s.insights.append(Insight("bad", "Quality", f"'{c}' fails on {v:.0f}% of inspections – the #1 quality issue."
                                      if c == fr.index[0] else f"'{c}' fails on {v:.0f}% of inspections.", 3 if c == fr.index[0] else 2))
    good_checks = [c for c, v in fr.items() if v < 2]
    if good_checks:
        s.insights.append(Insight("good", "Quality", f"{len(good_checks)} checks are under 2% failure: " + ", ".join(good_checks[:4]) + ".", 1))
    if pass_rate >= T["qc_pass_good"]:
        s.insights.append(Insight("good", "Quality", f"First-pass OK rate is {pass_rate:.1f}%.", 2))
    else:
        s.insights.append(Insight("bad", "Quality", f"Only {pass_rate:.1f}% of inspections pass every check (target {T['qc_pass_good']}%).", 2.5))
    if q["secs"].notna().any() and q["secs"].mean() < 300:
        s.insights.append(Insight("good", "Quality", f"Inspections are quick – about {q['secs'].mean()/60:.1f} min each, with photos attached.", .5))
    return s


# =========================================================== 4. MACHINES & MAINTENANCE
def _bearing_count(text) -> int:
    if text is None or pd.isna(text):
        return 0
    nums = re.findall(r"\d{4,5}\s*[=\-x\*]\s*0*(\d{1,3})", str(text))
    if nums:
        return sum(int(n) for n in nums)
    m = re.search(r"(\d{1,3})\s*(?:bearing|pcs)", str(text), re.I)
    return int(m.group(1)) if m else 0


def build_machines(d, today) -> Section:
    s = Section("machines", "Machine Health & Maintenance", "Log of Machine, Preventive_Maintenance and PM_responses")
    log, pm, pr = d["machine_log"].df.copy(), d["pm"].df.copy(), d["pm_responses"].df.copy()
    bd = log[log.get("status", pd.Series(dtype=str)).str.lower().str.contains("break", na=False)] if not log.empty else log
    pr_done = pr.get("done", pd.Series(dtype=str)).astype(str).str.contains("हाँ|yes|done|ha", case=False, na=False) if not pr.empty else pd.Series(dtype=bool)

    s.kpis = [("Breakdowns logged", fmt(len(bd)), f"{bd['machine_key'].nunique() if 'machine_key' in bd else 0} machines"),
              ("Breakdowns (30d)", fmt((bd["timestamp"] >= today - pd.Timedelta(days=30)).sum() if "timestamp" in bd else np.nan), ""),
              ("PM jobs started", fmt(len(pm)), ""),
              ("Avg PM duration", fmt(pr.loc[pr_done, "days_taken"].mean() if "days_taken" in pr else np.nan, 2, " days"), "completed PMs")]

    if len(bd) and "machine_key" in bd:
        c = bd["machine_key"].value_counts().sort_values()
        s.figures.append(("Breakdowns per machine", _fig(go.Figure(go.Bar(
            y=c.index, x=c.values, orientation="h",
            marker_color=[BAD if v >= c.max() * .7 else BLUE for v in c.values])), 360)))
        top = c.index[-1]
        s.insights.append(Insight("bad", "Maintenance", f"{top} has the most breakdowns ({c.iloc[-1]}). "
                                  f"Top reasons there: " + ", ".join(bd.loc[bd['machine_key'] == top, 'reason'].dropna().value_counts().head(2).index) + ".", 3))
    if len(bd) and "reason" in bd:
        r = bd["reason"].dropna().str.upper().value_counts().head(10).sort_values()
        s.figures.append(("Breakdown reasons", _fig(px.bar(x=r.values, y=r.index, orientation="h", labels={"x": "count", "y": ""}), 340)))
        if len(r):
            s.insights.append(Insight("warn", "Maintenance", f"Most common breakdown cause: {r.index[-1]} ({r.iloc[-1]} times) – "
                                      f"target it in the PM checklist.", 2))
    if len(bd) and "action" in bd:
        pend = bd[bd["action"].str.lower().str.strip().isin(["no", "not taken yet", "pending"]) | bd["action"].isna()]
        if len(pend):
            cols = [c for c in ["timestamp", "machine", "reason", "action", "remark"] if c in pend]
            s.tables.append(("Breakdowns with no action taken", pend[cols].sort_values(cols[0], ascending=False)))
            s.insights.append(Insight("bad", "Maintenance", f"{len(pend)} logged breakdowns show no action taken.", 2.5))
    if len(bd) and "timestamp" in bd:
        mth = bd.groupby(bd["timestamp"].dt.to_period("M").astype(str)).size()
        s.figures.append(("Breakdowns per month", _fig(px.bar(x=mth.index, y=mth.values, labels={"x": "", "y": "breakdowns"}), 280)))

    # PM status
    if not pm.empty and "pm_id" in pm:
        latest = pr.assign(is_done=pr_done).sort_values("timestamp").groupby("pm_id").tail(1) if "pm_id" in pr else pd.DataFrame()
        st = pm.merge(latest[["pm_id", "is_done", "days_taken"]] if len(latest) else pd.DataFrame(columns=["pm_id", "is_done", "days_taken"]),
                      on="pm_id", how="left")
        st["is_done"] = st["is_done"].astype("boolean").fillna(False)
        start = st.get("start", st.get("timestamp"))
        st["open_days"] = (today - start).dt.days
        open_pm = st[~st["is_done"].astype(bool)]
        stale = open_pm[open_pm["open_days"] > T["pm_open_days"]]
        s.kpis.append(("PM still open", fmt(len(open_pm)), f"{len(stale)} older than {T['pm_open_days']} days"))
        if len(stale):
            cols = [c for c in ["pm_id", "machine", "start", "fitter", "open_days"] if c in stale]
            s.tables.append(("Preventive maintenance not closed", stale.sort_values("open_days", ascending=False)[cols]))
            s.insights.append(Insight("bad", "Maintenance", f"{len(stale)} preventive-maintenance jobs have no 'done' response "
                                      f"after {T['pm_open_days']}+ days – close them in PM_responses or chase the fitter.", 2))
        done_rate = st["is_done"].astype(bool).mean() * 100
        if done_rate >= 80:
            s.insights.append(Insight("good", "Maintenance", f"{done_rate:.0f}% of PM jobs are confirmed complete – "
                                      f"good discipline in the PM response form.", 1.5))

    # bearings and spares
    if "bearings" in pr:
        pr["bearing_qty"] = pr["bearings"].map(_bearing_count)
        b = pr[pr["bearing_qty"] > 0].groupby("machine_key")["bearing_qty"].sum().sort_values(ascending=False)
        if len(b):
            s.figures.append(("Bearings replaced per machine (from PM responses)",
                              _fig(px.bar(x=b.index, y=b.values, labels={"x": "", "y": "bearings"}), 280)))
            s.insights.append(Insight("warn", "Maintenance", f"{b.index[0]} consumed {int(b.iloc[0])} bearings in PM – "
                                      f"check alignment/lubrication, recurring bearing failure is a root cause signal.", 1.5))

    # machine health scorecard = log + PM + production
    keys = set(bd.get("machine_key", pd.Series(dtype=str)).dropna()) | set(pm.get("machine_key", pd.Series(dtype=str)).dropna())
    prod = d["production"].df
    if _has(prod, "machine_key"):
        keys |= set(prod["machine_key"].dropna())
    keys = sorted([k for k in keys if k.startswith("TM")], key=lambda k: int(re.sub(r"\D", "", k) or 0)) + \
        sorted([k for k in keys if not k.startswith("TM")])
    if keys:
        card = pd.DataFrame(index=keys)
        if len(bd) and "machine_key" in bd:
            card["breakdowns"] = bd.groupby("machine_key").size()
            card["last_breakdown"] = bd.groupby("machine_key")["timestamp"].max().dt.date
        if "machine_key" in pm:
            card["pm_jobs"] = pm.groupby("machine_key").size()
            card["last_pm"] = pm.groupby("machine_key")[("start" if "start" in pm else "timestamp")].max().dt.date
        if _has(prod, "machine_key", "output_kg"):
            g = prod.groupby("machine_key").agg(out=("output_kg", "sum"), h=("hours", "sum"))
            card["output_t"] = (g["out"] / 1000).round(1)
            card["kg_per_hr"] = (g["out"] / g["h"].replace(0, np.nan)).round(0)
        card = card.fillna({"breakdowns": 0, "pm_jobs": 0})
        s.tables.insert(0, ("Machine health scorecard (breakdowns + PM + output)", card.reset_index(names="machine")))
        if "last_pm" in card and "breakdowns" in card:
            cutoff = (today - pd.Timedelta(days=T["pm_lookback_days"])).date()
            no_pm = card[(card["breakdowns"] > 0) & (card["last_pm"].isna() | (card["last_pm"].astype(object) < cutoff))]
            if len(no_pm):
                s.insights.append(Insight("bad", "Maintenance", f"{', '.join(no_pm.index[:6])} had breakdowns but no PM in the last "
                                          f"{T['pm_lookback_days']} days.", 2))
    return s


# =========================================================== 5. INVENTORY
def build_inventory(d, today) -> Section:
    s = Section("inventory", "Inventory – Finished Goods & Consumables", "Finished_Goods, Consumable, Consumable_out")
    fg, c, co = d["finished_goods"].df.copy(), d["consumable"].df.copy(), d["consumable_out"].df.copy()
    o = d["orders"].df

    if not fg.empty and "current_stock" in fg:
        fg["current_stock"] = fg["current_stock"].fillna(0)
        in_stock = fg[fg["current_stock"] > 0]
        msl_set = (fg.get("msl", pd.Series(0, index=fg.index)).fillna(0) > 0).sum()
        s.kpis += [("FG items", fmt(len(fg)), f"{len(in_stock)} with stock"),
                   ("FG stock", fmt(fg["current_stock"].sum() / 1000, 1, " t"), ""),
                   ("FG WIP", fmt(fg["wip"].sum() / 1000 if "wip" in fg else np.nan, 1, " t"), "work in progress"),
                   ("Items with MSL set", f"{msl_set}/{len(fg)}", "minimum stock level")]
        top = in_stock.sort_values("current_stock").tail(15)
        name = "item_name" if "item_name" in fg else "code"
        s.figures.append(("Biggest finished-goods stock (kg)", _fig(px.bar(top, x="current_stock", y=name, orientation="h",
                                                                            labels={"current_stock": "kg", name: ""}), 420)))
        if msl_set == 0:
            s.insights.append(Insight("bad", "Inventory", "MSL is 0/blank for every finished-goods item, so no automatic "
                                      "'reorder/produce' alert is possible. Set MSL = daily demand × lead time × safety factor.", 2.5))
        elif msl_set:
            below = fg[(fg["msl"] > 0) & (fg["current_stock"] < fg["msl"])]
            if len(below):
                s.tables.append(("Finished goods below MSL", below[[name, "current_stock", "msl"]]))
                s.insights.append(Insight("bad", "Inventory", f"{len(below)} finished-goods items are below MSL.", 2.5))
        # dead stock: stock but no orders in last 60 days
        if _has(o, "item_code", "po_date") and "code" in fg:
            recent = set(o.loc[o["po_date"] >= today - pd.Timedelta(days=60), "item_code"])
            dead = in_stock[~in_stock["code"].isin(recent)].sort_values("current_stock", ascending=False)
            if len(dead):
                s.tables.append(("Slow-moving stock – no order in 60 days", dead[["code", name, "current_stock"]].head(25)))
                s.insights.append(Insight("warn", "Inventory", f"{len(dead)} items hold {dead['current_stock'].sum()/1000:,.1f} t "
                                          f"with no order in 60 days – push to sales or stop producing.", 2))

    if not c.empty:
        filled = {f: c[f].notna().mean() * 100 for f in ["current_stock", "msl", "uom", "lead_time"] if f in c}
        s.kpis.append(("Consumable items", fmt(len(c)), f"{c['category'].nunique() if 'category' in c else ''} categories"))
        gaps = [f"{k} {v:.0f}% filled" for k, v in filled.items() if v < 50]
        if gaps:
            s.insights.append(Insight("bad", "Inventory", "Consumable master is incomplete (" + ", ".join(gaps) +
                                      ") – stock-out of flap wheels/bearings cannot be predicted.", 2))
    if not co.empty and "out_qty" in co:
        s.kpis.append(("Consumable issues", fmt(len(co)), f"{fmt(co['out_qty'].clip(lower=0).sum())} units issued"))
        name = "item_name" if "item_name" in co else "item_code"
        top = co.groupby(name)["out_qty"].sum().sort_values().tail(15)
        s.figures.append(("Most consumed consumables (qty)", _fig(px.bar(x=top.values, y=top.index, orientation="h",
                                                                         labels={"x": "qty", "y": ""}), 420)))
        if _has(co, "timestamp", "category"):
            mc = co.groupby([co["timestamp"].dt.to_period("M").astype(str), "category"])["out_qty"].sum().reset_index()
            s.figures.append(("Consumable usage per month by category",
                              _fig(px.bar(mc, x="timestamp", y="out_qty", color="category", labels={"timestamp": ""}))))
        neg = co[co["out_qty"] < 0]
        if len(neg):
            cols = [x for x in ["timestamp", "item_code", name, "out_qty", "out_by"] if x in neg]
            s.tables.append(("Negative consumable out entries (returns or typos?)", neg[cols]))
            s.insights.append(Insight("warn", "Data", f"{len(neg)} Consumable_out rows have a negative quantity – "
                                      f"use a separate 'return' entry so stock stays auditable.", 1.5))
        if "out_by" in co:
            ob = co["out_by"].str.upper().str.strip()
            weird = ob[ob.str.fullmatch(r"EMP0*", na=False)]
            if len(weird):
                s.insights.append(Insight("warn", "Data", f"{len(weird)} consumable issues are booked to a placeholder employee "
                                          f"('EMP00') – accountability is lost.", 1))
    return s


# =========================================================== 6. RAW MATERIAL
def build_raw(d, today) -> Section:
    s = Section("raw", "Raw Material (Coils)", "Item_Master_up – coil inward, suppliers and coil utilisation")
    rm, p = d["raw_material"].df.copy(), d["production"].df
    if rm.empty:
        s.insights.append(Insight("warn", "Raw material", "Item_Master_up is empty or unreadable."))
        return s
    used = set(p["coil_id"].dropna()) if "coil_id" in p else set()
    rm["used"] = rm["coil_id"].isin(used)
    rm["age_days"] = (today - rm["timestamp"]).dt.days if "timestamp" in rm else np.nan
    wt = "net_wt" if "net_wt" in rm else None
    s.kpis = [("Coils received", fmt(len(rm)), f"{fmt(rm[wt].sum()/1000,1)} t net" if wt else ""),
              ("Coils used", fmt(rm["used"].sum()), f"{rm['used'].mean()*100:.0f}% of received"),
              ("Unused coils", fmt((~rm["used"]).sum()), f"{fmt(rm.loc[~rm['used'], wt].sum()/1000,1)} t" if wt else ""),
              ("Suppliers", fmt(rm["supplier"].nunique() if "supplier" in rm else np.nan), "")]
    if "timestamp" in rm and wt:
        m = rm.groupby([rm["timestamp"].dt.to_period("M").astype(str)] + (["supplier"] if "supplier" in rm else []))[wt].sum().reset_index()
        s.figures.append(("Coil inward per month (kg)", _fig(px.bar(m, x="timestamp", y=wt, color="supplier" if "supplier" in m else None,
                                                                    labels={"timestamp": "", wt: "kg"}))))
    if "thickness" in rm and wt:
        t = rm.groupby(rm["thickness"].astype(str))[wt].sum().reset_index()
        s.figures.append(("Inward by thickness (kg)", _fig(px.pie(t, names="thickness", values=wt, hole=.5), 300)))
    old = rm[(~rm["used"]) & (rm["age_days"] > T["coil_aging_days"])]
    if len(old):
        cols = [c for c in ["coil_id", "timestamp", "supplier", "batch", "grade", "thickness", "width", "net_wt", "age_days"] if c in old]
        s.tables.append((f"Coils in stock > {T['coil_aging_days']} days (not yet used in production)",
                         old.sort_values("age_days", ascending=False)[cols].head(50)))
        s.insights.append(Insight("warn", "Raw material", f"{len(old)} coils ({old[wt].sum()/1000:,.1f} t) received more than "
                                  f"{T['coil_aging_days']} days ago have never been used – blocked working capital.", 2))
    if "supplier" in rm:
        sh = rm["supplier"].replace({"-": "Unknown"}).value_counts(normalize=True)
        if "Unknown" in sh and sh["Unknown"] > .2:
            s.insights.append(Insight("warn", "Data", f"{sh['Unknown']*100:.0f}% of coils have no supplier name ('-'), "
                                      f"so supplier quality cannot be tracked for them.", 1.5))
    if rm["used"].mean() > .8:
        s.insights.append(Insight("good", "Raw material", "Coil traceability works – most received coil IDs appear in production.", 1))
    return s


# =========================================================== 7. SALES MEETINGS
def build_meetings(d, today) -> Section:
    s = Section("meetings", "Sales Meetings", "Daily_Meeting_Tracking_Sheet")
    m = d["meeting"].df
    if m.empty:
        s.kpis = [("Meetings logged", "0", "")]
        s.insights.append(Insight("bad", "Sales", "No sales meetings are logged at all. Pipeline, follow-ups and quotes "
                                  "are invisible – make the meeting form mandatory for the sales team.", 2.5))
        return s
    s.kpis = [("Meetings", fmt(len(m)), ""),
              ("Sales people", fmt(m["emp_name"].nunique() if "emp_name" in m else np.nan), ""),
              ("Last 7 days", fmt((m["timestamp"] >= today - pd.Timedelta(days=7)).sum() if "timestamp" in m else np.nan), "")]
    if "emp_name" in m:
        e = m["emp_name"].value_counts()
        s.figures.append(("Meetings per salesperson", _fig(px.bar(x=e.index, y=e.values, labels={"x": "", "y": "meetings"}), 280)))
    if "stage" in m:
        st = m["stage"].value_counts()
        s.figures.append(("Pipeline stage", _fig(go.Figure(go.Funnel(y=st.index, x=st.values)), 300)))
    if "outcome" in m:
        oc = m["outcome"].value_counts().reset_index()
        s.figures.append(("Meeting outcome", _fig(px.pie(oc, names=oc.columns[0], values="count", hole=.5), 300)))
    if "follow_up" in m:
        od = m[(m["follow_up"] < today) & (~m.get("status", pd.Series("", index=m.index)).str.lower().str.contains("close|won|lost", na=False))]
        if len(od):
            s.tables.append(("Overdue follow-ups", od))
            s.insights.append(Insight("bad", "Sales", f"{len(od)} customer follow-ups are overdue.", 2))
    return s


# =========================================================== 8. DATA QUALITY
JUNK = re.compile(r"^(?:[bcdfghjklmnpqrstvwxz]{3,8}|test\w*|abcd?|asdf\w*|qwert\w*|sdf\w*|xyz|[a-z](?:,[a-z])+,?)$")
FREE_TEXT = {"remark", "remarks", "work", "action", "spares", "bearings", "roll_polish", "reason",
             "item_name", "finished_item", "used_for", "supplier", "party", "out_by"}


def build_data_quality(d, today) -> Section:
    s = Section("data", "Data Health", "Is every sheet being filled, and filled correctly?")
    rows = []
    for k, ds in d.items():
        df = ds.df
        last = df["timestamp"].max() if "timestamp" in df.columns and len(df) else pd.NaT
        junk = 0
        for c in [c for c in df.columns if c in FREE_TEXT]:
            junk += df[c].dropna().astype(str).str.strip().str.match(JUNK).sum()  # case-sensitive: typed test values are lowercase
        mapped = [f for f in ds.mapping if f in df.columns]
        blank = df[mapped].isna().mean().mean() * 100 if mapped and len(df) else np.nan
        rows.append({"sheet": k, "rows": len(df), "last_entry": last.date() if pd.notna(last) else None,
                     "days_since_last": (today - last).days if pd.notna(last) else None,
                     "blank_cells_%": round(blank, 1) if not np.isnan(blank) else None,
                     "junk_entries": int(junk), "unmatched_fields": ", ".join(ds.missing) or "",
                     "error": ds.error or ""})
        if ds.error:
            s.insights.append(Insight("bad", "Data", f"Sheet '{k}' could not be loaded: {ds.error[:120]}", 3))
        if junk:
            s.insights.append(Insight("warn", "Data", f"'{k}' contains {junk} test/junk entries (e.g. 'sdfres', 'gfdx') – delete them.", 1))
        if pd.notna(last) and (today - last).days > 7 and len(df):
            s.insights.append(Insight("warn", "Data", f"'{k}' has not been updated for {(today - last).days} days.", 1.5))
    tbl = pd.DataFrame(rows)
    s.tables.append(("Sheet health", tbl))
    s.kpis = [("Sheets loaded", f"{(tbl['error'] == '').sum()}/{len(tbl)}", ""),
              ("Total rows", fmt(tbl["rows"].sum()), ""),
              ("Junk entries", fmt(tbl["junk_entries"].sum()), "test values to clean")]
    o = d["orders"].df
    if _has(o, "po_number", "party", "item_code"):
        dup = o.duplicated(subset=["po_number", "party", "item_code"], keep=False).sum()
        if dup:
            s.insights.append(Insight("warn", "Data", f"{dup} order lines are duplicated (same PO, party, item).", 1.5))
    log, prod = d["machine_log"].df, d["production"].df
    if _has(log, "machine") and _has(prod, "machine"):
        if log["machine"].str.contains("Tube Mill", na=False).any() and prod["machine"].str.match(r"TM\d", na=False).any():
            s.insights.append(Insight("info", "Data", "Machine names differ between sheets ('Tube Mill 7' vs 'TM7'). "
                                      "The report normalises them, but use one dropdown list in all forms.", .5))
    return s


# =========================================================== EXECUTIVE SUMMARY
def build_all(d: dict[str, Dataset]) -> tuple[list[Section], pd.Timestamp]:
    today = _today(d)
    builders = [build_orders, build_production, build_quality, build_machines, build_inventory,
                build_raw, build_meetings, build_data_quality]
    sections = []
    for b in builders:
        try:
            sections.append(b(d, today))
        except Exception as e:  # never let one section break the report
            sec = Section(b.__name__.replace("build_", ""), b.__name__.replace("build_", "").title())
            sec.insights.append(Insight("warn", "Report", f"Section failed: {type(e).__name__}: {e}"))
            sections.append(sec)

    allins = [i for sec in sections for i in sec.insights]
    bad = sorted([i for i in allins if i.level == "bad"], key=lambda i: -i.weight)
    warn = sorted([i for i in allins if i.level == "warn"], key=lambda i: -i.weight)
    good = sorted([i for i in allins if i.level == "good"], key=lambda i: -i.weight)
    ov = Section("overview", "Executive Summary", f"Data up to {today:%d %b %Y}")
    pick = {sec.key: sec for sec in sections}
    for key, idx in [("production", 0), ("production", 3), ("orders", 2), ("orders", 3), ("quality", 1), ("machines", 1)]:
        if key in pick and len(pick[key].kpis) > idx:
            ov.kpis.append(pick[key].kpis[idx])
    ov.kpis.insert(0, ("Findings", f"{len(bad)} / {len(warn)} / {len(good)}", "problems / watch / wins"))
    ov.insights = bad + warn + good
    return [ov] + sections, today
