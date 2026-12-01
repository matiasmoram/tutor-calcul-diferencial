-- A professor's key to read the record of their activity from a program: one per professor and activity.
CREATE TABLE review_keys (
	participant_id VARCHAR(32) NOT NULL,
	activity_id VARCHAR(32) NOT NULL,
	token_digest VARCHAR(64) NOT NULL,
	created_at FLOAT NOT NULL,
	expires_at FLOAT NOT NULL,
	PRIMARY KEY (participant_id, activity_id),
	UNIQUE (token_digest),
	FOREIGN KEY(participant_id) REFERENCES participants (id) ON DELETE CASCADE,
	FOREIGN KEY(activity_id) REFERENCES activities (id) ON DELETE CASCADE
);
CREATE INDEX ix_review_keys_activity_id ON review_keys (activity_id);
ALTER TABLE review_keys ENABLE ROW LEVEL SECURITY;
