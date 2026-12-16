"""Factory Performance Dashboard – Streamlit app.

Run locally:   streamlit run app.py
Deploy:        push to GitHub -> share.streamlit.io -> New app -> pick this repo / app.py
"""
import json
import os

import pandas as pd
import streamlit as st

from src.analysis import build_all
from src.loader import load_all

st.set_page_config(page_title="Factory Performance Report", page_icon="🏭", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.6rem;}
div[data-testid="stMetric"] {background:#f6f7f9;border:1px solid #e6e8ec;border-radius:10px;padding:10px 14px;}
.ins {border-left:5px solid; padding:8px 12px; margin:6px 0; border-radius:6px; font-size:0.95rem;}
.ins.bad  {border-color:#c8463d; background:#fbeceb;}
.ins.warn {border-color:#d08a1e; background:#fdf4e6;}
.ins.good {border-color:#2f8f5b; background:#e9f5ee;}
.ins.info {border-color:#2f5d9e; background:#eaf0f8;}
.ins small {color:#666; text-transform:uppercase; letter-spacing:.04em; margin-right:6px;}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------- optional password gate
def _secret(key, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return os.environ.get(key.upper(), default)


pwd = _secret("app_password")
if pwd and not st.session_state.get("authed"):
    st.title("🏭 Factory Performance Report")
    if st.text_input("Password", type="password") == pwd:
        st.session_state.authed = True
        st.rerun()
    st.stop()


# ------------------------------------------------------------- data
def _creds():
    c = _secret("gcp_service_account")
    if c:
        return dict(c)
    env = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    return json.loads(env) if env else None


creds = _creds()
modes = (["service_account"] if creds else []) + ["public", "demo"]
labels = {"service_account": "Google Sheets (service account)", "public": "Google Sheets (public link)",
          "demo": "Demo data"}

with st.sidebar:
    st.header("🏭 Factory Report")
    mode = st.radio("Data source", modes, format_func=labels.get,
                    index=0 if creds else modes.index("demo"))
    if st.button("🔄 Refresh data", width="stretch"):
        st.cache_data.clear()


@st.cache_data(ttl=600, show_spinner="Reading Google Sheets…")
def get_data(mode):
    overrides = {}
    try:
        overrides = dict(st.secrets.get("sheets", {}))
    except Exception:
        pass
    dsets = load_all(mode, creds, overrides)
    sections, today = build_all(dsets)
    return dsets, sections, today


dsets, sections, today = get_data(mode)

with st.sidebar:
    page = st.radio("Section", [s.title for s in sections] + ["Data Check"])
    st.caption(f"Data up to **{today:%d %b %Y %H:%M}** · cached 10 min")
    if mode == "demo":
        st.info("Showing synthetic demo data. Add a service account in Secrets to use your sheets.")


# ------------------------------------------------------------- rendering
def insight_html(i):
    return f'<div class="ins {i.level}"><small>{i.area}</small>{i.text}</div>'


def render(sec):
    st.title(sec.title)
    if sec.subtitle:
        st.caption(sec.subtitle)
    if sec.kpis:
        cols = st.columns(min(len(sec.kpis), 6))
        for c, (label, value, note) in zip(cols * 3, sec.kpis):
            c.metric(label, value, note or None, delta_color="off")

    if sec.key == "overview":
        bad = [i for i in sec.insights if i.level == "bad"]
        warn = [i for i in sec.insights if i.level in ("warn", "info")]
        good = [i for i in sec.insights if i.level == "good"]
        a, b = st.columns([3, 2])
        with a:
            st.subheader(f"🚨 Problems to fix ({len(bad)})")
            st.markdown("".join(insight_html(i) for i in bad) or "None 🎉", unsafe_allow_html=True)
            st.subheader(f"👀 Watch list ({len(warn)})")
            st.markdown("".join(insight_html(i) for i in warn) or "–", unsafe_allow_html=True)
        with b:
            st.subheader(f"✅ What's going well ({len(good)})")
            st.markdown("".join(insight_html(i) for i in good) or "–", unsafe_allow_html=True)
        return

    if sec.insights:
        st.markdown("".join(insight_html(i) for i in sorted(
            sec.insights, key=lambda i: {"bad": 0, "warn": 1, "info": 2, "good": 3}[i.level])), unsafe_allow_html=True)

    for k in range(0, len(sec.figures), 2):
        cols = st.columns(2)
        for c, (title, fig) in zip(cols, sec.figures[k:k + 2]):
            with c:
                st.markdown(f"**{title}**")
                st.plotly_chart(fig, width="stretch")

    for title, df in sec.tables:
        with st.expander(f"📋 {title} ({len(df)} rows)", expanded=len(df) <= 15):
            st.dataframe(df, width="stretch", hide_index=True)
            st.download_button("Download CSV", df.to_csv(index=False).encode(), f"{title[:40]}.csv",
                               key=f"dl-{sec.key}-{title}")


if page == "Data Check":
    st.title("Data Check")
    st.caption("Which sheet columns were matched to which report field. Add missing headers to src/config.py.")
    for k, ds in dsets.items():
        icon = "❌" if ds.error else ("⚠️" if ds.missing else "✅")
        with st.expander(f"{icon} {k} — {len(ds.df):,} rows"):
            if ds.error:
                st.error(ds.error)
            st.write("**Matched:**", pd.DataFrame(ds.mapping.items(), columns=["field", "sheet column"]))
            if ds.missing:
                st.warning("Not found: " + ", ".join(ds.missing))
            st.dataframe(ds.df.head(20), width="stretch")
else:
    render(next(s for s in sections if s.title == page))
