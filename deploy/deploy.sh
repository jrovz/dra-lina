#!/usr/bin/env bash
# Despliega en el VPS una versión de master ya probada.
#
# Lo lanza GitHub Actions (.github/workflows/deploy.yml) por SSH con una llave
# limitada a este script (command= en authorized_keys, ver docs/guia-servidor.md).
# El commit llega en SSH_ORIGINAL_COMMAND. A mano, como dra-lina:
#   /srv/dra-lina/deploy/deploy.sh            # el último commit de master
#   /srv/dra-lina/deploy/deploy.sh <sha>      # un commit concreto de master
#
# Pasos: actualiza el código (solo avance rápido), instala dependencias si
# cambiaron, aplica migraciones, compila el frontend en una carpeta nueva
# (la web sigue sirviendo la anterior), reinicia los servicios y comprueba
# que respondan.
#
# Todo va dentro de main(): bash lee la función entera antes de ejecutarla,
# así que el `git merge` que reescribe este archivo no afecta a la ejecución en curso.

set -euo pipefail

APP_DIR="${APP_DIR:-/srv/dra-lina}"
BRANCH="${DEPLOY_BRANCH:-master}"
ENV_FILE="${ENV_FILE:-/etc/dra-lina/backend.env}"
STATE_DIR="$APP_DIR/.deploy-state"
# Último commit desplegado con éxito y carpeta de compilación activa de Next.js
OK_FILE="$STATE_DIR/ok-sha"
DIST_FILE="$STATE_DIR/next-dist.env"

log() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }

# ¿Cambió una ruta desde el último despliegue correcto? Sin despliegue previo, sí.
changed_since_ok() {
    local last
    last="$(cat "$OK_FILE" 2>/dev/null || true)"
    [[ -z "$last" ]] && return 0
    git -C "$APP_DIR" cat-file -e "$last^{commit}" 2>/dev/null || return 0
    ! git -C "$APP_DIR" diff --quiet "$last" HEAD -- "$@"
}

# El bot de WhatsApp es opcional: solo cuenta si su servicio está instalado y activado.
has_worker() { systemctl is-enabled --quiet dra-lina-worker 2>/dev/null; }

# Espera a que una URL responda 2xx (hasta ~60 s).
wait_for() {
    local url="$1" i
    for i in $(seq 1 30); do
        if curl -fsS -o /dev/null --max-time 5 "$url"; then
            echo "OK $url"
            return 0
        fi
        sleep 2
    done
    return 1
}

main() {
    # Un solo despliegue a la vez
    exec 9>"/tmp/dra-lina-deploy.lock"
    flock -n 9 || fail "ya hay un despliegue en curso"

    # El commit pedido: argumento, o lo que mandó el cliente SSH (llave limitada)
    local target="${1:-${SSH_ORIGINAL_COMMAND:-}}"
    target="${target//[[:space:]]/}"

    cd "$APP_DIR"
    mkdir -p "$STATE_DIR"

    log "Trayendo $BRANCH de GitHub"
    git fetch --quiet origin "$BRANCH"
    [[ "$(git rev-parse --abbrev-ref HEAD)" == "$BRANCH" ]] \
        || fail "el servidor no está en la rama $BRANCH (git checkout $BRANCH)"

    if [[ -z "$target" ]]; then
        target="$(git rev-parse "origin/$BRANCH")"
    elif [[ ! "$target" =~ ^[0-9a-f]{40}$ ]]; then
        fail "commit no válido: se espera un SHA completo de 40 caracteres"
    fi
    git merge-base --is-ancestor "$target" "origin/$BRANCH" 2>/dev/null \
        || fail "el commit $target no está en origin/$BRANCH"

    # Se comprueba antes de tocar nada: sin el permiso, el bot seguiría con el código viejo.
    if has_worker; then
        sudo -n -l /usr/bin/systemctl restart dra-lina-worker >/dev/null 2>&1 \
            || fail "falta el permiso para reiniciar dra-lina-worker (deploy/README.md, sección 7)"
    fi

    local before
    before="$(git rev-parse HEAD)"
    if git merge-base --is-ancestor "$target" HEAD \
        && [[ "$(cat "$OK_FILE" 2>/dev/null || true)" == "$before" ]]; then
        echo "Ya está desplegado ($(git log -1 --format='%h %s' HEAD)). Nada que hacer."
        return 0
    fi

    log "Código: $(git log -1 --format='%h' HEAD) -> $(git log -1 --format='%h %s' "$target")"
    git merge --ff-only --quiet "$target" \
        || fail "no se pudo avanzar el código: ¿hay cambios hechos a mano en el servidor? (git status)"

    log "Backend"
    cd "$APP_DIR/Backend"
    if changed_since_ok Backend/requirements.txt; then
        .venv/bin/pip install --quiet --disable-pip-version-check -r requirements.txt
    else
        echo "requirements.txt sin cambios: no se reinstala"
    fi
    # Las variables del backend (secretos incluidos) solo para las migraciones,
    # en una subshell: no llegan a npm ni al resto del script.
    (
        set -a
        # shellcheck disable=SC1090
        . "$ENV_FILE"
        set +a
        .venv/bin/flask db upgrade
    )

    log "Frontend"
    cd "$APP_DIR/frontend"
    if changed_since_ok frontend/package-lock.json || [[ ! -d node_modules ]]; then
        npm ci --no-audit --no-fund
    else
        echo "package-lock.json sin cambios: no se reinstala"
    fi
    # Se compila en la carpeta que no está en uso; la web sigue con la otra
    # hasta el reinicio, y si la compilación falla no se toca nada.
    local current next
    current="$(sed -n 's/^NEXT_DIST_DIR=//p' "$DIST_FILE" 2>/dev/null || true)"
    if [[ "$current" == ".next-a" ]]; then next=".next-b"; else next=".next-a"; fi
    rm -rf "$next"
    NEXT_DIST_DIR="$next" INTERNAL_API_URL="http://127.0.0.1:5000" npm run build
    [[ -f "$next/BUILD_ID" ]] \
        || fail "la compilación no quedó en $next (¿next.config.ts sin NEXT_DIST_DIR?); la web sigue con la versión anterior"
    printf 'NEXT_DIST_DIR=%s\n' "$next" > "$DIST_FILE.tmp"
    mv "$DIST_FILE.tmp" "$DIST_FILE"

    log "Reiniciando servicios"
    sudo -n /usr/bin/systemctl restart dra-lina-api dra-lina-web
    if has_worker; then
        sudo -n /usr/bin/systemctl restart dra-lina-worker
    fi

    log "Comprobando"
    wait_for "http://127.0.0.1:5000/api/health" || fail "la API no responde: journalctl -u dra-lina-api -n 50"
    wait_for "http://127.0.0.1:3000/" || fail "la web no responde: journalctl -u dra-lina-web -n 50"
    if has_worker; then
        sleep 5  # si falla al arrancar, systemd ya lo muestra
        systemctl is-active --quiet dra-lina-worker \
            || fail "el bot de WhatsApp no arrancó: journalctl -u dra-lina-worker -n 50"
        echo "OK dra-lina-worker"
    fi

    git rev-parse HEAD > "$OK_FILE"
    log "Desplegado $(git log -1 --format='%h %s' HEAD)"
}

main "$@"; exit
