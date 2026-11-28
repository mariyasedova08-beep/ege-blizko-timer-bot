"""Opt-in report queue. No Telegram calls from HTTP threads.
A claimed send is never retried automatically, including after a crash.
"""
import os
import sqlite3
import hashlib
from contextlib import closing
from io import BytesIO
from pathlib import Path
from parent_report_archive import connect, stamp

def recipients(admin, student):
    uri=Path(admin.bot.COREAPP_DB_PATH).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as conn:
        rows=conn.execute("""SELECT DISTINCT p.telegram_user_id FROM parent_links p
            JOIN students s ON s.id=p.student_id WHERE p.student_id=? AND p.active=1 AND s.active=1""",(student,)).fetchall()
        direct={int(x.strip()) for x in os.environ.get("PARENT_REPORT_DIRECT_IDS","").split(",") if x.strip()}
        if student in direct:
            if rows:
                raise ValueError("direct exception conflicts with active parent links")
            rows=conn.execute("SELECT telegram_user_id FROM students WHERE id=? AND active=1 AND telegram_user_id IS NOT NULL",(student,)).fetchall()
    return sorted({int(r[0]) for r in rows if int(r[0])>0})

def schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS deliveries (
      owner INTEGER NOT NULL, student INTEGER NOT NULL, start TEXT NOT NULL,
      end TEXT NOT NULL, recipient INTEGER NOT NULL, kind TEXT NOT NULL,
      draft TEXT NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL,
      updated TEXT NOT NULL, PRIMARY KEY(owner,student,start,end,recipient,kind))""")

def queue(path, owner, draft_id, digest, targets, kind, confirmed):
    if confirmed is not True or kind not in ("test","parent") or not targets:
        raise ValueError("confirmation and recipients required")
    if kind=="test" and list(targets)!=[owner]:
        raise ValueError("test must target owner")
    with closing(connect(path)) as conn, conn:
        schema(conn)
        row=conn.execute("SELECT student,start,end,pdf,digest,approved FROM drafts WHERE id=? AND owner=?",(draft_id,owner)).fetchone()
        if not row or row[4]!=digest or hashlib.sha256(row[3]).hexdigest()!=digest or (kind=="parent" and not row[5]):
            raise ValueError("invalid or unapproved draft")
        count=0
        for target in set(targets):
            cur=conn.execute("INSERT OR IGNORE INTO deliveries VALUES (?,?,?,?,?,?,?,?,?,?)",
                (owner,row[0],row[1],row[2],target,kind,draft_id,digest,"queued",stamp()))
            count+=cur.rowcount
        return count

def claim(path, owner, allow_parent=False):
    with closing(connect(path)) as conn, conn:
        schema(conn)
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("""SELECT d.rowid,d.student,d.recipient,d.kind,d.digest,r.pdf,r.approved
            FROM deliveries d JOIN drafts r ON r.id=d.draft AND r.owner=d.owner AND r.student=d.student
            WHERE d.owner=? AND d.state='queued' AND (d.kind='test' OR ?=1)
            ORDER BY d.rowid LIMIT 1""",(owner,int(allow_parent))).fetchone()
        if row:
            conn.execute("UPDATE deliveries SET state='claimed',updated=? WHERE rowid=?",(stamp(),row[0]))
        return row

def finish(path,rowid,state):
    with closing(connect(path)) as conn,conn:
        conn.execute("UPDATE deliveries SET state=?,updated=? WHERE rowid=? AND state='claimed'",(state,stamp(),rowid))

async def tick(admin, context):
    path=os.environ.get("PARENT_REPORT_ARCHIVE")
    if not path or os.environ.get("PARENT_REPORT_TEST_SEND")!="1":
        return
    owner=int(admin._admin_id())
    allow=os.environ.get("PARENT_REPORT_PARENT_SEND")=="1"
    row=claim(path,owner,allow)
    if not row:
        return
    rid,student,target,kind,digest,pdf,approved=row
    try:
        if hashlib.sha256(pdf).hexdigest()!=digest or (kind=="test" and target!=owner) or (kind=="parent" and (not allow or not approved or target not in recipients(admin,student))):
            finish(path,rid,"blocked")
            return
        await context.bot.send_document(chat_id=target,document=BytesIO(pdf),filename="EGE_BLIZKO_report.pdf",
            caption="Тестовый отчёт преподавателю" if kind=="test" else "ЕГЭ БЛИЗКО · индивидуальный отчёт")
    except Exception:
        finish(path,rid,"uncertain")
        return
    finish(path,rid,"sent")
