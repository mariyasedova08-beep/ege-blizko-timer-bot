"""Read-only SQLite diagnosis; never print records, paths or exception messages."""
import os
import sqlite3
from pathlib import Path
from contextlib import closing

def emit(k,v):
    print(k+"="+str(v),flush=True)

def main():
    emit("DIAGNOSTIC_VERSION","SQLITE_V3")
    root=Path("/opt/bots/ege-blizko")
    db=root/"data/coreapp_webhooks.db"
    emit("DB_PARENT_SEARCHABLE",os.access(db.parent,os.X_OK))
    emit("DB_EXISTS",db.is_file())
    emit("DB_READABLE",os.access(db,os.R_OK))
    required={"students":{"id","active","telegram_user_id"},
              "parent_links":{"student_id","telegram_user_id","active"},
              "probnik_results":{"id","student_name","event_name","event_date","primary_score","secondary_score","tasks_json"},
              "homework_submissions":{"received_at","user_id","user_email","lesson_id","lesson_name"},
              "attendance_records":{"student_id","lesson_number","status"},
              "attendance_sessions":{"lesson_number","lesson_date","finalized"}}
    try:
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=3)) as conn:
            conn.execute("PRAGMA query_only=ON")
            emit("DB_OPEN","OK")
            for table,expected in required.items():
                cols={r[1] for r in conn.execute("PRAGMA table_info("+table+")")}
                emit("SCHEMA_"+table.upper(), "OK" if expected<=cols else "MISSING:"+",".join(sorted(expected-cols)))
    except Exception as exc:
        emit("DB_EXCEPTION_TYPE",type(exc).__name__)
        emit("DB_SQLITE_ERROR",getattr(exc,"sqlite_errorname","UNAVAILABLE"))
    emit("NO_PRODUCTION_WRITES_NO_DEPLOYMENT","YES")

if __name__=="__main__":
    main()
