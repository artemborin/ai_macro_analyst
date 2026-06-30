#!/usr/bin/env bash
#
# Daily macro-analyst pipeline scheduler.
#
# Usage:
#   ./run_scheduled.sh              # run pipeline now
#   ./run_scheduled.sh --install    # install cron job (weekdays 7:00 AM)
#   ./run_scheduled.sh --uninstall  # remove cron job
#   ./run_scheduled.sh --status     # show cron job status
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="${MACRO_ANALYST_LOG_DIR:-$SCRIPT_DIR/logs}"
CONDA_BASE="${MACRO_ANALYST_CONDA_BASE:-${CONDA_BASE:-}}"
CONDA_ENV="${MACRO_ANALYST_CONDA_ENV:-macro-analyst}"
NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
CRON_SCHEDULE="${MACRO_ANALYST_CRON_SCHEDULE:-0 7 * * 1-5}"
CRON_MARKER="# macro-analyst-daily"

log_file() {
    local today
    today="$(date +%Y-%m-%d)"
    echo "$LOG_DIR/pipeline_${today}.log"
}

init_runtime() {
    # Cron starts with a minimal PATH. Load the same Node/Codex runtime used by
    # the interactive shell so agent steps do not fall back to /usr/local/bin.
    if [[ -n "${NVM_DIR:-}" && -s "$NVM_DIR/nvm.sh" ]]; then
        # shellcheck source=/dev/null
        source "$NVM_DIR/nvm.sh"
        nvm use --silent default
    fi

    # Source conda when a base path is provided. Otherwise rely on conda being
    # available on PATH, which is common in interactive shells and CI.
    if [[ -n "${CONDA_BASE:-}" && -s "$CONDA_BASE/etc/profile.d/conda.sh" ]]; then
        # shellcheck source=/dev/null
        source "$CONDA_BASE/etc/profile.d/conda.sh"
    fi
}

run_pipeline() {
    mkdir -p "$LOG_DIR"
    local logfile
    logfile="$(log_file)"

    echo "$(date '+%Y-%m-%d %H:%M:%S') — Pipeline starting" | tee -a "$logfile"

    init_runtime

    cd "$SCRIPT_DIR"

    echo "Runtime: node=$(command -v node 2>/dev/null || true) ($(node -v 2>/dev/null || echo n/a))" | tee -a "$logfile"
    echo "Runtime: codex=$(command -v codex 2>/dev/null || true)" | tee -a "$logfile"

    # Load .env if present
    if [[ -f .env ]]; then
        set -a
        # shellcheck source=/dev/null
        source .env
        set +a
    fi

    conda run -n "$CONDA_ENV" python src/data/run_daily.py "$@" 2>&1 | tee -a "$logfile"
    local exit_code=${PIPESTATUS[0]}

    if [[ $exit_code -eq 0 ]]; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') — Pipeline finished OK" | tee -a "$logfile"
    else
        echo "$(date '+%Y-%m-%d %H:%M:%S') — Pipeline finished with errors (exit $exit_code)" | tee -a "$logfile"
    fi

    # Prune logs older than 30 days
    find "$LOG_DIR" -name 'pipeline_*.log' -mtime +30 -delete 2>/dev/null || true

    return $exit_code
}

install_cron() {
    # Remove existing entry if present, then add
    local cron_line="$CRON_SCHEDULE mkdir -p $LOG_DIR && $SCRIPT_DIR/run_scheduled.sh >> $LOG_DIR/cron.log 2>&1 $CRON_MARKER"
    local existing
    existing="$(crontab -l 2>/dev/null || true)"

    if echo "$existing" | grep -qF "$CRON_MARKER"; then
        echo "Updating existing cron job..."
        existing="$(echo "$existing" | grep -vF "$CRON_MARKER")"
    fi

    echo "$existing
$cron_line" | crontab -

    echo "Cron job installed: $CRON_SCHEDULE (weekdays at 7:00 AM)"
    echo "Logs: $LOG_DIR/"
    echo ""
    echo "To change the schedule, edit CRON_SCHEDULE in this script and re-run --install."
}

uninstall_cron() {
    local existing
    existing="$(crontab -l 2>/dev/null || true)"

    if echo "$existing" | grep -qF "$CRON_MARKER"; then
        echo "$existing" | grep -vF "$CRON_MARKER" | crontab -
        echo "Cron job removed."
    else
        echo "No cron job found."
    fi
}

show_status() {
    echo "=== Cron job ==="
    local existing
    existing="$(crontab -l 2>/dev/null || true)"
    if echo "$existing" | grep -qF "$CRON_MARKER"; then
        echo "$existing" | grep -F "$CRON_MARKER"
    else
        echo "Not installed. Run: ./run_scheduled.sh --install"
    fi

    echo ""
    echo "=== Recent logs ==="
    if [[ -d "$LOG_DIR" ]]; then
        ls -lt "$LOG_DIR"/pipeline_*.log 2>/dev/null | head -5 || echo "No logs yet."
    else
        echo "No logs directory yet."
    fi
}

case "${1:-run}" in
    --install)
        install_cron
        ;;
    --uninstall)
        uninstall_cron
        ;;
    --status)
        show_status
        ;;
    run|--data-only|--agents-only|--agent-provider|--model|--dry-run|--example-root)
        # Pass all args through to the pipeline (strip leading "run" if present)
        if [[ "${1:-}" == "run" ]]; then
            shift
        fi
        run_pipeline "$@"
        ;;
    --help|-h)
        head -9 "$0" | tail -7
        ;;
    *)
        echo "Unknown option: $1"
        echo "Usage: ./run_scheduled.sh [--install|--uninstall|--status|--help]"
        exit 1
        ;;
esac
