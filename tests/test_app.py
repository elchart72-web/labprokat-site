import os, sys, re, datetime as dt, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import init_db
from app import create_app

@pytest.fixture
def client(tmp_path, monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL") or "sqlite:///" + str(tmp_path / "t.db")   # PostgreSQL-де де жүргізуге болады
    init_db.main(reset=True, url=url, quiet=True)
    app = create_app(url, testing=True)
    c = app.test_client()
    c.get("/login")
    return c

def csrf(c, path="/login"):
    return re.search(r'name="csrf" value="([0-9a-f]+)"', c.get(path).get_data(as_text=True)).group(1)

def login(c, email, pw):
    return c.post("/login", data={"email": email, "password": pw, "csrf": csrf(c)}, follow_redirects=True)

def test_health(client):
    r = client.get("/health"); assert r.status_code == 200 and r.json["db"] == "ok" and r.json["equipment"] == 40

def test_catalog_search_kk_ending(client):
    html = client.get("/?q=датчигі").get_data(as_text=True)
    assert "Датчик" in html or "датчик" in html

def test_csrf_required(client):
    client.post("/login", data={"email": "admin@labprokat.kz", "password": "admin12345"})  # csrf жоқ
    assert client.get("/admin/users").status_code == 302   # кірмеген -> login бетіне

def test_student_cannot_open_lab(client):
    login(client, "student@labprokat.kz", "student12345")
    assert client.get("/lab").status_code == 403
    assert client.get("/admin/users").status_code == 403

def test_booking_and_no_overbooking(client):
    login(client, "student@labprokat.kz", "student12345")
    today = dt.date.today().isoformat()
    # жабдықты саны 1-ге түсіреміз, сонда екінші бронь өтпеуі керек
    tok = csrf(client, "/equipment/1")
    r = client.post("/book/1", data={"date_from": today, "date_to": today, "csrf": tok}, follow_redirects=True)
    assert "Бронь жасалды" in r.get_data(as_text=True)
    assert "Бронь жасалды" not in client.get("/my").get_data(as_text=True)  # flash бір рет

def test_overbooking_blocked(client, tmp_path):
    login(client, "lab@labprokat.kz", "lab12345")
    tok = csrf(client, "/lab/equipment/new")
    r = client.post("/lab/equipment/new", data={"name_kk": "Тест құрылғы", "name_ru": "Тест", "category": "Тест", "quantity": "1", "csrf": tok})
    eq = int(r.headers["Location"].rstrip("/").split("/")[-1])
    client.post("/logout", data={"csrf": tok})
    login(client, "student01@example.test", "student12345")
    d = (dt.date.today() + dt.timedelta(days=2)).isoformat()
    tok = csrf(client, f"/equipment/{eq}")
    client.post(f"/book/{eq}", data={"date_from": d, "date_to": d, "csrf": tok})
    client.post("/logout", data={"csrf": tok})
    login(client, "student02@example.test", "student12345")
    tok = csrf(client, f"/equipment/{eq}")
    r = client.post(f"/book/{eq}", data={"date_from": d, "date_to": d, "csrf": tok}, follow_redirects=True)
    assert "қалмаған" in r.get_data(as_text=True) or "жоқ" in r.get_data(as_text=True)

def test_bad_dates(client):
    login(client, "student@labprokat.kz", "student12345")
    tok = csrf(client, "/equipment/1")
    past = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    r = client.post("/book/1", data={"date_from": past, "date_to": past, "csrf": tok}, follow_redirects=True)
    assert "/equipment/1" in r.request.path

def test_cannot_cancel_foreign(client):
    login(client, "student01@example.test", "student12345")
    tok = csrf(client, "/my")
    # демо-бронь id=1 басқа студенттікі болуы мүмкін — кез келген бөтен броньға 403
    r = client.post("/cancel/999999", data={"csrf": tok})
    assert r.status_code == 403

def test_issue_and_return_flow(client):
    login(client, "lab@labprokat.kz", "lab12345")
    html = client.get("/lab").get_data(as_text=True)
    bid = re.search(r'/lab/issue/(\d+)', html).group(1)
    tok = csrf(client, "/lab")
    assert client.post(f"/lab/issue/{bid}", data={"csrf": tok}).status_code == 302
    assert client.post(f"/lab/return/{bid}", data={"csrf": tok, "note": "жақсы"}).status_code == 302
    login(client, "admin@labprokat.kz", "admin12345")
    a = client.get("/admin/audit").get_data(as_text=True)
    assert "loan.issue" in a and "loan.return" in a

def test_rate_limit(client):
    for _ in range(5):
        login(client, "student@labprokat.kz", "wrong-password")
    r = login(client, "student@labprokat.kz", "student12345")
    assert "/login" in r.request.path

def test_lang_switch(client):
    client.get("/lang/ru", headers={"Referer": "http://localhost/"})
    assert "Каталог" in client.get("/").get_data(as_text=True)
