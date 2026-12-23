#!/usr/bin/env bash
# ClauseWise — run the whole development stack with one command.
#
#   ./dev.sh           check everything, start what is not running, show a status table, keep running
#                      (Ctrl+C stops what this script started; MySQL and Ollama keep running)
#   ./dev.sh status    only check and show the status table
#   ./dev.sh stop      stop the services this script started (ChromaDB, API, worker, frontend)
#
# Logs: .dev/logs/<service>.log  ·  Never prints values from backend/.env.
# Written for macOS (bash 3.2): MySQL from the official installer, Ollama from Homebrew or the app.

set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
STATE="$ROOT/.dev"
LOGS="$STATE/logs"
PIDS="$STATE/pids"
VENV="$BACKEND/.venv/bin"
MYSQL_DAEMON="com.oracle.oss.mysql.mysqld"

# ---------- output helpers ----------
if [ -t 1 ]; then G=$'\e[32m'; R=$'\e[31m'; Y=$'\e[33m'; B=$'\e[1m'; D=$'\e[2m'; N=$'\e[0m'; else G= R= Y= B= D= N=; fi
ok()   { printf "  ${G}✓${N} %s\n" "$*"; }
warn() { printf "  ${Y}!${N} %s\n" "$*"; }
bad()  { printf "  ${R}✗${N} %s\n" "$*"; }
step() { printf "\n${B}%s${N}\n" "$*"; }
die()  { bad "$*"; exit 1; }

# Connect to the port instead of using lsof: without sudo, lsof cannot see MySQL (it runs as another user).
# "localhost" tries IPv4 and IPv6; Vite may listen on ::1 only.
listening() { nc -z -G 2 localhost "$1" >/dev/null 2>&1; }

# wait_for <seconds> <command...> — run the command every second until it succeeds
wait_for() {
  local secs=$1; shift
  local i=0
  while [ "$i" -lt "$secs" ]; do
    "$@" >/dev/null 2>&1 && return 0
    sleep 1; i=$((i + 1))
  done
  return 1
}

# A non-secret setting from backend/.env (or its default). Only these keys are ever read.
env_setting() {
  local key=$1 default=$2 value
  value=$(grep -E "^${key}=" "$BACKEND/.env" 2>/dev/null | tail -1 | cut -d= -f2- | sed 's/[[:space:]]*#.*//; s/^"//; s/"$//')
  echo "${value:-$default}"
}

LLM_PROVIDER=$(env_setting LLM_PROVIDER ollama)
LLM_MODEL=$(env_setting LLM_MODEL llama3)

# ---------- health checks (used by start and status) ----------
# Another project can sit on the same port and answer the same paths, so check that it IS ClauseWise.
is_our_api()      { curl -s -m 3 "http://127.0.0.1:$1/api/v1/openapi.json" | grep -q '"title":"ClauseWise'; }
is_our_frontend() { curl -s -m 3 "http://localhost:$1/" | grep -qi '<title>[^<]*ClauseWise'; }

# pick_port <check> <ports...> — the port where ClauseWise already runs, else the first free one
pick_port() {
  local check=$1 port; shift
  for port in "$@"; do "$check" "$port" && { echo "$port"; return; }; done
  for port in "$@"; do listening "$port" || { echo "$port"; return; }; done
  echo "$1"
}
API_PORT=$(pick_port is_our_api 8000 8010 8011 8012)
WEB_PORT=$(pick_port is_our_frontend 5173 5174 5175 5176)

