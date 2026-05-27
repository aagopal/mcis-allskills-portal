---
description: "AMAPS Daily Pre-Run: copies hotfile, converts to parquet, refreshes reference workbook, runs fast hotfile for last 2 dates, generates controls report"
---

# AMAPS Daily Pre-Run

End-to-end daily pre-run for AMAPS risk data: copies the latest Risk Hotfile, converts to parquet, updates ownership, hard-refreshes the reference workbook, runs the fast hotfile for the last 2 dates, and generates the controls report (PDF + Excel).

## Python
`C:/Users/aagopal/AppData/Local/Programs/Python/Python313/python.exe`

---

## Step 1 — Copy latest Risk Hotfile to allhotfiles

Find the latest YYYYMMDD folder in `T:\Templates\Risk Process\`, copy the hotfile to `allhotfiles`, and remove any older files there.

```python
import os, re, shutil

src_base   = r"T:\Templates\Risk Process"
dst_folder = r"T:\India Risk\Aayush Gopal\MCIS OneApp\allhotfiles"

dated = sorted(
    [d for d in os.listdir(src_base) if re.match(r'^\d{8}$', d)],
    reverse=True
)
if not dated:
    raise FileNotFoundError("No dated folders found in T:\\Templates\\Risk Process")

latest_date = dated[0]
src_file    = os.path.join(src_base, latest_date, f"Risk Hotfile {latest_date}.xlsx")
dst_file    = os.path.join(dst_folder, f"Risk Hotfile {latest_date}.xlsx")

if not os.path.exists(src_file):
    raise FileNotFoundError(f"Source not found: {src_file}")

# Remove older files
for f in os.listdir(dst_folder):
    old = os.path.join(dst_folder, f)
    if os.path.isfile(old) and old != dst_file:
        os.remove(old)
        print(f"Removed: {f}")

shutil.copy2(src_file, dst_file)
print(f"Copied: {latest_date} → allhotfiles")
```

---

## Step 2 — Run extract_entities_parallel.py (Risk Hotfile → parquet_Risk_new)

```python
import subprocess, sys
result = subprocess.run(
    [sys.executable, r"T:\India Risk\Aayush Gopal\MCIS OneApp\extract_entities_parallel.py"],
    capture_output=False
)
print("extract_entities_parallel done. Exit:", result.returncode)
```

**Note:** "Files to process: 0" means the parquet for this date already exists — expected.

---

## Step 3 — Run AllFileLoader (Sensitivities.xlsx → parquet_data_sensitivities)

```python
import os, re, pandas as pd
from pathlib import Path
from datetime import date, timedelta

src_base = Path(r"T:\Templates\Risk Process")
dst_base = Path(r"T:\India Risk\Aayush Gopal\parquet_data_sensitivities")
start_dt = pd.to_datetime("06-05-2025")
current  = pd.to_datetime(date.today())
processed = 0

while current >= start_dt:
    ds       = current.strftime("%Y%m%d")
    src_file = src_base / ds / "Sensitivities.xlsx"
    dst_file = dst_base / f"Sensitivities {ds}.parquet"
    if dst_file.exists():
        print(f"SKIP: {ds}")
        current -= timedelta(days=1)
        continue
    if not src_file.exists():
        current -= timedelta(days=1)
        continue
    print(f"Processing {ds}...")
    df = pd.read_excel(src_file)
    dst_base.mkdir(parents=True, exist_ok=True)
    df.to_parquet(dst_file, engine="pyarrow", index=False)
    print(f"  Done: {len(df):,} rows")
    processed += 1
    current -= timedelta(days=1)

print(f"\nAllFileLoader done. New files: {processed}")
```

---

## Step 4 — Run extract_ownership_all_dates.py

```python
import subprocess, sys
result = subprocess.run(
    [sys.executable, r"T:\India Risk\Aayush Gopal\MCIS OneApp\extract_ownership_all_dates.py"],
    capture_output=False
)
print("extract_ownership_all_dates done. Exit:", result.returncode)
```

---

## Step 5 — Hard-refresh AMAPS Reference Information_8.xlsm via Excel COM

Recalculates all `_xll.APO.FxRate` formulas (Currency Tracker) using Bloomberg data. **Requires the workbook to be closed in Excel first. Must be on Apollo network / Bloomberg connected.**

```python
import subprocess, sys, os

