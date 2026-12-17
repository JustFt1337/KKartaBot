CREATE TABLE w_consent(
 pid TEXT PRIMARY KEY, uid TEXT NOT NULL, rev INTEGER NOT NULL,
 stats INTEGER NOT NULL, history INTEGER NOT NULL, bag INTEGER NOT NULL,
 inventory INTEGER NOT NULL, diagnostics INTEGER NOT NULL,
 FOREIGN KEY(uid,pid) REFERENCES profiles(uid,pid) ON DELETE CASCADE);
CREATE TABLE w_session(
 sid TEXT PRIMARY KEY, pid TEXT NOT NULL REFERENCES w_consent ON DELETE CASCADE,
 did TEXT NOT NULL, run TEXT NOT NULL, rev INTEGER NOT NULL, history INTEGER NOT NULL, bag INTEGER NOT NULL,
 started INTEGER NOT NULL, last_rx INTEGER NOT NULL, ended INTEGER,
 high INTEGER DEFAULT 0, last_at INTEGER, base TEXT, balance TEXT, expires INTEGER NOT NULL,
 UNIQUE(did,run));
CREATE INDEX w_sessions ON w_session(pid,started,sid);
CREATE INDEX w_close ON w_session(did,ended);
CREATE TRIGGER w_disconnect BEFORE DELETE ON devices BEGIN
 UPDATE w_session SET ended=last_rx WHERE did=OLD.did AND ended IS NULL;
END;
CREATE TABLE w_batch(
 sid TEXT REFERENCES w_session ON DELETE CASCADE, seq INTEGER, digest TEXT NOT NULL,
 expires INTEGER NOT NULL, PRIMARY KEY(sid,seq));
CREATE TABLE w_point(
 sid TEXT REFERENCES w_session ON DELETE CASCADE, at INTEGER,
 honey TEXT, pollen TEXT, capacity TEXT, expires INTEGER NOT NULL, PRIMARY KEY(sid,at));
CREATE TABLE w_hour(
 sid TEXT REFERENCES w_session ON DELETE CASCADE, at INTEGER,
 first_at INTEGER, last_at INTEGER, first TEXT, last TEXT, low TEXT, high TEXT,
 samples INTEGER, known INTEGER, covered INTEGER, expires INTEGER NOT NULL, PRIMARY KEY(sid,at));
CREATE TABLE w_latest(
 pid TEXT PRIMARY KEY REFERENCES w_consent ON DELETE CASCADE, sid TEXT NOT NULL,
 at INTEGER NOT NULL, honey TEXT, pollen TEXT, capacity TEXT, expires INTEGER NOT NULL);
CREATE TABLE w_snapshot(
 pid TEXT REFERENCES w_consent ON DELETE CASCADE, kind TEXT, at INTEGER NOT NULL,
 sid TEXT NOT NULL, items TEXT NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(pid,kind));
CREATE TABLE w_incident(
 pid TEXT REFERENCES w_consent ON DELETE CASCADE, id TEXT, at INTEGER NOT NULL,
 reason TEXT NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(pid,id));
CREATE INDEX w_session_ttl ON w_session(expires);
CREATE INDEX w_batch_ttl ON w_batch(expires);
CREATE INDEX w_point_ttl ON w_point(expires);
CREATE INDEX w_hour_ttl ON w_hour(expires);
CREATE INDEX w_latest_ttl ON w_latest(expires);
CREATE INDEX w_snapshot_ttl ON w_snapshot(expires);
CREATE INDEX w_incident_ttl ON w_incident(expires);
CREATE TABLE w_pair(
 secret TEXT PRIMARY KEY REFERENCES pairs ON DELETE CASCADE,
 stats INTEGER NOT NULL, diagnostics INTEGER NOT NULL);
CREATE TABLE w_scope(
 did TEXT PRIMARY KEY REFERENCES devices ON DELETE CASCADE,
 stats INTEGER NOT NULL, diagnostics INTEGER NOT NULL);
