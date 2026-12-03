# ai.py — разбор заказа нейросетью через OpenRouter (формат OpenAI).
# Сменить провайдера = поменять AI_BASE_URL и AI_MODEL в .env, код тот же.
import json
import os
import re
import time
import httpx

# Запасные бесплатные модели: если первая занята (ошибка 429), OpenRouter сам попробует следующую.
FALLBACK_MODELS = [
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-26b-a4b-it:free",
]

SYSTEM_PROMPT = """Ты помощник менеджера интернет-магазина. Тебе дают текст письма о заказе с сайта.
Верни ТОЛЬКО JSON без пояснений, строго такого вида:
{
  "customer": "имя клиента или пустая строка, если имени нет или это мусор вроде цифр",
  "phone": "телефон как в письме или пустая строка",
  "items": ["товар — количество", "..."],
  "total": число (итоговая сумма в рублях, 0 если не указана),
  "urgency": "high" | "normal" | "low",
  "summary": "одна короткая фраза: что заказали",
  "reply": "вежливый черновик ответа клиенту от имени магазина: поблагодарить, перечислить заказ, сказать, что менеджер скоро свяжется. 2-4 предложения, без выдуманных сроков и цен."
}
Срочность high — если клиент просит срочно, сегодня или к конкретной близкой дате. Технические поля (UID, черточки, «Доставка (asd)») в товары не включай."""


def _extract_json(text):
    """Достаёт JSON из ответа, даже если модель обернула его в ```json ... ```."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("Нейросеть вернула ответ без JSON")
    return json.loads(match.group(0))


def analyze_order(raw_text):
    """Отправляет текст письма нейросети и возвращает словарь с разобранным заказом."""
    api_key = os.getenv("AI_API_KEY")
    if not api_key:
        raise RuntimeError("Не задан AI_API_KEY в файле .env")
    base_url = os.getenv("AI_BASE_URL", "https://openrouter.ai/api/v1")
    model = os.getenv("AI_MODEL", "google/gemma-4-31b-it:free")

    # Своя модель из .env идёт первой, потом запасные (без повторов). OpenRouter принимает до 3 моделей.
    models = [model] + [m for m in FALLBACK_MODELS if m != model]
    models = models[:3]

    response = None
    for attempt in range(3):              # до 3 попыток с паузой, если все модели заняты
        response = httpx.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": models[0],
                "models": models,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": raw_text[:6000]},   # слишком длинные письма обрезаем
                ],
                "temperature": 0.2,   # поменьше фантазии
            },
            timeout=90,
        )
        if response.status_code != 429:
            break
        time.sleep(5 * (attempt + 1))     # ждём 5, потом 10 секунд
    if response.status_code == 429:
        raise RuntimeError("Бесплатные модели сейчас перегружены, попробуй через пару минут")
    if response.status_code != 200:
        raise RuntimeError(f"Ошибка нейросети {response.status_code}: {response.text[:300]}")

    content = response.json()["choices"][0]["message"]["content"]
    data = _extract_json(content)

    items = data.get("items") or []
    if isinstance(items, list):
        items = "; ".join(str(i) for i in items)
    urgency = data.get("urgency") if data.get("urgency") in ("high", "normal", "low") else "normal"
    try:
        total = float(data.get("total") or 0)
    except (TypeError, ValueError):
        total = 0.0
    return {
        "customer": str(data.get("customer") or "").strip(),
        "phone": str(data.get("phone") or "").strip(),
        "items": str(items).strip(),
        "total": total,
        "urgency": urgency,
        "summary": str(data.get("summary") or "").strip(),
        "reply": str(data.get("reply") or "").strip(),
    }
