"""Validated training examples and JSONL import/export."""
import hashlib, json
from .learning_memory import db

COLS=("id","question","answer","context","category","label","source")

def add(question,answer,context="",category="общее",label=1,source="manual"):
    question,answer=str(question).strip(),str(answer).strip()
    if not question or not answer: raise ValueError("Нужны вопрос и ответ")
    if len(question)>2000 or len(answer)>8000 or len(str(context))>8000: raise ValueError("Слишком длинный пример")
    label=1 if int(label)>0 else -1
    h=hashlib.sha256((question.lower()+"\0"+answer.lower()+"\0"+str(label)).encode()).hexdigest()
    with db() as run:
        return run("INSERT INTO bl_examples(question,answer,context,category,label,source,hash) VALUES(?,?,?,?,?,?,?) ON CONFLICT(hash) DO NOTHING",
          (question,answer,str(context),str(category)[:60] or "общее",label,str(source)[:40],h)).rowcount>0

def all_examples(limit=None):
    sql="SELECT "+",".join(COLS)+" FROM bl_examples ORDER BY id DESC"
    with db() as run:
        cur=run(sql+" LIMIT ?",(int(limit),)) if limit else run(sql)
        return [dict(zip(COLS,row)) for row in cur.fetchall()]

def delete(example_id):
    with db() as run: return run("DELETE FROM bl_examples WHERE id=?",(int(example_id),)).rowcount>0

def export_jsonl():
    return "".join(json.dumps({k:e[k] for k in COLS[1:]},ensure_ascii=False)+"\n" for e in reversed(all_examples()))

def import_jsonl(text):
    added=skipped=0; errors=[]
    for n,line in enumerate(str(text).splitlines(),1):
        if not line.strip(): continue
        try:
            d=json.loads(line)
            ok=add(d["question"],d["answer"],d.get("context",""),d.get("category","общее"),d.get("label",1),"import")
            added+=int(ok); skipped+=int(not ok)
        except (ValueError,KeyError,TypeError) as e: errors.append(f"строка {n}: {e}")
    return {"added":added,"duplicates":skipped,"errors":errors[:20]}
