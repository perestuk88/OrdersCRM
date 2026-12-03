# Тесты заказов: создание, статусы, удаление, панель.

ORDER = {"site": "shop.ru", "customer": "Анна", "phone": "+7 900 000-00-00",
         "items": "Пицца — 1", "total": 985}


def test_create_and_get(api):
    created = api.post("/orders", json=ORDER).json()
    assert created["status"] == "new"
    assert api.get(f"/orders/{created['id']}").json()["customer"] == "Анна"


def test_change_status(api):
    oid = api.post("/orders", json=ORDER).json()["id"]
    assert api.patch(f"/orders/{oid}/status", json={"status": "in_work"}).json()["status"] == "in_work"


def test_bad_status_is_400(api):
    oid = api.post("/orders", json=ORDER).json()["id"]
    assert api.patch(f"/orders/{oid}/status", json={"status": "whatever"}).status_code == 400


def test_filter_by_status(api):
    api.post("/orders", json=ORDER)
    oid = api.post("/orders", json=ORDER).json()["id"]
    api.patch(f"/orders/{oid}/status", json={"status": "done"})
    done = api.get("/orders", params={"status": "done"}).json()
    assert [o["id"] for o in done] == [oid]


def test_delete(api):
    oid = api.post("/orders", json=ORDER).json()["id"]
    assert api.delete(f"/orders/{oid}").json() == {"deleted": oid}
    assert api.get(f"/orders/{oid}").status_code == 404


def test_panel_add_and_search(admin):
    admin.post("/panel/orders", data={**ORDER, "total": "985"})
    admin.post("/panel/orders", data={**ORDER, "customer": "Борис"})
    page = admin.get("/", params={"q": "Борис"}).text
    assert "Борис" in page and "Анна" not in page
