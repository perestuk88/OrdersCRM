# mail_import.py — забираем письма о заказах из почты и складываем в базу.
# Письма только читаем (BODY.PEEK) и НЕ помечаем прочитанными,
# чтобы не мешать боту MaxOrders, который смотрит на тот же ящик.
import email
import html
import imaplib
import os
import re
from datetime import datetime, timedelta
from email.header import decode_header
from email.utils import getaddresses, parsedate_to_datetime

ORDER_SUBJECT = "оформлен новый заказ"     # так UralCMS подписывает письма о заказах
CUT_FROM = "Статистика посещений"          # всё ниже этой строки — мусор
IMAP_TIMEOUT = 30


# ---------- Разбор письма ----------

def decode_text(value):
    """Расшифровывает заголовок письма (тема, отправитель)."""
    if value is None:
        return ""
    result = ""
    for text, charset in decode_header(value):
        if isinstance(text, bytes):
            result += text.decode(charset or "utf-8", errors="replace")
        else:
            result += text
    return result


def html_to_text(raw_html):
    """HTML письма → обычный текст по строкам."""
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>", "\n", raw_html)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def get_body(msg):
    """Текст письма: берём HTML-версию, если есть, иначе обычный текст."""
    plain, rich = None, None
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        content = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if part.get_content_type() == "text/plain" and plain is None:
            plain = content
        elif part.get_content_type() == "text/html" and rich is None:
            rich = content
    text = html_to_text(rich) if rich else (plain or "")
    if CUT_FROM in text:
        text = text.split(CUT_FROM)[0]
    return text.strip().rstrip("-").strip()


def find_site(subject, from_header):
    """Домен сайта: сначала из темы «На сайте site.ru оформлен…», потом из адреса отправителя."""
    found = re.search(r"на\s+сайте\s+(\S+)\s+оформлен", subject or "", re.IGNORECASE)
    if found:
        site = found.group(1)
    else:
        addrs = [a for _n, a in getaddresses([from_header or ""]) if "@" in a]
        site = addrs[0].rsplit("@", 1)[1] if addrs else "неизвестно"
    site = re.sub(r"^https?://", "", site.lower()).strip("/")
    return site[4:] if site.startswith("www.") else site


def find_value(body, *labels):
    """Значение из строки вида «Подпись: значение» по первой подходящей подписи."""
    for line in body.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        if any(label in key.lower() for label in labels):
            return value.strip()
    return ""


def find_total(body):
    """Сумма из строки «Итого…: 1 500 р.» → 1500.0"""
    for line in body.splitlines():
        if line.lower().startswith("итого") and ":" in line:
            digits = re.sub(r"[^\d.,]", "", line.split(":", 1)[1]).replace(",", ".")
            try:
                return float(digits.strip("."))
            except ValueError:
                return 0.0
    return 0.0


def find_items(body):
    """Что заказали: строки между «Заказ №…» и «Итого». Если не нашли — пусто."""
    lines, inside = [], False
    for line in body.splitlines():
        if line.startswith("Заказ №"):
            inside = True
            continue
        if line.lower().startswith("итого"):
            break
        if inside and line.strip():
            lines.append(line.strip())
    return "; ".join(lines)


def parse_order_mail(msg):
    """Письмо → словарь с полями заказа. None, если это не письмо о заказе."""
    subject = decode_text(msg.get("Subject"))
    if ORDER_SUBJECT not in subject.lower():
        return None
    body = get_body(msg)
    try:
        received = parsedate_to_datetime(msg.get("Date"))
    except (TypeError, ValueError):
        received = None
    return {
        "message_id": (msg.get("Message-ID") or "").strip() or None,
        "site": find_site(subject, decode_text(msg.get("From"))),
        "customer": find_value(body, "имя", "фио", "заказчик") or "Не указано",
        "phone": find_value(body, "телефон"),
        "items": find_items(body) or "См. текст письма",
        "total": find_total(body),
        "raw_text": body,
        "received_at": received,
    }


# ---------- Работа с почтой ----------

def fetch_order_mails(days=7):
    """Забирает письма о заказах за последние N дней. Возвращает список словарей."""
    login = os.getenv("EMAIL_LOGIN")
    password = os.getenv("EMAIL_PASSWORD")
    server = os.getenv("IMAP_SERVER", "imap.gmail.com")
    if not login or not password:
        raise RuntimeError("Не заданы EMAIL_LOGIN и EMAIL_PASSWORD в файле .env")

    mail = imaplib.IMAP4_SSL(server, timeout=IMAP_TIMEOUT)
    try:
        mail.login(login, password)
        mail.select("INBOX", readonly=True)       # readonly — точно ничего не меняем
        since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
        _status, data = mail.search(None, f'(SINCE "{since}")')
        result = []
        for msg_id in (data[0].split() if data and data[0] else []):
            _status, msg_data = mail.fetch(msg_id, "(BODY.PEEK[])")
            msg = email.message_from_bytes(msg_data[0][1])
            order = parse_order_mail(msg)
            if order:
                result.append(order)
        return result
    finally:
        try:
            mail.logout()
        except Exception:
            pass
