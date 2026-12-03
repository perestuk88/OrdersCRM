from datetime import datetime, timezone, timedelta
from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import SQLModel, Field, Session, create_engine, select, or_

# --- Модель: как выглядит один заказ в базе ---
class Order(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    site: str
    customer: str
    phone: str = ""
    items: str
    total: float = 0
    status: str = "new"            # new / in_work / done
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
EKB = timezone(timedelta(hours=5))   # время Екатеринбурга для показа

engine = create_engine("sqlite:///orders.db")
SQLModel.metadata.create_all(engine)

app = FastAPI(title="OrdersCRM")
templates = Jinja2Templates(directory="templates")

def to_ekb(dt: datetime) -> str:
    if dt.tzinfo is None:            # SQLite отдаёт время без пояса, а хранили мы UTC
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(EKB).strftime("%d.%m.%Y %H:%M")

# ================= ВЕБ-ПАНЕЛЬ =================

@app.get("/", response_class=HTMLResponse)
def panel(request: Request, status: str = "", q: str = ""):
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
        "current_status": status, "q": q, "to_ekb": to_ekb,
    })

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