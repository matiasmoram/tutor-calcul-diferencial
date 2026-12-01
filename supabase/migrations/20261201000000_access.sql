-- The entrance from a learning platform (LTI 1.1): who enters, from which activity, the access a launch grants (only
-- the digest of its token), and the nonces that stop a launch from being sent twice. No names and no emails.
CREATE TABLE participants (
	id VARCHAR(32) NOT NULL,
	platform VARCHAR(255) NOT NULL,
	platform_user_id VARCHAR(255) NOT NULL,
	created_at FLOAT NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (platform, platform_user_id)
);
ALTER TABLE participants ENABLE ROW LEVEL SECURITY;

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
ALTER TABLE activities ENABLE ROW LEVEL SECURITY;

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
ALTER TABLE accesses ENABLE ROW LEVEL SECURITY;

CREATE TABLE launch_nonces (
	nonce VARCHAR(255) NOT NULL,
	used_at FLOAT NOT NULL,
	PRIMARY KEY (nonce)
);
CREATE INDEX ix_launch_nonces_used_at ON launch_nonces (used_at);
ALTER TABLE launch_nonces ENABLE ROW LEVEL SECURITY;
