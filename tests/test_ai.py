# Тесты ИИ-разбора. Настоящую нейросеть не вызываем — подменяем её ответ.
import json

import ai
import main

GOOD = {"customer": "Анна", "phone": "+7 900", "items": ["Пицца — 1", "Кола — 2"],
        "total": 1285, "urgency": "high", "summary": "Пицца и кола", "reply": "Спасибо за заказ!"}


class FakeResponse:
    def __init__(self, status=200, content=""):
        self.status_code = status
        self.text = content
        self._content = content

    def json(self):
        return {"choices": [{"message": {"content": self._content}}]}


def test_analyze_order_parses_json_in_code_block(monkeypatch):
    monkeypatch.setattr(ai.httpx, "post", lambda *a, **k: FakeResponse(200, "```json\n" + json.dumps(GOOD) + "\n```"))
    data = ai.analyze_order("текст письма")
    assert data["items"] == "Пицца — 1; Кола — 2"
    assert data["urgency"] == "high"
    assert data["total"] == 1285


def test_analyze_order_fixes_bad_urgency(monkeypatch):
    bad = {**GOOD, "urgency": "СРОЧНО!!!", "total": "не знаю"}
    monkeypatch.setattr(ai.httpx, "post", lambda *a, **k: FakeResponse(200, json.dumps(bad)))
    data = ai.analyze_order("текст")
    assert data["urgency"] == "normal" and data["total"] == 0


def test_rate_limit_retries_then_gives_up(monkeypatch):
    calls = []
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)
    monkeypatch.setattr(ai.httpx, "post", lambda *a, **k: calls.append(1) or FakeResponse(429, "busy"))
    try:
        ai.analyze_order("текст")
        assert False, "должна быть ошибка"
    except RuntimeError as e:
        assert "перегружены" in str(e)
    assert len(calls) == 3


def test_ai_button_updates_order(monkeypatch, api, admin):
    monkeypatch.setattr(main, "analyze_order", lambda text: {**GOOD, "items": "Пицца — 1; Кола — 2"})
    oid = api.post("/orders", json={"site": "s.ru", "customer": "213", "items": "UID: 1"}).json()["id"]
    admin.post(f"/panel/orders/{oid}/ai")
    order = api.get(f"/orders/{oid}").json()
    assert order["customer"] == "Анна"
    assert order["ai_status"] == "ok"
    assert order["reply_draft"] == "Спасибо за заказ!"


def test_ai_error_is_saved_not_crashed(monkeypatch, api, admin):
    def boom(text):
        raise RuntimeError("нейросеть недоступна")
    monkeypatch.setattr(main, "analyze_order", boom)
    oid = api.post("/orders", json={"site": "s.ru", "customer": "x", "items": "y"}).json()["id"]
    admin.post("/panel/ai-all")
    order = api.get(f"/orders/{oid}").json()
    assert order["ai_status"] == "error" and "недоступна" in order["ai_error"]
