#!/usr/bin/env bash
# Серверде іске қосылады: ./deploy.sh <commit-sha>
# Қадамдар: дерекқор көшірмесі → жаңа образ → миграция → health-check → сәтсіз болса автоматты кері қайтару
set -euo pipefail
NEW="$1"; cd /opt/labprokat
PREV="$(cat .current_tag 2>/dev/null || echo none)"
TS="$(date +%Y%m%d-%H%M)"
pg_dump -Fc "$DATABASE_URL" > "/backup/predeploy-$TS.dump"          # миграция алдындағы көшірме (ҚР, бөлек диск)
export TAG="$NEW"
docker compose pull web
docker compose run --rm web python init_db.py --no-demo           # кестелерді құрады (IF NOT EXISTS), деректерді өшірмейді, демо аккаунт қоспайды
docker compose up -d web
for i in $(seq 1 12); do                                            # 60 секунд health-check
  if curl -fsS http://127.0.0.1:8000/health >/dev/null; then
    echo "$NEW" > .current_tag; echo "OK: $PREV -> $NEW"; exit 0
  fi
  sleep 5
done
echo "Health-check өтпеді, кері қайтару: $NEW -> $PREV" >&2
if [ "$PREV" != "none" ]; then
  export TAG="$PREV"; docker compose up -d web
fi
# Миграция схеманы бұзса — дерекқорды қолмен қалпына келтіру runbook бойынша (11-ЗЖ), автоматты емес
exit 1
