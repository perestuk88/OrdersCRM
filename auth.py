# auth.py — вход в панель по логину и паролю из .env.
# После входа браузер получает подписанную «куку» (cookie). Подделать её без SECRET_KEY нельзя.
# Для API (ботов и скриптов) можно вместо входа передать заголовок X-API-Key.
import hashlib
import hmac
import os

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware

COOKIE_NAME = "crm_session"
PUBLIC_PATHS = {"/login", "/logout", "/health", "/docs", "/openapi.json"}


def _secret():
    # Без SECRET_KEY подписываем паролем админа: работать будет, но лучше задать свой ключ
    return (os.getenv("SECRET_KEY") or os.getenv("ADMIN_PASSWORD") or "").encode()


def make_session(login):
    """Строка для куки: логин + подпись."""
    sign = hmac.new(_secret(), login.encode(), hashlib.sha256).hexdigest()
    return f"{login}|{sign}"


def check_session(value):
    """Кука настоящая и логин совпадает с админским?"""
    if not value or "|" not in value or not os.getenv("ADMIN_PASSWORD"):
        return False
    login = value.split("|", 1)[0]
    return login == os.getenv("ADMIN_LOGIN", "admin") and hmac.compare_digest(value, make_session(login))


def check_password(login, password):
    real_password = os.getenv("ADMIN_PASSWORD", "")
    if not real_password:
        return False                      # пароль не задан — никого не пускаем
    return (hmac.compare_digest(login, os.getenv("ADMIN_LOGIN", "admin"))
            and hmac.compare_digest(password, real_password))


def check_api_key(request: Request):
    token = os.getenv("API_TOKEN", "")
    given = request.headers.get("X-API-Key", "")
    return bool(token) and hmac.compare_digest(given, token)


class AuthMiddleware(BaseHTTPMiddleware):
    """Проверяет каждый запрос до того, как он дойдёт до кода страниц."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in PUBLIC_PATHS or check_session(request.cookies.get(COOKIE_NAME)):
            return await call_next(request)
        if path.startswith("/orders"):    # API: пускаем по ключу, иначе ошибка 401
            if check_api_key(request):
                return await call_next(request)
            return JSONResponse({"detail": "Нужен вход или заголовок X-API-Key"}, status_code=401)
        return RedirectResponse("/login", status_code=303)   # панель: отправляем на вход
