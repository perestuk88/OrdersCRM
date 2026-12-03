# 📦 OrdersCRM

[![tests](https://github.com/perestuk88/OrdersCRM/actions/workflows/tests.yml/badge.svg)](https://github.com/perestuk88/OrdersCRM/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.13-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-336791)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED)

Мини-CRM для заказов с сайтов: сама забирает заказы из почты, разбирает их нейросетью
и готовит вежливый черновик ответа клиенту.

![Панель заказов](docs/screenshots/panel.png)

## Зачем

Сайты (например, на UralCMS) присылают заказы письмами: неудобный формат, технический мусор,
тестовые заявки вперемешку с настоящими. OrdersCRM собирает их в одну таблицу со статусами,
а ИИ приводит каждый заказ в порядок.

## Возможности

- 📥 **Импорт из почты (IMAP)** — только чтение, письма не помечаются прочитанными; дубли отсекаются по `Message-ID`.
- 🤖 **ИИ-разбор заказа** — имя, телефон, чистый список товаров, сумма, срочность и короткое описание.
- ✉️ **Черновик ответа клиенту** — готовый вежливый текст, копируется одной кнопкой.
- 🗂 **Статусы и поиск** — Новый / В работе / Выполнен, поиск по клиенту, телефону, сайту, товарам.
- 🔐 **Вход по паролю** — подписанная cookie-сессия; для API — ключ в заголовке `X-API-Key`.
- 🔌 **REST API** с автодокументацией Swagger на `/docs`.
- 🛡 **Устойчивость** — запасные бесплатные модели и повтор при перегрузке (HTTP 429), ошибка ИИ не ломает заказ.
- ✅ **23 автотеста** и GitHub Actions на каждый пуш.

![Черновик ответа клиенту](docs/screenshots/reply.png)

## Стек

| Что | Чем |
|---|---|
| Бэкенд | Python 3.13, FastAPI, Uvicorn |
| База | PostgreSQL 17 (SQLModel / SQLAlchemy), SQLite для локальной разработки |
| Веб-панель | Jinja2, HTML/CSS без фреймворков |
| ИИ | OpenRouter (OpenAI-совместимый API), бесплатные модели Gemma / Nemotron |
| Почта | imaplib, email |
| Инфраструктура | Docker, Docker Compose, GitHub Actions |
| Тесты | pytest, FastAPI TestClient, подмена внешних сервисов |

## Как устроено

```mermaid
flowchart LR
    M[📧 Почта IMAP] --> I[mail_import.py<br/>разбор письма]
    I --> DB[(PostgreSQL)]
    DB --> P[Веб-панель<br/>FastAPI + Jinja2]
    P -- 🤖 Разобрать --> AI[ai.py<br/>OpenRouter]
    AI --> DB
    API[REST API /orders] --> DB
```

| Файл | Что делает |
|---|---|
| `main.py` | модель заказа, веб-панель и REST API |
| `mail_import.py` | забирает письма и вытаскивает из них поля заказа |
| `ai.py` | промпт, запрос к нейросети, проверка JSON-ответа |
| `auth.py` | вход по паролю и проверка ключа API |
| `tests/` | автотесты (почта и нейросеть подменяются) |

## Быстрый старт (Docker)

```bash
git clone https://github.com/perestuk88/OrdersCRM.git
cd OrdersCRM
cp .env.example .env      # впиши почту, ключ OpenRouter и пароль админа
docker compose up --build
```

Открой http://127.0.0.1:8000 и войди с `ADMIN_LOGIN` / `ADMIN_PASSWORD` из `.env`.

![Вход](docs/screenshots/login.png)

## Без Docker (для разработки)

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn main:app --reload       # без DATABASE_URL используется SQLite-файл orders.db
pytest -v
```

## Настройки (`.env`)

| Переменная | Зачем |
|---|---|
| `EMAIL_LOGIN`, `EMAIL_PASSWORD`, `IMAP_SERVER` | почта с заказами (для Gmail — пароль приложения) |
| `AI_API_KEY`, `AI_MODEL` | ключ и модель [OpenRouter](https://openrouter.ai) |
| `ADMIN_LOGIN`, `ADMIN_PASSWORD` | вход в панель |
| `SECRET_KEY` | подпись cookie-сессии |
| `API_TOKEN` | ключ для API в заголовке `X-API-Key` (необязательно) |
| `DATABASE_URL` | адрес базы; в Docker подставляется автоматически |

## API

| Метод | Путь | Что делает |
|---|---|---|
| `GET` | `/orders?status=new` | список заказов |
| `POST` | `/orders` | создать заказ |
| `GET` | `/orders/{id}` | один заказ |
| `PATCH` | `/orders/{id}/status` | сменить статус |
| `DELETE` | `/orders/{id}` | удалить |
| `POST` | `/orders/import` | забрать новые заказы из почты |
| `POST` | `/orders/{id}/ai` | разобрать заказ нейросетью |
| `GET` | `/health` | проверка «сервер жив» |

```bash
curl -H "X-API-Key: $API_TOKEN" http://127.0.0.1:8000/orders
```

## Планы

- [ ] Деплой на сервер
- [ ] Автоимпорт почты по расписанию
- [ ] Уведомления о новых заказах в Telegram / MAX (см. [MaxOrders Bot](https://github.com/perestuk88/maxorders-bot))

## Лицензия

MIT
