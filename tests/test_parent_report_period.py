import unittest
from datetime import date
from parent_report_period import summarize_trainers, monthly_summary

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

    def test_month_boundaries(self):
        m=monthly_summary([{"date":"2026-09-01","status":"present"},{"date":"2026-11-29","status":"absent"}],
                          [{"due_date":"2026-10-01","done":True}],
                          [{"finished_at":"2026-11-28T12:00:00"}],date(2026,9,1),date(2026,11,28))
        self.assertEqual([x["month"] for x in m],["2026-09","2026-10","2026-11"])
        self.assertEqual(m[0]["present"],1)
        self.assertEqual(m[1]["homework_done_now"],1)
        self.assertEqual(m[2]["trainer_sessions"],1)
        self.assertEqual(m[2]["absent"],0)

    def test_expanded_pdf(self):
        import os
        from io import BytesIO
        from pypdf import PdfReader
        from parent_report_drafts import build_draft, render_pdf
        r=build_draft({"id":1,"name":"Тестовый ученик"},date(2026,9,1),date(2026,11,28))
        r["monthly"]=monthly_summary([],[],[],date(2026,9,1),date(2026,11,28))
        r["exams"]=[{"date":"2026-11-28","event":"Пробник","primary":40,"secondary":74,"score":74,"score_kind":"secondary","tasks":{"34":2}}]
        r["trainer_linked"]=True
        r["trainers_period"]=[{"trainer":"Оксиды","sessions":8,"total":80,"correct":70,"accuracy":87.5}]
        pdf=render_pdf(r,os.environ["PARENT_REPORT_TEST_FONT"])
        s=" ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
        for expected in ("Динамика по месяцам","2026-09","№34: 2","Оксиды","74"):
            self.assertIn(expected,s)
