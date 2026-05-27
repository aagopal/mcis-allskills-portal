---
description: "AMAPS Daily Post-Run: full production merge of all dates via amapsriskhotfiel_fast.py, then pushes to Snowflake"
---

# AMAPS Daily Post-Run

Runs `amapsriskhotfiel_fast.py` for **all available dates** (full production merge), then pushes the result to Snowflake via `push_v4_to_snowflake.py`.

## Python
`C:/Users/aagopal/AppData/Local/Programs/Python/Python313/python.exe`

## Key paths
| Role | Path |
|------|------|
| Fast hotfile script | `T:\India Risk\Aayush Gopal\MCIS OneApp\amapsriskhotfiel_fast.py` |
| Risk parquet dir | `T:\India Risk\Aayush Gopal\parquet_Risk_new\` |
| Full merged output | `T:\India Risk\Aayush Gopal\RiskHotfile_merged_v4.parquet` |
| Snowflake push script | `T:\India Risk\Aayush Gopal\MCIS OneApp\push_v4_to_snowflake.py` |
| Pre-run parquet (read by Snowflake push) | `T:\India Risk\Aayush Gopal\MCIS OneApp\pre run\RiskHotfile_merged_v4.parquet` |

---

## Step 1 — Run amapsriskhotfiel_fast.py for ALL dates

`amapsriskhotfiel_fast.py` has `RUN_DATES = set()` which processes every date in the Control sheet. Run it as-is — no patching needed.

```python
import subprocess, sys

SCRIPT = r"T:\India Risk\Aayush Gopal\MCIS OneApp\amapsriskhotfiel_fast.py"

print("Running amapsriskhotfiel_fast.py for all dates...")
result = subprocess.run([sys.executable, SCRIPT], capture_output=False)
if result.returncode != 0:
    raise RuntimeError(f"amapsriskhotfiel_fast.py failed with exit code {result.returncode}")
print("amapsriskhotfiel_fast.py done.")
```

**Expected output:** `RiskHotfile_merged_v4.parquet` and `RiskHotfile_merged_v4.xlsx` written to `T:\India Risk\Aayush Gopal\`.

---

## Step 2 — Push to Snowflake

Runs `push_v4_to_snowflake.py`. This script:
- Bypasses corporate SSL/proxy
- Reads the merged parquet from `T:\India Risk\Aayush Gopal\MCIS OneApp\pre run\RiskHotfile_merged_v4.parquet`
- Pushes to `MCIS_DB.AMAPS.RISKHOTFILE_MERGED` on Snowflake via externalbrowser auth

**Requires:** Apollo network / VPN and Snowflake access.

```python
import subprocess, sys

PUSH_SCRIPT = r"T:\India Risk\Aayush Gopal\MCIS OneApp\push_v4_to_snowflake.py"

print("Pushing to Snowflake...")
result = subprocess.run([sys.executable, PUSH_SCRIPT], capture_output=False)
if result.returncode != 0:
    raise RuntimeError(f"push_v4_to_snowflake.py failed with exit code {result.returncode}")
print("Snowflake push done.")
```

---

## Instructions

When this skill is invoked, execute Step 1 then Step 2 sequentially. Print a status line after each step. If Step 1 fails, do not proceed to Step 2 — pushing stale data to Snowflake is worse than not pushing at all.

The full run in Step 1 processes all historical dates from the Control sheet and can take significantly longer than the pre-run (which only processes 2 dates). This is expected.
