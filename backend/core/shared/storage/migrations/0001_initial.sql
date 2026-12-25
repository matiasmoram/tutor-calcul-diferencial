-- The schema when SQLite databases became versioned. Never edited: a change of schema is a new file.

CREATE TABLE activities (
    id VARCHAR(32) NOT NULL,
    platform VARCHAR(255) NOT NULL,
    resource_link_id VARCHAR(255) NOT NULL,
    context_id VARCHAR(255) NOT NULL,
    title VARCHAR(200) NOT NULL,
    created_at FLOAT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (platform, resource_link_id)
);

CREATE TABLE launch_nonces (
    nonce VARCHAR(255) NOT NULL,
    used_at FLOAT NOT NULL,
    PRIMARY KEY (nonce)
);
CREATE INDEX ix_launch_nonces_used_at ON launch_nonces (used_at);

CREATE TABLE llm_calls (
    id INTEGER NOT NULL,
    session_id VARCHAR(64),
    turn INTEGER,
    created_at FLOAT NOT NULL,
    stage VARCHAR(32) NOT NULL,
    model VARCHAR(96) NOT NULL,
    ok BOOLEAN NOT NULL,
    latency_ms INTEGER,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cached_tokens INTEGER,
    error VARCHAR,
    response JSON,
    system VARCHAR,
    prompt VARCHAR,
    PRIMARY KEY (id)
);
CREATE INDEX ix_llm_calls_created_at ON llm_calls (created_at);
CREATE INDEX ix_llm_calls_session_id ON llm_calls (session_id);

