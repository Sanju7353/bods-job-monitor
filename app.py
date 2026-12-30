from datetime import datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

import ai
import data
import sample_data

st.set_page_config(page_title="BODS Job Monitor", page_icon="📊", layout="wide")
BLUE, RED, GRAY = "#257de0", "#dc3c3d", "#8a8a8a"


def secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except FileNotFoundError:
        return default


@st.cache_data(ttl=60, show_spinner="Reading job history…")
def get_runs(repo_url):
    return data.load_runs(repo_url or None)


@st.cache_data(ttl=3600, show_spinner="Loading models…")
def get_models(provider, key):
    return ai.list_models(provider, key)


@st.cache_resource
def make_sample(day):
    sample_data.build()


repo_url = secret("REPO_URL")
real = bool(repo_url)
if not real:
    make_sample(str(datetime.now().date()))
try:
    runs = get_runs(repo_url)
except Exception as e:
    st.error(f"Could not read the BODS repository ({type(e).__name__}). Check REPO_URL, the driver and the login.")
    st.stop()

# ---------- AI settings ----------
with st.sidebar:
    st.header("AI settings")
    provider = st.selectbox("AI provider", list(ai.PROVIDERS))
    conf, key, model, ready = ai.PROVIDERS[provider], "", None, False
    cloud = bool(conf and conf[1])
    if cloud and real and secret("ALLOW_CLOUD_AI", False) is not True:
        st.error("Cloud AI is blocked for real job data. Use Ollama, or set ALLOW_CLOUD_AI after client approval.")
    elif conf:
        if cloud:
            key = secret(conf[1]) or st.text_input("API key", type="password",
                                                   help="Kept only for this browser session.")
            st.warning("Use free cloud keys with sample data only, unless the client approves.")
        if key or not cloud:
            try:
                models = get_models(provider, key)
                pick = next((i for i, m in enumerate(models) if "flash" in m or "gpt-oss" in m), 0)
                model = st.selectbox("Model", models, index=pick if models else None)
                ready = bool(model)
                if not models:
                    st.info("No models found. For Ollama, download one first.")
            except ai.AIError as e:
                st.error(str(e))
    if st.button("Refresh data", width="stretch"):
        get_runs.clear()
        st.rerun()

# ---------- Filters ----------
st.title("BODS Job Monitor")
st.caption("Live repository" if real else "Sample data: all jobs and errors on this page are made up")
f1, f2, f3 = st.columns([1, 2, 1])
span = f1.selectbox("Period", ["Today", "Last 7 days", "Last 30 days"], index=1)
jobs = f2.multiselect("Jobs", sorted(runs["job"].unique()), placeholder="All jobs")
result = f3.selectbox("Result", ["All", "Succeeded", "Failed", "Running"])
first = datetime.now().date() - timedelta(days={"Today": 0, "Last 7 days": 6, "Last 30 days": 29}[span])
view = runs[runs["start"].dt.date >= first]
if jobs:
    view = view[view["job"].isin(jobs)]
schedule = [] if real else [(j[0], j[1]) for j in sample_data.JOBS if not jobs or j[0] in jobs]
missed = data.missed(runs, schedule, first)
failed = view[view["result"] == "Failed"]
count = view["result"].value_counts()
good, bad = int(count.get("Succeeded", 0)), int(count.get("Failed", 0))

for col, (label, value) in zip(st.columns(6), [
    ("Total runs", len(view)), ("✓ Succeeded", good), ("✕ Failed", bad),
    ("Running", int(count.get("Running", 0))),
    ("Success rate", f"{good / (good + bad):.0%}" if good + bad else "–"),
    ("Not started", len(missed) if schedule else "–"),
]):
    col.metric(label, value, border=True)

# ---------- Charts ----------
c1, c2 = st.columns([3, 2])
names = {"Succeeded": "✓ Succeeded", "Failed": "✕ Failed", "Running": "Running"}
with c1:
    st.subheader("Runs per day")
    daily = view.assign(Day=view["start"].dt.strftime("%Y-%m-%d"), Result=view["result"].map(names))
    daily = daily.dropna(subset=["Result"]).groupby(["Day", "Result"]).size().reset_index(name="Runs")
    daily["Order"] = daily["Result"].map({"✕ Failed": 0, "✓ Succeeded": 1, "Running": 2})
    st.altair_chart(alt.Chart(daily).mark_bar(size=16, stroke="white", strokeWidth=1).encode(
        x=alt.X("Day:O", title=None, axis=alt.Axis(labelAngle=0, labelOverlap=True,
                labelExpr="timeFormat(toDate(datum.value), '%d %b')")),
        y=alt.Y("Runs:Q", title="Runs", axis=alt.Axis(tickMinStep=1)),
        color=alt.Color("Result:N", scale=alt.Scale(domain=list(names.values()), range=[BLUE, RED, GRAY]),
                        legend=alt.Legend(orient="top", title=None)),
        order="Order:Q", tooltip=["Day", "Result", "Runs"]).properties(height=280), width="stretch")
