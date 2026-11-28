"""Conservative historical homework status, based on recorded webhook receipt.
Never infer an assignment from a schedule alone or treat ambiguous matches as debt.
"""
from datetime import datetime
from collections import defaultdict

def receipt_day(value, tz):
    try:
        dt=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        if dt.tzinfo is None:
            return None
        return dt.astimezone(tz).date()
    except (ValueError,TypeError):
        return None

def evaluate(assignments, rows, student_id, email, normalize, match, end, tz):
    evidence=defaultdict(list)
    ambiguous=set()
    for received,uid,mail,lid,name in rows:
        candidates=[a for a in assignments if match(lid,name,a["due_no"],a["lesson"],a["source_date"])]
        if len(candidates)>1:
            ambiguous.update(a["lesson"] for a in candidates)
            continue
        if len(candidates)==1:
            evidence[candidates[0]["lesson"]].append((receipt_day(received,tz),str(uid or "").strip(),normalize(mail or "")))
    output=[]
    for a in assignments:
        due=a["due_date"]
        if a["source_date"]>end:
            continue
        records=evidence[a["lesson"]]
        own=[d for d,uid,mail in records if (student_id and uid==student_id) or (email and mail==email and (not uid or not student_id or uid==student_id))]
        valid=[d for d in own if d is not None and a["source_date"]<=d<=end]
        first=min(valid) if valid else None
        if first:
            status="on_time" if first<=due else "late"
        elif not (student_id or email) or a["lesson"] in ambiguous or any(d is None or d<a["source_date"] for d in own):
            status="unknown"
        elif not any(d is not None and a["source_date"]<=d<=end for d,_,_ in records):
            status="unknown"
        elif due>=end:
            status="pending"
        else:
            status="unconfirmed_debt"
        output.append({"lesson":a["lesson"],"due_date":due.isoformat(),"source_date":a["source_date"].isoformat(),
                       "receipt_date":first.isoformat() if first else None,"status":status,
                       "done":status in ("on_time","late"),"overdue":status=="unconfirmed_debt"})
    return output
