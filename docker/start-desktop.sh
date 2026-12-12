#!/usr/bin/env bash
set -eo pipefail

# VNC is private to the container. Compose exposes only the local browser port.
Xtigervnc :1 -geometry 1440x900 -depth 24 -localhost yes \
    -SecurityTypes None -rfbport 5901 &
vnc_pid=$!
desktop_pid=
web_pid=
cleanup() {
    kill "$vnc_pid" ${desktop_pid:+"$desktop_pid"} ${web_pid:+"$web_pid"} 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT

ready=false
for attempt in {1..100}; do
    if xdpyinfo -display :1 >/dev/null 2>&1; then
        ready=true
        break
    fi
    kill -0 "$vnc_pid" 2>/dev/null || { echo 'VNC failed to start.' >&2; exit 1; }
    sleep 0.1
done
if [ "$ready" != true ]; then
    echo 'Timed out waiting for the desktop display.' >&2
    exit 1
fi

dbus-run-session -- startxfce4 &
desktop_pid=$!
websockify --web=/usr/share/novnc "${NOVNC_LISTEN:-6080}" localhost:5901 &
web_pid=$!
wait -n "$vnc_pid" "$desktop_pid" "$web_pid"
