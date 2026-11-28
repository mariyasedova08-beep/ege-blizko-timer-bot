"""Read-only period adapter for the existing administrator WebApp.
All access is via the authenticated admin action. No delivery or persistence.
"""
import sqlite3
from datetime import date, datetime, timedelta
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from parent_report_drafts import build_draft, day

def summarize_trainers(rows, start, end):
    groups = defaultdict(lambda: {"sessions":0,"total":0,"correct":0})
    for row in rows:
        d = day(row.get("finished_at"))
        if d is None or not start <= d <= end:
            continue
        group = groups[str(row.get("trainer") or "Тренажёр")]
        group["sessions"] += 1
        group["total"] += int(row.get("total") or 0)
        group["correct"] += int(row.get("correct") or 0)
    return [{"trainer": name, **values, "accuracy":round(100*values["correct"]/values["total"],1) if values["total"] else None}
            for name,values in sorted(groups.items())]

def monthly_summary(attendance, homework, trainers, start, end):
    months = {}
    cursor = start.replace(day=1)
    while cursor <= end:
        months[cursor.strftime("%Y-%m")] = {"month":cursor.strftime("%Y-%m"),"present":0,"absent":0,"other":0,"homework_recorded":0,"homework_done_now":0,"trainer_sessions":0}
        cursor = (cursor.replace(day=28)+timedelta(days=4)).replace(day=1)
    for rows,field,kind in ((attendance,"date","attendance"),(homework,"due_date","homework"),(trainers,"finished_at","trainer")):
        for row in rows:
            d=day(row.get(field))
            if d is None or not start <= d <= end:
                continue
            m=months[d.strftime("%Y-%m")]
            if kind=="attendance":
                status=row.get("status")
                m[status if status in ("present","absent") else "other"]+=1
            elif kind=="homework":
                m["homework_recorded"]+=1
                m["homework_done_now"]+=int(row.get("done") is True)
            else:
                m["trainer_sessions"]+=1
    return list(months.values())

def individual_ids():
    import os
    return {int(x.strip()) for x in os.environ.get("PARENT_REPORT_INDIVIDUAL_IDS","").split(",") if x.strip()}

def collect(admin, student_id, start, end, comment=""):
    today = datetime.now(admin.bot.TIMEZONE).date()
    if type(start) is not date or type(end) is not date or start > end or end > today or (end-start).days > 366:
        raise ValueError("invalid_period")
    students = admin.live34._student_rows()
    student = next((s for s in students if int(s[0]) == student_id), None)
    if student is None:
        raise ValueError("unknown_student")
    # Use canonical matching logic; do not guess names or disclose unmatched rows.
    db_uri = Path(admin.bot.COREAPP_DB_PATH).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(db_uri, uri=True)) as conn:
        records = conn.execute("""SELECT id,student_name,event_name,event_date,primary_score,secondary_score,tasks_json
            FROM probnik_results WHERE primary_score IS NOT NULL OR secondary_score IS NOT NULL ORDER BY id""").fetchall()
        submissions=conn.execute("SELECT received_at,user_id,lower(user_email),lesson_id,lesson_name FROM homework_submissions").fetchall()
    exams = {}
    for rid,name,event,event_date,primary,secondary,tasks_json in records:
        d=day(event_date)
        if d is None or not start <= d <= end:
            continue
        match=admin.live56.unique_probnik_student_match(name,students)
        if not match or int(match[0]) != student_id:
            continue
        scores=admin._task_scores(tasks_json)
        tasks={str(i):scores[str(i)] for i in range(1,35) if str(i) in scores}
        exams[(d,str(event or "Пробник"))]={"date":d.isoformat(),"event":str(event or "Пробник"),
            "primary":admin._num(primary),"secondary":admin._num(secondary),"tasks":tasks,
            "score":admin._num(secondary if secondary is not None else primary),
            "score_kind":"secondary" if secondary is not None else "primary"}
    exams=list(v for k,v in sorted(exams.items()))
    if student_id in individual_ids():
        report=build_draft({"id":student_id,"name":admin.live34._shown_name(student)},start,end,comment)
        report["exams"]=exams
        report["individual"]=True
        report["warnings"]=["Индивидуальный формат: только доступные результаты пробников. Групповая посещаемость, ДЗ и тренажёры не оцениваются."]
        return report
    # Current CoreApp matching is reused; timestamps and missing assignments need validation.
    core_id=str(student[4] or "").strip()
    email_norm=admin.live79.live31._norm(str(student[3] or ""))
    from parent_report_homework import evaluate
    assignments=[]
    for source_no,source_date in enumerate(admin.deadlines._course_dates(),1):
        if source_date>end:
            continue
        due=admin.deadlines.due_lesson_for_source(source_date)
        if due:
            assignments.append({"lesson":source_no,"source_date":source_date,"due_date":due[0],"due_no":due[1]})
    homework=evaluate(assignments,submissions,core_id,email_norm,admin.live79.live31._norm,
                      admin.deadlines._explicit_match,end,admin.bot.TIMEZONE)
    detail={"id":student_id,"name":admin.live34._shown_name(student),
            "attendance_history":admin._attendance_by_student().get(student_id,[]),
            "homework_history":homework,"probnik":{"history":exams}}
    report=build_draft(detail,start,end,comment)
    report["exams"]=exams
    report["homework_status"]=[r for r in homework if start<=day(r["due_date"])<=end]
    report["homework"]["recorded"]=sum(r["status"]!="unknown" for r in report["homework_status"])
    report["homework"]["done_now"]=sum(r["done"] for r in report["homework_status"])
    trainers=admin._trainer_rows_for_student(student[5])
    report["trainers_period"]=summarize_trainers(trainers,start,end)
    report["monthly"]=monthly_summary(detail["attendance_history"],[r for r in homework if r["status"]!="unknown"],trainers,start,end)
    report["trainer_linked"]=student[5] is not None
    report["warnings"]=[
        "ДЗ: дата получения события CoreApp, не обязательно фактическая дата сдачи. Сравнение по календарному дню, не часу. Неоднозначные и неподтверждённые задания исключены из долгов.",
        "Задолженности предварительные: нет подтверждённой сдачи к концу периода; требуется сверка с CoreApp.",
        "Пробники: все найденные и однозначно сопоставленные результаты; повтор одной даты и названия заменён последней записью.",
        "Тренажёры: доступные записи завершённых сессий по привязанному Telegram; возможны отсутствующие источники.",
        "Итоговые работы и индивидуальные ученики вне текущего списка пока не подключены."
    ]
    return report

