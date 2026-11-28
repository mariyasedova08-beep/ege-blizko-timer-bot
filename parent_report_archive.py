"""Private immutable draft archive. No delivery implementation."""
import sqlite3
import hashlib
import secrets
import os
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

def connect(path):
    path=Path(path)
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.parent.stat().st_mode & 0o077:
        raise PermissionError("archive directory must be private")
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    os.close(fd)
    if path.stat().st_mode & 0o077:
        raise PermissionError("archive file must be private")
    conn=sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS drafts (
        id TEXT PRIMARY KEY, owner INTEGER NOT NULL, student INTEGER NOT NULL,
        start TEXT NOT NULL, end TEXT NOT NULL, digest TEXT NOT NULL,
        pdf BLOB NOT NULL, created TEXT NOT NULL, approved TEXT,
        UNIQUE(owner,student,start,end,digest))""")
    return conn

def stamp():
    return datetime.now(timezone.utc).isoformat()

def save(path, owner, report, pdf):
    if not pdf.startswith(b"%PDF") or len(pdf)>5_000_000:
        raise ValueError("invalid pdf")
    digest=hashlib.sha256(pdf).hexdigest()
    with closing(connect(path)) as conn, conn:
        conn.execute("INSERT OR IGNORE INTO drafts VALUES (?,?,?,?,?,?,?,?,NULL)",
                     (secrets.token_hex(16),owner,report["student_id"],report["start"],report["end"],digest,pdf,stamp()))
        row=conn.execute("SELECT id,approved FROM drafts WHERE owner=? AND student=? AND start=? AND end=? AND digest=?",
                         (owner,report["student_id"],report["start"],report["end"],digest)).fetchone()
        return {"id":row[0],"digest":digest,"approved":bool(row[1]),"student_id":report["student_id"]}

def get(path, owner, draft_id):
    with closing(connect(path)) as conn:
        row=conn.execute("SELECT pdf,digest,approved FROM drafts WHERE owner=? AND id=?",(owner,draft_id)).fetchone()
    if row is None or hashlib.sha256(row[0]).hexdigest()!=row[1]:
        raise ValueError("draft unavailable")
    return row

def approve(path, owner, draft_id, digest, confirmed):
    if confirmed is not True:
        raise ValueError("explicit confirmation required")
    with closing(connect(path)) as conn, conn:
        row=conn.execute("SELECT pdf,digest FROM drafts WHERE owner=? AND id=?",(owner,draft_id)).fetchone()
        if not row or row[1]!=digest or hashlib.sha256(row[0]).hexdigest()!=digest:
            raise ValueError("version mismatch")
        conn.execute("UPDATE drafts SET approved=COALESCE(approved,?) WHERE owner=? AND id=?",(stamp(),owner,draft_id))
    return {"id":draft_id,"digest":digest,"approved":True,"delivery_enabled":False}
