#!/usr/bin/env bash
# Copia de seguridad cifrada de PostgreSQL con retención limitada.
#
# Variables (en /etc/dra-lina/backup.env):
#   DATABASE_URL           cadena de conexión de PostgreSQL (la misma del backend)
#   BACKUP_DIR             carpeta de las copias, p. ej. /var/backups/dra-lina
#   BACKUP_AGE_RECIPIENT   clave pública de age (age1...). La clave privada NO se
#                          guarda en el servidor: así, quien entre al servidor no
#                          puede leer las copias.
#   BACKUP_RETENTION_DAYS  días que se guardan las copias (por defecto 30). Debe
#                          coincidir con BACKUP_RETENTION_DAYS del backend, que es
#                          el plazo que anuncia la política de privacidad.
#
# Restaurar (en un equipo con la clave privada):
#   age -d -i clave.txt dra-lina-AAAAMMDD-HHMMSS.sql.gz.age | gunzip | psql "$DATABASE_URL"
set -euo pipefail

: "${DATABASE_URL:?Falta DATABASE_URL}"
: "${BACKUP_DIR:?Falta BACKUP_DIR}"
: "${BACKUP_AGE_RECIPIENT:?Falta BACKUP_AGE_RECIPIENT}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
# pg_dump no entiende el dialecto de SQLAlchemy (postgresql+psycopg2://)
PG_URL="${DATABASE_URL/postgresql+psycopg2:/postgresql:}"

umask 077
mkdir -p "$BACKUP_DIR"
stamp="$(date -u +%Y%m%d-%H%M%S)"
target="$BACKUP_DIR/dra-lina-$stamp.sql.gz.age"
partial="$target.partial"

# Si algo falla a mitad, no queda una copia incompleta con el nombre definitivo
trap 'rm -f "$partial"' EXIT
pg_dump --no-owner --no-privileges "$PG_URL" | gzip -9 | age -r "$BACKUP_AGE_RECIPIENT" -o "$partial"
mv "$partial" "$target"
trap - EXIT

# Retención: las copias antiguas se borran, y con ellas los datos ya suprimidos
find "$BACKUP_DIR" -maxdepth 1 -type f -name 'dra-lina-*.sql.gz.age' -mtime +"$RETENTION_DAYS" -delete

echo "Copia creada: $(basename "$target") ($(du -h "$target" | cut -f1))"
