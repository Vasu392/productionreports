"""Synthetic data shaped exactly like the real sheets (same headers, same quirks).
Used for 'demo' mode and tests. Deterministic (fixed seed)."""
from __future__ import annotations

import numpy as np
import pandas as pd

RNG = np.random.default_rng(7)
FMT = "%d/%m/%Y %H:%M:%S"
DFMT = "%d/%m/%Y"
START = pd.Timestamp("2026-07-01")
END = pd.Timestamp("2026-12-14 18:00")


def _rand_ts(n, start=START, end=END):
    span = (end - start).total_seconds()
    return sorted(start + pd.to_timedelta(RNG.uniform(0, span, n), unit="s"))


def _hex(n):
    return ["".join(RNG.choice(list("0123456789ABCDEF"), 6)) for _ in range(n)]


SIZES = ["1/2\"", "5/8\"", "3/4\"", "1\"", "1.5\"", "2\"", "12x12", "15x15", "20x20", "25x25",
         "30x30", "40x40", "50x50", "80x80", "10x20", "13x26", "25x50", "20x40", "10x40", "80x40"]
THK = [1.45, 1.18, 0.88]
MACHINES = [f"TM{i}" for i in range(1, 14)]
OPERATORS = ["Anoop Kumar", "Devendra Kumar", "Mukesh Kumar", "Babul kumar", "Amit singh",
             "Rajesh Kumar", "Mansingh"]
HELPERS = ["Ram jivan", "Murat singh", "Suraj pal", "Gaurav singh", "Md.waris", "Shivnaresh",
           "Neeraj singh", "Virendra Singh"]
SUPPLIERS = ["BMB", "JSL Traders", "Steelex", "Ambica Metals"]
PARTIES = ["MORADABAD METALS", "DELHI STEEL HOUSE", "KANPUR PIPES", "AGRA TRADERS",
           "LUCKNOW INOX", "JAIPUR STEEL"]


