-- SQLite schema for the cleaned tables.
-- Primary keys and foreign keys make the database reject duplicate ids and
-- (with PRAGMA foreign_keys = ON) rows that point at a user who does not exist.
-- events.user_id has no FOREIGN KEY here on purpose: one orphan event (U9999)
-- is kept and flagged rather than dropped, see cleaning_log.

CREATE TABLE users (
    user_id             TEXT PRIMARY KEY,
    signup_date         DATE NOT NULL,
    state               TEXT NOT NULL,          -- 'Unknown' when missing at source
    age_group           TEXT NOT NULL,
    acquisition_channel TEXT NOT NULL,          -- 'Unknown' when missing at source
    platform            TEXT NOT NULL CHECK (platform IN ('Android', 'Web', 'WhatsApp')),
    dq_flag             TEXT NOT NULL DEFAULT ''
);

CREATE TABLE events (
    event_id        TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL,
    event_name      TEXT NOT NULL,
    event_timestamp DATETIME,                   -- NULL for one source row, flagged
    platform        TEXT NOT NULL,
    session_id      TEXT NOT NULL,
    dq_flag         TEXT NOT NULL DEFAULT ''
);

CREATE TABLE chatbot_interactions (
    interaction_id        TEXT PRIMARY KEY,
    user_id               TEXT NOT NULL REFERENCES users (user_id),
    interaction_timestamp DATETIME NOT NULL,
    topic                 TEXT NOT NULL,
    response_status       TEXT NOT NULL CHECK (response_status IN ('Answered', 'Escalated', 'Unanswered')),
    message_count         INTEGER CHECK (message_count >= 1),   -- NULL when the source value was invalid
    dq_flag               TEXT NOT NULL DEFAULT ''
);

CREATE INDEX idx_events_user_time ON events (user_id, event_timestamp);
CREATE INDEX idx_chat_user ON chatbot_interactions (user_id);
