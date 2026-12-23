from flask import Flask, request, jsonify, send_from_directory
from pathlib import Path
import json, re, random

BASE = Path(__file__).parent
app = Flask(__name__, static_folder="static")
DATA = json.loads((BASE / "knowledge.json").read_text(encoding="utf-8"))

def norm(value):
    return re.sub(r"[^a-zа-я0-9+#.\\s]", " ", str(value).lower().replace("ё", "е")).strip()

def rank(message, entry):
    msg = norm(message)
    best = 0
    words_msg = set(msg.split())
    for phrase in entry["triggers"]:
        p = norm(phrase)
        if not p:
            continue
        if p in msg:
            best = max(best, 12 + min(len(p), 30) / 10)
            continue
        words = [w for w in p.split() if len(w) > 2]
        if words:
            overlap = sum(w in words_msg for w in words) / len(words)
            if overlap == 1 and len(words) >= 2:
                overlap += 0.25
            best = max(best, 6 * overlap)
    return best

def adapt_answer(answer, memories, model):
    # Memory is supplied by the user's browser and is never stored on the server.
    prefs = " ".join(norm(x) for x in memories if isinstance(x, str))
    if any(x in prefs for x in ("объясняй просто", "простыми словами", "проще")):
        answer = answer.replace("взаимодействие", "влияние").replace("процедурно генерируемым", "создаваемым автоматически")
    if any(x in prefs for x in ("короткие ответы", "отвечай кратко", "коротко")):
        paragraphs = [p.strip() for p in answer.split("\\n\\n") if p.strip()]
        answer = "\\n\\n".join(paragraphs[:2])
    if model == "baza-1100" and not answer.endswith(("?", "!", ".")):
        answer += "."
    return answer

@app.get("/")
def home():
    return send_from_directory(BASE / "static", "index.html")

@app.get("/static/<path:filename>")
def static_files(filename):
    return send_from_directory(BASE / "static", filename)

@app.post("/api/chat")
def chat():
    body = request.get_json(silent=True) or {}
    message = str(body.get("message", ""))[:1000]
    memories = body.get("memory", [])
    if not isinstance(memories, list):
        memories = []
    memories = [str(x)[:180] for x in memories[:20]]
    model = str(body.get("model", "auto"))
    scored = sorted(((rank(message, entry), entry) for entry in DATA), key=lambda x: x[0], reverse=True)
    if scored and scored[0][0] >= 2.2:
        answer = random.choice(scored[0][1]["answers"])
        return jsonify({"answer": adapt_answer(answer, memories, model), "mode": "knowledge-base", "build": "1100"})
    fallback = "Я пока не нашёл точного совпадения в своей базе знаний. Попробуй переформулировать вопрос или уточнить, что именно нужно. Можешь также попросить меня запомнить предпочтение — память хранится только в этом браузере."
    return jsonify({"answer": fallback, "mode": "knowledge-base", "build": "1100"})

@app.get("/api/suggest")
def suggest():
    q = norm(request.args.get("q", "")[:120])
    if not q:
        return jsonify({"suggestions": ["Что приготовить быстро?", "Как спланировать день?", "Почему телефон быстро разряжается?", "Как лучше запоминать информацию?"]})
    found = []
    for entry in DATA:
        for trigger in entry["triggers"]:
            tn = norm(trigger)
            if q in tn or any(w in tn for w in q.split() if len(w) > 2):
                if trigger not in found:
                    found.append(trigger)
    if not found:
        found = [q + " простыми словами", "Как это работает?", "Приведи пример: " + q]
    return jsonify({"suggestions": found[:6]})

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "entries": len(DATA), "build": "1100"})