def handle_action(admin, payload):
    try:
        import os
        import base64
        from parent_report_drafts import render_pdf
        from parent_report_archive import save, get, approve
        action=payload.get("action")
        owner=int(admin._admin_id())
        archive=os.environ.get("PARENT_REPORT_ARCHIVE")
        if action=="parent_report_archive_list":
            from parent_report_archive import connect
            if not archive:
                return {"ok":False,"error":"private_archive_not_configured"}
            with closing(connect(archive)) as conn:
                rows=conn.execute("SELECT id,student,digest,approved,start,end FROM drafts WHERE owner=? ORDER BY created DESC LIMIT 300",(owner,)).fetchall()
            return {"ok":True,"drafts":[{"id":r[0],"student_id":r[1],"digest":r[2],"approved":bool(r[3]),"start":r[4],"end":r[5]} for r in rows]}
        if action in {"parent_report_test_send","parent_report_parent_send"}:
            from parent_report_delivery import queue,recipients
            from parent_report_archive import connect
            if not archive or os.environ.get("PARENT_REPORT_TEST_SEND")!="1":
                return {"ok":False,"error":"delivery_disabled"}
            draft_id=str(payload["draft_id"])
            digest=str(payload["digest"])
            with closing(connect(archive)) as conn:
                row=conn.execute("SELECT student FROM drafts WHERE id=? AND owner=?",(draft_id,owner)).fetchone()
            if not row:
                raise ValueError("unknown draft")
            kind="test" if action=="parent_report_test_send" else "parent"
            if kind=="parent" and os.environ.get("PARENT_REPORT_PARENT_SEND")!="1":
                return {"ok":False,"error":"parent_delivery_disabled"}
            targets=[owner] if kind=="test" else recipients(admin,row[0])
            count=queue(archive,owner,draft_id,digest,targets,kind,payload.get("confirmed"))
            return {"ok":True,"queued":count}
        if action in {"parent_report_batch","parent_report_saved_pdf","parent_report_approve","parent_report_save"}:
            if not archive:
                return {"ok":False,"error":"private_archive_not_configured"}
            if action=="parent_report_saved_pdf":
                pdf,digest,approved=get(archive,owner,str(payload["draft_id"]))
                return {"ok":True,"pdf":base64.b64encode(pdf).decode("ascii"),"digest":digest,"approved":bool(approved)}
            if action=="parent_report_approve":
                return {"ok":True,"draft":approve(archive,owner,str(payload["draft_id"]),str(payload["digest"]),payload.get("confirmed"))}
            if action=="parent_report_save":
                comment=str(payload.get("comment") or "")
                if len(comment)>4000:
                    raise ValueError("comment too long")
                report=collect(admin,int(payload["student_id"]),date.fromisoformat(payload["start"]),date.fromisoformat(payload["end"]),comment)
                font=os.environ.get("PARENT_REPORT_FONT","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
                return {"ok":True,"draft":save(archive,owner,report,render_pdf(report,font))}
            ids=payload["student_ids"]
            if not isinstance(ids,list) or not 1<=len(ids)<=30 or any(type(i) is not int for i in ids):
                raise ValueError("invalid batch")
            start=date.fromisoformat(payload["start"])
            end=date.fromisoformat(payload["end"])
            font=os.environ.get("PARENT_REPORT_FONT","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
            results=[]
            for sid in dict.fromkeys(ids):
                try:
                    report=collect(admin,sid,start,end)
                    results.append(save(archive,owner,report,render_pdf(report,font)))
                except Exception:
                    results.append({"student_id":sid,"error":"draft_unavailable"})
            return {"ok":True,"drafts":results,"delivery_enabled":False}
        sid=int(payload["student_id"])
        start=date.fromisoformat(payload["start"])
        end=date.fromisoformat(payload["end"])
        comment=str(payload.get("comment") or "")
        if len(comment)>4000:
            raise ValueError("comment_too_long")
        result=collect(admin,sid,start,end,comment)
        if payload.get("action") == "parent_report_pdf":
            import base64
            import os
            from parent_report_drafts import render_pdf
            font=os.environ.get("PARENT_REPORT_FONT","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
            return {"ok":True,"pdf":base64.b64encode(render_pdf(result,font)).decode("ascii")}
        return {"ok":True,"report":result}
    except (ValueError,KeyError,TypeError):
        return {"ok":False,"error":"invalid_report_request"}
    except Exception:
        # Avoid leaking database details, student names or comments into logs.
        return {"ok":False,"error":"report_source_unavailable"}
