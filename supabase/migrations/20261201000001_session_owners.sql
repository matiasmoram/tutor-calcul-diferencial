-- Whose each practice session is: the participant and the activity they entered from. Null for a session opened
-- without entering from a learning platform, as every existing one.
ALTER TABLE tutor_sessions ADD COLUMN participant_id VARCHAR(32), ADD COLUMN activity_id VARCHAR(32);
ALTER TABLE mistake_sessions ADD COLUMN participant_id VARCHAR(32), ADD COLUMN activity_id VARCHAR(32);
ALTER TABLE quiz_sessions ADD COLUMN participant_id VARCHAR(32), ADD COLUMN activity_id VARCHAR(32);
CREATE INDEX ix_tutor_sessions_activity_id ON tutor_sessions (activity_id);
CREATE INDEX ix_mistake_sessions_activity_id ON mistake_sessions (activity_id);
CREATE INDEX ix_quiz_sessions_activity_id ON quiz_sessions (activity_id);
