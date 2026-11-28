"""Parent report drafts; no bot imports, writes to DB, or delivery."""
from datetime import date, datetime
from collections import Counter
from html import escape
from io import BytesIO

def day(value):
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(value)[:10], fmt).date()
        except ValueError:
            pass
    return None

def build_draft(detail, start, end, comment=""):
    """Build from one authorized admin detail snapshot, not a historical DB replay."""
    if type(start) is not date or type(end) is not date or start > end:
        raise ValueError("invalid period")
    if not isinstance(detail, dict) or type(detail.get("id")) is not int:
        raise ValueError("invalid student")
    def select(rows, field):
        return [r for r in rows if (d := day(r.get(field))) and start <= d <= end]
    attendance = select(detail.get("attendance_history") or [], "date")
    att = Counter(r.get("status") for r in attendance)
    homework = select(detail.get("homework_history") or [], "due_date")
    exams = select((detail.get("probnik") or {}).get("history") or [], "date")
    exams.sort(key=lambda r: day(r["date"]))
    # Existing API returns only the latest 20 trainer sessions and 6 exams.
    # Do not present these as complete period totals.
    return {
        "student_id": detail["id"], "name": str(detail.get("name") or ""),
        "start": start.isoformat(), "end": end.isoformat(),
        "attendance": {"present": att["present"], "absent": att["absent"],
                       "other": len(attendance)-att["present"]-att["absent"]},
        "absences": [dict(date=r["date"], lesson=r.get("lesson"))
                     for r in attendance if r.get("status") == "absent"],
        "homework": {"recorded": len(homework), "done_now": sum(r.get("done") is True for r in homework)},
        "unconfirmed_debts": [dict(lesson=r.get("lesson"), due_date=r["due_date"])
                             for r in homework if r.get("overdue") is True and r.get("done") is not True and day(r["due_date"]) < end],
        "exams": [{k:r.get(k) for k in ("event","date","score","score_kind")} for r in exams],
        "trainers_recent": (detail.get("trainers") or {}).get("recent"),
        "comment": str(comment),
        "warnings": [
            "ДЗ: текущие отметки по доступному снимку, не исторический статус на конец периода.",
            "Задолженности предварительные, требуется сверка с CoreApp.",
            "История пробников ограничена шестью последними результатами.",
            "Тренажёры: только последние 14 дней на момент выгрузки, не итог периода.",
            "Нет детализации всех 34 заданий, сроков фактической сдачи и итоговых работ по периоду."
        ],
        "status": "draft"
    }

def render_pdf(report, font_path):
    """Return PDF bytes. Cyrillic TTF path supplied by deployment, no network."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    pdfmetrics.registerFont(TTFont("ParentReport", font_path))
    style = ParagraphStyle("body", fontName="ParentReport", fontSize=11, leading=16,
                           textColor=HexColor("#342B30"), spaceAfter=7)
    title = ParagraphStyle("title", parent=style, fontSize=20, leading=26,
                           textColor=HexColor("#A85C78"), spaceAfter=14)
    section = ParagraphStyle("section", parent=style, fontSize=14, leading=20,
                             textColor=HexColor("#A85C78"), spaceBefore=12)
    story = []
    def add(value, s=style):
        story.append(Paragraph(escape(str(value)).replace("\n", "<br/>"), s))
    add("ЕГЭ БЛИЗКО · Черновик отчёта", title)
    add(report["name"], title)
    add(report["start"]+" — "+report["end"])
    add("Посещаемость", section)
    a=report["attendance"]
    add(f"Присутствовал(а): {a['present']}; пропуски: {a['absent']}; другие отметки: {a['other']}" if sum(a.values()) else "Нет доступных отметок за период.")
    for r in report["absences"]:
        add(f"{r['date']} — урок №{r['lesson']}")
    add("Домашние задания", section)
    h=report["homework"]
    add(f"Выполнено на момент выгрузки: {h['done_now']} из {h['recorded']} учтённых работ" if h["recorded"] else "Нет доступных записей о ДЗ за период.")
    for r in report["unconfirmed_debts"]:
        add(f"Предварительный долг: урок №{r['lesson']}, срок {r['due_date']}")
    add("Пробники", section)
    for r in report["exams"]:
        kind = {"primary":"первичные", "secondary":"вторичные"}.get(r["score_kind"], "тип не указан")
        add(f"{r['date']} — {r['event']}: {r['score']} ({kind})")
    if not report["exams"]:
        add("Нет доступных результатов за период.")
    add("Дополнительная практика", section)
    recent=report.get("trainers_recent")
    add("Последние 14 дней: "+str(recent.get("sessions", "нет данных"))+" тренировок" if recent else "Нет данных.")
    add("Заключение преподавателя", section)
    add(report["comment"] or "Требуется заполнение преподавателем.")
    add("Ограничения данных", section)
    for warning in report["warnings"]:
        add(warning)
    out=BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=42, rightMargin=42,
                      topMargin=42, bottomMargin=42).build(story)
    return out.getvalue()

