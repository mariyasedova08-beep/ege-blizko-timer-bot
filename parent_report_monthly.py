"""Monthly drafts only; no parent delivery. Existing scheduler calls tick."""
import os
from datetime import datetime,timedelta
from contextlib import closing
from parent_report_archive import connect,save
from parent_report_period import collect
from parent_report_drafts import render_pdf

def monthly_period(now):
    if now.hour<19 or (now.date()+timedelta(days=1)).month==now.month:
        return None
    return now.date().replace(day=1),now.date()

def generate(admin,path,owner,start,end,font):
    with closing(connect(path)) as conn,conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS monthly_runs (
           owner INTEGER, period TEXT, student INTEGER, PRIMARY KEY(owner,period,student))""")
    for student in admin.live34._student_rows():
        sid=int(student[0])
        with closing(connect(path)) as conn:
            if conn.execute("SELECT 1 FROM monthly_runs WHERE owner=? AND period=? AND student=?",(owner,end.isoformat(),sid)).fetchone():
                continue
        try:
            report=collect(admin,sid,start,end)
            save(path,owner,report,render_pdf(report,font))
            with closing(connect(path)) as conn,conn:
                conn.execute("INSERT OR IGNORE INTO monthly_runs VALUES (?,?,?)",(owner,end.isoformat(),sid))
        except Exception:
            continue

async def tick(admin):
    if os.environ.get("PARENT_REPORT_MONTHLY")!="1" or not os.environ.get("PARENT_REPORT_ARCHIVE"):
        return
    period=monthly_period(datetime.now(admin.bot.TIMEZONE))
    if period:
        import asyncio
        await asyncio.to_thread(generate,admin,os.environ["PARENT_REPORT_ARCHIVE"],int(admin._admin_id()),*period,
            os.environ.get("PARENT_REPORT_FONT","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
