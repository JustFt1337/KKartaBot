import unittest
from ops.guiding_check import ranking


class Guiding(unittest.TestCase):
    def test_exact_conditional(self):
        names=list("FEDCBA")
        values={k:str(2**53+i) for i,k in enumerate(reversed(names))}
        result=ranking(names,values)
        self.assertEqual([x["field"] for x in result],list("ABCDE"))
        self.assertEqual([x["percent"] for x in result],[33,27,20,13,7])
        self.assertEqual(sum(x["weight"] for x in result),15)
        for bad in (dict(values,F=values["E"]),dict(values,B=values["A"]),
                    dict(values,A=1.0),dict(values,G="0"),{}):
            self.assertRaises(ValueError,ranking,names,bad)
