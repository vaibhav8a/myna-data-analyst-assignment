"""Build the Task D dashboard from myna.db.

Usage:  python dashboard.py
Writes: output/dashboard.html (interactive Plotly: hover, zoom, date range slider/filter)
        output/dashboard.pdf  (static copy of the same visuals plus KPI definitions)
"""

import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

OUT = Path("output")
FUNNEL_STAGES = ["app_open", "content_view", "chatbot_start", "chatbot_message_sent", "return_visit"]
STATUS_COLOURS = {"Answered": "#2a9d8f", "Escalated": "#e9c46a", "Unanswered": "#e76f51"}

KPI_NOTES = [
    ("Registered users", "Distinct user_id in the cleaned users table (1 exact duplicate removed). Period: all signups, 1 Aug - 28 Oct 2026."),
    ("Weekly signups", "Count of users by the week (Mon start) of signup_date."),
    ("Monthly active users (MAU)", "Distinct registered users with >= 1 event in the calendar month. Excludes the orphan user U9999 and the event with no timestamp. Jan 2027 is partial (data ends 17 Jan)."),
    ("Users by state / channel", "Registered users grouped by state or acquisition_channel. 'Unknown' = missing at source."),
    ("Event mix", "Count of events by event_name and the event's platform, all dates. unknown_event (1 row) shown as recorded."),
    ("Chatbot resolution", "Share of chatbot_interactions per topic by response_status. Numerator: interactions with that status. Denominator: all interactions for the topic. All dates."),
    ("Engagement funnel", "Users who ever recorded each event type / registered users (120). Stages are not forced into time order, so a later stage can exceed an earlier one."),
    ("Month-2 retention", "Users with >= 1 event in the calendar month after their signup month / users with >= 1 event in their signup month, by signup cohort."),
]


def load(con):
    q = lambda s: pd.read_sql_query(s, con)
    data = {
        "signups": q("SELECT date(signup_date, '-6 days', 'weekday 1') AS week, COUNT(*) AS users "
                     "FROM users GROUP BY week ORDER BY week"),
        "mau": q("SELECT strftime('%Y-%m-01', e.event_timestamp) AS month, COUNT(DISTINCT e.user_id) AS mau "
                 "FROM events e JOIN users u USING (user_id) WHERE e.event_timestamp IS NOT NULL "
                 "GROUP BY month ORDER BY month"),
        "state": q("SELECT state, COUNT(*) AS users FROM users GROUP BY state ORDER BY users DESC"),
        "channel": q("SELECT acquisition_channel, COUNT(*) AS users FROM users "
                     "GROUP BY acquisition_channel ORDER BY users DESC"),
        "events": q("SELECT event_name, platform, COUNT(*) AS n FROM events GROUP BY event_name, platform"),
        "chat": q("SELECT topic, response_status, COUNT(*) AS n FROM chatbot_interactions "
                  "WHERE topic <> 'Unknown' GROUP BY topic, response_status"),
        "funnel": q("SELECT event_name, COUNT(DISTINCT user_id) AS users FROM events "
                    "WHERE user_id IN (SELECT user_id FROM users) GROUP BY event_name"),
        "retention": pd.read_csv(OUT / "q7b.csv"),
        "registered": q("SELECT COUNT(*) AS n FROM users")["n"][0],
    }
    data["mau"]["month"] = pd.to_datetime(data["mau"]["month"])
    data["signups"]["week"] = pd.to_datetime(data["signups"]["week"])
    chat = data["chat"].pivot(index="topic", columns="response_status", values="n").fillna(0)
    data["chat_pct"] = (chat.div(chat.sum(axis=1), axis=0) * 100).sort_values("Answered")
    funnel = data["funnel"].set_index("event_name").reindex(FUNNEL_STAGES)["users"]
    data["funnel_pct"] = (funnel / data["registered"] * 100).round(1)
    return data


