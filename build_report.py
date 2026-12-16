"""Build a single self-contained HTML report (for email / GitHub Actions).

    python build_report.py --mode demo
    python build_report.py --mode service_account        # reads GOOGLE_SERVICE_ACCOUNT_JSON env var
    python build_report.py --mode public --out site/index.html
"""
import argparse
import html
import json
import os
import tomllib
from datetime import datetime
from pathlib import Path

import pandas as pd

from src.analysis import build_all
from src.loader import load_all

CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;margin:0;background:#f4f5f7;color:#1d2330}
header{background:#1f2a44;color:#fff;padding:22px 32px}header h1{margin:0;font-size:24px}
header p{margin:4px 0 0;opacity:.75}
nav{background:#fff;border-bottom:1px solid #e3e5e9;padding:8px 32px;position:sticky;top:0;z-index:5;overflow-x:auto;white-space:nowrap}
nav a{margin-right:18px;color:#2f5d9e;text-decoration:none;font-weight:600;font-size:14px}
main{max-width:1280px;margin:auto;padding:12px 24px 60px}
section{background:#fff;border:1px solid #e3e5e9;border-radius:12px;padding:18px 22px;margin:22px 0}
h2{margin:0 0 2px}.sub{color:#6b7280;margin:0 0 14px;font-size:14px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:10px 0 16px}
.kpi{background:#f6f7f9;border:1px solid #e6e8ec;border-radius:10px;padding:10px 14px}
.kpi b{display:block;font-size:22px;margin:2px 0}.kpi span{font-size:12px;color:#6b7280}
.ins{border-left:5px solid;padding:8px 12px;margin:6px 0;border-radius:6px;font-size:14px}
.ins small{color:#666;text-transform:uppercase;letter-spacing:.04em;margin-right:6px}
.bad{border-color:#c8463d;background:#fbeceb}.warn{border-color:#d08a1e;background:#fdf4e6}
.good{border-color:#2f8f5b;background:#e9f5ee}.info{border-color:#2f5d9e;background:#eaf0f8}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(520px,1fr));gap:14px}
.card{min-width:0;overflow:hidden}.card h4{margin:10px 0 0;font-size:14px}
.cols{display:grid;grid-template-columns:3fr 2fr;gap:22px}
details{margin:10px 0}summary{cursor:pointer;font-weight:600}
table{border-collapse:collapse;font-size:12.5px;width:100%;margin-top:6px}
th,td{border-bottom:1px solid #eceef1;padding:5px 8px;text-align:left}th{background:#f6f7f9}
.tw{max-height:420px;overflow:auto}
@media(max-width:800px){.cols{grid-template-columns:1fr}.grid{grid-template-columns:1fr}}
"""


def ins(i):
    return f'<div class="ins {i.level}"><small>{html.escape(i.area)}</small>{html.escape(i.text)}</div>'


def render(sections, today, mode, inline_js=False) -> str:
    nav = "".join(f'<a href="#{s.key}">{html.escape(s.title)}</a>' for s in sections)
    body = []
    for s in sections:
        parts = [f'<section id="{s.key}"><h2>{html.escape(s.title)}</h2><p class="sub">{html.escape(s.subtitle)}</p>']
        if s.kpis:
            parts.append('<div class="kpis">' + "".join(
                f'<div class="kpi"><span>{html.escape(l)}</span><b>{html.escape(str(v))}</b><span>{html.escape(n or "")}</span></div>'
                for l, v, n in s.kpis) + "</div>")
        if s.key == "overview":
            bad = [i for i in s.insights if i.level == "bad"]
            warn = [i for i in s.insights if i.level in ("warn", "info")]
            good = [i for i in s.insights if i.level == "good"]
            parts.append(f'<div class="cols"><div><h3>🚨 Problems to fix ({len(bad)})</h3>{"".join(map(ins, bad))}'
                         f'<h3>👀 Watch list ({len(warn)})</h3>{"".join(map(ins, warn))}</div>'
                         f'<div><h3>✅ What is going well ({len(good)})</h3>{"".join(map(ins, good))}</div></div>')
        else:
            order = {"bad": 0, "warn": 1, "info": 2, "good": 3}
            parts.append("".join(ins(i) for i in sorted(s.insights, key=lambda i: order[i.level])))
            if s.figures:
                parts.append('<div class="grid">')
                for title, fig in s.figures:
                    div = fig.to_html(full_html=False, include_plotlyjs=False,
                                      config={"displaylogo": False, "responsive": True}, default_width="100%")
                    parts.append(f'<div class="card"><h4>{html.escape(title)}</h4>{div}</div>')
                parts.append("</div>")
            for title, df in s.tables:
                parts.append(f'<details {"open" if len(df) <= 15 else ""}><summary>📋 {html.escape(title)} ({len(df)} rows)</summary>'
                             f'<div class="tw">{df.to_html(index=False, border=0, na_rep="")}</div></details>')
        parts.append("</section>")
        body.append("".join(parts))
    stamp = datetime.now().strftime("%d %b %Y %H:%M")
    if inline_js:
        from plotly.offline import get_plotlyjs
        js = f"<script>{get_plotlyjs()}</script>"
    else:
        from plotly.offline.offline import get_plotlyjs_version
        js = f'<script src="https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js" charset="utf-8"></script>'
    js += ("<script>window.addEventListener('load',()=>document.querySelectorAll('.plotly-graph-div')"
           ".forEach(g=>window.Plotly&&Plotly.Plots.resize(g)));</script>")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Factory Performance Report</title><style>{CSS}</style>{js}</head><body>"
            f"<header><h1>🏭 Factory Performance Report</h1><p>{html.escape(sections[0].subtitle)} · generated {stamp}"
            f"{' · DEMO DATA' if mode == 'demo' else ''}</p></header><nav>{nav}</nav><main>{''.join(body)}</main></body></html>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default=os.environ.get("REPORT_MODE", "auto"),
                    choices=["auto", "service_account", "public", "demo"])
    ap.add_argument("--days", type=int, default=int(os.environ.get("REPORT_DAYS", 30)),
                    help="report period = last N days (0 = all history)")
    ap.add_argument("--out", default="site/index.html")
    ap.add_argument("--inline-js", action="store_true", help="embed plotly.js (works offline / as email attachment, ~4 MB)")
    a = ap.parse_args()

    # STREAMLIT_SECRETS = the same TOML text you pasted into Streamlit Secrets (GitHub secret)
    sec = tomllib.loads(os.environ.get("STREAMLIT_SECRETS", "") or "")
    creds = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    creds = json.loads(creds) if creds else sec.get("gcp_service_account")
    mode = a.mode
    if mode == "auto":
        mode = "service_account" if creds else "public"
    if mode == "service_account" and not creds:
        raise SystemExit("No service-account credentials found.")

    dsets = load_all(mode, creds, sec.get("sheets"), sec.get("columns"), sec.get("gids"))
    end = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None).normalize()
    start = end - pd.Timedelta(days=a.days - 1) if a.days > 0 else None
    sections, today = build_all(dsets, start, end)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(sections, today, mode, a.inline_js), encoding="utf-8")
    print(f"Report written to {out} ({out.stat().st_size/1024:,.0f} KB)")


if __name__ == "__main__":
    main()
