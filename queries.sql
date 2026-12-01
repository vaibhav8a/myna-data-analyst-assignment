-- Myna Bolo practice dataset: Task C queries
-- Dialect: SQLite 3.51 (window functions need SQLite 3.25+).
-- Run against myna.db, which clean.py builds from dataset.xlsx.
-- Tables used are the CLEANED ones (users, events, chatbot_interactions).
-- Exact duplicates are already removed, and other problem rows carry a dq_flag
-- and each query says which flags it excludes.
-- Run all queries with:  python run_queries.py


-- Q1a. Unique registered users, overall.
-- COUNT(DISTINCT) guards against duplicates even though users is keyed on user_id.
SELECT COUNT(DISTINCT user_id) AS registered_users
FROM users;

-- Q1b. Unique registered users by state ('Unknown' = state missing at source).
SELECT state,
       COUNT(DISTINCT user_id) AS registered_users
FROM users
GROUP BY state
ORDER BY registered_users DESC;


-- Q2. Total events by event_name and platform.
-- All de-duplicated events are counted, including the flagged ones,
-- so the totals reconcile with the cleaned table (1,380 rows).
SELECT event_name,
       platform,
       COUNT(*) AS total_events
FROM events
GROUP BY event_name, platform
ORDER BY event_name, total_events DESC;


-- Q3. Users who started a chatbot interaction, and the share of registered users.
-- Definition: a user "started a chatbot interaction" if they have at least one row in
-- chatbot_interactions. For comparison, the same count from the events log
-- (event_name = 'chatbot_start') is shown. The two sources disagree, see the insight note.
WITH registered AS (
    SELECT COUNT(*) AS n FROM users
),
chat_users AS (
    SELECT COUNT(DISTINCT c.user_id) AS n
    FROM chatbot_interactions c
    JOIN users u ON u.user_id = c.user_id
),
start_event_users AS (
    SELECT COUNT(DISTINCT e.user_id) AS n
    FROM events e
    JOIN users u ON u.user_id = e.user_id
    WHERE e.event_name = 'chatbot_start'
)
SELECT 'chatbot_interactions table' AS source, cu.n AS users_started,
       ROUND(100.0 * cu.n / r.n, 1) AS pct_of_registered
FROM chat_users cu, registered r
UNION ALL
SELECT 'events: chatbot_start', se.n, ROUND(100.0 * se.n / r.n, 1)
FROM start_event_users se, registered r;


-- Q4. Monthly active users: unique registered users with at least one event in each month.
-- Excludes events with no timestamp and the orphan user (inner join to users).
-- January 2027 is a partial month (data ends 17 Jan).
SELECT strftime('%Y-%m', e.event_timestamp) AS month,
       COUNT(DISTINCT e.user_id)           AS monthly_active_users,
       COUNT(*)                            AS events
FROM events e
JOIN users u ON u.user_id = e.user_id
WHERE e.event_timestamp IS NOT NULL
GROUP BY month
ORDER BY month;


-- Q5. User-level summary: signup date, total events, total chatbot interactions,
-- most recent activity (latest event OR chatbot interaction).
-- Events and interactions are aggregated separately in CTEs before joining,
-- so the join cannot multiply rows (a classic fan-out bug).
WITH ev AS (
    SELECT user_id,
           COUNT(*)             AS total_events,
           MAX(event_timestamp) AS last_event_at      -- MAX ignores the NULL timestamp
    FROM events
    GROUP BY user_id
),
ch AS (
    SELECT user_id,
           COUNT(*)                   AS total_chatbot_interactions,
           MAX(interaction_timestamp) AS last_chat_at
    FROM chatbot_interactions
    GROUP BY user_id
)
SELECT u.user_id,
       u.signup_date,
       u.state,
       COALESCE(ev.total_events, 0)               AS total_events,
       COALESCE(ch.total_chatbot_interactions, 0) AS total_chatbot_interactions,
       MAX(COALESCE(ev.last_event_at, ''), COALESCE(ch.last_chat_at, '')) AS most_recent_activity
FROM users u
LEFT JOIN ev ON ev.user_id = u.user_id
LEFT JOIN ch ON ch.user_id = u.user_id
ORDER BY total_events DESC, u.user_id;


-- Q6. Rank states by registered users with a window function.
-- RANK() leaves gaps after ties, DENSE_RANK() would not. Share of total added with SUM() OVER ().
SELECT state,
       COUNT(*) AS registered_users,
       RANK() OVER (ORDER BY COUNT(*) DESC) AS state_rank,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_of_users
FROM users
GROUP BY state
ORDER BY state_rank, state;


-- Q7. Users active in their signup month with no event in the following calendar month.
-- Retention definition used here: a user is "retained into month 2" if they record at least
-- one event (any event type, excluding the flagged unknown_event and NULL-timestamp rows)
-- in the calendar month after the month they signed up.
-- Limitations: calendar months, not 30-day windows, so a user who signs up on the 31st has
-- far less time in "month 1" than one who signs up on the 1st. Chatbot_interactions are not
-- counted as activity (only the events log). Signups run Aug-Oct, so month 2 (Sep-Nov) is fully observed.
WITH activity AS (
    SELECT DISTINCT user_id, strftime('%Y-%m', event_timestamp) AS month
    FROM events
    WHERE event_timestamp IS NOT NULL
      AND event_name <> 'unknown_event'
),
cohort AS (
    SELECT user_id,
           signup_date,
           strftime('%Y-%m', signup_date)                       AS signup_month,
           strftime('%Y-%m', signup_date, 'start of month', '+1 month') AS next_month
    FROM users
)
SELECT c.user_id, c.signup_date, c.signup_month, c.next_month
FROM cohort c
WHERE EXISTS (SELECT 1 FROM activity a WHERE a.user_id = c.user_id AND a.month = c.signup_month)
  AND NOT EXISTS (SELECT 1 FROM activity a WHERE a.user_id = c.user_id AND a.month = c.next_month)
ORDER BY c.signup_date;

-- Q7b. The same idea as a cohort retention rate (denominator = users active in their signup month).
WITH activity AS (
    SELECT DISTINCT user_id, strftime('%Y-%m', event_timestamp) AS month
    FROM events
    WHERE event_timestamp IS NOT NULL
      AND event_name <> 'unknown_event'
),
cohort AS (
    SELECT u.user_id,
           strftime('%Y-%m', u.signup_date) AS signup_month,
           strftime('%Y-%m', u.signup_date, 'start of month', '+1 month') AS next_month
    FROM users u
    WHERE EXISTS (SELECT 1 FROM activity a
                  WHERE a.user_id = u.user_id AND a.month = strftime('%Y-%m', u.signup_date))
)
SELECT c.signup_month,
       COUNT(*) AS active_in_signup_month,
       SUM(EXISTS (SELECT 1 FROM activity a WHERE a.user_id = c.user_id AND a.month = c.next_month)) AS active_next_month,
       ROUND(100.0 * SUM(EXISTS (SELECT 1 FROM activity a
                                 WHERE a.user_id = c.user_id AND a.month = c.next_month)) / COUNT(*), 1)
           AS month2_retention_pct
FROM cohort c
GROUP BY c.signup_month
ORDER BY c.signup_month;
