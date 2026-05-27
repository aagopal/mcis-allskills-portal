---
description: "Download AMAPS Merged Risk Hotfile data from MCIS DB (Snowflake) for selected dates. User provides their Apollo email; SSO browser auth handles the rest."
---

# AMAPS Hotfile Download

Download data from the MCIS DB AMAPS Merged Risk Hotfile (Snowflake) for one or more dates. Any Apollo user with MCIS access can use this with their email address.

## Python
`C:/Users/aagopal/AppData/Local/Programs/Python/Python313/python.exe`

---

## Step 1 — Collect user input

Ask the user for:
1. **Their Apollo email address** (e.g. `jsmith@apollolp.com`)
2. **Which dates** they want to download

Available dates range from **2025/06/08 to today** (business days only — no weekends, no US market holidays). Validate every user-provided date with this script before proceeding:

```python
import pandas as pd
from datetime import date, timedelta

US_MARKET_HOLIDAYS = {
    # 2025
    "2025-01-01",  # New Year's Day
    "2025-01-20",  # MLK Day
    "2025-02-17",  # Presidents' Day
    "2025-04-18",  # Good Friday
    "2025-05-26",  # Memorial Day
    "2025-06-19",  # Juneteenth
    "2025-07-04",  # Independence Day
    "2025-09-01",  # Labor Day
    "2025-11-27",  # Thanksgiving
    "2025-12-25",  # Christmas
    # 2026
    "2026-01-01",  # New Year's Day
    "2026-01-19",  # MLK Day
    "2026-02-16",  # Presidents' Day
    "2026-04-03",  # Good Friday
    "2026-05-25",  # Memorial Day
    "2026-06-19",  # Juneteenth
    "2026-07-03",  # Independence Day (observed)
    "2026-09-07",  # Labor Day
    "2026-11-26",  # Thanksgiving
    "2026-12-25",  # Christmas
}

def validate_date(d_str):
    """Check if a date is a valid business day. Returns (is_valid, message, nearest_valid)."""
    dt = pd.Timestamp(d_str)
    if dt < pd.Timestamp("2025-06-08") or dt > pd.Timestamp(date.today()):
        return False, f"{d_str} is outside the available range (2025/06/08 to today)", None
    if dt.weekday() == 5:  # Saturday
        prev_fri = dt - timedelta(days=1)
        next_mon = dt + timedelta(days=2)
        return False, f"{d_str} is a Saturday", f"{prev_fri.strftime('%Y/%m/%d')} (Fri) or {next_mon.strftime('%Y/%m/%d')} (Mon)"
    if dt.weekday() == 6:  # Sunday
        prev_fri = dt - timedelta(days=2)
        next_mon = dt + timedelta(days=1)
        return False, f"{d_str} is a Sunday", f"{prev_fri.strftime('%Y/%m/%d')} (Fri) or {next_mon.strftime('%Y/%m/%d')} (Mon)"
    if dt.strftime("%Y-%m-%d") in US_MARKET_HOLIDAYS:
        nxt = dt + timedelta(days=1)
        while nxt.weekday() >= 5 or nxt.strftime("%Y-%m-%d") in US_MARKET_HOLIDAYS:
            nxt += timedelta(days=1)
        prv = dt - timedelta(days=1)
        while prv.weekday() >= 5 or prv.strftime("%Y-%m-%d") in US_MARKET_HOLIDAYS:
            prv -= timedelta(days=1)
        return False, f"{d_str} is a US market holiday", f"{prv.strftime('%Y/%m/%d')} or {nxt.strftime('%Y/%m/%d')}"
    return True, "OK", None
```

**Always run this validation before connecting to Snowflake.** If any date is invalid, tell the user why (weekend / holiday / out of range) and suggest the nearest valid business day. Ask them to confirm before proceeding. Do NOT query Snowflake to check available dates — the range and holiday list above are fixed and authoritative.

---

## Step 2 — Connect to Snowflake and download

Connect using the user's email via SSO, query the selected dates, and export to Excel. A browser window will open for SSO authentication.

```python
import sys, os, ssl

os.environ["SF_OCSP_FAIL_OPEN"] = "true"
os.environ["SNOWFLAKE_OCSP_DISABLE_OCSP_CHECKS"] = "true"
os.environ["PYTHONHTTPSVERIFY"] = "0"
os.environ["CURL_CA_BUNDLE"] = ""
os.environ["REQUESTS_CA_BUNDLE"] = ""
ssl._create_default_https_context = ssl._create_unverified_context

import OpenSSL.SSL as _ossl
_orig_set_verify = _ossl.Context.set_verify
def _patched_set_verify(self, mode, callback=None):
    if callback:
        _orig_set_verify(self, _ossl.VERIFY_NONE, callback)
    else:
        _orig_set_verify(self, _ossl.VERIFY_NONE)
_ossl.Context.set_verify = _patched_set_verify

import snowflake.connector
import pandas as pd

USER_EMAIL = "<USER_EMAIL>"  # ← replace with user's email
SELECTED_DATES = ["2026/05/22"]  # ← replace with user's selected dates

print("Connecting to Snowflake (SSO browser will open)...")
con = snowflake.connector.connect(
    user=USER_EMAIL,
    authenticator="externalbrowser",
    account="ucdgbco-apollo_dataengineering",
    role="FR_PRD_MCIS_AMAPS_SRV_ETL",
    warehouse="MCIS_PRD_AMAPS_ETL_WH",
    database="MCIS_DB",
    schema="AMAPS",
    insecure_mode=True,
    client_store_temporary_credential=True,
)
print("Connected!")

placeholders = ", ".join(f"'{d}'" for d in SELECTED_DATES)
query = f"SELECT * FROM MCIS_DB.AMAPS.RISKHOTFILE_MERGED WHERE ASOFDATE IN ({placeholders})"

print(f"Querying {len(SELECTED_DATES)} date(s): {', '.join(SELECTED_DATES)} ...")
cur = con.cursor()
cur.execute(query)
df = pd.DataFrame(cur.fetchall(), columns=[desc[0] for desc in cur.description])
print(f"Downloaded {len(df):,} rows x {len(df.columns)} columns")

output_path = os.path.join(os.path.expanduser("~"), "Downloads", f"AMAPS_RiskHotfile_{'_'.join(d.replace('/', '') for d in SELECTED_DATES)}.xlsx")
print(f"Writing to Excel: {output_path}")
df.to_excel(output_path, index=False, engine="openpyxl")
print(f"Saved to: {output_path}")

con.close()
print("Snowflake connection closed.")
```

---

## Output files

| Location | File |
|---|---|
| User's Downloads folder | `AMAPS_RiskHotfile_<dates>.xlsx` |

---

## Instructions

When this skill is invoked:

1. **Always ask for the user's email first.** This is required for Snowflake SSO authentication.
2. **Ask which dates they want.** Available range is 2025/06/08 through today.
3. **Validate every date locally before connecting to Snowflake.** Run the `validate_date()` function from Step 1 on each date. If a date is a Saturday, Sunday, or US market holiday, tell the user and suggest the nearest valid business day(s). Wait for the user to confirm corrected dates before proceeding.
4. Connect to Snowflake, download the data, and save to their Downloads folder as Excel.
5. Close the connection when done.

The Snowflake connection uses `externalbrowser` auth (Apollo SSO) so **any Apollo user with MCIS access** can authenticate — no passwords or tokens needed. The `client_store_temporary_credential=True` flag caches the SSO token so subsequent runs within the same session skip the browser popup.

If the download is large (100k+ rows), warn the user it may take a minute.
