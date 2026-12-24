"""Smoke tests for the Baza Learning B 0.2 integration."""
import os, tempfile, json

os.environ.pop("DATABASE_URL", None)
os.environ.pop("RENDER", None)
os.environ["BAZA_SQLITE"] = tempfile.mktemp(suffix=".sqlite3")
os.environ["BAZA_ADMIN_TOKEN"] = "test-admin-token"

import app as baza

def run():
    client = baza.app.test_client()
    assert client.get("/learn").status_code == 200
    lab = client.get("/learn/client")
    assert lab.status_code == 200 and b"BAZA LAB" in lab.data
    assert client.get("/api/learn/v2/status").status_code == 401
    headers = {"X-Admin-Token": os.environ["BAZA_ADMIN_TOKEN"]}
    assert client.get("/api/learn/v2/status", headers=headers).status_code == 200

    payload = {"question": "Что такое тестовый датасет?", "answer": "Это набор проверенных примеров для обучения.", "category": "тест"}
    response = client.post("/api/learn/v2/examples", headers=headers, json=payload)
    assert response.status_code == 200 and response.json["added"]

    categories = client.get("/api/learn/v2/categories", headers=headers)
    assert categories.status_code == 200 and any(x["name"] == "тест" for x in categories.json)
    filtered = client.get("/api/learn/v2/examples?category=тест", headers=headers)
    assert filtered.status_code == 200 and len(filtered.json) == 1
    quality = client.get("/api/learn/v2/quality", headers=headers)
    assert quality.status_code == 200 and quality.json["ready"] is False

    trained = client.post("/api/learn/v2/train", headers=headers)
    assert trained.status_code == 200
    chat = client.post("/api/chat", json={"message": payload["question"], "model": "baza-1201"})
    assert chat.status_code == 200
    assert chat.json["answer"] == payload["answer"]

    feedback = client.post("/api/learn/feedback", json={
        "query": "Как проверить обратную связь?", "answer": "Сохранённый пример.",
        "rating": 1, "concepts": []
    })
    assert feedback.status_code == 200 and feedback.json["ok"]
    print("Baza Learning B 0.2 integration: OK")

if __name__ == "__main__":
    run()
