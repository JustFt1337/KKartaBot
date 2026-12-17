import unittest

from contract import FIXTURE, Invalid, ingest
from read_model import page, search


T = 1800000000


def example(*, depth=4, rows=None, complete=True, captured=T+1):
    if rows is None:
        rows = [dict(rank=i,player=f"fixture:p{i}",score=str(9007199254741000-i))
                for i in range(1,depth+1)]
    return ingest(dict(schema=1,source=FIXTURE.id,category=FIXTURE.category,period="all-time",
                       start=None,end=None,as_of=T,captured_at=captured,depth=depth,
                       completeness="full-prefix" if complete else "partial",rows=rows))


def args(**extra):
    return dict(dict(audience="lab",availability="available",now=T+20),**extra)


class ReadModel(unittest.TestCase):
    def test_public_never_exposes_fixture(self):
        for s in (None,example()):
            for response in (page(s,now=T+20,availability="available"),
                             search(s,now=T+20,availability="available",player="fixture:p1")):
                self.assertEqual(response["status"],"no-public-source")
                for k,v in response.items():
                    if k not in ("schema","status"):
                        self.assertIsNone(v,(k,v))

    def test_snapshot_bound_pagination_and_exact_scores(self):
        s = example()
        p1 = page(s,**args(limit=2))
        self.assertEqual([x["rank"] for x in p1["rows"]],[1,2])
        self.assertIsInstance(p1["rows"][0]["score"],str)
        p2 = page(s,**args(limit=2,cursor=p1["next_cursor"]))
        self.assertEqual([x["rank"] for x in p2["rows"]],[3,4])
        self.assertIsNone(p2["next_cursor"])
        self.assertEqual(p1["snapshot_version"],p2["snapshot_version"])
        self.assertEqual(p1["coverage"]["cutoff"],"9007199254740996")

    def test_source_disappears_or_withdraws_between_pages(self):
        s = example()
        first = page(s,**args(limit=1))
        for status in ("unavailable","withdrawn"):
            p2 = page(s,**args(availability=status,cursor=first["next_cursor"]))
            self.assertEqual(p2["status"],"source-unavailable")
            self.assertIsNone(p2["rows"])
            self.assertIsNone(p2["coverage"])
            self.assertIsNone(p2["source"])
            self.assertIsNone(p2["snapshot_version"])
            self.assertIsNone(p2["next_cursor"])
            self.assertIsNone(search(s,**args(availability=status),player="fixture:p1")["result"])

    def test_version_change_does_not_glue_pages(self):
        old = page(example(),**args(limit=1))
        changed = page(example(captured=T+2),**args(cursor=old["next_cursor"]))
        self.assertEqual(changed["status"],"snapshot-changed")
        self.assertIsNone(changed["rows"])
        self.assertIsNone(changed["next_cursor"])

    def test_sparse_results_use_source_rank_and_no_cutoff(self):
        rows = [dict(rank=2,player="fixture:b",score="20"), dict(rank=8,player="fixture:z",score="0")]
        s = example(depth=10,rows=rows,complete=False)
        a = page(s,**args(limit=1))
        b = page(s,**args(limit=1,cursor=a["next_cursor"]))
        self.assertEqual((a["rows"][0]["rank"],b["rows"][0]["rank"]),(2,8))
        self.assertIsNone(a["coverage"]["cutoff"])
        self.assertEqual(search(s,**args(),player="fixture:z")["result"],dict(status="observed",rank=8,score="0"))
        self.assertEqual(search(s,**args(),player="fixture:nope")["result"]["status"],"unknown")
        self.assertEqual(search(example(),**args(),player="fixture:nope")["result"],
                         dict(status="not-in-covered-prefix",rank=None,score=None))
        self.assertEqual(page(example(depth=10,rows=[],complete=False),**args())["rows"],[])

    def test_stale_and_future_no_rows_or_cached_cursor(self):
        s = example()
        self.assertEqual(page(s,**args(now=T+180))["status"],"lab-fixture")
        p = page(s,**args(now=T+181))
        self.assertEqual(p["status"],"stale")
        self.assertIsNone(p["rows"])
        self.assertEqual(p["as_of"],T)
        self.assertEqual(page(s,**args(now=T))["status"],"not-yet-available")
        self.assertEqual(page(None,**args())["status"],"source-unavailable")

    def test_input_limits(self):
        s = example()
        for kw in (dict(limit=0),dict(limit=True),dict(limit=51),dict(max_age=0),
                   dict(cursor="%%%"),dict(cursor="k"*200),dict(audience="external")):
            with self.subTest(kw=kw), self.assertRaises(Invalid):
                page(s,**args(**kw))
        with self.assertRaises(Invalid):
            search(s, **args(),player="not-a-fixture")


if __name__ == "__main__":
    unittest.main()
