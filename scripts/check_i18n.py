"""CI: қазақша және орысша сөздіктердің кілттері бірдей екенін және шаблондағы әр кілт бар екенін тексереді."""
import re, glob, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from i18n import T
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
used = set()
for f in glob.glob(os.path.join(root, "templates", "*.html")):
    used |= set(re.findall(r"t\('([a-z_]+)'\)", open(f, encoding="utf-8").read()))
used |= set(re.findall(r'T\("([a-z_]+)"\)', open(os.path.join(root, "app.py"), encoding="utf-8").read()))
errs = [f"{l}: '{k}' жоқ" for l in T for k in sorted(used - set(T[l]))]
errs += [f"kk/ru айырмасы: {k}" for k in sorted(set(T["kk"]) ^ set(T["ru"]))]
print("\n".join(errs) or f"OK: {len(T['kk'])} кілт, екі тіл сәйкес")
sys.exit(1 if errs else 0)
