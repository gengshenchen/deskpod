#!/usr/bin/env bash
# DeskPod V1.0 — Non-blocking Multi-Agent Hook Notifier
#
# Usage (wire into ~/.gemini/config/hooks.json, ~/.claude/settings.json, or CI scripts):
#   deskpod-notify.sh <agent> <running|waiting|success|error|info> [message] [progress]
#
# Examples:
#   deskpod-notify.sh agy running "Thinking & editing code..."
#   deskpod-notify.sh agy waiting "Waiting for your review"
#   deskpod-notify.sh claude error "Build failed on test_core"
#   DESKPOD_HOST=127.0.0.1:8088 ./scripts/deskpod-notify.sh agy success "All tests green" 100
#
# Never blocks or fails your Agent: runs in background with a 400ms max timeout.

set -u

AGENT="${1:-agent}"
LEVEL="${2:-info}"
MSG="${3:-}"
PROGRESS="${4:-}"

HOST="${DESKPOD_HOST:-deskpod.local}"
REPO="$(basename "${PWD}")"
AGENT_UPPER="$(printf '%s' "${AGENT}" | tr '[:lower:]' '[:upper:]')"
REPO_UPPER="$(printf '%s' "${REPO}" | tr '[:lower:]' '[:upper:]')"

ID="$(printf '%s:%s' "${AGENT}" "${REPO}" | tr '[:upper:]' '[:lower:]')"
TITLE="${AGENT_UPPER} · ${REPO_UPPER}"

if [ -z "${MSG}" ]; then
  case "${LEVEL}" in
    running) MSG="Working in ${REPO}..." ;;
    waiting) MSG="Waiting for your input in ${REPO}" ;;
    success) MSG="Task completed in ${REPO}" ;;
    error)   MSG="Action needed: error in ${REPO}" ;;
    *)       MSG="Update from ${AGENT} (${REPO})" ;;
  esac
fi

# Escape double quotes & backslashes safely for JSON
json_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

ESC_ID="$(json_escape "${ID}")"
ESC_TITLE="$(json_escape "${TITLE}")"
ESC_MSG="$(json_escape "${MSG}")"
ESC_LEVEL="$(json_escape "${LEVEL}")"

if [ -n "${PROGRESS}" ] && [[ "${PROGRESS}" =~ ^[0-9]+$ ]]; then
  PROG_JSON="${PROGRESS}"
else
  PROG_JSON="null"
fi

PAYLOAD="{\"id\":\"${ESC_ID}\",\"title\":\"${ESC_TITLE}\",\"msg\":\"${ESC_MSG}\",\"progress\":${PROG_JSON},\"level\":\"${ESC_LEVEL}\"}"

(
  curl -fsS --connect-timeout 0.25 --max-time 0.4 \
    -X POST "http://${HOST}/api/notify" \
    -H "Content-Type: application/json" \
    -d "${PAYLOAD}" >/dev/null 2>&1
) &

exit 0
