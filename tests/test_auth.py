# Тесты входа: чужих не пускаем, своих пускаем.

def test_panel_redirects_to_login(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_api_without_key_is_401(client):
    assert client.get("/orders").status_code == 401


def test_api_with_wrong_key_is_401(client):
    assert client.get("/orders", headers={"X-API-Key": "wrong"}).status_code == 401


def test_wrong_password(client):
    r = client.post("/login", data={"login": "admin", "password": "nope"})
    assert r.status_code == 401
    assert "Неверный логин или пароль" in r.text


def test_fake_cookie_rejected(client):
    client.cookies.set("crm_session", "admin|fakesignature")
    assert client.get("/", follow_redirects=False).status_code == 303


def test_login_and_logout(admin):
    assert admin.get("/").status_code == 200
    admin.get("/logout")
    assert admin.get("/", follow_redirects=False).status_code == 303


def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok"}
