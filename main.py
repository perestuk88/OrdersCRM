from datetime import datetime, timezone, timedelta
from urllib.parse import quote
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import SQLModel, Field, Session, create_engine, select, or_

from mail_import import fetch_order_mails
from ai import analyze_order
from auth import AuthMiddleware, COOKIE_NAME, check_password, make_session

import os

load_dotenv()   # читаем логин и пароль почты из файла .env

# --- Модель: как выглядит один заказ в базе ---
class Order(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    site: str
    customer: str
    phone: str = ""
    items: str
    total: float = 0
    status: str = "new"            # new / in_work / done
    source: str = "manual"         # manual — добавлен руками, email — из почты
    message_id: str | None = Field(default=None, unique=True)  # ID письма, защита от дублей
    raw_text: str = ""             # исходный текст письма
    ai_status: str = ""            # "" — не разбирали, ok — разобрано ИИ, error — ошибка
    urgency: str = ""              # high / normal / low (от ИИ)
    summary: str = ""              # короткое описание заказа (от ИИ)
    reply_draft: str = ""          # черновик ответа клиенту (от ИИ)
    ai_error: str = ""             # текст ошибки, если разбор не удался
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OrderCreate(SQLModel):
    site: str
    customer: str
    phone: str = ""
    items: str
    total: float = 0

class StatusUpdate(SQLModel):
    status: str

STATUSES = {"new": "Новый", "in_work": "В работе", "done": "Выполнен"}
URGENCY = {"high": "🔥 срочно", "normal": "обычный", "low": "не срочно"}
EKB = timezone(timedelta(hours=5))   # время Екатеринбурга для показа

# Адрес базы берём из .env. Нет адреса — работаем как раньше, с файлом orders.db.
# В Docker сюда подставляется PostgreSQL (см. docker-compose.yml).
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///orders.db")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SQLModel.metadata.create_all(engine)

app = FastAPI(title="OrdersCRM")
app.add_middleware(AuthMiddleware)     # без входа — только страница логина
templates = Jinja2Templates(directory="templates")

def to_ekb(dt: datetime) -> str:
    if dt.tzinfo is None:            # SQLite отдаёт время без пояса, а хранили мы UTC
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(EKB).strftime("%d.%m.%Y %H:%M")

def import_from_mail(days: int = 7) -> int:
    """Забирает заказы из почты и сохраняет новые. Возвращает, сколько добавлено."""
    added = 0
    with Session(engine) as s:
        for data in fetch_order_mails(days):
            if data["message_id"]:
                exists = s.exec(select(Order).where(Order.message_id == data["message_id"])).first()
                if exists:
                    continue             # это письмо уже загружали
            received = data.pop("received_at")
            order = Order(**data, source="email")
            if received:
                order.created_at = received.astimezone(timezone.utc)
            s.add(order)
            added += 1
        s.commit()
    return added

def run_ai(order: Order) -> None:
    """Разбирает заказ нейросетью и записывает результат в сам заказ."""
    text = order.raw_text or f"Клиент: {order.customer}\nТелефон: {order.phone}\nЗаказ: {order.items}\nСумма: {order.total}"
    try:
        data = analyze_order(text)
    except Exception as e:
        order.ai_status, order.ai_error = "error", str(e)[:500]
        return
    if data["customer"]:
        order.customer = data["customer"]
    if data["phone"]:
        order.phone = data["phone"]
    if data["items"]:
        order.items = data["items"]
    if data["total"]:
        order.total = data["total"]
    order.urgency, order.summary, order.reply_draft = data["urgency"], data["summary"], data["reply"]
    order.ai_status, order.ai_error = "ok", ""

# ================= ВХОД / ВЫХОД =================

@app.get("/health")
def health():
    """Проверка «сервер жив» — для хостинга и мониторинга."""
    return {"status": "ok"}

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    error = "" if os.getenv("ADMIN_PASSWORD") else "Задай ADMIN_PASSWORD в файле .env"
    return templates.TemplateResponse(request, "login.html", {"error": error})

@app.post("/login")
def login(request: Request, login: str = Form(...), password: str = Form(...)):
    if not check_password(login, password):
        return templates.TemplateResponse(request, "login.html",
                                          {"error": "Неверный логин или пароль"}, status_code=401)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(COOKIE_NAME, make_session(login), httponly=True, samesite="lax",
                        max_age=60 * 60 * 24 * 30)          # помним 30 дней
    return response

@app.get("/logout")
def logout():
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(COOKIE_NAME)
    return response

# ================= ВЕБ-ПАНЕЛЬ =================

@app.get("/", response_class=HTMLResponse)
def panel(request: Request, status: str = "", q: str = "", msg: str = ""):
    with Session(engine) as s:
        query = select(Order).order_by(Order.created_at.desc())
        if status in STATUSES:
            query = query.where(Order.status == status)
        if q:
            like = f"%{q}%"
            query = query.where(or_(Order.customer.like(like), Order.phone.like(like),
                                    Order.site.like(like), Order.items.like(like)))
        orders = s.exec(query).all()
    return templates.TemplateResponse(request, "index.html", {
        "orders": orders, "statuses": STATUSES,
        "current_status": status, "q": q, "msg": msg, "to_ekb": to_ekb, "urgency": URGENCY,
    })

@app.post("/panel/import")
def panel_import():
    try:
        added = import_from_mail()
        msg = f"Загружено новых заказов из почты: {added}"
    except Exception as e:
        msg = f"Ошибка загрузки из почты: {e}"
    return RedirectResponse(f"/?msg={quote(msg)}", status_code=303)

@app.post("/panel/orders/{order_id}/ai")
def panel_ai(order_id: int):
    with Session(engine) as s:
        order = s.get(Order, order_id)
        if not order:
            return RedirectResponse("/?msg=" + quote("Заказ не найден"), status_code=303)
        run_ai(order)
        s.add(order)
        s.commit()
        msg = f"Заказ #{order_id} разобран ИИ" if order.ai_status == "ok" else f"ИИ не смог разобрать заказ #{order_id}: {order.ai_error}"
    return RedirectResponse(f"/?msg={quote(msg)}", status_code=303)

@app.post("/panel/ai-all")
def panel_ai_all():
    done, failed = 0, 0
    with Session(engine) as s:
        orders = s.exec(select(Order).where(Order.ai_status != "ok")).all()
        for order in orders:
            run_ai(order)
            s.add(order)
            s.commit()             # сохраняем после каждого, чтобы не потерять при сбое
            if order.ai_status == "ok":
                done += 1
            else:
                failed += 1
    return RedirectResponse("/?msg=" + quote(f"ИИ разобрал заказов: {done}, ошибок: {failed}"), status_code=303)

@app.post("/panel/orders")
def panel_create(site: str = Form(...), customer: str = Form(...), phone: str = Form(""),
                 items: str = Form(...), total: float = Form(0)):
    with Session(engine) as s:
        s.add(Order(site=site, customer=customer, phone=phone, items=items, total=total))
        s.commit()
    return RedirectResponse("/", status_code=303)

@app.post("/panel/orders/{order_id}/status")
def panel_status(order_id: int, status: str = Form(...)):
    with Session(engine) as s:
        order = s.get(Order, order_id)
        if order and status in STATUSES:
            order.status = status
            s.add(order)
            s.commit()
    return RedirectResponse("/", status_code=303)

@app.post("/panel/orders/{order_id}/delete")
def panel_delete(order_id: int):
    with Session(engine) as s:
        order = s.get(Order, order_id)
        if order:
            s.delete(order)
            s.commit()
    return RedirectResponse("/", status_code=303)

# ================= API (для ботов и интеграций) =================

@app.post("/orders/{order_id}/ai")
def api_ai(order_id: int):
    with Session(engine) as s:
        order = s.get(Order, order_id)
        if not order:
            raise HTTPException(404, "Заказ не найден")
        run_ai(order)
        s.add(order)
        s.commit()
        s.refresh(order)
        return order

@app.post("/orders/import")
def api_import(days: int = 7):
    return {"added": import_from_mail(days)}

@app.post("/orders")
def create_order(data: OrderCreate):
    order = Order(**data.model_dump())
    with Session(engine) as s:
        s.add(order)
        s.commit()
        s.refresh(order)
        return order

@app.get("/orders")
def list_orders(status: str | None = None):
    with Session(engine) as s:
        query = select(Order).order_by(Order.created_at.desc())
        if status:
            query = query.where(Order.status == status)
        return s.exec(query).all()

@app.get("/orders/{order_id}")
def get_order(order_id: int):
    with Session(engine) as s:
        order = s.get(Order, order_id)
        if not order:
            raise HTTPException(404, "Заказ не найден")
        return order

@app.patch("/orders/{order_id}/status")
def change_status(order_id: int, data: StatusUpdate):
    if data.status not in STATUSES:
        raise HTTPException(400, f"Статус должен быть одним из: {', '.join(STATUSES)}")
    with Session(engine) as s:
        order = s.get(Order, order_id)
        if not order:
            raise HTTPException(404, "Заказ не найден")
        order.status = data.status
        s.add(order)
        s.commit()
        s.refresh(order)
        return order

@app.delete("/orders/{order_id}")
def delete_order(order_id: int):
    with Session(engine) as s:
        order = s.get(Order, order_id)
        if not order:
            raise HTTPException(404, "Заказ не найден")
        s.delete(order)
        s.commit()
        return {"deleted": order_id}