with c2:
    st.subheader("Failures by job")
    if failed.empty:
        st.success("No failed jobs in this period.")
    else:
        by_job = failed.groupby("job").size().reset_index(name="Failures")
        base = alt.Chart(by_job).encode(
            y=alt.Y("job:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
            x=alt.X("Failures:Q", axis=None), tooltip=[alt.Tooltip("job", title="Job"), "Failures"])
        st.altair_chart((base.mark_bar(size=16, color=RED, cornerRadiusEnd=4)
                         + base.mark_text(align="left", dx=5, color=GRAY).encode(text="Failures:Q"))
                        .properties(height=280), width="stretch")

# ---------- Details ----------
t1, t2, t3, t4 = st.tabs(["Failed jobs", "All runs", "Slow or not started", "Ask AI"])


def log_of(row):
    return data.read_log(row["log_path"], real)


def explain(row):
    log = log_of(row)
    if not ready:
        return ai.rule_summary(log)
    cache = st.session_state.setdefault("summaries", {})
    slot = (provider, model, row["run_id"])
    if slot not in cache:
        cache[slot] = ai.ask(provider, key, model, ai.SUMMARY, f"Job: {row['job']}\n{log}")
    return cache[slot]


with t1:
    if failed.empty:
        st.info("Nothing failed in this period.")
    else:
        options = failed.set_index("run_id")
        chosen = st.selectbox("Choose a failed run", options.index, format_func=lambda i:
                              f"{options.loc[i, 'job']}  ·  {options.loc[i, 'start']:%d %b %Y, %H:%M}")
        row = failed[failed["run_id"] == chosen].iloc[0]
        left, right = st.columns(2)
        with left:
            st.markdown("#### Failure summary")
            if not ready:
                st.caption("From built-in rules. Choose an AI provider in the sidebar for AI summaries.")
                st.markdown(explain(row))
            else:
                done = (provider, model, row["run_id"]) in st.session_state.get("summaries", {})
                if done or st.button("Explain with AI", type="primary"):
                    try:
                        with st.spinner("Reading the log…"):
                            st.markdown(explain(row))
                        st.caption(f"Written by {model}. Check it against the log before acting.")
                    except ai.AIError as e:
                        st.error(str(e))
        with right:
            st.markdown("#### Original error log")
            st.code(log_of(row) or "No error log recorded.", language=None, wrap_lines=True)

with t2:
    table = view if result == "All" else view[view["result"] == result]
    table = table[["job", "start", "end", "seconds", "result"]].rename(columns={
        "job": "Job", "start": "Start", "end": "End", "seconds": "Seconds", "result": "Result"})
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("Download CSV", table.to_csv(index=False), "bods_runs.csv", "text/csv")

with t3:
    a, b = st.columns(2)
    a.markdown("#### Slower than usual")
    a.caption("Successful runs that took over 1.5 times the job's typical time")
    slow = view[view["slow"]]
    a.dataframe(pd.DataFrame({"Job": slow["job"], "Start": slow["start"], "Minutes": (slow["seconds"] / 60).round(1),
                              "Typical minutes": (slow["typical"] / 60).round(1)}), hide_index=True, width="stretch")
    b.markdown("#### Scheduled but not started")
    b.caption("No run found more than 30 minutes after the expected time" if schedule
              else "Add your job schedule to turn this check on")
    b.dataframe(missed, hide_index=True, width="stretch")


def chat_context():
    per_job = view.groupby(["job", "result"]).size().unstack(fill_value=0)
    parts = [f"Period: {span}. Now: {datetime.now():%Y-%m-%d %H:%M}. Total {len(view)}, succeeded {good}, failed {bad}.",
             "Runs per job:\n" + per_job.to_csv(), "Not started:\n" + missed.to_csv(index=False),
             f"Newest failures ({min(len(failed), 15)} of {len(failed)}):"]
    parts += [f"{r['job']} at {r['start']}:\n{log_of(r)[:700]}" for _, r in failed.head(15).iterrows()]
    return "\n\n".join(parts)


with t4:
    if not ready:
        st.info("Choose an AI provider in the sidebar to ask questions about the jobs.")
    else:
        chat = st.session_state.setdefault("chat", [])
        for m in chat:
            st.chat_message(m["role"]).markdown(m["content"])
        if q := st.chat_input("Example: Why did the sales load fail?"):
            st.chat_message("user").markdown(q)
            try:
                with st.spinner("Thinking…"):
                    answer = ai.ask(provider, key, model, q, chat_context(), chat[-6:])
                st.chat_message("assistant").markdown(answer)
                chat += [{"role": "user", "content": q}, {"role": "assistant", "content": answer}]
            except ai.AIError as e:
                st.error(str(e))
