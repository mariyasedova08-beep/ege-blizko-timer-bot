import unittest
from datetime import datetime
from tempfile import TemporaryDirectory
from pathlib import Path
from parent_report_archive import save,approve
from parent_report_delivery import queue,claim,finish
from parent_report_monthly import monthly_period

class DeliveryTests(unittest.TestCase):
    def test_queue_and_duplicate(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"private"/"archive.db"
            report={"student_id":1,"start":"2026-11-01","end":"2026-11-30"}
            a=save(path,7,report,b"%PDF test")
            with self.assertRaises(ValueError):
                queue(path,7,a["id"],a["digest"],[8],"parent",True)
            with self.assertRaises(ValueError):
                queue(path,7,a["id"],a["digest"],[8],"test",True)
            approve(path,7,a["id"],a["digest"],True)
            self.assertEqual(queue(path,7,a["id"],a["digest"],[8],"parent",True),1)
            self.assertEqual(queue(path,7,a["id"],a["digest"],[8],"parent",True),0)
            self.assertIsNone(claim(path,7))
            row=claim(path,7,True)
            self.assertEqual(row[2],8)
            finish(path,row[0],"uncertain")
            self.assertIsNone(claim(path,7,True))
            b=save(path,7,report,b"%PDF revision")
            approve(path,7,b["id"],b["digest"],True)
            self.assertEqual(queue(path,7,b["id"],b["digest"],[8],"parent",True),0)

    def test_monthly(self):
        self.assertIsNone(monthly_period(datetime(2026,11,29,19)))
        self.assertIsNone(monthly_period(datetime(2026,11,30,18)))
        self.assertEqual(monthly_period(datetime(2026,11,30,19))[1].day,30)
