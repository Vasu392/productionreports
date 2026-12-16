"""
Sheet registry + column mapping.

>>> VERIFY THE SPREADSHEET IDs <<<
The IDs below were read from screenshots, so characters like l / I / 1 and
0 / O may be wrong. Open each sheet, copy the part of the URL between
/d/ and /edit, and paste it here (or override with the env var / secret
named in `env`).

Column headers in the screenshots were cut off, so every dataset uses a
list of *keywords* per field. The loader matches a header if it equals,
starts with, or contains the keyword (case/space/underscore-insensitive).
If a field shows as "not found" on the app's "Data Check" page, add the
real header text to its keyword list below.
"""

SPREADSHEETS = {
    "consumable_master": {
        "id": "1d2QqJzc4SHRtFLWvCzFhSWw9LMPvQMwqzoyLaIW8k0c",
        "env": "SHEET_CONSUMABLE_MASTER",
    },
    "qc_tm": {
        "id": "1dxqiKFNE4tzU-c2LkQy_v-M1APlxoZv6lxtDvYlFB8Y",
        "env": "SHEET_QC_TM",
    },
    "row_material_out": {
        "id": "1SWLlj8RNGtMrgLcYq1fNxlWJvavpFO1HNSQyZbhTaOY",
        "env": "SHEET_ROW_MATERIAL_OUT",
    },
    "row_material_master": {
        "id": "1r8cD5w0N9G90AiUuOSChMhQL4uVEodo8QIrNwdnOrPA",
        "env": "SHEET_ROW_MATERIAL_MASTER",
    },
    "meeting": {
        "id": "1G5nHddBTE713Le6CzF_u4kiG62hwME5vd8N8obdq5T0",
        "env": "SHEET_MEETING",
    },
    "machine_log": {
        "id": "1lf0UNcLvu6aZqDXRs6Ojc-matvPq7619XrBunScXAEY",
        "env": "SHEET_MACHINE_LOG",
    },
    "pm": {
        "id": "1BfmvUYccWw7S4oI4mrBVdVFe33jxa6bgEr8XrVD4F4A",
        "env": "SHEET_PM",
    },
    "finished_goods": {
        "id": "1bWtWo4bneaop19GeduR2TfP9_Bov_KhGlOI2MPy7Muo",
        "env": "SHEET_FINISHED_GOODS",
    },
    "orders": {
        "id": "1vBWYYKO5dDKG6ZlCWUyX5EHGmmeTey0lgnl-0Xg1u9s",
        "env": "SHEET_ORDERS",
    },
}

# Tab IDs (the number after gid= in the URL when that tab is open). Used in public-link mode
# because Google's plain CSV export is more reliable than export-by-name. Unknown -> None.
TAB_GIDS = {
    "orders": 486598745,
    "finished_goods": 0,
    "consumable": 1671802214,
    "consumable_out": 72071909,
    "quality": 0,
    "production": 1692632248,
    "raw_material": 1204932647,
    "machine_log": 0,
    "meeting": 0,
    "pm": None,
    "pm_responses": None,
}

# Which date column each activity sheet is filtered on by the date-range picker.
# Master sheets (finished_goods, consumable) are snapshots and are never filtered.
EVENT_DATE = {
    "orders": ["po_date", "timestamp"],
    "production": ["start_time", "timestamp"],
    "quality": ["timestamp", "date"],
    "consumable_out": ["timestamp"],
    "raw_material": ["timestamp"],
    "machine_log": ["timestamp"],
    "pm": ["start", "timestamp"],
    "pm_responses": ["timestamp"],
    "meeting": ["timestamp"],
}

