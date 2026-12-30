"""Builds a fake BODS repository (SQLite) plus error logs. No client data."""
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

SAMPLE = Path(__file__).parent / "sample"
DB = SAMPLE / "repo.db"

# job, start "HH:MM", normal seconds, failure chance
JOBS = [
    ("JOB_SALES_DAILY_LOAD", "01:00", 1500, .16),
    ("JOB_CUSTOMER_MASTER", "01:30", 600, .05),
    ("JOB_INVENTORY_SNAPSHOT", "02:00", 900, .08),
    ("JOB_FINANCE_GL_POSTING", "03:00", 2100, .10),
    ("JOB_VENDOR_SYNC", "03:45", 300, .04),
    ("JOB_HR_EMPLOYEE_SYNC", "04:15", 240, .05),
    ("JOB_PRICING_FILE_IMPORT", "05:00", 180, .14),
    ("JOB_DWH_AGGREGATES", "06:00", 2700, .06),
]
ERRORS = [
    ("DBS-070401", "|Data flow {df}|Loader Query_TGT_{t}",
     "ODBC data source <DWH_PROD> error message for operation <SQLExecute>: "
     "<[Microsoft][ODBC Driver 17 for SQL Server][SQL Server]Violation of PRIMARY KEY constraint "
     "'PK_{t}'. Cannot insert duplicate key in object 'dbo.{t}'.>."),
    ("DBS-070300", "|Session {job}|Data flow {df}",
     "ODBC data source <DWH_PROD> error message for operation <SQLDriverConnect>: "
     "<Login timeout expired. Server 10.20.4.17 is not accessible.>."),
    ("FIL-080101", "|Data flow {df}|Reader SRC_{t}",
     "Cannot open file </data/inbound/{t}.csv>. Please check its path and permissions."),
    ("DBS-070401", "|Data flow {df}|Loader TGT_{t}",
     "ORA-01653: unable to extend table DWH.{t} by 8192 in tablespace DWH_DATA."),
    ("DBS-070401", "|Data flow {df}|Loader TGT_{t}",
     "ORA-12899: value too large for column \"DWH\".\"{t}\".\"DESCRIPTION\" (actual: 164, maximum: 100)."),
]


def build(now=None):
    now = now or datetime.now()
    rng = random.Random(now.toordinal())
    logs = SAMPLE / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    for old in logs.glob("error_*.txt"):
        old.unlink()
    rows, info = [], []
    key = 1000
    for back in range(30, -1, -1):
        day = (now - timedelta(days=back)).replace(hour=0, minute=0, second=0, microsecond=0)
        for i, (job, at, secs, p) in enumerate(JOBS):
            h, m = map(int, at.split(":"))
            start = day + timedelta(hours=h, minutes=m, seconds=rng.randint(0, 40))
            if start > now or (back == 1 and job == "JOB_HR_EMPLOYEE_SYNC"):
                continue  # the HR job is skipped yesterday to show "not started"
            key += 1
            fail = rng.random() < p or (back == 1 and i in (0, 6))
            took = int(secs * rng.uniform(.85, 1.2))
            if fail:
                took = int(took * rng.uniform(.1, .8))
            elif rng.random() < .05:
                took = int(took * 2.3)
            end = start + timedelta(seconds=took)
            path = ""
            if end > now:
                status, err, end_s, took = "S", 0, None, None
            else:
                end_s = str(end)
                # some failures finish as D with errors logged, as real BODS jobs can
                status = ("D" if rng.random() < .25 else "E") if fail else "D"
                err = 4 if fail else 0
            if fail and status != "S":
                pool = [ERRORS[2]] if "FILE" in job else [e for e in ERRORS if e[0] != "FIL-080101"]
                code, ctx, msg = rng.choice(pool)
                t = job.replace("JOB_", "")
                f = dict(job=job, df="DF_" + t, t=t)
                stamp = end.strftime("%m/%d/%Y %I:%M:%S %p")
                path = f"logs/error_{key}.txt"
                (SAMPLE / path).write_text(
                    f"(14.2) {stamp} (E) (9124:7716) {code}: {ctx.format(**f)}\n"
                    f"{msg.format(**f)}\n"
                    f"(14.2) {stamp} (E) (9124:7716) RUN-050304: |Session {job}\n"
                    f"Function call <raise_exception> failed, due to error in data flow <{f['df']}>.\n",
                    encoding="utf-8")
            rows.append((key, job, str(start), end_s, took, status, err))
            info.append((key, path))
    con = sqlite3.connect(DB)
    con.executescript("""
        DROP VIEW IF EXISTS ALVW_HISTORY; DROP TABLE IF EXISTS AL_HISTORY; DROP TABLE IF EXISTS LOGS;
        CREATE TABLE AL_HISTORY(OBJECT_KEY INTEGER, SERVICE TEXT, START_TIME TEXT, END_TIME TEXT,
                                EXECUTION_TIME INTEGER, STATUS TEXT, HAS_ERROR INTEGER);
        CREATE TABLE LOGS(OBJECT_KEY INTEGER, ERROR_LOG TEXT);
        CREATE VIEW ALVW_HISTORY AS SELECT h.*, l.ERROR_LOG FROM AL_HISTORY h JOIN LOGS l USING(OBJECT_KEY);
    """)
    con.executemany("INSERT INTO AL_HISTORY VALUES(?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT INTO LOGS VALUES(?,?)", info)
    con.commit()
    con.close()


if __name__ == "__main__":
    build()
    print("Sample repository created:", DB)
