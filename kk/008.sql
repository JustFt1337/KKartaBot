-- W2.5 isolated schedule/outbox. One metadata-only row per opted-in profile.
-- S1 upload/auto preferences never implicitly create a W2 subscription.
CREATE TABLE w25_schedule(
 pid TEXT PRIMARY KEY REFERENCES w_consent(pid) ON DELETE CASCADE,
 uid TEXT NOT NULL, binding TEXT NOT NULL, consent_rev INTEGER NOT NULL,
 license_gen INTEGER NOT NULL, profile_rev INTEGER NOT NULL,
 rev INTEGER NOT NULL, hours INTEGER NOT NULL CHECK(hours IN(0,1,3,6)),
 next_at INTEGER NOT NULL, last_sid TEXT, last_end INTEGER
);
CREATE INDEX w25_owner ON w25_schedule(uid);
CREATE INDEX w25_due ON w25_schedule(next_at,pid) WHERE hours>0;
CREATE TABLE w25_job(
 pid TEXT PRIMARY KEY REFERENCES w25_schedule(pid) ON DELETE CASCADE,
 slot INTEGER NOT NULL, schedule_rev INTEGER NOT NULL, pref_rev INTEGER NOT NULL,
 sid TEXT NOT NULL, end_at INTEGER NOT NULL, due INTEGER NOT NULL, expires INTEGER NOT NULL,
 attempt INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL
 CHECK(state IN ('queued','render','sending','sent','text','unknown','failed','cancelled','expired'))
);
CREATE INDEX w25_jobs_expiry ON w25_job(expires);
CREATE INDEX w25_jobs_active ON w25_job(state) WHERE state IN ('queued','render','sending');
CREATE INDEX w25_jobs_due ON w25_job(due,pid) WHERE state='queued';
CREATE TRIGGER w25_consent AFTER UPDATE OF rev ON w_consent WHEN OLD.rev!=NEW.rev
 BEGIN DELETE FROM w25_schedule WHERE pid=NEW.pid; END;
CREATE TRIGGER w25_unlink AFTER DELETE ON identities WHEN OLD.kind='telegram'
 BEGIN DELETE FROM w25_schedule WHERE uid=OLD.uid; END;
CREATE TRIGGER w25_rebind AFTER UPDATE OF value,verified ON identities WHEN OLD.kind='telegram'
 BEGIN DELETE FROM w25_schedule WHERE uid=OLD.uid; END;
CREATE TRIGGER w25_stop_account AFTER UPDATE OF state ON users WHEN NEW.state!='active'
 BEGIN DELETE FROM w25_schedule WHERE uid=NEW.uid; END;
CREATE TRIGGER w25_stop_profile AFTER UPDATE OF active,rev ON profiles WHEN NEW.active=0 OR NEW.rev!=OLD.rev
 BEGIN DELETE FROM w25_schedule WHERE pid=NEW.pid; END;
CREATE TRIGGER w25_stop_license AFTER UPDATE OF status,generation,features ON licenses
 WHEN NEW.status!='active' OR NEW.generation!=OLD.generation OR
 NOT EXISTS(SELECT 1 FROM json_each(NEW.features) WHERE value='stats')
 BEGIN DELETE FROM w25_schedule WHERE uid=NEW.uid; END;