result = subprocess.run([sys.executable, "-c", """
import win32com.client, os
path = r'T:\\India Risk\\Aayush Gopal\\MCIS OneApp\\AMAPS Reference Information_8.xlsm'
print("Opening Excel...")
xl = win32com.client.Dispatch("Excel.Application")
xl.Visible = False
xl.DisplayAlerts = False
wb = xl.Workbooks.Open(os.path.abspath(path))
print("Recalculating all formulas...")
xl.CalculateFull()
wb.Save()
wb.Close()
xl.Quit()
print("Hard refresh done.")
"""], capture_output=False)
print("COM refresh exit:", result.returncode)
```

---

## Step 6 — Run amapsriskhotfiel_fast.py for the last 2 available dates

Temporarily patches `RUN_DATES` in `amapsriskhotfiel_fast.py` to the 2 most recent dates from `parquet_Risk_new`, runs it, then restores the file to `RUN_DATES = set()`.

Output goes to `T:\India Risk\Aayush Gopal\` (parquet + xlsx: `RiskHotfile_merged_v4.*`).

```python
import os, re, subprocess, sys

SCRIPT = r"T:\India Risk\Aayush Gopal\MCIS OneApp\amapsriskhotfiel_fast.py"
PQ_DIR = r"T:\India Risk\Aayush Gopal\parquet_Risk_new"

# Find last 2 available dates
available = sorted(
    [re.search(r'(\d{8})', f).group(1)
     for f in os.listdir(PQ_DIR)
     if f.endswith('.parquet') and re.search(r'(\d{8})', f)],
    reverse=True
)
last2 = available[:2]
if len(last2) < 2:
    raise ValueError(f"Need at least 2 dates in parquet_Risk_new, found: {last2}")

print(f"Running for dates: {sorted(last2)}")

# Read original script
with open(SCRIPT, 'r', encoding='utf-8') as f:
    original = f.read()

# Patch RUN_DATES = set()  →  RUN_DATES = {"YYYYMMDD", "YYYYMMDD"}
dates_str = ', '.join(f'"{d}"' for d in sorted(last2))
patched = original.replace(
    'RUN_DATES = set()',
    f'RUN_DATES = {{{dates_str}}}',
    1
)

if patched == original:
    raise ValueError("Could not find 'RUN_DATES = set()' in script to patch")

# Write patched version
with open(SCRIPT, 'w', encoding='utf-8') as f:
    f.write(patched)

try:
    result = subprocess.run([sys.executable, SCRIPT], capture_output=False)
    print("amapsriskhotfiel_fast done. Exit:", result.returncode)
finally:
    # Always restore original (even if run failed)
    with open(SCRIPT, 'w', encoding='utf-8') as f:
        f.write(original)
    print("Script restored to original (RUN_DATES = set())")
```

---

## Step 7 — Generate controls report (PDF + Excel → pre run)

```python
import subprocess, sys
result = subprocess.run(
    [sys.executable, r"T:\India Risk\Aayush Gopal\MCIS OneApp\pre run\build_controls_report.py"],
    capture_output=False
)
print("build_controls_report done. Exit:", result.returncode)
```

---

## Output files

| Location | Files |
|---|---|
| `T:\India Risk\Aayush Gopal\` | `RiskHotfile_merged_v4.parquet`, `RiskHotfile_merged_v4.xlsx` |
| `T:\India Risk\Aayush Gopal\MCIS OneApp\pre run\` | `AMAPS_Daily_Controls_<D1>_vs_<D2>.pdf`, `AMAPS_Flagged_Positions_<D1>_vs_<D2>.xlsx` |

---

## Instructions

When this skill is invoked, execute each step sequentially. Print a status line after each step. If any step fails, stop and report the error — do not proceed with bad data.

Steps 1–4 are idempotent. Step 5 requires the xlsm closed in Excel and Bloomberg connected. Step 6 patches and restores the original script atomically via try/finally — the original is always restored even on failure.
