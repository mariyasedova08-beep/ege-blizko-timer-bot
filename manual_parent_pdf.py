"""Manual PDF delivery; private queue, no changes to core database."""
import base64
import hashlib
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from io import BytesIO

MAX_PDF = 5 * 1024 * 1024

def enabled():
    return os.getenv("MANUAL_PARENT_PDF_ENABLED") == "1"

@contextmanager
def store():
    root = Path(os.environ["MANUAL_PARENT_PDF_DIR"])
    if not root.is_absolute():
        raise ValueError("private directory required")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or root.stat().st_mode & 0o077 or root.stat().st_uid != os.getuid():
        raise ValueError("unsafe private directory")
    path = root / "delivery.sqlite3"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    if path.stat().st_mode & 0o077 or path.stat().st_uid != os.getuid():
        raise ValueError("unsafe queue")
    with closing(sqlite3.connect(path, timeout=5)) as c, c:
        c.execute("""CREATE TABLE IF NOT EXISTS deliveries
          (owner INTEGER, student INTEGER, target INTEGER, kind TEXT, digest TEXT,
           pdf BLOB, state TEXT, updated INTEGER,
           PRIMARY KEY(owner,student,target,kind,digest))""")
        yield c

def recipients(admin, student):
    uri = Path(admin.bot.COREAPP_DB_PATH).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as c:
        rows=c.execute("""SELECT DISTINCT p.telegram_user_id FROM parent_links p
          JOIN students s ON s.id=p.student_id
          WHERE s.id=? AND s.active=1 AND p.active=1""",(student,)).fetchall()
        parents=sorted({int(r[0]) for r in rows if r[0] and int(r[0])>0})
        direct={int(v.strip()) for v in os.getenv("MANUAL_PARENT_PDF_DIRECT_IDS","").split(",") if v.strip()}
        if student in direct:
            if parents:
                raise ValueError("direct exception conflicts with parent links")
            rows=c.execute("SELECT telegram_user_id FROM students WHERE id=? AND active=1 AND telegram_user_id IS NOT NULL",(student,)).fetchall()
            return sorted({int(r[0]) for r in rows if r[0] and int(r[0])>0})
        return parents

def roster(admin):
    return [{"id":r["id"],"name":r["name"]} for r in admin._student_rows()]

def handle(admin,p):
    if not enabled():
        return {"ok":False,"error":"disabled"}
    owner=int(admin._admin_id())
    act=p.get("action")
    if act=="manual_pdf_test_target":
        return {"ok":True,"targets":[owner]}
    if act=="manual_pdf_roster":
        return {"ok":True,"items":roster(admin)}
    if act=="manual_pdf_history":
        with store() as c:
            rows=c.execute("SELECT student,target,kind,digest,state,updated FROM deliveries WHERE owner=? ORDER BY updated DESC LIMIT 100",(owner,)).fetchall()
        return {"ok":True,"items":[dict(zip(("student","target","kind","digest","state","updated"),r)) for r in rows]}
    student=int(p["student_id"])
    if student not in {r["id"] for r in roster(admin)}:
        raise ValueError("unknown student")
    targets=recipients(admin,student)
    if act=="manual_pdf_targets":
        return {"ok":True,"targets":targets}
    if act!="manual_pdf_queue" or p.get("confirmed") is not True:
        raise ValueError("confirmation required")
    kind=p.get("kind")
    if kind=="test":
        targets=[owner]
    elif kind=="parent" and os.getenv("MANUAL_PARENT_PDF_PARENT_SEND")=="1":
        if not targets:
            raise ValueError("no parent")
    else:
        raise ValueError("parent sending disabled")
    if p.get("targets")!=targets:
        raise ValueError("recipients changed")
    raw=base64.b64decode(p["pdf"],validate=True)
    if not 0<len(raw)<=MAX_PDF or not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-2048:]:
        raise ValueError("invalid PDF")
    digest=hashlib.sha256(raw).hexdigest()
    if p.get("digest")!=digest:
        raise ValueError("file changed")
    with store() as c:
        n=0
        for target in targets:
            n+=c.execute("INSERT OR IGNORE INTO deliveries VALUES (?,?,?,?,?,?,?,?)",
                (owner,student,target,kind,digest,raw,"queued",int(time.time()))).rowcount
    return {"ok":True,"queued":n}

async def tick(admin,context):
    if not enabled():
        return
    owner=int(admin._admin_id())
    allow=os.getenv("MANUAL_PARENT_PDF_PARENT_SEND")=="1"
    with store() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT rowid,student,target,kind,digest,pdf FROM deliveries WHERE owner=? AND state='queued' AND (kind='test' OR ?=1) ORDER BY rowid LIMIT 1",(owner,int(allow))).fetchone()
        if not row:
            return
        c.execute("UPDATE deliveries SET state='claimed',updated=? WHERE rowid=?",(int(time.time()),row[0]))
    rid,student,target,kind,digest,pdf=row
    state="uncertain"
    try:
        valid=(kind=="test" and target==owner) or (kind=="parent" and allow and target in recipients(admin,student))
        if not valid or hashlib.sha256(pdf).hexdigest()!=digest:
            state="blocked"
        else:
            await context.bot.send_document(chat_id=target,document=BytesIO(pdf),filename="EGE_BLIZKO_report.pdf",caption="Тестовый отчёт" if kind=="test" else "ЕГЭ БЛИЗКО · индивидуальный отчёт")
            state="sent"
    except Exception:
        pass
    with store() as c:
        c.execute("UPDATE deliveries SET state=?,pdf=NULL,updated=? WHERE rowid=? AND state='claimed'",(state,int(time.time()),rid))
