"""Clean the Myna practice workbook and load it into SQLite.

Usage:  python clean.py
Reads:  dataset.xlsx
Writes: myna.db (SQLite: raw_* tables as received, cleaned tables, cleaning_log)
        output/cleaned_workbook.xlsx (cleaned sheets + cleaning_log sheet)

Rule: nothing is deleted silently. Exact duplicate rows are removed (and logged);
every other problem row is kept and marked in a dq_flag column, so each query can
decide whether to include it.
"""

import sqlite3
from pathlib import Path

import pandas as pd

SRC = Path("dataset.xlsx")
DB = Path("myna.db")
OUT = Path("output")

log = []


def record(table, issue, rows, action, ids):
    log.append({
        "table": table,
        "issue": issue,
        "records_affected": int(rows),
        "action": action,
        "record_ids": ", ".join(map(str, ids))[:200],
    })


def add_flag(df, mask, flag):
    """Append a flag to dq_flag for rows matching mask (several flags are ';'-joined)."""
    current = df.loc[mask, "dq_flag"]
    df.loc[mask, "dq_flag"] = current.where(current == "", current + ";") + flag


def drop_exact_duplicates(df, table, key):
    dup = df.duplicated(keep="first")
    record(table, f"Exact duplicate row (same {key} and all columns)", dup.sum(),
           "Removed the second copy; the first is kept", df.loc[dup, key])
    return df[~dup].copy()


def clean_users(u):
    u = drop_exact_duplicates(u, "users", "user_id")
    u["dq_flag"] = ""
    u["signup_date"] = pd.to_datetime(u["signup_date"]).dt.date
    for col in ["state", "acquisition_channel"]:
        miss = u[col].isna()
        record("users", f"Missing {col}", miss.sum(),
               f"Kept; filled with 'Unknown' and flagged missing_{col}", u.loc[miss, "user_id"])
        add_flag(u, miss, f"missing_{col}")
        u[col] = u[col].fillna("Unknown")
    return u


def clean_events(e, users):
    e = drop_exact_duplicates(e, "events", "event_id")
    e["dq_flag"] = ""
    e["event_timestamp"] = pd.to_datetime(e["event_timestamp"], errors="coerce")

    checks = [
        (e["event_timestamp"].isna(), "missing_timestamp", "Missing event_timestamp",
         "Kept and flagged; excluded from time-based metrics (MAU, retention, last activity)"),
        (~e["user_id"].isin(users["user_id"]), "unmatched_user", "user_id not in users (orphan)",
         "Kept and flagged; excluded from user-level metrics; to be raised with the product team"),
        (e["event_name"].eq("unknown_event"), "unknown_event_name", "event_name 'unknown_event' (not a valid event type)",
         "Kept and flagged; shown separately in the event mix, excluded from funnel"),
    ]
    for mask, flag, issue, action in checks:
        record("events", issue, mask.sum(), action, e.loc[mask, "event_id"])
        add_flag(e, mask, flag)

    shared = e.groupby("session_id")["user_id"].transform("nunique") > 1
    record("events", "session_id values shared by more than one user (count = session ids)", e.loc[shared, "session_id"].nunique(),
           "Kept, not flagged per row; session_id is treated as unique only together with user_id",
           sorted(e.loc[shared, "session_id"].unique())[:15])

    e["event_timestamp"] = e["event_timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
    return e


def clean_chats(c, users):
    c = drop_exact_duplicates(c, "chatbot_interactions", "interaction_id")
    c["dq_flag"] = ""
    c["interaction_timestamp"] = pd.to_datetime(c["interaction_timestamp"]).dt.strftime("%Y-%m-%d %H:%M:%S")

    miss = c["topic"].isna()
    record("chatbot_interactions", "Missing topic", miss.sum(),
           "Kept; filled with 'Unknown' and flagged missing_topic", c.loc[miss, "interaction_id"])
    add_flag(c, miss, "missing_topic")
    c["topic"] = c["topic"].fillna("Unknown")

    bad = c["message_count"] < 1
    record("chatbot_interactions", "message_count below 1 (invalid, e.g. -1)", bad.sum(),
           "Kept the interaction; message_count set to NULL (true value unknown) and flagged",
           c.loc[bad, "interaction_id"])
    add_flag(c, bad, "invalid_message_count")
    c["message_count"] = c["message_count"].astype("Int64").mask(bad)

    orphan = ~c["user_id"].isin(users["user_id"])
    record("chatbot_interactions", "user_id not in users (orphan)", orphan.sum(), "None found", [])
    return c


def main():
    raw = pd.read_excel(SRC, sheet_name=None)
    users = clean_users(raw["users"].copy())
    events = clean_events(raw["events"].copy(), users)
    chats = clean_chats(raw["chatbot_interactions"].copy(), users)

    record("events", "Events dated after the assignment was received (1 Dec 2026)",
           (pd.to_datetime(events["event_timestamp"]) > "2026-12-01").sum(),
           "Kept; the data is synthetic, so the window is taken as Aug 2026 - Jan 2027. "
           "Jan 2027 is partial (last event 17 Jan) and is marked partial in monthly views", [])

    log_df = pd.DataFrame(log)
    log_df = log_df[log_df["records_affected"] > 0].reset_index(drop=True)

    if DB.exists():
        DB.unlink()
    with sqlite3.connect(DB) as con:
        for name, df in raw.items():
            if name != "data_dictionary":
                df.to_sql(f"raw_{name}", con, index=False)
        con.executescript(Path("schema.sql").read_text())
        users.to_sql("users", con, index=False, if_exists="append")
        events.to_sql("events", con, index=False, if_exists="append")
        chats.to_sql("chatbot_interactions", con, index=False, if_exists="append")
        log_df.to_sql("cleaning_log", con, index=False)

    OUT.mkdir(exist_ok=True)
    with pd.ExcelWriter(OUT / "cleaned_workbook.xlsx") as xw:
        users.to_excel(xw, sheet_name="users", index=False)
        events.to_excel(xw, sheet_name="events", index=False)
        chats.to_excel(xw, sheet_name="chatbot_interactions", index=False)
        log_df.to_excel(xw, sheet_name="cleaning_log", index=False)

    print(log_df[["table", "issue", "records_affected"]].to_string(index=False))
    print(f"\nusers {len(users)}, events {len(events)}, chatbot_interactions {len(chats)} -> {DB}")


if __name__ == "__main__":
    main()
