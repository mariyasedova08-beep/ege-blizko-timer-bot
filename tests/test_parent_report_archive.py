import unittest
from datetime import date,timezone
from tempfile import TemporaryDirectory
from pathlib import Path
from parent_report_homework import evaluate
from parent_report_archive import save,get,approve

class HomeworkTests(unittest.TestCase):
    def test_cutoff_and_ambiguity(self):
        a=[{"lesson":i,"source_date":date(2026,11,1),"due_date":date(2026,11,7),"due_no":i+1} for i in (1,2,3,4)]
        rows=[("2026-11-06T12:00:00+00:00","x","","1",""),
              ("2026-11-08T12:00:00+00:00","x","","2",""),
              ("2026-11-09T12:00:00+00:00","y","","3",""),
              ("2026-12-01T12:00:00+00:00","x","","3",""),
              ("2026-11-06T12:00:00+00:00","y","","amb","")]
        def match(lid,name,due,lesson,source):
            return lid==str(lesson) or (lid=="amb" and lesson in (3,4))
        result=evaluate(a,rows,"x","",str,match,date(2026,11,28),timezone.utc)
        self.assertEqual([r["status"] for r in result],["on_time","late","unknown","unknown"])
    def test_debt_and_no_evidence(self):
        a=[{"lesson":i,"source_date":date(2026,11,1),"due_date":date(2026,11,7),"due_no":i+1} for i in (1,2)]
        rows=[("2026-11-06T12:00:00+00:00","y","","1","")]
        r=evaluate(a,rows,"x","",str,lambda lid,n,d,l,s:lid==str(l),date(2026,11,28),timezone.utc)
        self.assertEqual([x["status"] for x in r],["unconfirmed_debt","unknown"])

class ArchiveTests(unittest.TestCase):
    def test_version_owner_confirmation(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"private"/"reports.db"
            report={"student_id":1,"start":"2026-09-01","end":"2026-11-28"}
            pdf=b"%PDF synthetic"
            a=save(path,7,report,pdf)
            self.assertEqual(save(path,7,report,pdf)["id"],a["id"])
            with self.assertRaises(ValueError): get(path,8,a["id"])
            with self.assertRaises(ValueError): approve(path,7,a["id"],a["digest"],False)
            with self.assertRaises(ValueError): approve(path,7,a["id"],"wrong",True)
            self.assertFalse(approve(path,7,a["id"],a["digest"],True)["delivery_enabled"])
            b=save(path,7,report,pdf+b" revision")
            self.assertFalse(b["approved"])
            self.assertNotEqual(a["id"],b["id"])
