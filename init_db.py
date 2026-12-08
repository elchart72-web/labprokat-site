"""Дерекқорды құру және демо деректерді жүктеу.
python init_db.py           -> кестелер + демо деректер (бос болса)
python init_db.py --reset   -> барлығын жойып, қайта құру (тек демо/тест үшін!)
"""
import csv, os, sys, datetime as dt, random
from werkzeug.security import generate_password_hash
from db import DB, schema_sql

CATS = {  # жабдық санаты және данасы (демо)
    "E01": ("Микроконтроллерлер", 8), "E02": ("Микроконтроллерлер", 4), "E03": ("Микроконтроллерлер", 6), "E04": ("Микроконтроллерлер", 6),
    "E05": ("Микроконтроллерлер", 6), "E06": ("Датчиктер", 10), "E07": ("Датчиктер", 6), "E08": ("Датчиктер", 8), "E09": ("Датчиктер", 6),
    "E10": ("Датчиктер", 4), "E11": ("Қозғалтқыштар", 10), "E12": ("Қозғалтқыштар", 4), "E13": ("Қозғалтқыштар", 4),
    "E14": ("Жинақтар", 12), "E15": ("Өлшеу құралдары", 5), "E16": ("Өлшеу құралдары", 1), "E17": ("Өлшеу құралдары", 2),
    "E18": ("Өлшеу құралдары", 2), "E19": ("Компьютерлер", 6), "E20": ("Компьютерлер", 2), "E21": ("Презентация", 2),
    "E22": ("Презентация", 3), "E23": ("Презентация", 4), "E24": ("VR және 3D", 1), "E25": ("VR және 3D", 1), "E26": ("Желі", 4),
    "E27": ("Желі", 4), "E28": ("Желі", 2), "E29": ("Желі", 3), "E30": ("Модульдер", 6), "E31": ("Модульдер", 6), "E32": ("Модульдер", 6),
    "E33": ("Модульдер", 4), "E34": ("Модульдер", 3), "E35": ("Модульдер", 4), "E36": ("Модульдер", 4), "E37": ("Энергия", 2),
    "E38": ("Компьютерлер", 2), "E39": ("Компьютерлер", 3), "E40": ("VR және 3D", 1),
}

def main(reset=False, url=None, quiet=False, demo=True):
    db = DB(url)
    if reset:
        for tname in ["audit_log", "bookings", "equipment", "users"]:
            db.script(f"DROP TABLE IF EXISTS {tname}" + (" CASCADE" if db.pg else ""))
    db.script(schema_sql(db.pg))
    if not demo:
        quiet or print("Кестелер дайын (демо деректерсіз)."); db.close(); return
    if db.one("SELECT COUNT(*) AS n FROM users")["n"] > 0:
        quiet or print("Дерекқор бұрыннан толтырылған — демо деректер қосылмады."); return
    users = [("Әкімші (меңгеруші)", None, "admin@labprokat.kz", "admin12345", "admin"),
             ("Лаборант", None, "lab@labprokat.kz", "lab12345", "lab"),
             ("Студент Демо", "ИС-23-07", "student@labprokat.kz", "student12345", "student")]
    rnd = random.Random(7)
    for i in range(1, 13):
        users.append((f"Студент {i:02d}", f"ИС-23-0{1 + i % 7}", f"student{i:02d}@example.test", "student12345", "student"))
    uid = {}
    for fn, g, em, pw, role in users:
        uid[em] = db.run("INSERT INTO users (full_name, group_code, email, password_hash, role) VALUES (?,?,?,?,?)",
                         fn, g, em, generate_password_hash(pw), role)
    eq = {}
    path = os.path.join(os.path.dirname(__file__), "data", "catalog.csv")
    for k, r in enumerate(csv.DictReader(open(path, encoding="utf-8")), 1):
        cat, qty = CATS[r["id"]]
        eq[r["id"]] = db.run("INSERT INTO equipment (name_kk, name_ru, category, description, inv_number, quantity) VALUES (?,?,?,?,?,?)",
                             r["name_kk"], r["name_ru"], cat, r["desc_kk"], f"КАФ-{1000 + k}", qty)
    # демо берілімдер: бронь, берілген, кешіккен, қайтарылған
    today = dt.date.today(); lab = uid["lab@labprokat.kz"]
    studs = [v for k, v in uid.items() if k.startswith("student")]
    def b(u, e, d0, d1, status, due=None, ret=None):
        bid = db.run("INSERT INTO bookings (user_id, equipment_id, date_from, date_to, status, due_date) VALUES (?,?,?,?,?,?)",
                     u, e, str(d0), str(d1), status, str(due) if due else None)
        if status in ("issued", "returned", "lost"):
            db.run("UPDATE bookings SET issued_at = ?, issued_by = ? WHERE id = ?", str(d0) + " 10:00:00", lab, bid)
        if status in ("returned",):
            db.run("UPDATE bookings SET returned_at = ?, returned_by = ?, condition_note = ? WHERE id = ?", str(ret) + " 15:00:00", lab, "жақсы", bid)
    d = dt.timedelta
    b(uid["student@labprokat.kz"], eq["E01"], today + d(1), today + d(3), "booked")
    b(studs[1], eq["E06"], today, today + d(2), "booked")
    b(studs[2], eq["E03"], today - d(3), today + d(2), "issued", due=today + d(2))
    b(studs[3], eq["E21"], today - d(6), today - d(2), "issued", due=today - d(2))       # кешіккен
    b(studs[4], eq["E15"], today - d(9), today - d(5), "issued", due=today - d(5))       # кешіккен
    for i in range(14):                                                                  # өткен айлардың тарихы
        s0 = today - d(rnd.randint(8, 60)); e = eq[f"E{rnd.randint(1, 40):02d}"]
        b(rnd.choice(studs), e, s0, s0 + d(rnd.randint(1, 5)), "returned", due=s0 + d(5), ret=s0 + d(rnd.randint(1, 7)))
    quiet or print(f"Дайын: {len(users)} пайдаланушы, {len(eq)} жабдық, демо берілімдер. База: {'PostgreSQL' if db.pg else 'SQLite (labprokat.db)'}")
    db.close()

if __name__ == "__main__":
    main(reset="--reset" in sys.argv, demo="--no-demo" not in sys.argv)
