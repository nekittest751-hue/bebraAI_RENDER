from flask import Flask, request, jsonify, send_from_directory
from pathlib import Path
import json, re, random
BASE=Path(__file__).parent
app=Flask(__name__,static_folder="static")
DATA=json.loads((BASE/"knowledge.json").read_text(encoding="utf-8"))
def norm(s): return re.sub(r"[^a-zа-я0-9+#.\\s]"," ",s.lower().replace("ё","е")).strip()
def rank(message,entry):
    msg=norm(message); best=0
    for phrase in entry["triggers"]:
        p=norm(phrase)
        if p and p in msg: best=max(best,10+len(p)/10)
        else:
            words=[w for w in p.split() if len(w)>2]
            if words: best=max(best,5*sum(w in msg for w in words)/len(words))
    return best
@app.get("/")
def home(): return send_from_directory(BASE/"static","index.html")
@app.get("/static/<path:filename>")
def static_files(filename): return send_from_directory(BASE/"static",filename)
@app.post("/api/chat")
def chat():
    body=request.get_json(silent=True) or {}; message=str(body.get("message",""))[:1000]
    scored=sorted(((rank(message,e),e) for e in DATA),key=lambda x:x[0],reverse=True)
    if scored and scored[0][0]>=2.2: return jsonify({"answer":random.choice(scored[0][1]["answers"]),"mode":"knowledge-base"})
    return jsonify({"answer":"Я пока не нашёл точного совпадения в своей базе. Попробуй переформулировать вопрос или выбрать подсказку. Я работаю на готовых ответах, а не генерирую новые знания.","mode":"knowledge-base"})
@app.get("/api/suggest")
def suggest():
    q=norm(request.args.get("q","")[:120])
    if not q: return jsonify({"suggestions":["Что такое Python?","Как создать сайт?","Как работает интернет?","Объясни искусственный интеллект"]})
    found=[]
    for e in DATA:
        for t in e["triggers"]:
            tn=norm(t)
            if q in tn or any(w in tn for w in q.split() if len(w)>2):
                if t not in found: found.append(t)
    if not found: found=[q+" простыми словами","Как это работает?","Приведи пример: "+q]
    return jsonify({"suggestions":found[:6]})
@app.get("/api/health")
def health(): return jsonify({"ok":True,"entries":len(DATA)})
