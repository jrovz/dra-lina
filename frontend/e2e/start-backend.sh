#!/usr/bin/env bash
# Backend aislado para los tests e2e: base SQLite nueva en cada ejecución,
# datos de demostración (seed_data.py) y un administrador de prueba.
# La contraseña llega por variable de entorno y nunca se imprime.
set -euo pipefail

: "${E2E_ADMIN_USER:?falta E2E_ADMIN_USER}"
: "${E2E_ADMIN_PASSWORD:?falta E2E_ADMIN_PASSWORD}"
: "${E2E_API_PORT:=5002}"

cd "$(dirname "$0")/../../Backend"
mkdir -p instance
DB="$PWD/instance/e2e-playwright.db"
rm -f "$DB"

# REDIS_URL=memory:// aísla los límites de peticiones del backend de desarrollo
export FLASK_APP=wsgi FLASK_ENV=development PROXY_COUNT=1 DATABASE_URL="sqlite:///$DB" REDIS_URL=memory://

.venv/bin/flask db upgrade >/dev/null
.venv/bin/python seed_data.py >/dev/null
ADMIN_PASSWORD="$E2E_ADMIN_PASSWORD" .venv/bin/flask create-admin --username "$E2E_ADMIN_USER" >/dev/null

exec .venv/bin/flask run --port "$E2E_API_PORT"