api_health()      { curl -s -m 3 "http://127.0.0.1:$API_PORT/api/v1/health"; }
api_ok()          { is_our_api "$API_PORT" && api_health | grep -q '"database":"ok"'; }
chroma_ok()       { curl -s -m 3 -o /dev/null -f http://127.0.0.1:8001/api/v2/heartbeat; }
# The page is ours, and its /api proxy reaches our API (not another project's)
frontend_ok()     { is_our_frontend "$WEB_PORT" &&
                    [ "$(curl -s -m 3 "http://localhost:$WEB_PORT/api/v1/health")" = "$(api_health)" ]; }
ollama_ok()       { curl -s -m 3 -o /dev/null -f http://127.0.0.1:11434/api/tags; }
model_ok()        { curl -s -m 3 http://127.0.0.1:11434/api/tags | grep -q "\"name\":\"${LLM_MODEL}[\":]"; }
worker_pid() {      # the worker whose working directory is this project's backend
  local pid
  for pid in $(pgrep -f "app.workers.processor"); do
    lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | grep -qx "n$BACKEND" && { echo "$pid"; return; }
  done
}

status_table() {
  step "Status"
  if listening 3306; then ok "MySQL         running on :3306"; else bad "MySQL         stopped"; fi
  if [ "$LLM_PROVIDER" = "ollama" ]; then
    if ollama_ok && model_ok; then ok "Ollama        running, model ${LLM_MODEL} ready"
    elif ollama_ok; then bad "Ollama        running, but model ${LLM_MODEL} is missing (ollama pull ${LLM_MODEL})"
    else bad "Ollama        stopped"; fi
  else
    ok "LLM           provider ${LLM_PROVIDER} (Ollama not needed)"
  fi
  if chroma_ok; then ok "ChromaDB      running on 127.0.0.1:8001"; else bad "ChromaDB      not responding on :8001"; fi
  if api_ok; then ok "API           http://localhost:$API_PORT  (database ok · docs at /docs)"
  elif is_our_api "$API_PORT"; then bad "API           up, but unhealthy: $(api_health)"
  else bad "API           not running"; fi
  if [ -n "$(worker_pid)" ]; then ok "Worker        running (pid $(worker_pid))"; else bad "Worker        not running (uploads would stay \"processing\")"; fi
  if frontend_ok; then ok "Frontend      ${B}http://localhost:$WEB_PORT${N}"; else bad "Frontend      not running"; fi
}

all_ok() {
  listening 3306 && chroma_ok && api_ok && [ -n "$(worker_pid)" ] && frontend_ok &&
    { [ "$LLM_PROVIDER" != "ollama" ] || { ollama_ok && model_ok; }; }
}

# ---------- stopping ----------
stop_started() {
  [ -f "$PIDS" ] || { echo "  Nothing was started by dev.sh."; return 0; }
  local name pid
  while read -r name pid; do
    if kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null && echo "  stopping $name (pid $pid)"
    fi
  done < "$PIDS"
  # the worker finishes its current job first; give everything up to 15 s
  local i=0
  while [ $i -lt 15 ]; do
    local alive=0
    while read -r name pid; do kill -0 "$pid" 2>/dev/null && alive=1; done < "$PIDS"
    [ $alive -eq 0 ] && break
    sleep 1; i=$((i + 1))
  done
  while read -r name pid; do
    kill -0 "$pid" 2>/dev/null && { kill -KILL "$pid" 2>/dev/null; warn "$name did not stop in time; killed"; }
  done < "$PIDS"
  rm -f "$PIDS"
  ok "Stopped. (MySQL and Ollama keep running.)"
}

# ---------- starting ----------
# start_bg <name> <dir> <command...> — run in the background, log to .dev/logs/<name>.log, remember the pid
start_bg() {
  local name=$1 dir=$2; shift 2
  : > "$LOGS/$name.log"
  ( cd "$dir" && exec "$@" ) >> "$LOGS/$name.log" 2>&1 &
  echo "$name $!" >> "$PIDS"
}

show_log_tail() { printf "${D}"; tail -n 15 "$LOGS/$1.log" 2>/dev/null | sed 's/^/      /'; printf "${N}"; }

preflight() {
  step "1. Checking the project"
  [ -x "$VENV/python" ] && ok "Python virtual env (backend/.venv)" || die "backend/.venv is missing — see README › Backend setup"
  [ -f "$BACKEND/.env" ] && ok "backend/.env present" || die "backend/.env is missing — copy backend/.env.example and fill it in"
  [ -d "$FRONTEND/node_modules" ] && ok "frontend packages installed" || {
    warn "frontend/node_modules missing — running npm install"; (cd "$FRONTEND" && npm install) || die "npm install failed"; }
  command -v tesseract >/dev/null && ok "Tesseract (OCR for scanned PDFs)" || warn "Tesseract not installed — scanned PDFs won't be read (brew install tesseract)"
}

start_mysql() {
  step "2. MySQL"
  if listening 3306; then ok "already running"; return; fi
  warn "MySQL is stopped. Starting it — macOS will ask for your Mac password."
  sudo launchctl kickstart "system/$MYSQL_DAEMON" 2>/dev/null ||
    sudo launchctl bootstrap system "/Library/LaunchDaemons/$MYSQL_DAEMON.plist" ||
    die "could not start MySQL (System Settings › MySQL › Start, then run ./dev.sh again)"
  wait_for 30 listening 3306 && ok "started" || die "MySQL did not start within 30 s"
}

check_database() {
  step "3. Database"
  local out
  if out=$(cd "$BACKEND" && "$VENV/python" -m scripts.check_db 2>&1); then ok "app user can connect"
  else bad "cannot connect:"; echo "$out" | sed 's/^/      /'; exit 1; fi
  if (cd "$BACKEND" && "$VENV/alembic" current 2>/dev/null) | grep -q "(head)"; then ok "schema up to date"
  else
    warn "new migrations found — applying them"
    (cd "$BACKEND" && "$VENV/alembic" upgrade head) >> "$LOGS/migrations.log" 2>&1 && ok "migrations applied" ||
      { bad "migration failed (see .dev/logs/migrations.log)"; exit 1; }
  fi
}

start_ollama() {
  step "4. AI model (${LLM_PROVIDER})"
  if [ "$LLM_PROVIDER" != "ollama" ]; then ok "using ${LLM_PROVIDER}; Ollama not needed"; return; fi
  if ! ollama_ok; then
    if [ -d /Applications/Ollama.app ]; then open -a Ollama
    elif command -v ollama >/dev/null; then start_bg ollama "$ROOT" ollama serve
    else die "Ollama is not installed (brew install ollama)"; fi
    wait_for 30 ollama_ok && ok "Ollama started" || die "Ollama did not start within 30 s"
  else ok "Ollama running"; fi
  if model_ok; then ok "model ${LLM_MODEL} ready"
  else
    warn "model ${LLM_MODEL} not downloaded — pulling it now (several GB, one time only)"
    ollama pull "$LLM_MODEL" && ok "model ${LLM_MODEL} ready" || die "ollama pull ${LLM_MODEL} failed"
  fi
}

start_services() {
  step "5. App services"
  # ChromaDB listens on 127.0.0.1 only (CVE-2026-45829, see README) — never add --host 0.0.0.0
  if chroma_ok; then ok "ChromaDB already running"
  else
    listening 8001 && die "port 8001 is used by something that is not ChromaDB"
    start_bg chroma "$BACKEND" "$VENV/chroma" run --path storage/chroma --host 127.0.0.1 --port 8001
    wait_for 30 chroma_ok && ok "ChromaDB started" || { bad "ChromaDB did not start"; show_log_tail chroma; exit 1; }
  fi

  if api_ok; then ok "API already running"
  else
    is_our_api "$API_PORT" && die "the API is running on :$API_PORT but is not healthy: $(api_health)"
    listening "$API_PORT" && die "ports 8000 and 8010-8012 are all used by other programs"
    [ "$API_PORT" = 8000 ] || warn "port 8000 is used by another program — using $API_PORT"
    start_bg api "$BACKEND" "$VENV/uvicorn" app.main:app --port "$API_PORT" --reload --reload-dir app --no-proxy-headers
    wait_for 60 api_ok && ok "API started" || { bad "API did not become healthy"; show_log_tail api; exit 1; }
  fi

  if [ -n "$(worker_pid)" ]; then ok "worker already running"
  else
    start_bg worker "$BACKEND" "$VENV/python" -m app.workers.processor
    sleep 3
    [ -n "$(worker_pid)" ] && ok "worker started" || { bad "worker exited"; show_log_tail worker; exit 1; }
  fi

  if frontend_ok; then ok "frontend already running"
  else
    is_our_frontend "$WEB_PORT" && die "a ClauseWise frontend on :$WEB_PORT does not reach the API on :$API_PORT — stop it and run ./dev.sh again"
    listening "$WEB_PORT" && die "ports 5173-5176 are all used by other programs"
    [ "$WEB_PORT" = 5173 ] || warn "port 5173 is used by another program — using $WEB_PORT"
    start_bg frontend "$FRONTEND" env API_PORT="$API_PORT" "$FRONTEND/node_modules/.bin/vite" --port "$WEB_PORT" --strictPort
    wait_for 30 frontend_ok && ok "frontend started" || { bad "frontend did not start"; show_log_tail frontend; exit 1; }
  fi
}

# Stay in the foreground: report a crash, stop our services on Ctrl+C.
watch_services() {
  if [ ! -s "$PIDS" ]; then
    printf "\nEverything was already running, so there is nothing for this window to manage.\n"
    printf "Stop the services from the terminals that started them, or close those terminals.\n"
    return
  fi
  trap 'printf "\n"; step "Stopping"; stop_started; exit 0' INT TERM
  printf "\n${B}Ready.${N} Logs: .dev/logs/  ·  ${B}Ctrl+C${N} stops ChromaDB, the API, the worker and the frontend.\n"
  local name pid
  while true; do
    sleep 5
    while read -r name pid; do
      if ! kill -0 "$pid" 2>/dev/null; then
        bad "$name stopped unexpectedly. Last lines of .dev/logs/$name.log:"; show_log_tail "$name"
        grep -v "^$name " "$PIDS" > "$PIDS.tmp"; mv "$PIDS.tmp" "$PIDS"
      fi
    done < "$PIDS"
  done
}

mkdir -p "$LOGS"
case "${1:-start}" in
  status) status_table; all_ok ;;
  stop)   step "Stopping"; stop_started ;;
  start)
    printf "${B}ClauseWise — starting the development stack${N}\n"
    if [ -f "$PIDS" ]; then   # forget pids from an earlier run that are gone
      while read -r name pid; do kill -0 "$pid" 2>/dev/null && echo "$name $pid"; done < "$PIDS" > "$PIDS.tmp"
      mv "$PIDS.tmp" "$PIDS"
    fi
    preflight; start_mysql; check_database; start_ollama; start_services
    status_table
    all_ok || { warn "Something is not healthy — see above and .dev/logs/"; }
    watch_services ;;
  *) echo "Usage: ./dev.sh [start|status|stop]"; exit 2 ;;
esac
