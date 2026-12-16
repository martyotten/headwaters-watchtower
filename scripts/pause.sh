#!/usr/bin/env bash
# Soft switch. Every Function checks WATCHTOWER_PAUSED first and exits without work.
#   scripts/pause.sh       pause
#   scripts/pause.sh off   resume
set -euo pipefail
source "$(dirname "$0")/_common.sh"
VALUE=true; [[ "${1:-on}" == "off" ]] && VALUE=false
az functionapp config appsettings set -g "$RG" -n "$APP" --settings WATCHTOWER_PAUSED=$VALUE -o none
echo "WATCHTOWER_PAUSED=$VALUE on $APP"
