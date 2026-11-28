import unittest
from datetime import date
from parent_report_period import summarize_trainers

class PeriodTests(unittest.TestCase):
    def test_full_period(self):
        rows=[{"trainer":"A","finished_at":"2026-09-01T10:00:00","total":10,"correct":8} for _ in range(25)]
        rows += [{"trainer":"A","finished_at":"2026-12-01T10:00:00","total":10,"correct":10},
                 {"trainer":"B","finished_at":"2026-11-28T10:00:00","total":4,"correct":3}]
        result=summarize_trainers(rows,date(2026,9,1),date(2026,11,28))
        self.assertEqual(result,[{"trainer":"A","sessions":25,"total":250,"correct":200,"accuracy":80.0},
                                 {"trainer":"B","sessions":1,"total":4,"correct":3,"accuracy":75.0}])
    def test_empty(self):
        self.assertEqual(summarize_trainers([],date(2026,9,1),date(2026,11,28)),[])
