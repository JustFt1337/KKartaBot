CREATE TABLE licenses(
 uid TEXT PRIMARY KEY REFERENCES users ON DELETE CASCADE,
 license_id TEXT UNIQUE NOT NULL, status TEXT NOT NULL CHECK(status IN ('active','revoked')),
 issued INTEGER NOT NULL, activated INTEGER NOT NULL, ends INTEGER CHECK(ends>activated),
 slots INTEGER NOT NULL CHECK(slots>=0), features TEXT NOT NULL,
 source TEXT NOT NULL, comment TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1,
 generation INTEGER NOT NULL DEFAULT 1);
CREATE INDEX license_expiry ON licenses(ends);
CREATE TABLE profiles(
 pid TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
 name TEXT NOT NULL COLLATE NOCASE, roblox TEXT, active INTEGER NOT NULL CHECK(active IN (0,1)),
 created INTEGER NOT NULL, seen INTEGER, rev INTEGER NOT NULL DEFAULT 1,
 assigned INTEGER, display TEXT, avatar TEXT, theme TEXT,
 UNIQUE(uid,pid), UNIQUE(uid,name), UNIQUE(uid,roblox));
CREATE INDEX seats ON profiles(uid,active,assigned,pid);
CREATE TABLE devices(
 did TEXT PRIMARY KEY, uid TEXT NOT NULL, pid TEXT NOT NULL,
 digest TEXT NOT NULL UNIQUE, name TEXT NOT NULL, created INTEGER NOT NULL,
 seen INTEGER, expires INTEGER NOT NULL, generation INTEGER NOT NULL, profile_rev INTEGER NOT NULL,
 FOREIGN KEY(uid,pid) REFERENCES profiles(uid,pid) ON DELETE CASCADE);
CREATE INDEX profile_devices ON devices(uid,pid);
CREATE INDEX device_expiry ON devices(expires);
CREATE TABLE pairs(
 secret TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 expires INTEGER NOT NULL, poll INTEGER NOT NULL, uid TEXT, pid TEXT,
 FOREIGN KEY(uid,pid) REFERENCES profiles(uid,pid) ON DELETE CASCADE);
CREATE INDEX pair_expiry ON pairs(expires);
CREATE TABLE license_keys(
 id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE, mask TEXT NOT NULL,
 days INTEGER NOT NULL, slots INTEGER NOT NULL, features TEXT NOT NULL, uses INTEGER NOT NULL,
 expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0, comment TEXT NOT NULL);
CREATE TABLE activations(
 id TEXT REFERENCES license_keys, subject TEXT NOT NULL, at INTEGER NOT NULL,
 PRIMARY KEY(id,subject));
CREATE TABLE trial_policy(
 id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL, days INTEGER NOT NULL,
 slots INTEGER NOT NULL, features TEXT NOT NULL, condition TEXT NOT NULL);
CREATE TABLE trial_claims(subject TEXT PRIMARY KEY);
CREATE TABLE badges(
 uid TEXT REFERENCES users ON DELETE CASCADE, badge TEXT NOT NULL, PRIMARY KEY(uid,badge));
CREATE TABLE audit(
 event TEXT PRIMARY KEY, actor TEXT NOT NULL, subject TEXT NOT NULL,
 action TEXT NOT NULL, reason TEXT NOT NULL, at INTEGER NOT NULL,
 changes TEXT NOT NULL, request_hash TEXT NOT NULL);
CREATE INDEX audit_subject ON audit(subject,at);
CREATE TABLE permissions(
 role TEXT NOT NULL, action TEXT NOT NULL, PRIMARY KEY(role,action));
INSERT INTO permissions VALUES ('moderator','health'),('moderator','search'),
 ('admin','search'),('admin','health'),('admin','block'),('admin','unblock'),
 ('admin','grant'),('admin','extend'),('admin','revoke'),('admin','restore'),
 ('admin','limit'),('admin','features'),('admin','badge'),('admin','unbadge'),
 ('admin','device'),('admin','suspend'),('admin','keys'),('admin','list_keys'),
 ('admin','revoke_key'),('admin','trial'),('admin','give_trial'),('admin','audit');