CREATE TABLE mistake_exercises (
    id VARCHAR(16) NOT NULL,
    source_kind VARCHAR(16) NOT NULL,
    source_id VARCHAR(64) NOT NULL,
    difficulty VARCHAR(16) NOT NULL,
    created_at FLOAT NOT NULL,
    data JSON NOT NULL,
    layout VARCHAR(16) DEFAULT 'sencer' NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_mistake_exercises_source ON mistake_exercises (source_id, difficulty);

CREATE TABLE participants (
    id VARCHAR(32) NOT NULL,
    platform VARCHAR(255) NOT NULL,
    platform_user_id VARCHAR(255) NOT NULL,
    created_at FLOAT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (platform, platform_user_id)
);

CREATE TABLE quizzes (
    id VARCHAR(32) NOT NULL,
    source_id VARCHAR(64) NOT NULL,
    difficulty VARCHAR(16) NOT NULL,
    topic INTEGER NOT NULL,
    created_at FLOAT NOT NULL,
    data JSON NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_quizzes_source_difficulty ON quizzes (source_id, difficulty);

CREATE TABLE tutor_sessions (
    id VARCHAR(64) NOT NULL,
    exercise_id VARCHAR(32) NOT NULL,
    created_at FLOAT NOT NULL,
    updated_at FLOAT NOT NULL,
    closed BOOLEAN NOT NULL,
    version INTEGER NOT NULL,
    turn_started_at FLOAT,
    state JSON NOT NULL,
    history JSON NOT NULL,
    participant_id VARCHAR(32),
    activity_id VARCHAR(32),
    PRIMARY KEY (id),
    CONSTRAINT ck_tutor_sessions_owner CHECK ((participant_id IS NULL) = (activity_id IS NULL))
);
CREATE INDEX ix_tutor_sessions_activity_id ON tutor_sessions (activity_id);
CREATE INDEX ix_tutor_sessions_exercise_id ON tutor_sessions (exercise_id);
CREATE INDEX ix_tutor_sessions_updated_at ON tutor_sessions (updated_at);

CREATE TABLE accesses (
    token_digest VARCHAR(64) NOT NULL,
    participant_id VARCHAR(32) NOT NULL,
    activity_id VARCHAR(32) NOT NULL,
    role VARCHAR(16) NOT NULL,
    created_at FLOAT NOT NULL,
    expires_at FLOAT NOT NULL,
    PRIMARY KEY (token_digest),
    FOREIGN KEY(participant_id) REFERENCES participants (id) ON DELETE CASCADE,
    FOREIGN KEY(activity_id) REFERENCES activities (id) ON DELETE CASCADE
);
CREATE INDEX ix_accesses_activity_id ON accesses (activity_id);
CREATE INDEX ix_accesses_expires_at ON accesses (expires_at);
CREATE INDEX ix_accesses_participant_id ON accesses (participant_id);

CREATE TABLE export_keys (
    participant_id VARCHAR(32) NOT NULL,
    activity_id VARCHAR(32) NOT NULL,
    token_digest VARCHAR(64) NOT NULL,
    created_at FLOAT NOT NULL,
    expires_at FLOAT NOT NULL,
    PRIMARY KEY (participant_id, activity_id),
    FOREIGN KEY(participant_id) REFERENCES participants (id) ON DELETE CASCADE,
    FOREIGN KEY(activity_id) REFERENCES activities (id) ON DELETE CASCADE,
    UNIQUE (token_digest)
);
CREATE INDEX ix_export_keys_activity_id ON export_keys (activity_id);

CREATE TABLE mistake_sessions (
    id VARCHAR(64) NOT NULL,
    source_kind VARCHAR(16) NOT NULL,
    source_id VARCHAR(64) NOT NULL,
    exercise_id VARCHAR(16) NOT NULL,
    difficulty VARCHAR(16) NOT NULL,
    created_at FLOAT NOT NULL,
    grading_started_at FLOAT,
    layout VARCHAR(16) DEFAULT 'sencer' NOT NULL,
    participant_id VARCHAR(32),
    activity_id VARCHAR(32),
    PRIMARY KEY (id),
    CONSTRAINT ck_mistake_sessions_owner CHECK ((participant_id IS NULL) = (activity_id IS NULL)),
    FOREIGN KEY(exercise_id) REFERENCES mistake_exercises (id)
);
CREATE INDEX ix_mistake_sessions_activity_id ON mistake_sessions (activity_id);
CREATE INDEX ix_mistake_sessions_source_id ON mistake_sessions (source_id);

CREATE TABLE quiz_sessions (
    id VARCHAR(64) NOT NULL,
    source_id VARCHAR(64) NOT NULL,
    difficulty VARCHAR(16) NOT NULL,
    quiz_id VARCHAR(32) NOT NULL,
    hints_used JSON NOT NULL,
    created_at FLOAT NOT NULL,
    updated_at FLOAT NOT NULL,
    version INTEGER NOT NULL,
    grading_started_at FLOAT,
    participant_id VARCHAR(32),
    activity_id VARCHAR(32),
    PRIMARY KEY (id),
    CONSTRAINT ck_quiz_sessions_owner CHECK ((participant_id IS NULL) = (activity_id IS NULL)),
    FOREIGN KEY(quiz_id) REFERENCES quizzes (id)
);
CREATE INDEX ix_quiz_sessions_activity_id ON quiz_sessions (activity_id);

CREATE TABLE transcriptions (
    id INTEGER NOT NULL,
    session_id VARCHAR(64),
    created_at FLOAT NOT NULL,
    result JSON NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(session_id) REFERENCES tutor_sessions (id) ON DELETE CASCADE
);
CREATE INDEX ix_transcriptions_session_id ON transcriptions (session_id);

CREATE TABLE tutor_turns (
    id INTEGER NOT NULL,
    session_id VARCHAR(64) NOT NULL,
    number INTEGER NOT NULL,
    created_at FLOAT NOT NULL,
    origin VARCHAR(16) NOT NULL,
    student_text VARCHAR NOT NULL,
    tutor_text VARCHAR NOT NULL,
    action VARCHAR(32),
    step VARCHAR(64),
    level INTEGER,
    fallback BOOLEAN NOT NULL,
    latency_ms INTEGER,
    trace JSON NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(session_id) REFERENCES tutor_sessions (id) ON DELETE CASCADE
);
CREATE INDEX ix_tutor_turns_session_id_number ON tutor_turns (session_id, number);

CREATE TABLE mistake_gradings (
    id INTEGER NOT NULL,
    session_id VARCHAR(64) NOT NULL,
    created_at FLOAT NOT NULL,
    annotations JSON NOT NULL,
    result JSON NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (session_id),
    FOREIGN KEY(session_id) REFERENCES mistake_sessions (id) ON DELETE CASCADE
);

CREATE TABLE mistake_part_gradings (
    id INTEGER NOT NULL,
    session_id VARCHAR(64) NOT NULL,
    part INTEGER NOT NULL,
    hint_used BOOLEAN NOT NULL,
    created_at FLOAT NOT NULL,
    annotations JSON NOT NULL,
    result JSON NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (session_id, part),
    FOREIGN KEY(session_id) REFERENCES mistake_sessions (id) ON DELETE CASCADE
);

CREATE TABLE mistake_part_hints (
    session_id VARCHAR(64) NOT NULL,
    part INTEGER NOT NULL,
    created_at FLOAT NOT NULL,
    PRIMARY KEY (session_id, part),
    FOREIGN KEY(session_id) REFERENCES mistake_sessions (id) ON DELETE CASCADE
);

CREATE TABLE quiz_gradings (
    session_id VARCHAR(64) NOT NULL,
    created_at FLOAT NOT NULL,
    answers JSON NOT NULL,
    hints JSON NOT NULL,
    result JSON NOT NULL,
    PRIMARY KEY (session_id),
    FOREIGN KEY(session_id) REFERENCES quiz_sessions (id) ON DELETE CASCADE
);
