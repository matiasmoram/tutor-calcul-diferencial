-- Flags ("avisos") raised on something the models produced, with why it looks wrong.
CREATE TABLE reports (
	id VARCHAR(32) NOT NULL,
	created_at FLOAT NOT NULL,
	participant_id VARCHAR(32),
	activity_id VARCHAR(32),
	role VARCHAR(16) NOT NULL,
	mode VARCHAR(32) NOT NULL,
	session_id VARCHAR(64),
	location VARCHAR(120) NOT NULL,
	shown VARCHAR NOT NULL,
	comment VARCHAR NOT NULL,
	page VARCHAR(300) NOT NULL,
	status VARCHAR(16) NOT NULL,
	note VARCHAR NOT NULL,
	resolved_at FLOAT,
	PRIMARY KEY (id)
);
CREATE INDEX ix_reports_activity_id ON reports (activity_id);
CREATE INDEX ix_reports_created_at ON reports (created_at);
ALTER TABLE reports ENABLE ROW LEVEL SECURITY;
