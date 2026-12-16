CREATE TABLE IF NOT EXISTS job_origin(
 job INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
 did TEXT NOT NULL, binding TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS origin_device ON job_origin(did);
CREATE TRIGGER IF NOT EXISTS cancel_pending_report BEFORE DELETE ON jobs
 WHEN OLD.state!='sending' AND OLD.scene NOT IN ('bag_full','planter_ready')
 BEGIN
 UPDATE latest SET status='cancelled' WHERE profile=OLD.profile
 AND end=OLD.end AND status='queued';
 END;
CREATE TRIGGER IF NOT EXISTS disconnect_stats BEFORE DELETE ON devices
 BEGIN
 DELETE FROM jobs WHERE state!='sending'
 AND id IN (SELECT job FROM job_origin WHERE did=OLD.did);
 END;
CREATE TRIGGER IF NOT EXISTS unassign_stats AFTER UPDATE OF active ON profiles
 WHEN NEW.active=0 BEGIN
 DELETE FROM jobs WHERE profile=OLD.pid AND state!='sending';
 END;
CREATE TRIGGER IF NOT EXISTS remove_stats BEFORE DELETE ON profiles
 BEGIN
 DELETE FROM jobs WHERE profile=OLD.pid;
 DELETE FROM seen WHERE profile=OLD.pid;
 DELETE FROM latest WHERE profile=OLD.pid;
 DELETE FROM pilot WHERE profile=OLD.pid AND owner=OLD.uid;
 END;
CREATE TRIGGER IF NOT EXISTS stop_stats AFTER UPDATE ON licenses
 WHEN NEW.status!='active' OR NOT EXISTS(
 SELECT 1 FROM json_each(NEW.features) WHERE value='stats')
 BEGIN
 DELETE FROM jobs WHERE state!='sending' AND profile IN
 (SELECT pid FROM profiles WHERE uid=OLD.uid);
 END;
CREATE TRIGGER IF NOT EXISTS stop_user_stats AFTER UPDATE OF state ON users
 WHEN NEW.state!='active' BEGIN
 DELETE FROM jobs WHERE state!='sending' AND profile IN
 (SELECT pid FROM profiles WHERE uid=OLD.uid);
 END;
DELETE FROM jobs WHERE id NOT IN (SELECT job FROM job_origin);
