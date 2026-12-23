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


def chat_legacy():
    body = request.get_json(silent=True) or {}
    message = str(body.get("message", "")).strip()[:1000]
    memories = body.get("memory", [])
    if not isinstance(memories, list):
        memories = []
    memories = [str(x)[:180] for x in memories[:20]]
    history = clean_history(body.get("history", []))
    model = str(body.get("model", "auto"))
    previous_answer = next((x["text"] for x in reversed(history[:-1]) if x["role"] == "assistant"), "")
    repeated = repeated_greeting(message, history)
    if repeated:
        return jsonify({"answer": repeated, "mode": "repeat-detection", "build": "1104"})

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
    return jsonify({"answer": fallback, "mode": "knowledge-base", "context_used": bool(query_with_context != message), "build": "1104"})



# ---------------- Baza 1.0 / 1200 engines ----------------
import html as html_lib

SYNONYMS = {
    "сайт": ["вебсайт", "страница", "вебстраница", "веб"],
    "компьютер": ["пк", "комп", "ноутбук", "машина"],
    "оперативная": ["озу", "оперативка", "ram"],
    "телефон": ["смартфон", "мобильник", "мобила"],
    "картинка": ["изображение", "рисунок", "иллюстрация", "арт"],
    "создать": ["сделать", "разработать", "сгенерировать", "построить"],
    "объяснить": ["рассказать", "пояснить", "разобрать"],
    "программа": ["приложение", "софт", "скрипт"],
}
WORD_TO_ROOT = {alias: root for root, aliases in SYNONYMS.items() for alias in aliases}


def expand_words(text):
    words = norm(text).split()
    expanded = set(words)
    for word in words:
        if word in WORD_TO_ROOT:
            expanded.add(WORD_TO_ROOT[word])
        for root, aliases in SYNONYMS.items():
            if word == root or word in aliases:
                expanded.update([root] + aliases)
    return expanded


def connected_rank(message, entry):
    query_words = expand_words(message)
    best = rank(message, entry)
    for trigger in entry.get("triggers", []):
        trigger_words = expand_words(trigger)
        useful = {w for w in trigger_words if len(w) > 2}
        if useful:
            overlap = len(query_words & useful) / len(useful)
            best = max(best, overlap * 7.5)
    return best


