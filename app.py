"""Factory Performance Dashboard – Streamlit app.

Run locally:   streamlit run app.py
Deploy:        push to GitHub -> share.streamlit.io -> New app -> main file: app.py
"""
import html
import json
import os
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from src.analysis import build_all
from src.config import DATASETS
from src.loader import load_all

st.set_page_config(page_title="Premier Steel – Factory Report", page_icon="🏭", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.4rem;}
.kpis {display:grid; grid-template-columns:repeat(auto-fill,minmax(190px,1fr)); gap:10px; margin:6px 0 18px;}
.kpi {background:#f6f7f9; border:1px solid #e6e8ec; border-radius:10px; padding:10px 14px;}
.kpi .l {font-size:.82rem; color:#5b6270;}
.kpi .v {font-size:1.55rem; font-weight:700; line-height:1.25; margin:2px 0; word-break:break-word;}
.kpi .n {font-size:.78rem; color:#6b7280;}
.kpi .n.up {color:#2f8f5b;} .kpi .n.down {color:#c8463d;}
.ins {border-left:5px solid; padding:8px 12px; margin:6px 0; border-radius:6px; font-size:0.95rem;}
.ins.bad  {border-color:#c8463d; background:#fbeceb;}
.ins.warn {border-color:#d08a1e; background:#fdf4e6;}
.ins.good {border-color:#2f8f5b; background:#e9f5ee;}
.ins.info {border-color:#2f5d9e; background:#eaf0f8;}
.ins small {color:#666; text-transform:uppercase; letter-spacing:.04em; margin-right:6px;}
</style>""", unsafe_allow_html=True)


def _secret(key, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return os.environ.get(key.upper(), default)


# ------------------------------------------------------------- password gate
pwd = _secret("app_password")
if pwd and not st.session_state.get("authed"):
    st.title("🏭 Factory Performance Report")
    if st.text_input("Password", type="password") == str(pwd):
        st.session_state.authed = True
        st.rerun()
    st.stop()


# ------------------------------------------------------------- data source
def _creds():
    c = _secret("gcp_service_account")
    if c and "..." not in str(dict(c).get("private_key", "...")):
        return dict(c)
    env = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    return json.loads(env) if env else None


def _section(name):
    try:
        return {k: (dict(v) if hasattr(v, "keys") else v) for k, v in dict(st.secrets.get(name, {})).items()}
    except Exception:
        return {}


creds = _creds()
modes = (["service_account"] if creds else []) + ["public"]
labels = {"service_account": "Google Sheets (service account)", "public": "Google Sheets (public link)"}


@st.cache_data(ttl=600, show_spinner="Reading Google Sheets…")
def get_data(mode):
    if os.environ.get("FACTORY_DEMO"):  # developer testing only – never shown to users
        mode = "demo"
    return load_all(mode, creds, _section("sheets"), _section("columns"), _section("gids"))


# ------------------------------------------------------------- date range
TODAY = pd.Timestamp.now(tz="Asia/Kolkata").date()


def fy_start(d: date) -> date:          # Indian financial year starts 1 April
    return date(d.year if d.month >= 4 else d.year - 1, 4, 1)


def q_start(d: date) -> date:           # FY quarters: Apr, Jul, Oct, Jan
    m = ((d.month - 1) // 3) * 3 + 1
    return date(d.year, m, 1)


first_of_month = TODAY.replace(day=1)
last_month_end = first_of_month - timedelta(days=1)
PRESETS = {
    "Today": (TODAY, TODAY),
    "Yesterday": (TODAY - timedelta(days=1), TODAY - timedelta(days=1)),
    "Last 7 days": (TODAY - timedelta(days=6), TODAY),
    "Last 30 days": (TODAY - timedelta(days=29), TODAY),
    "This month": (first_of_month, TODAY),
    "Last month": (last_month_end.replace(day=1), last_month_end),
    "This quarter": (q_start(TODAY), TODAY),
    "This financial year": (fy_start(TODAY), TODAY),
    "Last financial year": (date(fy_start(TODAY).year - 1, 4, 1), fy_start(TODAY) - timedelta(days=1)),
    "All time": (None, TODAY),
    "Custom…": None,
}

with st.sidebar:
    st.header("🏭 Factory Report")
    mode = st.radio("Data source", modes, format_func=labels.get) if len(modes) > 1 else modes[0]
    if len(modes) == 1:
        st.caption(f"Data source: {labels[mode]}")

    preset = st.selectbox("📅 Period", list(PRESETS), index=list(PRESETS).index("Last 30 days"))
    if preset == "Custom…":
        rng = st.date_input("From – To", (TODAY - timedelta(days=29), TODAY), max_value=TODAY, format="DD/MM/YYYY")
        start, end = (rng[0], rng[1]) if isinstance(rng, (list, tuple)) and len(rng) == 2 else (rng[0] if isinstance(rng, (list, tuple)) else rng, TODAY)
    else:
        start, end = PRESETS[preset]
    st.caption("Stock, open orders and unfinished maintenance always use all data. "
               "% changes compare with the same-length period before.")

    if st.button("🔄 Refresh data", width="stretch"):
        st.cache_data.clear()

dsets = get_data(mode)
sections, today = build_all(dsets, pd.Timestamp(start) if start else None, pd.Timestamp(end))

with st.sidebar:
    page = st.radio("Section", [s.title for s in sections] + ["Data Check"])
    period_txt = f"{start:%d %b %Y} – {end:%d %b %Y}" if start else f"All data up to {end:%d %b %Y}"
    st.caption(f"**{period_txt}** · data cached 10 min")


# ------------------------------------------------------------- rendering
def insight_html(i):
    return f'<div class="ins {i.level}"><small>{html.escape(i.area)}</small>{html.escape(i.text)}</div>'


def kpi_html(kpis):
    cards = []
    for label, value, note in kpis:
        n = str(note or "")
        cls = "" if n.startswith(("+0%", "-0%")) else "up" if n.startswith("+") else "down" if n.startswith("-") else ""
        cards.append(f'<div class="kpi"><div class="l">{html.escape(label)}</div><div class="v">{html.escape(str(value))}</div>'
                     f'<div class="n {cls}">{html.escape(note or "")}</div></div>')
    return f'<div class="kpis">{"".join(cards)}</div>'


def render(sec):
    st.title(sec.title)
    st.caption(f"{sec.subtitle}  ·  **{period_txt}**" if sec.key != "overview" else sec.subtitle)
    if sec.kpis:
        st.markdown(kpi_html(sec.kpis), unsafe_allow_html=True)

    if sec.key == "overview":
        bad = [i for i in sec.insights if i.level == "bad"]
        warn = [i for i in sec.insights if i.level in ("warn", "info")]
        good = [i for i in sec.insights if i.level == "good"]
        a, b = st.columns([3, 2])
        with a:
            st.subheader(f"🚨 Problems to fix ({len(bad)})")
            st.markdown("".join(map(insight_html, bad)) or "None 🎉", unsafe_allow_html=True)
            st.subheader(f"👀 Watch list ({len(warn)})")
            st.markdown("".join(map(insight_html, warn)) or "–", unsafe_allow_html=True)
        with b:
            st.subheader(f"✅ What's going well ({len(good)})")
            st.markdown("".join(map(insight_html, good)) or "–", unsafe_allow_html=True)
        return

    order = {"bad": 0, "warn": 1, "info": 2, "good": 3}
    if sec.insights:
        st.markdown("".join(insight_html(i) for i in sorted(sec.insights, key=lambda i: order[i.level])),
                    unsafe_allow_html=True)
    for k in range(0, len(sec.figures), 2):
        cols = st.columns(2)
        for c, (title, fig) in zip(cols, sec.figures[k:k + 2]):
            with c:
                st.markdown(f"**{title}**")
                st.plotly_chart(fig, width="stretch", key=f"fig-{sec.key}-{title}")
    for title, df in sec.tables:
        with st.expander(f"📋 {title} ({len(df)} rows)", expanded=len(df) <= 15):
            st.dataframe(df, width="stretch", hide_index=True)
            st.download_button("Download CSV", df.to_csv(index=False).encode(), f"{title[:40]}.csv",
                               key=f"dl-{sec.key}-{title}")


if page == "Data Check":
    st.title("Data Check")
    st.caption("Which sheet column was matched to which report field. If a field is wrong or missing, "
               "add the exact header under [columns.<sheet>] in Streamlit Secrets (example shown for each sheet).")
    for k, ds in dsets.items():
        colmap = DATASETS[k][2]
        icon = "❌" if ds.error else ("⚠️" if ds.missing else "✅")
        with st.expander(f"{icon} {k} — tab '{DATASETS[k][1]}' — {len(ds.df):,} rows"):
            if ds.error:
                st.error(ds.error)
                continue
            st.dataframe(pd.DataFrame(ds.mapping.items(), columns=["report field", "sheet column"]),
                         hide_index=True, width="stretch")
            extra = [c for c in ds.df.columns if c not in colmap and c != "machine_key"]
            if ds.missing:
                st.warning("Not found: " + ", ".join(ds.missing))
            if extra:
                st.write("**Other columns in this sheet:**", ", ".join(extra))
            if ds.missing:
                st.code(f"[columns.{k}]\n" + "\n".join(f'{f} = "Exact header from your sheet"' for f in ds.missing[:3]),
                        language="toml")
            st.dataframe(ds.df.head(15), width="stretch")
else:
    render(next(s for s in sections if s.title == page))
