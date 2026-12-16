CREATE TABLE users(
 uid TEXT PRIMARY KEY, kkid INTEGER UNIQUE NOT NULL,
 username TEXT COLLATE NOCASE UNIQUE, display TEXT NOT NULL DEFAULT '',
 avatar TEXT NOT NULL DEFAULT '', state TEXT NOT NULL CHECK(state IN ('bootstrap','active','blocked')),
 role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','moderator','admin','owner')),
 lang TEXT NOT NULL DEFAULT 'ru', tz TEXT NOT NULL DEFAULT 'UTC',
 bio TEXT NOT NULL DEFAULT '', public INTEGER NOT NULL DEFAULT 0,
 created INTEGER NOT NULL, consent TEXT NOT NULL DEFAULT 'phase-a-v1');
CREATE UNIQUE INDEX one_owner ON users(role) WHERE role='owner';
CREATE TABLE identities(uid TEXT REFERENCES users ON DELETE CASCADE, kind TEXT NOT NULL,
 value TEXT NOT NULL, verified INTEGER NOT NULL, PRIMARY KEY(uid,kind), UNIQUE(kind,value));
CREATE TABLE credentials(uid TEXT PRIMARY KEY REFERENCES users ON DELETE CASCADE, phc TEXT NOT NULL);
CREATE TABLE web_sessions(sid TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
 token TEXT UNIQUE NOT NULL, created INTEGER NOT NULL, seen INTEGER NOT NULL, expires INTEGER NOT NULL);
CREATE INDEX session_owner ON web_sessions(uid);
CREATE TABLE challenges(id TEXT PRIMARY KEY, purpose TEXT NOT NULL, secret TEXT UNIQUE NOT NULL,
 uid TEXT REFERENCES users ON DELETE CASCADE, browser TEXT, address TEXT, username TEXT,
 code TEXT, telegram TEXT, expires INTEGER NOT NULL);
CREATE INDEX challenge_expiry ON challenges(expires);
CREATE TABLE mfa_used(uid TEXT PRIMARY KEY REFERENCES users ON DELETE CASCADE, step INTEGER NOT NULL);
CREATE TABLE processed_updates(id INTEGER PRIMARY KEY, created INTEGER NOT NULL);
CREATE TABLE admin_requests(id TEXT PRIMARY KEY, uid TEXT REFERENCES users ON DELETE CASCADE, command TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE initialization(name TEXT PRIMARY KEY, applied INTEGER NOT NULL);