def make_svg(prompt):
    p = prompt.lower()
    title = html_lib.escape(prompt[:70] or "Baza AI artwork")
    if any(w in p for w in ("космос", "space", "галактик", "звезд")):
        bg, accent = "#10152e", "#a9b8ff"
        shapes = ''.join(
            f'<circle cx="{(i*83+37)%760}" cy="{(i*47+29)%430}" r="{2+(i%4)}" fill="#fff" opacity="{0.45+(i%5)*0.1}"/>'
            for i in range(38)
        ) + '<circle cx="570" cy="210" r="95" fill="#7d69d8" opacity=".8"/><circle cx="535" cy="180" r="95" fill="#10152e"/><ellipse cx="570" cy="230" rx="170" ry="38" fill="none" stroke="#a9b8ff" stroke-width="9" opacity=".7" transform="rotate(-18 570 230)"/>'
    elif any(w in p for w in ("море", "океан", "пляж", "закат")):
        bg, accent = "#ffb36b", "#147d91"
        shapes = '<circle cx="600" cy="145" r="65" fill="#fff0b0"/><path d="M0 245 Q180 205 360 245 T760 245 V450 H0Z" fill="#147d91"/><path d="M0 310 Q180 270 360 310 T760 310 V450 H0Z" fill="#07596f"/><path d="M0 365 Q180 330 360 365 T760 365 V450 H0Z" fill="#063e58"/>'
    elif any(w in p for w in ("лес", "природ", "горы", "гора")):
        bg, accent = "#b9e2d0", "#245b51"
        shapes = '<circle cx="610" cy="100" r="48" fill="#fff2b0"/><path d="M0 330 L180 95 350 330Z" fill="#6c9889"/><path d="M220 340 L470 70 730 340Z" fill="#416f65"/><path d="M400 330 L600 145 790 330Z" fill="#2c5d53"/><path d="M0 330 Q180 270 370 345 T760 320 V450 H0Z" fill="#245b51"/>'
    else:
        bg, accent = "#f0eaff", "#6953c7"
        shapes = '<circle cx="580" cy="180" r="115" fill="#c6b8ff"/><circle cx="580" cy="180" r="75" fill="#8d78e8"/><rect x="110" y="115" width="170" height="170" rx="34" fill="#fff" opacity=".9" transform="rotate(-12 195 200)"/><path d="M145 235 L195 145 245 235Z" fill="#9d8ae9"/><circle cx="390" cy="300" r="58" fill="#f3a8c8"/>'
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="760" height="450" viewBox="0 0 760 450">
<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="{bg}"/><stop offset="1" stop-color="{accent}"/></linearGradient></defs>
<rect width="760" height="450" rx="28" fill="url(#bg)"/>{shapes}
<text x="34" y="405" fill="{('#ffffff' if 'космос' in p else '#23313a')}" font-family="Arial,sans-serif" font-size="17" opacity=".82">{title}</text></svg>'''
    return svg


def make_code(prompt):
    p = prompt.lower()
    if any(w in p for w in ("html", "сайт", "страниц", "веб")):
        code = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Мой проект</title>
  <style>
    *{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;
    font:16px Arial;background:#f4f5f8;color:#202124}
    main{max-width:560px;padding:32px;border-radius:20px;background:white;
    box-shadow:0 12px 40px #18204418}button{padding:12px 18px;border:0;border-radius:10px;
    background:#222;color:white;cursor:pointer}
  </style>
</head>
<body><main><h1>Мой первый сайт</h1><p>Это стартовая страница проекта.</p>
<button id="action">Нажми меня</button></main>
<script>document.querySelector('#action').onclick=()=>alert('Работает!');</script></body>
</html>"""
        lang = "html"
    elif "python" in p or "питон" in p:
        code = """def main():
    name = input("Как тебя зовут? ").strip()
    if not name:
        name = "друг"
    print(f"Привет, {name}! Программа работает.")


if __name__ == "__main__":
    main()
"""
        lang = "python"
    else:
        code = """// Стартовый JavaScript
function main() {
  const message = "Привет! Проект запущен.";
  console.log(message);
}

main();
"""
        lang = "javascript"
    return {"type": "code", "language": lang, "content": code, "filename": "index." + {"html":"html","python":"py","javascript":"js"}[lang]}


def goal_plan(prompt):
    p = prompt.strip()
    steps = [
        "Уточнить конечный результат и ограничения.",
        "Разбить задачу на небольшие проверяемые этапы.",
        "Выполнить первый этап и проверить результат.",
        "Исправить проблемы, затем перейти к следующему этапу.",
        "Проверить итог по исходной цели."
    ]
    if any(w in p.lower() for w in ("сайт", "веб", "html", "приложен")):
        steps = ["Определить страницы и основные функции.", "Собрать структуру интерфейса.", "Реализовать логику и сохранение данных.", "Проверить мобильную версию и ошибки.", "Опубликовать проект и проверить доступность."]
    return "Я понял цель: **" + p[:180] + "**\\n\\nПредлагаю такой план:\\n" + "\\n".join(f"{i+1}. {step}" for i, step in enumerate(steps)) + "\\n\\nНачнём с первого проверяемого этапа. Если есть конкретные ограничения, добавь их в чат."



# ---------------- Baza 1.0 / 1201 Native Reasoning ----------------
STOP_WORDS = set("а без бы в во вы где да для до если есть же за и из или как когда кто ли мне мы на над не нет ни но о об он она они оно от по под при про с со так там то ты у уже что чтобы я хочу можно нужно".split())

def meaningful_tokens(text):
    return [w for w in norm(text).split() if len(w) > 2 and w not in STOP_WORDS]

def retrieve_concepts(message, limit=5):
    q = set(meaningful_tokens(message))
    scored = []
    for entry in DATA:
        title = set(meaningful_tokens(entry.get("title", "")))
        triggers = set()
        exact = 0
        for trigger in entry.get("triggers", []):
            t = norm(trigger)
            if t and t in norm(message): exact = max(exact, 1)
            triggers.update(meaningful_tokens(trigger))
        overlap = len(q & (title | triggers))
        score = max(connected_rank(message, entry), rank(message, entry), overlap * 2.0 + exact * 4)
        if score >= 2.2: scored.append((score, entry))
    scored.sort(key=lambda x:x[0], reverse=True)
    out, seen = [], set()
    for score, entry in scored:
        title = entry.get("title", "")
        if title not in seen:
            out.append((score, entry)); seen.add(title)
        if len(out) >= limit: break
    return out

def text_sentences(text):
    return [x.strip(" -*") for x in re.split(r"(?<=[.!?])\s+|\n+", text) if len(x.strip()) > 18]

def compose_reasoned_answer(message, history, memories):
    query = contextual_query(message, history)
    hits = retrieve_concepts(query, 5)
    if not hits: return None, []
    primary = hits[0][1]
    if len(hits) == 1:
        previous = next((x["text"] for x in reversed(history[:-1]) if x["role"]=="assistant"), "")
        choices = [x for x in primary.get("answers",[]) if x.strip()!=previous.strip()]
        answer = random.choice(choices or primary.get("answers", [""]))
        return adapt_answer(answer, memories, "baza-1201", history), [primary.get("title","")]
    compare = any(x in norm(message) for x in ("сравни","разница между","чем отличается","отличие"))
    if compare:
        blocks=[]
        for _, entry in hits[:2]:
            raw=random.choice(entry.get("answers",[""]))
            parts=text_sentences(raw)
            blocks.append("**"+entry.get("title","Тема")+"**\n"+(" ".join(parts[:2]) if parts else raw))
        answer="\n\n".join(blocks)+"\n\n**Вывод:** это связанные, но разные понятия. Выбор зависит от конкретной задачи; имеющихся сведений недостаточно, чтобы объявить одно универсально лучшим."
    else:
        blocks=[]
        for _, entry in hits[:3]:
            raw=random.choice(entry.get("answers",[""]))
            parts=text_sentences(raw)
            fact=" ".join(parts[:3]) if parts else raw.strip()
            if fact: blocks.append("**"+entry.get("title","Тема")+":** "+fact)
        answer="\n\n".join(blocks)
        t=norm(message)
        if any(x in t for x in ("по шагам","пошагово","инструкция","как создать","как сделать")):
            answer+="\n\n**Порядок работы:**\n1. Определи нужный результат.\n2. Подготовь компоненты, описанные выше.\n3. Собери решение по этапам.\n4. Проверь каждый этап отдельно."
        else:
            answer+="\n\nЯ объединил сведения из нескольких связанных тем. Если вопрос требует точных деталей, которых нет в локальной базе, я не буду их додумывать."
    return adapt_answer(answer, memories, "baza-1201", history), [e.get("title","") for _,e in hits[:3]]

def reasoning_fallback(message):
    if len(meaningful_tokens(message))>=2:
        return "Я разобрал запрос на ключевые понятия, но в локальной базе пока нет достаточных фактов для уверенного ответа. Уточни контекст или добавь нужные сведения — я не буду выдумывать факты."
    return "Пока не хватает контекста. Опиши задачу подробнее: что уже есть и какой результат нужен?"


@app.post("/api/chat")
def chat():
    body=request.get_json(silent=True) or {}
    message=str(body.get("message","")).strip()[:1000]
    memories=body.get("memory",[])
    if not isinstance(memories,list): memories=[]
    memories=[str(x)[:180] for x in memories[:20]]
    history=clean_history(body.get("history",[]))
    model=str(body.get("model","baza-1201"))
    if model=="baza-1104": return chat_legacy()
    if not message: return jsonify({"answer":"Напиши вопрос или опиши задачу.","mode":"reasoning","build":"1201"})
    repeated=repeated_greeting(message,history)
    if repeated: return jsonify({"answer":repeated,"mode":"reasoning","build":"1201"})
    low=message.lower()
    if any(x in low for x in ("нарисуй","создай картинку","сделай картинку","изобрази","сгенерируй изображение","сделай изображение")):
        return jsonify({"answer":"Подготовил SVG по шаблонному визуальному движку. Это не нейросеть генерации изображений.","artifact":{"type":"svg","content":make_svg(message),"filename":"baza-art.svg"},"mode":"visual-engine","build":"1201"})
    if any(x in low for x in ("напиши код","создай код","сделай сайт","напиши программу","сгенерируй html","создай html","напиши html","напиши python","сделай приложение")):
        return jsonify({"answer":"Подготовил стартовый шаблон кода. Сложные требования можно уточнять и дорабатывать по этапам.","artifact":make_code(message),"mode":"code-engine","build":"1201"})
    if any(x in low for x in ("помоги достичь","хочу создать","хочу сделать","моя цель","план разработки","составь план","помоги спланировать")):
        return jsonify({"answer":goal_plan(message),"mode":"goal-engine","build":"1201"})
    answer, concepts=compose_reasoned_answer(message,history,memories)
    if answer:
        return jsonify({"answer":answer,"mode":"native-reasoning","concepts":concepts,"context_used":contextual_query(message,history)!=message,"build":"1201"})
    return jsonify({"answer":reasoning_fallback(message),"mode":"reasoning-fallback","build":"1201"})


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
    return jsonify({"ok": True, "entries": len(DATA), "build": "1201", "context": True, "reasoning": True})


# ---------------- Baza Learning Machine / Phase B 0.1 ----------------
# Local online-learning layer: feedback updates token weights used by retrieval.
# On Render Free the local SQLite file is ephemeral unless BAZA_LEARNING_DB
# points to a persistent mounted disk or external database.
import os, sqlite3, time

LEARNING_DB = os.environ.get("BAZA_LEARNING_DB", "/tmp/baza_learning.sqlite3")

def learning_db():
    conn = sqlite3.connect(LEARNING_DB, timeout=10)
    conn.execute("""CREATE TABLE IF NOT EXISTS token_weights (
        token TEXT PRIMARY KEY, weight REAL NOT NULL DEFAULT 0,
        positive INTEGER NOT NULL DEFAULT 0, negative INTEGER NOT NULL DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL,
        concepts TEXT NOT NULL, rating INTEGER NOT NULL, created REAL NOT NULL
    )""")
    conn.commit()
    return conn

def learning_tokens(text):
    return [w for w in meaningful_tokens(text) if len(w) > 2][:40]

def learning_adjustment(text):
    tokens = learning_tokens(text)
    if not tokens:
        return 0.0
    conn = learning_db()
    try:
        rows = conn.execute(
            "SELECT token, weight FROM token_weights WHERE token IN (%s)" %
            ",".join("?" for _ in tokens), tokens
        ).fetchall()
        weights = {token: weight for token, weight in rows}
        return sum(weights.get(token, 0.0) for token in tokens) / max(1, len(tokens))
    finally:
        conn.close()

_original_retrieve_concepts = retrieve_concepts
def retrieve_concepts(message, limit=5):
    hits = _original_retrieve_concepts(message, limit=limit)
    adjustment = learning_adjustment(message)
    if not adjustment or not hits:
        return hits
    return sorted(
        [(score + adjustment, entry) for score, entry in hits],
        key=lambda item: item[0], reverse=True
    )

@app.post("/api/learn/feedback")
def learn_feedback():
    body = request.get_json(silent=True) or {}
    query = str(body.get("query", "")).strip()[:1000]
    rating = body.get("rating")
    concepts = body.get("concepts", [])
    if not query or rating not in (-1, 1):
        return jsonify({"ok": False, "error": "query and rating (-1 or 1) required"}), 400
    if not isinstance(concepts, list):
        concepts = []
    conn = learning_db()
    try:
        conn.execute(
            "INSERT INTO feedback(query, concepts, rating, created) VALUES(?,?,?,?)",
            (query, json.dumps([str(x)[:100] for x in concepts[:8]], ensure_ascii=False), rating, time.time())
        )
        tokens = learning_tokens(query)
        # Small bounded online update; repeated feedback gradually changes ranking.
        for token in tokens:
            row = conn.execute("SELECT weight, positive, negative FROM token_weights WHERE token=?", (token,)).fetchone()
            old, pos, neg = row if row else (0.0, 0, 0)
            delta = 0.12 if rating > 0 else -0.16
            new = max(-2.0, min(2.0, old + delta))
            conn.execute(
                """INSERT INTO token_weights(token,weight,positive,negative) VALUES(?,?,?,?)
                   ON CONFLICT(token) DO UPDATE SET weight=excluded.weight,
                   positive=excluded.positive, negative=excluded.negative""",
                (token, new, pos + (1 if rating > 0 else 0), neg + (1 if rating < 0 else 0))
            )
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        learned = conn.execute("SELECT COUNT(*) FROM token_weights").fetchone()[0]
        return jsonify({"ok": True, "feedback_count": total, "learned_tokens": learned,
                        "message": "Обратная связь учтена: веса поиска обновлены."})
    finally:
        conn.close()

@app.get("/api/learn/status")
def learning_status():
    conn = learning_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        learned = conn.execute("SELECT COUNT(*) FROM token_weights").fetchone()[0]
        positive = conn.execute("SELECT COALESCE(SUM(positive),0) FROM token_weights").fetchone()[0]
        negative = conn.execute("SELECT COALESCE(SUM(negative),0) FROM token_weights").fetchone()[0]
        return jsonify({"ok": True, "phase": "B 0.1", "feedback_examples": total,
                        "learned_tokens": learned, "positive_feedback": positive,
                        "negative_feedback": negative, "storage": "local SQLite; ephemeral on Render Free"})
    finally:
        conn.close()