def make_demo() -> dict[str, pd.DataFrame]:
    global RNG
    RNG = np.random.default_rng(7)  # same data on every call
    # ---------- finished goods master
    fg = []
    code = 1
    for t in THK:
        for s in SIZES:
            name = f"{s}_{t}_Pipe_304_20F_Mr"
            prod = int(RNG.choice([0, 0, RNG.integers(80, 11000)]))
            fg.append({
                "Code": f"F{code:02d}", "Grade": "304", "Item_Category": "Pipe", "Thickness": t,
                "Size": s, "Length": "20F", "Finish": "Mr", "Uom": "Kg", "Price per Unit": "",
                "Item_Encoded_Name": name, "Item_Image": "", "One_Time_Stock": "",
                "Production_Qty": prod or "", "Total_Out": "", "Current_Stock": prod, "MSL": 0,
                "1_Day_Consump": "", "Safety_Factor": "", "Lead_Time": "", "Cost_Price": "",
                "WIP": int(RNG.integers(0, 7000)) if RNG.random() < .5 else "", "Pcs": 1,
                "Weight per Piece": round(RNG.uniform(1.5, 22), 2),
            })
            code += 1
    fg_df = pd.DataFrame(fg)

    # ---------- raw material coils
    n_coils = 320
    coil_ids = _hex(n_coils)
    coil_ts = _rand_ts(n_coils, START, END - pd.Timedelta(days=3))
    rm = pd.DataFrame({
        "Timestamp": [t.strftime(FMT) for t in coil_ts],
        "item_id": coil_ids, "Uploaded": "U001", "Challan No.": "",
        "Vehicle No.": RNG.choice(["UP78JT2093", "1495", "4115", "5908"], n_coils),
        "Customer Name": RNG.choice(SUPPLIERS, n_coils, p=[.45, .25, .2, .1]),
        "Mother Coil No.": "",
        "New Batch No.": [f"VS{RNG.integers(10,30)}C{RNG.integers(26000,26999)}" for _ in range(n_coils)],
        "Grade": RNG.choice(["304", "JT"], n_coils), "Thk": RNG.choice(THK + [1.95], n_coils),
        "Width": RNG.choice([49, 59, 79, 99, 119, 159, 199], n_coils), "Length": 0,
        "No. Of SLIT": 1, "Net Wt": RNG.integers(350, 1700, n_coils), "Gross Wt": "",
        "Pallet Type": "NONE",
    })

    # ---------- production (Packing tab)
    rows = []
    used_coils = list(RNG.choice(coil_ids[:270], 900))
    prod_ts = _rand_ts(900)
    for i, (ts, cid) in enumerate(zip(prod_ts, used_coils)):
        m = RNG.choice(MACHINES)
        hrs = round(RNG.uniform(0.2, 11.5), 2)
        rate = {"TM3": 70, "TM7": 75}.get(m, 105) * RNG.uniform(.7, 1.3)
        out = round(hrs * rate)
        scrap_rate = {"TM5": .06, "TM10": .05}.get(m, .015)
        scrap = int(max(0, RNG.normal(out * scrap_rate, out * .01)))
        open_job = ts > END - pd.Timedelta(hours=30) and RNG.random() < .6
        item = RNG.choice(fg_df["Item_Encoded_Name"])
        rows.append({
            "Timestamp": ts.strftime(FMT), "Date": ts.strftime(DFMT),
            "Month": ts.strftime("%b_%y"), "item_id": cid,
            "Enter_qty_in_kg": int(RNG.integers(350, 2000)), "Used_for": "Pipe",
            "Select_tube_machine": m, "Priority": RNG.choice(["P1", "P1", "P2"]),
            "Start_tube_machine": ts.strftime(FMT), "Select_finished_item": item,
            "Stoptime_tube_machine": "" if open_job else (ts + pd.Timedelta(hours=hrs)).strftime(FMT),
            "Consumed_time": "" if open_job else hrs, "Enter_output_kg": "" if open_job else out,
            "Pipe_qty_in_pcs": "" if open_job else int(out / RNG.uniform(3, 12)),
            "Total_scrap": "" if open_job else scrap,
            "Total_scrap_length": "" if open_job else int(RNG.integers(0, 3)),
            "Number_of_repairs": "" if open_job else int(RNG.poisson(1.2)),
            "Shift": "A" if 8 <= ts.hour < 20 else "B",
            "TM_helper_name": "SAUMYA", "Remark_if_any": "NA",
            "Helper_name": RNG.choice(HELPERS), "Operator_name": RNG.choice(OPERATORS),
        })
    prod_df = pd.DataFrame(rows)

    # ---------- quality
    q_ts = _rand_ts(420, pd.Timestamp("2026-09-01"))
    qcoils = RNG.choice(used_coils, 420)
    sup_of = dict(zip(rm["item_id"], rm["Customer Name"]))
    qrows = []
    for ts, cid in zip(q_ts, qcoils):
        bad = .25 if sup_of.get(cid) == "Ambica Metals" else .06
        def pf(p):
            return "Fail" if RNG.random() < p else "Pass"
        rnd = pf(.30)
        r = {"Timestamp": ts.strftime(FMT), "Date": ts.strftime(DFMT), "Item_id": cid,
             "Coil No.": f"VS12G26{RNG.integers(100,160)}", "Grade": RNG.choice(["JT", "304"]),
             "Thickness": RNG.choice(THK), "NO MARKING ON PIPE": pf(bad / 3),
             "NO BENDING": pf(bad / 2), "PERFECT CORNER": pf(bad), "LENGTH ACCURACY": pf(.02),
             "ROUNDNESS AND SHAPE": rnd, "BEAD LINE CLEAN": pf(bad / 2),
             "CLEAN STAMPING": pf(.01),
             "REMARKS / OBSERVATION": "Round pipe" if rnd == "Fail" else RNG.choice(["Okay", "NA"]),
             "Time taken to check": f"00:0{RNG.integers(2,4)}:{RNG.integers(10,59)}",
             "Upload_image": "Quality_Images/x.jpg"}
        qrows.append(r)
    q_df = pd.DataFrame(qrows)

    # ---------- orders
    orows = []
    po = 1
    for d in pd.date_range("2026-09-10", "2026-12-12", freq="4D"):
        party = RNG.choice(PARTIES, p=[.45, .15, .12, .1, .1, .08])
        for _ in range(RNG.integers(5, 20)):
            it = fg_df.sample(1, random_state=int(RNG.integers(1e9))).iloc[0]
            qty = int(RNG.choice([300, 400, 500, 800, 1000, 2000]))
            packed = qty * RNG.uniform(.8, 1) if (d < pd.Timestamp("2026-11-20") and RNG.random() < .7) else ""
            orows.append({
                "timestamp": d.strftime(FMT), "po_number": po, "po_date": d.strftime(DFMT),
                "party_name": party, "dispatch_date": (d + pd.Timedelta(days=12)).strftime(DFMT),
                "delivery_term": "To_Pay", "item_code": it["Code"], "grade": "JT", "type": "Pipe",
                "thickness": it["Thickness"], "item_name": it["Item_Encoded_Name"],
                "order_qty": qty, "ordered in unit": "Kg", "QTY (Kg)": qty, "total_kg": "",
                "city": "MORADABAD", "state": "UTTAR PRADESH", "review_timestamp": "",
                "Status after review": "", "Packed_qty(kg)": round(packed) if packed != "" else "",
                "Packed_qty(pcs)": "", "Packing_date": "",
            })
        po += 1
    o_df = pd.DataFrame(orows)

    # ---------- consumables
    cons = []
    names = ([("Flap Wheel", f"Flap Wheel({s}#300x{w}mm)") for s in (1000, 1200) for w in (15, 20, 25, 30, 40, 50)]
             + [("BEARING", f"BEARING {b}") for b in (6205, 6206, 6207, 6306, 32008, 32210, 51106)]
             + [("BELT", f"BELT A {n}") for n in (42, 46, 48)])
    for i, (cat, nm) in enumerate(names, 1):
        cons.append({"Item_Code": f"RM0{i}", "Item_Type": "Raw_Material", "Category": cat,
                     "Item_name": nm, "Uom": "", "Image": "", "One_Time_Stock": "",
                     "Total_In_After_Qc": "", "Total_Out": int(RNG.integers(0, 40)),
                     "Current_Stock": "", "MSL": "", "1_Day_Consump": "", "Safety_Factor": "",
                     "Lead_Time": ""})
    c_df = pd.DataFrame(cons)
    co_ts = _rand_ts(220, pd.Timestamp("2026-07-22"))
    co = []
    for ts in co_ts:
        it = c_df.sample(1, random_state=int(RNG.integers(1e9))).iloc[0]
        qty = round(float(RNG.choice([1, 1, 2, 2, 4, 6, 0.99, 1.99])), 2)
        if RNG.random() < .03:
            qty = -qty
        co.append({"Timestamp": ts.strftime(FMT), "Item_Code": it["Item_Code"],
                   "Category": it["Category"], "Item_Type": "Raw_Material",
                   "Item_name": it["Item_name"], "Enter_require_qty": "", "item_idp": "",
                   "Select_finished_item": "", "Source": "", "Enter_out_qty": qty,
                   "out_by": RNG.choice(["EMP016", "EMP00", "EMP002", "Emp00"]),
                   "Upload Image": ""})
    co_df = pd.DataFrame(co)

    # ---------- machine log
    reasons = ["WELDING MACHINE PROBLEM", "ROLLS PROBLEM", "DIE MAINTENANCE", "BEARING WORN",
               "STAND MAINTENANCE", "GEAR BROKEN", "CUTTER MAINTENANCE", "CROSS SHAFT"]
    ml = []
    for ts in _rand_ts(70):
        m = RNG.choice(MACHINES + ["TM3", "TM7", "TM7", "TM13"])
        bd = RNG.random() < .55
        ml.append({"Timestamp": ts.strftime(FMT), "Machine type": "Tube Mill",
                   "Machine Name": f"Tube Mill {m[2:]}", "Machine frequency": 60,
                   "Status": "Breakdown" if bd else "Working",
                   "Select reason type": RNG.choice(reasons) if bd else "",
                   "Action taken": RNG.choice(["Yes", "Yes", "No", "Not taken yet"]) if bd else "",
                   "If Any Remark": RNG.choice(["Bearing broken", "Over load", "NA"]) if bd else "NA"})
    ml.append({"Timestamp": "19/09/2026 17:45:00", "Machine type": "AIR COMPRESSOR",
               "Machine Name": "AC1", "Machine frequency": 30, "Status": "Ideal",
               "Select reason type": "", "Action taken": "", "If Any Remark": "sdg"})
    ml_df = pd.DataFrame(ml)

    # ---------- PM + responses
    pm, pr = [], []
    for ts in _rand_ts(45, pd.Timestamp("2026-07-31")):
        m = RNG.choice(MACHINES)
        pid = "".join(RNG.choice(list("0123456789abcdef"), 8))
        pm.append({"Timestamp": ts.strftime(FMT), "Date": ts.strftime(DFMT), "id": pid,
                   "Machine_type": "Tube Mill", "Start maintenance": ts.strftime(FMT),
                   "Machine_Name": f"Tube Mill {m[2:]}", "Fitter_Name": RNG.choice(["Anirudh sharma", "Prem narayan", "Rajesh foreman"]),
                   "Helper_Name": RNG.choice(HELPERS), "days_require": ""})
        done = RNG.random() < .8
        pr.append({"Timestamp": (ts + pd.Timedelta(hours=6)).strftime(FMT),
                   "Date": ts.strftime(DFMT), "foreign_id": pid, "Machine_type": "Tube Mill",
                   "Start Date": ts.strftime(FMT), "Machine_Name": f"Tube Mill {m[2:]}",
                   "क्या मेंटेनेंस हो गया": "हाँ" if done else "काम जारी है।",
                   "आज मशीन के मेंटेनेंस में क्या काम हुआ": RNG.choice(["Bearing change", "Shaft repair", "Die setting", "gfdx"]),
                   "Fitter_Name": "Anirudh sharma", "Helper_Name": "Shiv kumar",
                   "Spares_Used": RNG.choice(["No", "Gear-1", "Shaft 2 pcs"]),
                   "Bearing_Used": RNG.choice(["No", "6307=16pcs", "32210=2pcs", "6206=02 pcs"]),
                   "Roll set polish": RNG.choice(["No", "Yes"]),
                   "Days Taken": round(RNG.uniform(0.03, 3), 2) if done else 0})
    pm_df, pr_df = pd.DataFrame(pm), pd.DataFrame(pr)

    meeting_cols = ["Timestamp", "meeting_id", "Emp_Id", "Emp_Name", "Meeting With", "Meeting type",
                    "customer name", "contact person", "phone", "Location", "Image", "city", "stage",
                    "Purpose", "Customer Type", "Designation", "Product Requirement", "Quantity",
                    "Rate Quoted", "Discussion Notes", "Outcome", "Next Action", "Follow-up Date",
                    "Status"]

    return {
        "orders": o_df, "finished_goods": fg_df, "consumable": c_df, "consumable_out": co_df,
        "quality": q_df, "production": prod_df, "raw_material": rm, "machine_log": ml_df,
        "pm": pm_df, "pm_responses": pr_df, "meeting": pd.DataFrame(columns=meeting_cols),
    }
