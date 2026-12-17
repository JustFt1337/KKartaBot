from datetime import date, datetime
import unittest

from policy_reference import after_attempt, decide, delivery_key, digest_instant, digest_order


def utc(s):
    return int(datetime.fromisoformat(s.replace("Z","+00:00")).timestamp())


def intent(**override):
    fields = dict(category="stats.hourly", channel="telegram", mode="scheduled",
                  owner_profile_verified=True, valid_revisions=True, binding_verified=True,
                  evidence={"stats","history"}, subscribed=True, available=True,
                  now=utc("2024-01-02T12:00:00Z"), preferences={"tz":"UTC","quiet":[22*60,7*60]})
    fields.update(override)
    return decide(**fields)


class W5Notifications(unittest.TestCase):
    def test_denies_implicit_or_stale_access(self):
        for args in ({"evidence":{"stats"}}, {"category":"diagnostics.incident"},
                     {"subscribed":False},{"valid_revisions":False},{"available":False},
                     {"owner_profile_verified":False},{"binding_verified":False},{"subscribed":"false"},
                     {"category":"rank.watched","evidence":{"source-redistribution"}}):
            with self.subTest(args=args):
                self.assertEqual(intent(**args),"deny")
        self.assertEqual(intent(category="diagnostics.incident", evidence={"diagnostics"}),"scheduled-candidate")

    def test_website_is_passive_not_telegram(self):
        at = utc("2024-01-02T23:00:00Z")
        self.assertEqual(intent(now=at), "skip-quiet-window")
        self.assertEqual(intent(now=at, channel="website-inbox", mode="passive", binding_verified=False),
                         "passive-entry")
        self.assertEqual(intent(channel="website-inbox"), "deny")
        self.assertEqual(intent(now=at, mode="manual"), "manual-candidate")
        self.assertEqual(intent(now=at, mode="manual", valid_revisions=False), "deny")

    def test_overnight_and_half_open_boundaries(self):
        for wall, result in [("21:59","scheduled-candidate"),("22:00","skip-quiet-window"),
                             ("00:01","skip-quiet-window"),("06:59","skip-quiet-window"),
                             ("07:00","scheduled-candidate")]:
            with self.subTest(wall=wall):
                self.assertEqual(intent(now=utc("2024-01-02T"+wall+":00Z")),result)

    def test_fold_quiet_both_occurrences(self):
        pref = {"tz":"America/New_York","quiet":[90,120]}  # 01:30 to 02:00
        for wall in ("05:45","06:45"):
            self.assertEqual(intent(now=utc("2024-11-03T"+wall+":00Z"), preferences=pref), "skip-quiet-window")
        self.assertEqual(intent(now=utc("2024-11-03T07:00:00Z"), preferences=pref), "scheduled-candidate")

    def test_digest_gap_fold_half_hour_and_skipped_date(self):
        for d, mins, zone, expected in [
            (date(2024,11,3),90,"America/New_York","2024-11-03T05:30:00Z"),
            (date(2024,3,10),150,"America/New_York","2024-03-10T07:00:00Z"),
            (date(2024,10,6),135,"Australia/Lord_Howe","2024-10-05T15:30:00Z"),
            (date(2024,2,29),490,"UTC","2024-02-29T08:10:00Z")]:
            with self.subTest(d=d, zone=zone):
                self.assertEqual(digest_instant(d, mins, zone), utc(expected))
        self.assertIsNone(digest_instant(date(2011,12,30), 480, "Pacific/Apia"))
        with self.assertRaises(ValueError):
            digest_instant(date(2024,2,29), True, "UTC")

    def test_keys_scope_category_channel_and_sorting(self):
        args = dict(owner="u1", profile="p1", category="stats.hourly", event="window:1", channel="website-inbox")
        key = delivery_key(**args)
        self.assertEqual(key, delivery_key(**args))
        for change in ({"channel":"telegram"},{"profile":"p2"},{"owner":"u2"},{"category":"diagnostics.incident"}):
            self.assertNotEqual(key, delivery_key(**dict(args, **change)))
        entries = [("stats.hourly","01",110),("diagnostics.incident","err",112),("stats.hourly","01",110),
                   ("config.watched","v5",100)]
        chosen, remainder = digest_order(entries, 2)
        self.assertEqual(chosen, [("diagnostics.incident","err"),("config.watched","v5")])
        self.assertEqual(remainder, 1)
        with self.assertRaises(ValueError):
            digest_order(entries+[("stats.hourly","01",120)])

    def test_ambiguous_never_retried_and_delay_bounded(self):
        args = dict(now=100, attempts=1, expires=180)
        for outcome, expected in [("confirmed","sent"),("rejected","failed"),("forbidden","revoked"),
                                  ("lost-response","unknown"),("recovered-sending","unknown")]:
            self.assertEqual(after_attempt(outcome=outcome,**args),(expected,None))
        self.assertEqual(after_attempt(outcome="explicit-429",retry_after=10,**args),("retry",110))
        self.assertEqual(after_attempt(outcome="explicit-429",retry_after=80,**args),("expired",None))
        self.assertEqual(after_attempt(outcome="explicit-429",retry_after=5,
                                      **dict(args,attempts=3)),("failed",None))


if __name__ == "__main__":
    unittest.main()
