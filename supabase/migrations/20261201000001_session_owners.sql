-- Whose each practice session is: the participant and the activity they entered from. Null for a session opened
-- without entering from a learning platform, as every existing one.
ALTER TABLE tutor_sessions ADD COLUMN participant_id VARCHAR(32), ADD COLUMN activity_id VARCHAR(32);
ALTER TABLE mistake_sessions ADD COLUMN participant_id VARCHAR(32), ADD COLUMN activity_id VARCHAR(32);
ALTER TABLE quiz_sessions ADD COLUMN participant_id VARCHAR(32), ADD COLUMN activity_id VARCHAR(32);
-- Both columns or none: half an owner would be read as nobody, whose sessions anyone reaches.
ALTER TABLE tutor_sessions ADD CONSTRAINT ck_tutor_sessions_owner CHECK ((participant_id IS NULL) = (activity_id IS NULL));
ALTER TABLE mistake_sessions ADD CONSTRAINT ck_mistake_sessions_owner CHECK ((participant_id IS NULL) = (activity_id IS NULL));
ALTER TABLE quiz_sessions ADD CONSTRAINT ck_quiz_sessions_owner CHECK ((participant_id IS NULL) = (activity_id IS NULL));
CREATE INDEX ix_tutor_sessions_activity_id ON tutor_sessions (activity_id);
CREATE INDEX ix_mistake_sessions_activity_id ON mistake_sessions (activity_id);
CREATE INDEX ix_quiz_sessions_activity_id ON quiz_sessions (activity_id);
