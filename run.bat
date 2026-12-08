@echo off
chcp 65001 >nul
REM ЛабПрокат: Windows-та бір басумен іске қосу
REM Алдымен .env.example файлын .env деп көшіріп, ішіне PostgreSQL құпиясөзін жазыңыз
if not exist .env echo [!] .env файлы жоқ - сайт SQLite демо режимінде іске қосылады
if not exist .venv (
  python -m venv .venv
  call .venv\Scripts\activate
  pip install -r requirements.txt
  python init_db.py
) else (
  call .venv\Scripts\activate
)
echo.
echo Сайт: http://127.0.0.1:5000   (тоқтату: Ctrl+C)
start "" http://127.0.0.1:5000
python app.py
pause