# dataset key -> (spreadsheet key, worksheet/tab name, column map)
DATASETS = {
    "orders": ("orders", "Order_List", {
        "timestamp": ["timestamp"],
        "po_number": ["po_number"],
        "po_date": ["po_date"],
        "party": ["party_name", "party"],
        "dispatch_date": ["dispatch_date"],
        "delivery_term": ["delivery_term"],
        "item_code": ["item_code"],
        "grade": ["grade"],
        "type": ["type"],
        "thickness": ["thickness"],
        "item_name": ["item_name"],
        "order_qty": ["order_qty"],
        "rate": ["rate", "price", "unit_price"],
        "unit": ["ordered in unit", "ordered_in_unit", "unit"],
        "qty_kg": ["qty (kg)", "qty_kg", "qtykg"],
        "city": ["city"],
        "state": ["state"],
        "review_status": ["status after rev", "status"],
        "packed_kg": ["packed_qty(kg", "packed_qty_kg", "packed_qty(kg)"],
        "packed_pcs": ["packed_qty(pc", "packed_qty_pcs"],
        "packing_date": ["packing_date"],
    }),
    "finished_goods": ("finished_goods", "Finished_Goods", {
        "code": ["code"],
        "grade": ["grade"],
        "category": ["item_category"],
        "thickness": ["thickness"],
        "size": ["size"],
        "item_name": ["item_encoded_name", "item_name"],
        "price": ["price per unit", "price"],
        "production_qty": ["production_qty"],
        "total_out": ["total_out"],
        "current_stock": ["current_stock"],
        "msl": ["msl"],
        "daily_consumption": ["1_day_consump", "1_day"],
        "lead_time": ["lead_time"],
        "cost_price": ["cost_price"],
        "wip": ["wip"],
        "weight_per_piece": ["weight per piece", "weight_per"],
    }),
    "consumable": ("consumable_master", "Consumable", {
        "item_code": ["item_code"],
        "item_type": ["item_type"],
        "category": ["category"],
        "item_name": ["item_name"],
        "uom": ["uom"],
        "one_time_stock": ["one_time_stock"],
        "total_in": ["total_in"],
        "total_out": ["total_out"],
        "current_stock": ["current_stock"],
        "msl": ["msl"],
        "daily_consumption": ["1_day_consump", "1_day"],
        "safety_factor": ["safety_factor"],
        "lead_time": ["lead_time"],
    }),
    "consumable_out": ("consumable_master", "Consumable_out", {
        "timestamp": ["timestamp"],
        "item_code": ["item_code"],
        "category": ["category"],
        "item_type": ["item_type"],
        "item_name": ["item_name"],
        "required_qty": ["enter_require", "require"],
        "coil_id": ["item_idp", "item_id"],
        "finished_item": ["select_finished"],
        "source": ["source"],
        "out_qty": ["enter_out_qty", "out_qty"],
        "out_by": ["out_by"],
    }),
    "quality": ("qc_tm", "Quality", {
        "timestamp": ["timestamp"],
        "date": ["date"],
        "coil_id": ["item_id"],
        "coil_no": ["coil no", "coil"],
        "grade": ["grade"],
        "thickness": ["thickness"],
        "remarks": ["remarks", "remark"],
        "check_time": ["time taken", "time_taken"],
    }),
    "production": ("row_material_out", "Packing", {
        "timestamp": ["timestamp"],
        "date": ["date"],
        "month": ["month"],
        "coil_id": ["item_id", "item id"],
        "input_kg": ["enter_qty_in", "enter_qty"],
        "used_for": ["used_for"],
        "machine": ["select_tub", "tube_mill", "machine"],
        "priority": ["priority"],
        "start_time": ["start_tube", "start_time", "start"],
        "finished_item": ["select_finished", "finished"],
        "stop_time": ["stoptime", "stop_time", "stop"],
        "hours": ["consumed_tim", "consumed_time"],
        "output_kg": ["enter_output", "enter_out", "enter_o", "output", "out_put", "production_qty", "prod_qty"],
        "pcs": ["pipe_qty"],
        "scrap_length": ["total_scrap_len", "total_sort_len", "scrap_len"],
        "scrap_kg": ["total_scrap", "scrap"],
        "repairs": ["number_of_re", "no_of_re"],
        "shift": ["shift"],
        "helper": ["helper_name"],
        "operator": ["operator_name", "operator"],
        "remark": ["remark"],
    }),
    "raw_material": ("row_material_master", "Item_Master_up", {
        "timestamp": ["timestamp"],
        "coil_id": ["item_id"],
        "challan": ["challan"],
        "vehicle": ["vehicle"],
        "supplier": ["customer name", "customer", "supplier"],
        "mother_coil": ["mother coil"],
        "batch": ["new batch", "batch"],
        "grade": ["grade"],
        "thickness": ["thk", "thickness"],
        "width": ["width"],
        "length": ["length"],
        "slits": ["no. of slit", "slit"],
        "net_wt": ["net wt", "net_wt"],
        "gross_wt": ["gross wt", "gross_wt"],
    }),
    "machine_log": ("machine_log", "Log of Machine", {
        "timestamp": ["timestamp"],
        "machine_type": ["machine type", "machine_type"],
        "machine": ["machine name", "machine_name"],
        "frequency": ["machine freq", "frequency"],
        "status": ["status"],
        "reason": ["select reason", "reason"],
        "action": ["action taken", "action"],
        "remark": ["if any remark", "remark"],
    }),
    "pm": ("pm", "Preventive_Maintenance", {
        "timestamp": ["timestamp"],
        "date": ["date"],
        "pm_id": ["id"],
        "machine_type": ["machine_type"],
        "start": ["start maint", "start"],
        "machine": ["machine_name"],
        "fitter": ["fitter_name", "fitter"],
        "helper": ["helper_name", "helper"],
        "days_required": ["days_req"],
    }),
    "pm_responses": ("pm", "PM_responses", {
        "timestamp": ["timestamp"],
        "date": ["date"],
        "pm_id": ["foreign_id"],
        "machine_type": ["machine_type"],
        "start": ["start date", "start"],
        "machine": ["machine_name"],
        "done": ["क्या", "maintenance done", "done"],
        "work": ["आज", "work"],
        "fitter": ["fitter_name"],
        "helper": ["helper_name"],
        "spares": ["spares_used", "spares"],
        "bearings": ["bearing_used", "bearing"],
        "roll_polish": ["roll set", "roll"],
        "days_taken": ["days taken", "days_taken"],
    }),
    "meeting": ("meeting", "Meeting", {
        "timestamp": ["timestamp"],
        "meeting_id": ["meeting_id"],
        "emp_id": ["emp_id"],
        "emp_name": ["emp_name"],
        "meeting_with": ["meeting with"],
        "meeting_type": ["meeting type"],
        "customer": ["customer name"],
        "city": ["city"],
        "stage": ["stage"],
        "purpose": ["purpose"],
        "customer_type": ["customer type"],
        "product": ["product req"],
        "quantity": ["quantity"],
        "rate": ["rate quoted"],
        "outcome": ["outcome"],
        "next_action": ["next action"],
        "follow_up": ["follow-up", "follow_up"],
        "status": ["status"],
    }),
}

# Thresholds used by the insight engine – tune to your plant.
THRESHOLDS = {
    "scrap_pct_bad": 3.0,          # scrap % of (output + scrap) above this = problem
    "qc_pass_good": 95.0,          # overall QC pass % at/above this = good
    "qc_check_fail_bad": 10.0,     # any single check failing more than this % = problem
    "open_job_hours": 24,          # production job without stop time older than this
    "pm_open_days": 3,             # PM still "in progress" for more than this many days
    "pm_lookback_days": 30,        # machine should get a PM at least every N days
    "coil_aging_days": 30,         # coil received but not consumed for N days
    "customer_concentration": 40,  # one party > N% of ordered kg = risk
}
