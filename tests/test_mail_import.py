# Тесты разбора писем с заказами (без настоящей почты).
from email.message import EmailMessage

import main
from mail_import import find_site, find_total, parse_order_mail

BODY = """Заказ №123
Пицца "Пепперони" — 1 шт.
Кола — 2 шт.
Итого к оплате: 1 285 руб.
Имя: Анна
Телефон: +7 (900) 111-22-33
Статистика посещений
мусор, который надо отрезать"""


def make_mail(subject="На сайте shop.ru оформлен новый заказ", msg_id="<1@test>"):
    m = EmailMessage()
    m["Subject"] = subject
    m["From"] = "robot@shop.ru"
    m["Date"] = "Wed, 02 Dec 2026 09:38:00 +0500"
    m["Message-ID"] = msg_id
    m.set_content(BODY)
    return m


def test_parse_order_mail():
    data = parse_order_mail(make_mail())
    assert data["site"] == "shop.ru"
    assert data["customer"] == "Анна"
    assert data["phone"] == "+7 (900) 111-22-33"
    assert data["total"] == 1285
    assert "Кола" in data["items"]
    assert "мусор" not in data["raw_text"]


def test_not_an_order_mail():
    assert parse_order_mail(make_mail(subject="Привет, как дела?")) is None


def test_find_site_from_sender():
    assert find_site("Без домена в теме", "Магазин <info@www.example.ru>") == "example.ru"


def test_find_total_without_total():
    assert find_total("Просто текст") == 0


def test_import_skips_duplicates(monkeypatch, session):
    mails = [parse_order_mail(make_mail(msg_id="<a@t>")), parse_order_mail(make_mail(msg_id="<b@t>"))]
    monkeypatch.setattr(main, "fetch_order_mails", lambda days: [dict(m) for m in mails])
    assert main.import_from_mail() == 2
    assert main.import_from_mail() == 0          # повторно те же письма не добавляются
