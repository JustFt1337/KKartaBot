ALTER TABLE license_keys ADD COLUMN badge TEXT NOT NULL DEFAULT '';
ALTER TABLE license_keys ADD COLUMN batch TEXT NOT NULL DEFAULT '';
-- Founder is a display badge, never a role. Existing owner data is preserved.
INSERT OR IGNORE INTO badges(uid,badge) SELECT uid,'Founder' FROM users WHERE role='owner';
