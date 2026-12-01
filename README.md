# Myna Mahila Foundation: Data Analyst Intern assignment

Vaibhav Srivastava · [github.com/vaibhav8a](https://github.com/vaibhav8a)

## Deliverables

| Checklist item | File |
|---|---|
| SQL file with all queries, commented | [`queries.sql`](queries.sql) (SQLite), results in [`output/query_results.md`](output/query_results.md) |
| Cleaned workbook and cleaning log | [`output/cleaned_workbook.xlsx`](output/cleaned_workbook.xlsx) (sheets: users, events, chatbot_interactions, cleaning_log) |
| Dashboard | [`output/dashboard.pdf`](output/dashboard.pdf) (static) and [`output/dashboard.html`](output/dashboard.html) (interactive, with date range buttons, zoom and hover) |
| Insight note (1 page) | [`insight_note.md`](insight_note.md) |
| README | this file (Tasks A, B and F are answered below) |

## Tools and how to reproduce

Python 3.10+ with pandas, openpyxl, matplotlib and plotly; SQLite 3.25+ (for window functions).

```bash
pip install -r requirements.txt
python clean.py        # dataset.xlsx -> myna.db + output/cleaned_workbook.xlsx
python run_queries.py  # queries.sql   -> output/query_results.md + output/qN.csv
python dashboard.py    # myna.db       -> output/dashboard.html + output/dashboard.pdf
```

`schema.sql` defines the cleaned tables (keys and CHECK constraints). The raw sheets are also loaded unchanged as `raw_users`, `raw_events` and `raw_chatbot_interactions`, so every cleaning step can be compared against the source.

## Task A: data understanding and database concepts

| Table | What one row is | Primary key | Relationships |
|---|---|---|---|
| `users` (121 rows raw, 120 clean) | One registered user: signup date, state, age group, acquisition channel, registration platform | `user_id` | Parent of both other tables |
| `events` (1,381 raw, 1,380 clean) | One action on the platform (app_open, content_view, chatbot_start, chatbot_message_sent, service_info_view, return_visit) with timestamp, platform and session | `event_id` | `events.user_id` → `users.user_id` (many events per user) |
| `chatbot_interactions` (451 raw, 450 clean) | One chatbot conversation: topic, response status (Answered / Escalated / Unanswered) and number of messages | `interaction_id` | `chatbot_interactions.user_id` → `users.user_id` (many per user) |
| `data_dictionary` | Documentation of the key columns, not data | – | – |

`session_id` is not a key: the same session id appears under different users (365 of 426 ids), so a session can only be identified by `(user_id, session_id)`. Events and chatbot interactions have no shared key, so they can only be linked through `user_id` and time.

**Preventing duplicates in production**
- Declare the primary keys (`user_id`, `event_id`, `interaction_id`) as `PRIMARY KEY` / `UNIQUE` so the database rejects a second copy, as `schema.sql` does.
- Have the app generate a unique id once per event (e.g. a UUID created on the device) and load with `INSERT ... ON CONFLICT DO NOTHING`, so a retried upload of the same event is ignored instead of stored twice.
- For users, also add a unique constraint on the natural identifier (e.g. phone number) so one person cannot register twice under two ids.
- Add `FOREIGN KEY` constraints so an event or interaction cannot reference a user that does not exist.

**Checks before joining**
1. Key uniqueness on the "one" side: `users.user_id` must be unique, or the join multiplies event rows (the raw data has U0015 twice, which would double-count that user's events).
2. Referential integrity: every `user_id` in events and interactions should exist in users. One event belongs to `U9999`, who is not in users; an inner join would silently drop it.
3. Matching types and formats: ids are text in all tables with the same `U0001` pattern, and timestamps parse as dates (one event has a blank timestamp).
4. Grain: aggregate events and interactions per user separately before joining them together, otherwise a user with 10 events and 4 chats becomes 40 rows (Q5 does this).

## Task B: data cleaning

The full log, with record ids, is the `cleaning_log` sheet in `output/cleaned_workbook.xlsx` and the `cleaning_log` table in `myna.db`. Nothing is deleted silently: only exact duplicate rows are removed; every other issue is kept and marked in a `dq_flag` column so each query decides whether to use it.

| Table | Issue | Records | Action |
|---|---|---|---|
| users | Exact duplicate row (U0015) | 1 | Removed the second copy |
| users | Missing `state` (U0008) | 1 | Kept, set to 'Unknown', flagged |
| users | Missing `acquisition_channel` (U0020) | 1 | Kept, set to 'Unknown', flagged |
| events | Exact duplicate row (E00006) | 1 | Removed the second copy |
| events | Missing `event_timestamp` (E00031) | 1 | Kept, flagged, excluded from time-based metrics |
| events | `user_id` U9999 not in users (E00011) | 1 | Kept, flagged, excluded from user-level metrics |
| events | `event_name` = 'unknown_event' (E00021) | 1 | Kept, flagged, excluded from retention activity |
| events | `session_id` shared across users | 365 ids | Kept; sessions keyed on (user_id, session_id) |
| events | Dated after 1 Dec 2026, when the assignment was received | 234 | Kept: the data is synthetic, so the window is taken as Aug 2026 – Jan 2027, with Jan marked partial |
| chatbot_interactions | Exact duplicate row (C00041) | 1 | Removed the second copy |
| chatbot_interactions | Missing `topic` (C00013) | 1 | Kept, set to 'Unknown', flagged |
| chatbot_interactions | `message_count` = -1 (C00026) | 1 | Kept, value set to NULL (true count unknown), flagged |

Also checked and found clean: no events or interactions before the user's signup date, no orphan user ids in chatbot_interactions, and all category values are spelled consistently.

**Data-quality rules for future collection**
1. Required fields: `state`, `acquisition_channel`, `topic` and every timestamp must be filled at the point of capture (a required dropdown, not free text); the pipeline rejects blanks.
2. Allowed values: `event_name`, `platform`, `response_status` and `topic` must come from a fixed list; anything else (like 'unknown_event') goes to a quarantine table and raises an alert.
3. Range checks: `message_count` must be at least 1; timestamps must not be in the future or before the user's signup date.
4. Uniqueness and integrity: unique ids enforced by the database and every `user_id` must exist in users, as described in Task A.

## Task C: SQL

All in [`queries.sql`](queries.sql), written for **SQLite**. It uses joins, GROUP BY, CTEs, correlated `EXISTS` subqueries and window functions (`RANK() OVER`, `SUM() OVER ()`). Headline results:

- Q1: 120 registered users; Maharashtra 56, Andhra Pradesh 30, Karnataka 22, Haryana 11, Unknown 1.
- Q3: 119 users (99.2%) started a chatbot interaction according to the interactions table; only 90 (75.0%) according to `chatbot_start` events.
- Q4: MAU 33 (Aug), 69, 102 (Oct), 87, 52, 13 (Jan, partial).
- Q7: 6 users were active in their signup month but not the next month. Month-2 retention: Aug cohort 87.9%, Sep 92.6%, Oct 100%. The definition and its limits are commented above the query.

## Task D: dashboard

Eight visuals: weekly signups, monthly active users, users by state, users by acquisition channel, events by type and platform, chatbot resolution by topic, an engagement funnel and month-2 retention by cohort. The HTML version has date range buttons and zoom on the time series; the PDF has the same visuals plus a page of KPI definitions (numerator, denominator and period for each).

## Task E: insights

See [`insight_note.md`](insight_note.md).

## Task F: learning agility

I had not used SQLite's date modifiers in depth before; in PostgreSQL I would write `date_trunc('week', ...)`, which SQLite does not have. I read the SQLite "Date and Time Functions" documentation and learned that modifiers are applied left to right, so `date(d, 'weekday 1', '-7 days')`, which I wrote first to get the Monday of the week, is wrong when the date is already a Monday (it jumps a whole week back). The correct form is `date(d, '-6 days', 'weekday 1')`, and `'start of month', '+1 month'` gives the next calendar month for the retention query. I caught the bug by checking a known Monday (3 Aug 2026) against the output. Next I would try Metabase on top of the same SQLite file, so the dashboard filters run live SQL instead of a static export.

## Assumptions

- The data is synthetic and runs to 17 Jan 2027, so dates after the assignment date are treated as valid; January 2027 is a partial month.
- "Active" means at least one event in the events table. Chatbot interactions are used for chatbot metrics but not counted as activity in MAU or retention, because they are logged separately.
- Calendar months are used for MAU and retention (not rolling 30-day windows).

## AI usage

I used Claude (Claude Code) as an assistant throughout: to write the Python scripts, the SQL queries and the chart code, and to help draft the cleaning log and insight note. I checked every number against the raw data (duplicate, orphan and missing-value counts, query totals) and can explain and reproduce every step.
