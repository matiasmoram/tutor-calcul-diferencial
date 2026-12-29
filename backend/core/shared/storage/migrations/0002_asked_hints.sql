-- Each hint of "Troba l'error" pas a pas as the student got it, with what they had marked and written when they asked.
CREATE TABLE mistake_asked_hints (
    id INTEGER NOT NULL,
    session_id VARCHAR(64) NOT NULL,
    part INTEGER NOT NULL,
    created_at FLOAT NOT NULL,
    marks JSON NOT NULL,
    message VARCHAR NOT NULL,
    hint VARCHAR NOT NULL,
    live BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(session_id) REFERENCES mistake_sessions (id) ON DELETE CASCADE
);
CREATE INDEX ix_mistake_asked_hints_session_id ON mistake_asked_hints (session_id);
