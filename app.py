from flask import Flask, request, jsonify, send_from_directory
from pathlib import Path
import json, re, random

BASE = Path(__file__).parent
app = Flask(__name__, static_folder="static")
DATA = json.loads((BASE / "knowledge.json").read_text(encoding="utf-8"))

def norm(value):
    return re.sub(r"[^a-zа-я0-9+#.\s]", " ", str(value).lower().replace("ё", "е")).strip()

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

@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


SYSTEM_CONTEXT = """
Ты — Baza AI, универсальный русскоязычный помощник.
Отвечай естественно, честно и по делу. Учитывай историю диалога и доступную память.
Для простых вопросов отвечай кратко, для сложных — последовательно и с примерами.
Не выдумывай факты, результаты проверок или возможности. Если знаний недостаточно, скажи об этом.
Подстраивай объяснение под запрос: пример, краткое объяснение, подробности или пошаговая инструкция.
Разнообразь формулировки, не меняя смысл и факты.
"""


def clean_history(raw):
    if not isinstance(raw, list):
        return []
    result = []
    for item in raw[-12:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("text", item.get("content", ""))
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        content = content.strip()[:1200]
        if content:
            result.append({"role": role, "text": content})
    return result


def last_user_messages(history):
    return [x["text"] for x in history if x["role"] == "user"][-5:]


def is_followup(message):
    t = norm(message)
    words = t.split()
    markers = (
        "а почему", "почему", "а как", "как именно", "а если", "и что",
        "что дальше", "продолжи", "подробнее", "поподробнее", "пример",
        "приведи пример", "объясни проще", "короче", "кратко", "это почему",
        "а в телефоне", "а на компьютере", "а там", "а он", "а она"
    )
    return len(words) <= 7 or any(x in t for x in markers)


def contextual_query(message, history):
    if not history or not is_followup(message):
        return message
    previous = last_user_messages(history)
    if len(previous) < 2:
        return message
    prior_user = previous[-2]
    prior_assistant = next(
        (x["text"] for x in reversed(history[:-1]) if x["role"] == "assistant"),
        ""
    )
    # Assistant's previous explanation supplies additional topic vocabulary.
    return (prior_user + " " + prior_assistant[:500] + " " + message).strip()



def greeting_key(text):
    value = norm(text).strip(" .,!?:;")
    aliases = {
        "привет": "привет", "прив": "привет", "приветик": "привет",
        "здравствуй": "здравствуй", "здравствуйте": "здравствуйте",
        "доброе утро": "доброе утро", "добрый день": "добрый день",
        "добрый вечер": "добрый вечер", "хай": "хай", "хелло": "хелло",
        "hello": "hello", "hi": "hi", "hey": "hey"
    }
    return aliases.get(value)


def repeated_greeting(message, history):
    key = greeting_key(message)
    if not key:
        return None
    count = sum(1 for item in history
                if item["role"] == "user" and greeting_key(item["text"]) == key)
    if count < 2:
        return None
    suffix = "раз" if count == 2 else "раза"
    greeting = "привет" if key == "привет" else key
    return f"Ты уже {count}-й {suffix} сказал «{greeting}». Чем могу помочь?"


def adapt_answer(answer, memories, model, history=None):
    prefs = " ".join(norm(x) for x in memories if isinstance(x, str))
    if any(x in prefs for x in ("объясняй просто", "простыми словами", "проще")):
        answer = answer.replace("взаимодействие", "влияние").replace("процедурно генерируемым", "создаваемым автоматически")
    if any(x in prefs for x in ("короткие ответы", "отвечай кратко", "коротко")):
        paragraphs = [p.strip() for p in answer.split("\n\n") if p.strip()]
        answer = "\n\n".join(paragraphs[:2])
    if model in ("baza-1101", "baza-1102", "baza-1103", "baza-1104") and not answer.endswith(("?", "!", ".")):
        answer += "."
    return answer


@app.post("/api/chat")
def chat():
    body = request.get_json(silent=True) or {}
    message = str(body.get("message", "")).strip()[:1000]
    memories = body.get("memory", [])
    if not isinstance(memories, list):
        memories = []
    memories = [str(x)[:180] for x in memories[:20]]
    history = clean_history(body.get("history", []))
    model = str(body.get("model", "auto"))
    previous_answer = next((x["text"] for x in reversed(history[:-1]) if x["role"] == "assistant"), "")\n    repeated = repeated_greeting(message, history)\n    if repeated:\n        return jsonify({"answer": repeated, "mode": "repeat-detection", "build": "1104"})

    scored_current = sorted(((rank(message, entry), entry) for entry in DATA), key=lambda x: x[0], reverse=True)
    query_with_context = contextual_query(message, history)
    scored_context = sorted(((rank(query_with_context, entry), entry) for entry in DATA), key=lambda x: x[0], reverse=True)

    selected = None
    if scored_current and scored_current[0][0] >= 2.2:
        selected = scored_current[0][1]
    elif scored_context and scored_context[0][0] >= 2.2:
        selected = scored_context[0][1]

    if selected:
        options = [x for x in selected["answers"] if x.strip() != previous_answer.strip()]
        answer = random.choice(options or selected["answers"])
        t = norm(message)
        if any(x in t for x in ("короче", "кратко", "коротко")):
            answer = answer.split("\n\n")[0]
        elif any(x in t for x in ("подробнее", "поподробнее", "объясни подробнее")):
            answer += "\n\nЕсли хочешь разобраться глубже, можно отдельно рассмотреть основные части этой темы и то, как они связаны."
        elif any(x in t for x in ("приведи пример", "пример из жизни", "дай пример")):
            answer += "\n\nМогу также разобрать конкретный пример на практике."
        return jsonify({
            "answer": adapt_answer(answer, memories, model, history),
            "mode": "contextual-knowledge",
            "topic": selected.get("title", ""),
            "context_used": bool(query_with_context != message),
            "build": "1104"
        })

    fallback = "Я пока не нашёл точного ответа в своей базе знаний. Можешь уточнить вопрос или назвать тему чуть подробнее. Я учитываю последние сообщения, но пока не подключён к полноценной языковой нейросети."
    return jsonify({"answer": fallback, "mode": "knowledge-base", "context_used": bool(query_with_context != message), "build": "1103"})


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
    return jsonify({"ok": True, "entries": len(DATA), "build": "1103", "context": True})
