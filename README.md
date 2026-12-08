# ЛабПрокат — веб-сайт

Кафедра лабораториясының жабдығын брондау, беру және қайтару жүйесі. Flask + PostgreSQL.

## Не істей алады

| Рөл | Мүмкіндіктер |
|---|---|
| Студент | Тіркелу, каталогтан іздеу (жалғаулармен: «датчигі» → «датчик»), 14 күнге бос даналарды көру, брондау, өз броньын болдырмау |
| Лаборант | Бронь бойынша беру, броньсыз беру, қайтаруды қабылдау (жағдайы туралы ескертпе), «жоғалды» белгісі, мерзімі өткендер тізімі, жабдық қосу/өзгерту/мұрағаттау, айлық есеп |
| Әкімші | Лаборанттың бәрі + пайдаланушылар рөлі, аудит журналы |

Екі тіл (ҚАЗ/РУС), күндер ДД.АА.ЖЖЖЖ пішімінде. Соңғы данаға екі студент қатар брондай алмайды (жол `FOR UPDATE` арқылы бұғатталады).

## Windows + PostgreSQL + VS Code арқылы іске қосу

Керек: Python 3.10+ (орнатқанда «Add to PATH» белгіленсін), PostgreSQL 14+, VS Code (Python кеңейтімімен).

1. **Дерекқор құру.** pgAdmin-де: *Databases → Create → Database…* → атауы `labprokat`. Немесе терминалда:
   ```
   psql -U postgres -c "CREATE DATABASE labprokat"
   ```
2. **Папканы VS Code-та ашу:** *File → Open Folder…* → `labprokat_site`.
3. **Байланыс жолын жазу.** `.env.example` файлын көшіріп, атын `.env` деп өзгертіңіз. Ішіндегі `ПАРОЛЬ` сөзін PostgreSQL орнатқанда берген құпиясөзіңізге ауыстырыңыз.
4. **Терминал ашу** (*Terminal → New Terminal*) және мына командаларды орындау:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python init_db.py
   python app.py
   ```
5. **Браузерде ашу:** http://127.0.0.1:5000

Оңай жол: 3-қадамнан кейін `run.bat` файлын екі рет басыңыз — қалғанын өзі жасайды.

VS Code-та F5 арқылы да іске қосуға болады: *Run and Debug → ЛабПрокат (Flask)*.

## Демо аккаунттар

| Рөл | Email | Құпиясөз |
|---|---|---|
| Әкімші | admin@labprokat.kz | admin12345 |
| Лаборант | lab@labprokat.kz | lab12345 |
| Студент | student@labprokat.kz | student12345 |

Тағы 12 демо студент бар: student01…student12@example.test, құпиясөзі student12345. Каталогта 40 жабдық, бірнеше бронь, берілім және мерзімі өткен берілім бар.

Деректерді басынан бастау: `python init_db.py --reset`. Нақты серверде демо аккаунттарсыз: `python init_db.py --no-demo`, содан кейін алғашқы әкімшіні тіркеліп, рөлін SQL арқылы `admin` етіңіз.

## PostgreSQL-сіз тез көру

`.env` файлы болмаса, сайт SQLite файлын (`labprokat.db`) қолданады — PostgreSQL орнатылмаған компьютерде көрсету үшін ыңғайлы:
```
pip install flask
python init_db.py
python app.py
```

## Тексеру

```
pip install -r requirements-dev.txt
pytest -q                     # 11 тест: рөлдер, CSRF, қатар бронь, беру/қайтару, аудит, тіл
python scripts/check_i18n.py  # ҚАЗ/РУС кілттері сәйкес пе
```
Денсаулық тексерісі: http://127.0.0.1:5000/health → `{"status":"ok","db":"ok",...}`

## Файлдар

```
app.py           маршруттар, рөлдер, брондау логикасы
db.py            PostgreSQL / SQLite қабаты, схема
init_db.py       кесте құру және демо деректер
i18n.py          қазақша/орысша мәтіндер
templates/       HTML беттер
static/style.css дизайн
tests/           pytest тестілері
scripts/         check_i18n.py (CI тексерісі)
docs/            беттердің скриншоттары
Dockerfile, docker-compose.yml   серверге жаю (gunicorn + PostgreSQL 16)
.github/workflows/  CI: flake8, PostgreSQL-де тесттер, қамту ≥70%, gitleaks/Trivy, образ
ops/deploy.sh    жаю: көшірме → кесте → health-check → сәтсіз болса кері қайтару
```

## Ақаулар

- `password authentication failed` — `DATABASE_URL` ішіндегі құпиясөз қате.
- Құпиясөзде `@`, `:`, `/` немесе `#` болса, оларды URL ішінде `%40`, `%3A`, `%2F`, `%23` деп жазыңыз.
- `database "labprokat" does not exist` — 1-қадамды орындаңыз.
- `'python' is not recognized` — Python PATH-қа қосылмаған; Python-ды «Add to PATH» белгісімен қайта орнатыңыз.
- PowerShell `activate` скриптін бұғаттаса: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