def build_html(d):
    fig = make_subplots(
        rows=4, cols=2, vertical_spacing=0.09,
        subplot_titles=["Weekly signups", "Monthly active users (Jan 2027 partial)",
                        "Registered users by state", "Registered users by acquisition channel",
                        "Events by type and platform", "Chatbot interactions by topic and status (%)",
                        "Engagement funnel (% of registered users)", "Month-2 retention by signup cohort (%)"])
    fig.add_bar(x=d["signups"]["week"], y=d["signups"]["users"], name="Signups", row=1, col=1, showlegend=False)
    fig.add_scatter(x=d["mau"]["month"], y=d["mau"]["mau"], mode="lines+markers", name="MAU",
                    row=1, col=2, showlegend=False)
    fig.add_bar(x=d["state"]["state"], y=d["state"]["users"], row=2, col=1, showlegend=False)
    fig.add_bar(x=d["channel"]["acquisition_channel"], y=d["channel"]["users"], row=2, col=2, showlegend=False)
    for platform, grp in d["events"].groupby("platform"):
        fig.add_bar(x=grp["event_name"], y=grp["n"], name=platform, legendgroup="platform", row=3, col=1)
    for status, colour in STATUS_COLOURS.items():
        fig.add_bar(y=d["chat_pct"].index, x=d["chat_pct"][status].round(1), name=status, orientation="h",
                    marker_color=colour, legendgroup="status", row=3, col=2)
    fig.add_bar(x=d["funnel_pct"].index, y=d["funnel_pct"].values, row=4, col=1, showlegend=False)
    fig.add_bar(x=d["retention"]["signup_month"], y=d["retention"]["month2_retention_pct"], row=4, col=2,
                showlegend=False)
    fig.update_layout(barmode="stack", height=1500, title="Myna Bolo engagement dashboard (synthetic practice data)",
                      template="plotly_white")
    # Date filters: range selector buttons and a draggable range on both time-series charts.
    fig.update_xaxes(row=1, col=1, rangeselector=dict(buttons=[
        dict(count=1, label="1m", step="month", stepmode="backward"),
        dict(count=2, label="2m", step="month", stepmode="backward"),
        dict(step="all", label="All")]))
    fig.update_xaxes(row=1, col=2, rangeselector=dict(buttons=[
        dict(count=3, label="3m", step="month", stepmode="backward"),
        dict(step="all", label="All")]))
    notes = "".join(f"<li><b>{k}</b>: {v}</li>" for k, v in KPI_NOTES)
    html = fig.to_html(include_plotlyjs="cdn", full_html=True)
    html = html.replace("</body>", f"<div style='font-family:sans-serif;max-width:1100px;margin:20px auto'>"
                                   f"<h2>KPI definitions</h2><ul>{notes}</ul></div></body>")
    (OUT / "dashboard.html").write_text(html)


def build_pdf(d):
    with PdfPages(OUT / "dashboard.pdf") as pdf:
        fig, ax = plt.subplots(4, 2, figsize=(14, 18))
        fig.suptitle("Myna Bolo engagement dashboard (synthetic practice data, Aug 2026 - Jan 2027)", fontsize=15)
        a = ax[0, 0]; a.bar(d["signups"]["week"], d["signups"]["users"], width=5); a.set_title("Weekly signups")
        a.tick_params(axis="x", rotation=30)
        a = ax[0, 1]; a.plot(d["mau"]["month"], d["mau"]["mau"], marker="o")
        a.set_title("Monthly active users (Jan 2027 partial)"); a.tick_params(axis="x", rotation=30)
        for x, y in zip(d["mau"]["month"], d["mau"]["mau"]):
            a.annotate(str(y), (x, y), textcoords="offset points", xytext=(0, 6), ha="center")
        ax[1, 0].bar(d["state"]["state"], d["state"]["users"]); ax[1, 0].set_title("Registered users by state")
        ax[1, 1].bar(d["channel"]["acquisition_channel"], d["channel"]["users"])
        ax[1, 1].set_title("Registered users by acquisition channel"); ax[1, 1].tick_params(axis="x", rotation=15)
        ev = d["events"].pivot(index="event_name", columns="platform", values="n").fillna(0)
        ev.plot.bar(stacked=True, ax=ax[2, 0], rot=25); ax[2, 0].set_title("Events by type and platform")
        ax[2, 0].set_xlabel("")
        d["chat_pct"][list(STATUS_COLOURS)].plot.barh(stacked=True, ax=ax[2, 1],
                                                      color=list(STATUS_COLOURS.values()))
        ax[2, 1].set_title("Chatbot interactions by topic and response status (%)"); ax[2, 1].set_ylabel("")
        ax[2, 1].legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3, frameon=False)
        a = ax[3, 0]; a.bar(d["funnel_pct"].index, d["funnel_pct"].values); a.tick_params(axis="x", rotation=20)
        a.set_title("Engagement funnel: % of 120 registered users who ever did each step")
        for i, v in enumerate(d["funnel_pct"].values):
            a.annotate(f"{v}%", (i, v), textcoords="offset points", xytext=(0, 4), ha="center")
        a = ax[3, 1]; a.bar(d["retention"]["signup_month"], d["retention"]["month2_retention_pct"])
        a.set_title("Month-2 retention by signup cohort (%)"); a.set_ylim(0, 110)
        for i, v in enumerate(d["retention"]["month2_retention_pct"]):
            a.annotate(f"{v}%", (i, v), textcoords="offset points", xytext=(0, 4), ha="center")
        fig.tight_layout(rect=(0, 0, 1, 0.97))
        pdf.savefig(fig); plt.close(fig)

        fig = plt.figure(figsize=(14, 9)); fig.suptitle("KPI definitions", fontsize=15)
        text = "\n\n".join(f"{k}: {v}" for k, v in KPI_NOTES)
        fig.text(0.05, 0.92, text, va="top", wrap=True, fontsize=11)
        pdf.savefig(fig); plt.close(fig)


def main():
    with sqlite3.connect("myna.db") as con:
        data = load(con)
    build_html(data)
    build_pdf(data)
    print("wrote output/dashboard.html and output/dashboard.pdf")


if __name__ == "__main__":
    main()
