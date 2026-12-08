"""«ЛабПрокат» — кафедра лабораториясының жабдығын брондау, беру және қайтару жүйесі.
Іске қосу: python app.py  ->  http://127.0.0.1:5000
"""
import os, secrets, time, datetime as dt
from functools import wraps
from flask import Flask, g, session, request, redirect, url_for, render_template, flash, abort, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from db import DB, as_date, fmt_date, fmt_ts
from i18n import t as _t

MAX_DAYS = 14
STATUSES_ACTIVE = ("booked", "issued")

def create_app(db_url=None, testing=False):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=8), TESTING=testing, DB_URL=db_url)
    failed = {}  # кіру әрекеттерін шектеу: email -> (саны, бұғат уақыты)

    # ---------- инфрақұрылым ----------
    def db():
        if "db" not in g: g.db = DB(app.config["DB_URL"])
        return g.db

    @app.teardown_appcontext
    def _close(exc):
        d = g.pop("db", None)
        if d: d.close()

    def lang():
        return session.get("lang", "kk")

    def T(key):
        return _t(lang(), key)

    def user():
        if "uid" not in session: return None
        if "user" not in g:
            g.user = db().one("SELECT id, full_name, group_code, email, role FROM users WHERE id = ?", session["uid"])
        return g.user

    def audit(action, obj_type=None, obj_id=None, details=None):
        u = user()
        db().run("INSERT INTO audit_log (user_id, action, object_type, object_id, details) VALUES (?,?,?,?,?)",
                 u["id"] if u else None, action, obj_type, obj_id, details)

    def csrf_token():
        if "csrf" not in session: session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    @app.before_request
    def _csrf():
        if request.method == "POST" and not app.config.get("WTF_CSRF_DISABLED"):
            if request.form.get("csrf") != session.get("csrf"):
                flash(T("m_csrf"), "err"); return redirect(request.referrer or url_for("catalog"))

    @app.after_request
    def _headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        return resp

    def login_required(f):
        @wraps(f)
        def w(*a, **k):
            if not user():
                flash(T("m_login_first"), "err"); return redirect(url_for("login", next=request.path))
            return f(*a, **k)
        return w

    def roles(*allowed):
        def deco(f):
            @wraps(f)
            @login_required
            def w(*a, **k):
                if user()["role"] not in allowed:   # ФЕТ 4: рөл серверде тексеріледі
                    abort(403)
                return f(*a, **k)
            return w
        return deco

    @app.errorhandler(403)
    def _403(e):
        return render_template("message.html", text=T("m_forbidden")), 403

    @app.context_processor
    def _ctx():
        return dict(t=T, lang=lang(), me=user(), fmt_date=fmt_date, fmt_ts=fmt_ts, csrf=csrf_token,
                    name=lambda e: e["name_kk"] if lang() == "kk" else e["name_ru"], today=dt.date.today())

    # ---------- бос даналарды есептеу ----------
    def busy_by_day(eq_id, d0, d1, exclude_id=None):
        """Әр күнге белсенді берілім/бронь саны. Берілген жабдық қайтарылғанша бос емес (кешіккен болса да)."""
        today = dt.date.today()
        rows = db().all("SELECT id, date_from, date_to, due_date, status FROM bookings WHERE equipment_id = ? AND status IN ('booked','issued')", eq_id)
        days = {d0 + dt.timedelta(i): 0 for i in range((d1 - d0).days + 1)}
        for r in rows:
            if r["id"] == exclude_id: continue
            s = as_date(r["date_from"]); e = as_date(r["due_date"]) or as_date(r["date_to"])
            if r["status"] == "issued": s = min(s, today); e = max(e, today)
            for day in days:
                if s <= day <= e: days[day] += 1
        return days

    def free_by_day(eq, d0, d1):
        return {d: eq["quantity"] - n for d, n in busy_by_day(eq["id"], d0, d1).items()}

    def equipment(eq_id, include_archived=False):
        e = db().one("SELECT * FROM equipment WHERE id = ?", eq_id)
        if not e or (e["archived"] and not include_archived): abort(404)
        return e

    def parse_date(s):
        try: return dt.date.fromisoformat(s)
        except (TypeError, ValueError): return None

    # ---------- іздеу (ADR-002: ЖИ-сыз, жалғау мен транслитерацияға төзімді) ----------
    TR = str.maketrans({"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "i", "к": "k", "л": "l",
                        "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
                        "ч": "ch", "ш": "sh", "ы": "y", "э": "e", "ю": "yu", "я": "ya", "қ": "q", "ү": "u", "ұ": "u", "і": "i", "ә": "a", "ө": "o", "ң": "n", "ғ": "g"})
    def matches(e, q):
        text = " ".join([e["name_kk"], e["name_ru"], e["description"] or "", e["category"]]).casefold()
        latin = text.translate(TR)
        for word in q.casefold().split():
            stem = word[:max(4, len(word) - 2)]          # қарапайым жалғау қиғышы: «датчигі» -> «датч»
            tr = stem.translate(TR)
            if stem not in text and tr not in latin and tr not in text: return False
        return True

    # ---------- беттер ----------
    @app.route("/")
    def catalog():
        q = (request.args.get("q") or "").strip(); cat = request.args.get("cat") or ""
        items = db().all("SELECT * FROM equipment WHERE archived = 0 ORDER BY category, name_kk")
        cats = sorted({e["category"] for e in items})
        if cat: items = [e for e in items if e["category"] == cat]
        if q: items = [e for e in items if matches(e, q)]
        today = dt.date.today()
        for e in items: e["free_today"] = free_by_day(e, today, today)[today]
        return render_template("catalog.html", items=items, q=q, cats=cats, cat=cat)

    @app.route("/equipment/<int:eq_id>")
    def equipment_page(eq_id):
        e = equipment(eq_id); today = dt.date.today()
        free = free_by_day(e, today, today + dt.timedelta(days=MAX_DAYS - 1))
        return render_template("equipment.html", e=e, free=free, max_days=MAX_DAYS)

    @app.post("/book/<int:eq_id>")
    @roles("student")
    def book(eq_id):
        e = equipment(eq_id); today = dt.date.today()
        d0, d1 = parse_date(request.form.get("date_from")), parse_date(request.form.get("date_to"))
        if not d0 or not d1 or d0 < today or d1 < d0 or (d1 - d0).days >= MAX_DAYS:
            flash(T("m_bad_dates"), "err"); return redirect(url_for("equipment_page", eq_id=eq_id))
        with db().tx():
            db().lock_equipment(eq_id)                     # US-06: қатар бронь болмайды
            if min(free_by_day(e, d0, d1).values()) < 1:
                flash(T("m_no_stock"), "err"); return redirect(url_for("equipment_page", eq_id=eq_id))
            bid = db().run("INSERT INTO bookings (user_id, equipment_id, date_from, date_to, status) VALUES (?,?,?,?, 'booked')",
                           user()["id"], eq_id, str(d0), str(d1))
            audit("booking.create", "booking", bid, f"{e['name_kk']} {d0}..{d1}")
        flash(T("m_booked"), "ok"); return redirect(url_for("my_bookings"))

    @app.route("/my")
    @login_required
    def my_bookings():
        rows = db().all("""SELECT b.*, e.name_kk, e.name_ru FROM bookings b JOIN equipment e ON e.id = b.equipment_id
                           WHERE b.user_id = ? ORDER BY b.date_from DESC, b.id DESC""", user()["id"])
        return render_template("my.html", rows=rows)

    @app.post("/cancel/<int:bid>")
    @login_required
    def cancel(bid):
        b = db().one("SELECT * FROM bookings WHERE id = ?", bid)
        if not b or b["user_id"] != user()["id"] or b["status"] != "booked": abort(403)   # тек өз броньы (IDOR қорғанысы)
        db().run("UPDATE bookings SET status = 'cancelled' WHERE id = ?", bid)
        audit("booking.cancel", "booking", bid)
        flash(T("m_cancelled"), "ok"); return redirect(url_for("my_bookings"))

    # ---------- лаборант ----------
    def lab_rows(where, *args):
        return db().all(f"""SELECT b.*, e.name_kk, e.name_ru, u.full_name, u.group_code, u.email FROM bookings b
                            JOIN equipment e ON e.id = b.equipment_id JOIN users u ON u.id = b.user_id WHERE {where}
                            ORDER BY b.date_from, b.id""", *args)

    @app.route("/lab")
    @roles("lab", "admin")
    def lab():
        today = dt.date.today()
        booked = lab_rows("b.status = 'booked' AND b.date_to >= ?", str(today))
        issued = lab_rows("b.status = 'issued'")
        overdue = [r for r in issued if as_date(r["due_date"]) and as_date(r["due_date"]) < today]
        for r in overdue: r["late_days"] = (today - as_date(r["due_date"])).days
        students = db().all("SELECT id, full_name, group_code, email FROM users WHERE role = 'student' ORDER BY full_name")
        items = db().all("SELECT id, name_kk, name_ru, quantity FROM equipment WHERE archived = 0 ORDER BY name_kk")
        return render_template("lab.html", booked=booked, issued=issued, overdue=overdue, students=students, items=items,
                               default_due=today + dt.timedelta(days=3))

    @app.post("/lab/issue/<int:bid>")
    @roles("lab", "admin")
    def issue(bid):
        b = db().one("SELECT * FROM bookings WHERE id = ?", bid)
        if not b or b["status"] != "booked": abort(400)
        due = parse_date(request.form.get("due_date")) or as_date(b["date_to"])
        db().run("UPDATE bookings SET status = 'issued', due_date = ?, issued_at = ?, issued_by = ? WHERE id = ?",
                 str(due), dt.datetime.now().isoformat(timespec="seconds"), user()["id"], bid)
        audit("loan.issue", "booking", bid, f"due {due}")
        flash(T("m_issued"), "ok"); return redirect(url_for("lab"))

    @app.post("/lab/walkin")
    @roles("lab", "admin")
    def walkin():
        today = dt.date.today()
        sid, eq_id = request.form.get("student_id", type=int), request.form.get("equipment_id", type=int)
        due = parse_date(request.form.get("due_date"))
        st = db().one("SELECT id FROM users WHERE id = ? AND role = 'student'", sid)
        if not st or not due or due < today or (due - today).days >= MAX_DAYS:
            flash(T("m_bad_dates"), "err"); return redirect(url_for("lab"))
        e = equipment(eq_id)
        with db().tx():
            db().lock_equipment(eq_id)
            if min(free_by_day(e, today, due).values()) < 1:
                flash(T("m_no_stock"), "err"); return redirect(url_for("lab"))
            bid = db().run("""INSERT INTO bookings (user_id, equipment_id, date_from, date_to, status, due_date, issued_at, issued_by)
                              VALUES (?,?,?,?, 'issued', ?, ?, ?)""", sid, eq_id, str(today), str(due), str(due),
                           dt.datetime.now().isoformat(timespec="seconds"), user()["id"])
            audit("loan.walkin", "booking", bid, e["name_kk"])
        flash(T("m_issued"), "ok"); return redirect(url_for("lab"))

    def close_loan(bid, status):
        b = db().one("SELECT * FROM bookings WHERE id = ?", bid)
        if not b or b["status"] != "issued": abort(400)
        db().run("UPDATE bookings SET status = ?, returned_at = ?, returned_by = ?, condition_note = ? WHERE id = ?",
                 status, dt.datetime.now().isoformat(timespec="seconds"), user()["id"], (request.form.get("note") or "").strip()[:500], bid)
        audit("loan." + ("return" if status == "returned" else "lost"), "booking", bid, request.form.get("note"))

    @app.post("/lab/return/<int:bid>")
    @roles("lab", "admin")
    def return_(bid):
        close_loan(bid, "returned"); flash(T("m_returned"), "ok"); return redirect(url_for("lab"))

    @app.post("/lab/lost/<int:bid>")
    @roles("lab", "admin")
    def lost(bid):
        close_loan(bid, "lost"); flash(T("m_lost"), "ok"); return redirect(url_for("lab"))

    @app.route("/lab/equipment/new", methods=["GET", "POST"])
    @app.route("/lab/equipment/<int:eq_id>/edit", methods=["GET", "POST"])
    @roles("lab", "admin")
    def equipment_form(eq_id=None):
        e = equipment(eq_id, True) if eq_id else None
        if request.method == "POST":
            f = request.form
            vals = (f["name_kk"].strip(), f["name_ru"].strip(), f["category"].strip(), f.get("description", "").strip(),
                    f.get("inv_number", "").strip(), max(0, f.get("quantity", type=int) or 0))
            if eq_id:
                db().run("UPDATE equipment SET name_kk=?, name_ru=?, category=?, description=?, inv_number=?, quantity=? WHERE id=?", *vals, eq_id)
                audit("equipment.update", "equipment", eq_id)
            else:
                eq_id = db().run("INSERT INTO equipment (name_kk, name_ru, category, description, inv_number, quantity) VALUES (?,?,?,?,?,?)", *vals)
                audit("equipment.create", "equipment", eq_id)
            flash(T("m_saved"), "ok"); return redirect(url_for("equipment_page", eq_id=eq_id))
        return render_template("equipment_form.html", e=e)

    @app.post("/lab/equipment/<int:eq_id>/archive")
    @roles("lab", "admin")
    def archive(eq_id):
        equipment(eq_id); db().run("UPDATE equipment SET archived = 1 WHERE id = ?", eq_id)
        audit("equipment.archive", "equipment", eq_id); flash(T("m_saved"), "ok"); return redirect(url_for("catalog"))

    # ---------- әкімші ----------
    @app.route("/admin/users", methods=["GET", "POST"])
    @roles("admin")
    def users():
        if request.method == "POST":
            uid, role = request.form.get("user_id", type=int), request.form.get("role")
            if role in ("student", "lab", "admin") and uid != user()["id"]:
                db().run("UPDATE users SET role = ? WHERE id = ?", role, uid)
                audit("user.role", "user", uid, role); flash(T("m_role"), "ok")
            return redirect(url_for("users"))
        rows = db().all("SELECT id, full_name, group_code, email, role, created_at FROM users ORDER BY role, full_name")
        return render_template("users.html", rows=rows)

    @app.route("/admin/audit")
    @roles("admin")
    def audit_page():
        rows = db().all("""SELECT a.*, u.full_name FROM audit_log a LEFT JOIN users u ON u.id = a.user_id
                           ORDER BY a.id DESC LIMIT 300""")
        return render_template("audit.html", rows=rows)

    @app.route("/admin/report")
    @roles("admin", "lab")
    def report():
        rows = db().all("SELECT status, date_from, due_date, issued_at, returned_at FROM bookings WHERE issued_at IS NOT NULL")
        today = dt.date.today(); months = {}
        for r in rows:
            m = as_date(r["issued_at"]).strftime("%Y-%m"); s = months.setdefault(m, dict(issued=0, returned=0, overdue=0, lost=0))
            s["issued"] += 1
            if r["status"] == "returned": s["returned"] += 1
            if r["status"] == "lost": s["lost"] += 1
            due, ret = as_date(r["due_date"]), as_date(r["returned_at"])
            if due and ((ret and ret > due) or (not ret and r["status"] == "issued" and today > due)): s["overdue"] += 1
        return render_template("report.html", months=sorted(months.items(), reverse=True))

    # ---------- кіру, тіркелу, тіл ----------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            n, until = failed.get(email, (0, 0))
            if until > time.time():
                flash(T("m_too_many"), "err"); return render_template("login.html")
            u = db().one("SELECT * FROM users WHERE email = ?", email)
            if not u or not check_password_hash(u["password_hash"], request.form.get("password") or ""):
                n += 1; failed[email] = (0, time.time() + 900) if n >= 5 else (n, 0)
                flash(T("m_login_fail"), "err"); return render_template("login.html")
            failed.pop(email, None); session.clear(); session["uid"] = u["id"]; session["lang"] = u["lang"]; session.permanent = True
            g.pop("user", None); audit("auth.login", "user", u["id"])
            nxt = request.args.get("next") or ""
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("catalog"))
        return render_template("login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            f = request.form; email = (f.get("email") or "").strip().lower(); pw = f.get("password") or ""
            if len(pw) < 8: flash(T("m_pw_short"), "err"); return render_template("register.html")
            if not f.get("consent") or "@" not in email or not f.get("full_name", "").strip():
                return render_template("register.html")
            if db().one("SELECT id FROM users WHERE email = ?", email):
                flash(T("m_exists"), "err"); return render_template("register.html")
            uid = db().run("INSERT INTO users (full_name, group_code, email, password_hash, role, lang) VALUES (?,?,?,?, 'student', ?)",
                           f["full_name"].strip()[:120], (f.get("group_code") or "").strip()[:40], email, generate_password_hash(pw), lang())
            db().run("INSERT INTO audit_log (user_id, action, object_type, object_id) VALUES (?, 'user.register', 'user', ?)", uid, uid)
            flash(T("m_registered"), "ok"); return redirect(url_for("login"))
        return render_template("register.html")

    @app.post("/logout")
    def logout():
        session.clear(); return redirect(url_for("catalog"))

    @app.route("/lang/<code>")
    def set_lang(code):
        if code in ("kk", "ru"):
            session["lang"] = code
            if user(): db().run("UPDATE users SET lang = ? WHERE id = ?", code, user()["id"])
        ref = request.referrer or ""
        return redirect(ref if ref.startswith(request.host_url) else url_for("catalog"))

    @app.route("/health")
    def health():
        try:
            n = db().one("SELECT COUNT(*) AS n FROM equipment")["n"]   # 11-ЗЖ: health дерекқорды да тексереді
            return jsonify(status="ok", db="ok", equipment=n)
        except Exception as ex:
            return jsonify(status="error", db=str(ex)[:200]), 503

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("DEBUG") == "1")
