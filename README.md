# 🏭 Factory Performance Report

A Python dashboard that reads the plant's Google Sheets and tells you **what's going wrong**
and **what's going well** across sales, production, quality, maintenance, inventory and raw material.

It comes in two parts that use the same analysis code:

| Part | File | Where it runs |
|---|---|---|
| Interactive dashboard | `app.py` (Streamlit) | Streamlit Community Cloud, deployed from this GitHub repo |
| Daily HTML report | `build_report.py` | GitHub Actions, every morning at 07:30 IST |

---

## What the report analyses

| Section | Sheets used | Key questions answered |
|---|---|---|
| **Executive Summary** | all | Ranked list of problems, watch items and wins |
| **Orders & Dispatch** | Order_List, Finished_Goods | Ordered vs packed, overdue lines, customer concentration, **open orders without enough finished stock** |
| **Production** | Packing | Output trend, kg/hour per tube mill, scrap % per mill, shift and operator performance, jobs never closed |
| **Quality** | Quality, Item_Master_up, Packing | Fail % per check, trend, by thickness, **by coil supplier**, **by tube mill** (linked through coil `item_id`) |
| **Machine Health** | Log of Machine, Preventive_Maintenance, PM_responses, Packing | Breakdowns per machine and reason, breakdowns with no action, PM jobs not closed, bearings consumed, **machine scorecard** (breakdowns + PM + output) |
| **Inventory** | Finished_Goods, Consumable, Consumable_out, Order_List | Stock, WIP, MSL coverage, slow-moving stock, consumable usage, negative entries |
| **Raw Material** | Item_Master_up, Packing | Coil inward by supplier and thickness, coils received but never used (aging) |
| **Sales Meetings** | Meeting | Meetings per salesperson, pipeline stage, overdue follow-ups (flags it if nobody fills the sheet) |
| **Data Health** | all | Rows, last entry date, blank cells, test/junk values, duplicates, load errors |

Thresholds such as scrap limit (3%), QC target (95%), PM overdue days etc. are in `THRESHOLDS` in `src/config.py`.

### Assumptions about columns (please check)
Some headers were cut off in the screenshots, so the code matches columns by keyword.
Open the **Data Check** page in the app to see exactly which column was matched to which field.

* Packing: `Enter_qty_in_kg` = coil kg issued, `Enter_output…` = kg produced, `Consumed_time` = running hours,
  `Total_scrap` = scrap kg, a blank `Stoptime…` = job still open.
* Quality: every column whose values are Pass/Fail is treated as a QC check.
* Machine names are normalised, so `TM7` and `Tube Mill 7` count as the same machine.
* `item_id` is the coil ID that links Item_Master_up → Packing → Quality.

If a field shows as "not found", add the real header text to its keyword list in `DATASETS` in `src/config.py`.

---

## 1. Give the app read access to your Google Sheets (one-time, ~10 min)

1. Go to <https://console.cloud.google.com/> and create a project (e.g. `factory-report`).
2. **APIs & Services → Library** → enable **Google Sheets API** and **Google Drive API**.
3. **IAM & Admin → Service Accounts → Create service account** (no roles needed).
4. Open it → **Keys → Add key → JSON**. A `.json` file downloads. **Keep it secret, never commit it.**
5. Copy the service account email (`…@…iam.gserviceaccount.com`) and **share each of the 9 spreadsheets
   with it as Viewer** (Share button in Google Sheets).
6. Check the spreadsheet IDs in `src/config.py`. They were read from screenshots, so confirm them against the
   real URLs (the part between `/d/` and `/edit`).

## 2. Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then paste your JSON key values in
streamlit run app.py
```

With no credentials the app opens in **Demo data** mode, so you can see the layout straight away.

## 3. Push to GitHub

```bash
git init
git add .
git commit -m "Factory performance report"
git branch -M main
git remote add origin https://github.com/<you>/factory-report.git   # create it as a PRIVATE repo
git push -u origin main
```

`.gitignore` already excludes `secrets.toml` and `*.json` keys.

## 4. Deploy the dashboard (Streamlit Community Cloud, free)

1. Sign in at <https://share.streamlit.io> with GitHub.
2. **Create app** → choose your repo, branch `main`, main file `app.py`.
3. **Advanced settings → Secrets**: paste the content of your `secrets.toml`
   (the `[gcp_service_account]` block and optionally `app_password`).
4. Deploy. In the app's sharing settings, restrict access to the people who should see company data.

The app caches data for 10 minutes; use **🔄 Refresh data** in the sidebar to reload immediately.

## 5. Daily HTML report with GitHub Actions

1. In GitHub: **Settings → Secrets and variables → Actions → New repository secret**
   * Name: `GOOGLE_SERVICE_ACCOUNT_JSON`
   * Value: the **entire** content of the downloaded JSON key file.
2. The workflow `.github/workflows/report.yml` runs every day at 07:30 IST, on every push, and from the
   **Actions → Daily factory report → Run workflow** button.
3. Open a run and download **factory-report** from the *Artifacts* box. `site/index.html` is the live
   report, `demo/index.html` is a smoke test.

> ⚠️ The report contains customer names, quantities and staff names. GitHub Pages sites are public on
> free plans, so the workflow deliberately keeps the report as a private artifact.

Other options:
```bash
python build_report.py --mode demo                       # demo data
python build_report.py --mode service_account            # needs GOOGLE_SERVICE_ACCOUNT_JSON env var
python build_report.py --mode public                     # sheets shared "Anyone with the link"
python build_report.py --mode service_account --inline-js --out report.html   # offline file for email
```

---

## Project layout

```
app.py                  Streamlit dashboard
build_report.py         Static HTML report
src/config.py           Sheet IDs, tab names, column keywords, thresholds   ← edit this
src/loader.py           Google Sheets reading, column matching, type cleaning
src/analysis.py         All KPIs, charts and insight rules
src/demo_data.py        Synthetic data with the same layout as your sheets
.github/workflows/      Daily report job
```

## Adding a new rule
Every section in `src/analysis.py` appends `Insight(level, area, text, weight)` objects.
`level` is `"bad"`, `"warn"`, `"good"` or `"info"`; `weight` ranks it on the Executive Summary. Example:

```python
if repairs_per_run > 2:
    s.insights.append(Insight("bad", "Production", f"{m} needs {repairs_per_run:.1f} repairs per run", 2))
```

## Make the data better (recommendations the report will keep flagging)
* Fill `MSL`, `1_Day_Consump`, `Lead_Time` in Finished_Goods and Consumable, otherwise reorder alerts can't work.
* Close every Packing job (stop time + output) and every PM job (हाँ in PM_responses).
* Use the same machine dropdown list in every Google Form.
* Delete test entries (`sdfres`, `gfdx`, `abcd`, …) and book returns as separate entries, not negative issues.
* Start using the Daily Meeting form. Today the sales pipeline is invisible.
