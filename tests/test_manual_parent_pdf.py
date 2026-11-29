import base64
import hashlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
import manual_parent_pdf as m

class Delivery(unittest.IsolatedAsyncioTestCase):
    async def test_queue_and_recipient_change(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"core.db"
            with sqlite3.connect(db) as c:
                c.executescript("CREATE TABLE students(id,active); INSERT INTO students VALUES(1,1); CREATE TABLE parent_links(student_id,telegram_user_id,active); INSERT INTO parent_links VALUES(1,123,1);")
            a=SimpleNamespace(bot=SimpleNamespace(COREAPP_DB_PATH=str(db)),_admin_id=lambda:99,_student_rows=lambda:[{"id":1,"name":"Synthetic"}])
            pdf=b"%PDF-1.4\n%%EOF"
            p=dict(action="manual_pdf_queue",student_id=1,kind="parent",confirmed=True,targets=[123],digest=hashlib.sha256(pdf).hexdigest(),pdf=base64.b64encode(pdf).decode())
            with patch.dict(os.environ,{"MANUAL_PARENT_PDF_DIR":str(Path(d)/"private"),"MANUAL_PARENT_PDF_ENABLED":"1","MANUAL_PARENT_PDF_PARENT_SEND":"1"}):
                self.assertEqual(m.handle(a,p)["queued"],1)
                self.assertEqual(m.handle(a,p)["queued"],0)
                with sqlite3.connect(db) as c:
                    c.execute("UPDATE parent_links SET active=0")
                ctx=SimpleNamespace(bot=SimpleNamespace(send_document=AsyncMock()))
                await m.tick(a,ctx)
                ctx.bot.send_document.assert_not_called()
                self.assertEqual(m.handle(a,{"action":"manual_pdf_history"})["items"][0]["state"],"blocked")
                p.update(kind="test",targets=[99])
                self.assertEqual(m.handle(a,p)["queued"],1)
                await m.tick(a,ctx)
                ctx.bot.send_document.assert_awaited_once()
                self.assertEqual(ctx.bot.send_document.call_args.kwargs["chat_id"],99)
    def test_direct_exception(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"core.db"
            with sqlite3.connect(db) as c:
                c.executescript("CREATE TABLE students(id,active,telegram_user_id); INSERT INTO students VALUES(1,1,321); CREATE TABLE parent_links(student_id,telegram_user_id,active);")
            a=SimpleNamespace(bot=SimpleNamespace(COREAPP_DB_PATH=str(db)))
            with patch.dict(os.environ,{"MANUAL_PARENT_PDF_DIRECT_IDS":"1"}):
                self.assertEqual(m.recipients(a,1),[321])
                with sqlite3.connect(db) as c:
                    c.execute("INSERT INTO parent_links VALUES(1,123,1)")
                with self.assertRaises(ValueError):
                    m.recipients(a,1)
    def test_disabled(self):
        with patch.dict(os.environ,{"MANUAL_PARENT_PDF_ENABLED":"0"}):
            self.assertFalse(m.handle(None,{})["ok"])

if __name__=="__main__":
    unittest.main()
