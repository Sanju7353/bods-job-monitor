"""Reads job runs. All counts come from here (SQL/pandas), never from the AI."""
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

import sample_data

# Column names can vary by BODS version: check against your DEV repository.
QUERY = """SELECT OBJECT_KEY, SERVICE, START_TIME, END_TIME, EXECUTION_TIME,
                  STATUS, HAS_ERROR, ERROR_LOG
           FROM ALVW_HISTORY WHERE START_TIME >= :since"""
COLS = ["run_id", "job", "start", "end", "seconds", "status_code", "has_error", "log_path"]


def classify(status, has_error):
    """A job can end as D (done) and still have logged errors, so check both."""
    if status == "E" or (pd.notna(has_error) and int(has_error) != 0):
        return "Failed"
    return {"D": "Succeeded", "S": "Running"}.get(status, "Other")


def load_runs(repo_url=None, days=31):
    since = datetime.now() - timedelta(days=days)
    if repo_url:
        engine, param = create_engine(repo_url), since
    else:
        engine, param = create_engine(f"sqlite:///{sample_data.DB.as_posix()}"), str(since)
    try:
        with engine.connect() as con:
            df = pd.read_sql(text(QUERY), con, params={"since": param})
    finally:
        engine.dispose()
    df.columns = COLS
    df["start"], df["end"] = pd.to_datetime(df["start"]), pd.to_datetime(df["end"])
    df["seconds"] = pd.to_numeric(df["seconds"])
    df["status_code"] = df["status_code"].astype(str).str.strip()
    df["result"] = [classify(s, e) for s, e in zip(df["status_code"], df["has_error"])]
    ok = df[df["result"] == "Succeeded"]
    df["typical"] = df["job"].map(ok.groupby("job")["seconds"].median())
    df["slow"] = (df["result"] == "Succeeded") & (df["seconds"] > 1.5 * df["typical"])
    return df.sort_values("start", ascending=False).reset_index(drop=True)


def read_log(log_path, real=False):
    if not log_path or pd.isna(log_path):
        return ""
    path = Path(log_path) if real else sample_data.SAMPLE / log_path
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:12000]
    except OSError as e:
        return f"[Could not open the log file: {e}]"


def missed(runs, schedule, first_day, now=None, grace=30):
    """Daily jobs whose start time has passed with no run that day."""
    now = now or datetime.now()
    seen = set(zip(runs["job"], runs["start"].dt.date))
    out, day = [], first_day
    while day <= now.date():
        for job, at in schedule:
            due = datetime.combine(day, datetime.strptime(at, "%H:%M").time())
            if due + timedelta(minutes=grace) < now and (job, day) not in seen:
                out.append({"Job": job, "Expected start": due})
        day += timedelta(days=1)
    return pd.DataFrame(out, columns=["Job", "Expected start"])
