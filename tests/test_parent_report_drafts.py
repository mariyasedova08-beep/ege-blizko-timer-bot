import unittest
from datetime import date
from parent_report_drafts import build_draft

class DraftTests(unittest.TestCase):
    def test_period_and_privacy(self):
        detail={"id": 1, "name":"Тестовый ученик", "email":"private@example.test",
                "attendance_history":[{"date":"2026-11-01","status":"absent","lesson":1},
                                      {"date":"2026-10-01","status":"present"}],
                "homework_history":[{"due_date":"2026-11-05","done":False,"overdue":True,"lesson":1}],
                "probnik":{"history":[{"date":"28.11.2026","score":70,"score_kind":"secondary","event":"Тест"}]}}
        r=build_draft(detail,date(2026,11,1),date(2026,11,30))
        self.assertEqual(r["attendance"]["absent"],1)
        self.assertEqual(r["attendance"]["present"],0)
        self.assertEqual(len(r["unconfirmed_debts"]),1)
        self.assertEqual(r["exams"][0]["score"],70)
        self.assertNotIn("private@example.test",str(r))
        self.assertEqual(r["status"],"draft")
    def test_missing(self):
        r=build_draft({"id":1},date(2026,11,1),date(2026,11,30))
        self.assertEqual(r["exams"],[])
        self.assertIsNone(r["trainers_recent"])
    def test_invalid_period(self):
        with self.assertRaises(ValueError):
            build_draft({"id":1},date(2026,12,1),date(2026,11,1))

    def test_due_on_end_not_debt(self):
        r=build_draft({"id":1,"homework_history":[{"due_date":"2026-11-30","done":False,"overdue":True}]},date(2026,11,1),date(2026,11,30))
        self.assertEqual(r["unconfirmed_debts"],[])

    def test_pdf_cyrillic(self):
        import os
        from io import BytesIO
        from parent_report_drafts import render_pdf
        from pypdf import PdfReader
        r=build_draft({"id":1,"name":"Тестовый ученик"},date(2026,11,1),date(2026,11,30),"Проверка < текста & символов")
        pdf=render_pdf(r,os.environ["PARENT_REPORT_TEST_FONT"])
        self.assertTrue(pdf.startswith(b"%PDF"))
        extracted=" ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
        self.assertIn("Тестовый ученик",extracted)
        self.assertIn("Проверка < текста & символов",extracted)
        self.assertIn("Нет доступных отметок",extracted)

if __name__=="__main__":
    unittest.main()

