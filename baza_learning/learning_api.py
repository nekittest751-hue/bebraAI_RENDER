"""Flask-independent learning API and admin dashboard."""
import hmac,json,os,pathlib,threading
from urllib.parse import urlsplit,parse_qs
from . import dataset,trainer,evaluator,engine,quality
from .learning_memory import db, export_database
PAGE=pathlib.Path(__file__).with_name("dashboard.html")
P="/api/learn/v2/"
_train_lock=threading.Lock()

def _json(data,status=200):
    return status,"application/json; charset=utf-8",json.dumps(data,ensure_ascii=False,default=str).encode()

def record_feedback(question,answer,positive):
    return engine.record_feedback(question,answer,positive)

def status():
    with db() as run:
        one=lambda s:run(s).fetchone()[0]
        out={"examples":one("SELECT COUNT(*) FROM bl_examples"),"params":one("SELECT COUNT(*) FROM bl_weights"),
             "positive":one("SELECT COUNT(*) FROM bl_examples WHERE source='feedback' AND label=1"),
             "negative":one("SELECT COUNT(*) FROM bl_examples WHERE source='feedback' AND label=-1")}
        out["trained_examples"]=one("SELECT examples FROM bl_history ORDER BY id DESC LIMIT 1") if one("SELECT COUNT(*) FROM bl_history") else 0
        out["pending_examples"]=max(0,out["examples"]-out["trained_examples"])
        keys=("examples","concepts","params","changed","loss","created")
        out["history"]=[dict(zip(keys,r)) for r in run("SELECT examples,concepts,params,changed,loss,created FROM bl_history ORDER BY id DESC LIMIT 20").fetchall()]
    out["concepts"]=out["history"][0]["concepts"] if out["history"] else 0
    return out


def restore_database(payload):
    if not isinstance(payload, dict) or payload.get("format") != "baza-learning-backup-v1":
        raise ValueError("Неподдерживаемый формат резервной копии")
    tables = payload.get("tables")
    required = ("bl_examples", "bl_weights", "bl_history")
    if not isinstance(tables, dict) or any(not isinstance(tables.get(t), list) for t in required):
        raise ValueError("В резервной копии отсутствуют таблицы")
    limits = {"bl_examples": 50000, "bl_weights": 200000, "bl_history": 10000}
    columns = {
        "bl_examples": ("id","question","answer","context","category","label","source","hash","created"),
        "bl_weights": ("q","a","w"),
        "bl_history": ("id","examples","concepts","params","changed","loss","created")
    }
    mandatory = {"bl_examples": ("question", "answer"), "bl_weights": ("q", "a", "w"), "bl_history": ("examples", "concepts", "params", "changed", "loss")}
    for table in required:
        if len(tables[table]) > limits[table]:
            raise ValueError("Слишком много записей в " + table)
        for row in tables[table]:
            if not isinstance(row, dict) or any(k not in columns[table] for k in row) or any(k not in row for k in mandatory[table]):
                raise ValueError("Некорректная запись в " + table)
    with db() as run:
        for table in required:
            run("DELETE FROM " + table)
            for row in tables[table]:
                keys = list(row.keys())
                if keys:
                    marks = ",".join("?" for _ in keys)
                    run("INSERT INTO " + table + " (" + ",".join(keys) + ") VALUES (" + marks + ")", tuple(row[k] for k in keys))
        for table in ("bl_examples", "bl_history"):
            run("UPDATE sqlite_sequence SET seq=(SELECT COALESCE(MAX(id),0) FROM " + table + ") WHERE name=?", (table,))
    return {t: len(tables[t]) for t in required}

def handle(method,path,body=b"",headers=None):
    method=method.upper()
    parsed=urlsplit(path); query=parse_qs(parsed.query); path=parsed.path.rstrip("/")
    if method=="GET" and path=="/learn": return 200,"text/html; charset=utf-8",PAGE.read_bytes()
    if not path.startswith(P): return _json({"error":"не найдено"},404)
    name=path[len(P):]; h={k.lower():v for k,v in (headers or {}).items()}; token=os.getenv("BAZA_ADMIN_TOKEN","")
    if not token or not hmac.compare_digest(h.get("x-admin-token","").encode(),token.encode()):
        return _json({"error":"нужен токен администратора (BAZA_ADMIN_TOKEN)"},401)
    if len(body)>20_000_000: return _json({"error":"файл больше 20 МБ"},413)
    try:
        if method=="GET" and name=="status": return _json(status())
        if method=="GET" and name=="categories":
            with db() as run:
                rows=run("SELECT category,COUNT(*),SUM(CASE WHEN label>0 THEN 1 ELSE 0 END),SUM(CASE WHEN label<0 THEN 1 ELSE 0 END) FROM bl_examples GROUP BY category ORDER BY COUNT(*) DESC,category").fetchall()
            return _json([{"name":r[0],"count":r[1],"positive":r[2] or 0,"negative":r[3] or 0} for r in rows])
        if method=="GET" and name=="examples":
            category=query.get("category",[""])[0]
            if category:
                with db() as run:
                    rows=run("SELECT "+",".join(dataset.COLS)+" FROM bl_examples WHERE category=? ORDER BY id DESC LIMIT 500",(category,)).fetchall()
                return _json([dict(zip(dataset.COLS,row)) for row in rows])
            return _json(dataset.all_examples(500))
        if method=="GET" and name=="review": return _json(evaluator.review_similar())
        if method=="GET" and name=="quality": return _json(quality.evaluate_retrieval())
        if method=="GET" and name=="export": return 200,"application/x-ndjson; charset=utf-8",dataset.export_jsonl().encode()
        if method=="GET" and name=="backup": return 200,"application/json; charset=utf-8",export_database().encode("utf-8")
        if method=="POST" and name=="restore":
            restored = restore_database(json.loads(body.decode("utf-8-sig")))
            return _json({"restored": restored})
        if method=="DELETE" and name.startswith("examples/"): return _json({"deleted":dataset.delete(name.split("/")[1])})
        if method=="POST" and name=="import": return _json(dataset.import_jsonl(body.decode("utf-8-sig")))
        if method=="POST" and name=="examples":
            d=json.loads(body); return _json({"added":dataset.add(d["question"],d["answer"],d.get("context",""),d.get("category","общее"),d.get("label",1))})
        if method=="POST" and name in ("train","evaluate"):
            if not _train_lock.acquire(blocking=False): return _json({"error":"обучение уже идёт"},409)
            try: return _json(engine.train() if name=="train" else evaluator.evaluate())
            finally: _train_lock.release()
    except (ValueError,KeyError,TypeError) as e: return _json({"error":f"неверные данные: {e}"},400)
    return _json({"error":"не найдено"},404)
