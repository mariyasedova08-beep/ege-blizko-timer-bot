"""Read-only server preflight. Output only fixed status labels; no student data."""
import ast
import sqlite3
import subprocess
from pathlib import Path
from contextlib import closing

ROOT=Path("/opt/bots/ege-blizko")
def check(label, fn):
    try:
        ok=bool(fn())
    except Exception:
        ok=False
    print(label+"="+("OK" if ok else "BLOCKED"),flush=True)
    return ok

def source(name):
    p=ROOT/name
    if p.is_symlink() or not p.is_file() or p.stat().st_size>2_000_000:
        raise ValueError("source")
    return p.read_text(encoding="utf-8")

def functions():
    tree=ast.parse(source("ege_admin_webapp.py"))
    names={n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    return {"_action","_view","_http_post","_validate_launch_token","_attendance_by_student","_trainer_rows_for_student","install","_task_scores","_num","_admin_id"} <= names

def tables():
    db=ROOT/"data/coreapp_webhooks.db"
    required={"students":{"id","active","telegram_user_id"},"parent_links":{"student_id","telegram_user_id","active"},
              "probnik_results":{"id","student_name","event_name","event_date","primary_score","secondary_score","tasks_json"},
              "homework_submissions":{"received_at","user_id","user_email","lesson_id","lesson_name"}}
    import os
    print("DB_EXPECTED_PATH_EXISTS="+("YES" if db.is_file() else "NO"))
    print("DB_READABLE="+("YES" if os.access(db,os.R_OK) else "NO"))
    try:
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
            conn.execute("PRAGMA query_only=ON")
            complete=True
            for table, columns in required.items():
                actual={r[1] for r in conn.execute("PRAGMA table_info("+table+")")}
                missing=columns-actual
                print("SCHEMA_"+table.upper()+"="+("OK" if not missing else "MISSING_EXPECTED_COLUMNS:"+",".join(sorted(missing))))
                complete=complete and not missing
            return complete
    except sqlite3.Error as exc:
        print("DB_OPEN_OR_READ_ERROR="+str(getattr(exc,"sqlite_errorname","SQLITE_ERROR")))
        return False

def runtime():
    p=ROOT/".venv/bin/python"
    r=subprocess.run([str(p),"-B","-c","import sys; assert sys.version_info >= (3,10); import telegram"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
    return r.returncode==0

def dependencies():
    r=subprocess.run([str(ROOT/".venv/bin/python"),"-B","-c","import reportlab"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15)
    return r.returncode==0

if __name__=="__main__":
    results=[check("ADMIN_PY_INTERFACES",functions),check("ADMIN_HTML_PRESENT",lambda:"function renderHome" in source("ege_admin_webapp.html")),
             check("DATABASE_SCHEMA",tables),check("PYTHON_RUNTIME",runtime),check("REPORTLAB_INSTALLED",dependencies),
             check("CYRILLIC_FONT",lambda:Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").is_file())]
    print("NO_PRODUCTION_WRITES_NO_DEPLOYMENT")
    raise SystemExit(0 if all(results) else 1)
