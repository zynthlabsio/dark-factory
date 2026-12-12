#!/usr/bin/env bash
# Rekam layar headless: Xvfb 1920x1080 + openbox + ffmpeg x11grab.
# Teruji 12 Des 2026 dengan band-desktop 0.6.3 (evidence/band-desktop-xvfb-test.mp4).
# openbox WAJIB: tanpa window manager jendela band-desktop bergeser keluar layar.
# Pemakaian: ./record_room.sh <durasi_detik> <output.mp4> -- <perintah GUI>
set -euo pipefail
DUR="${1:?durasi detik}"; OUT="${2:?output mp4}"; shift 2
[ "${1:-}" = "--" ] && shift
DISP=":99"
Xvfb "$DISP" -screen 0 1920x1080x24 &
XVFB_PID=$!
trap 'kill $XVFB_PID 2>/dev/null || true' EXIT
sleep 2
DISPLAY="$DISP" openbox &
sleep 2
if [ "$#" -gt 0 ]; then
  DISPLAY="$DISP" WEBKIT_DISABLE_DMABUF_RENDERER=1 LIBGL_ALWAYS_SOFTWARE=1 "$@" &
  APP_PID=$!; sleep 10
fi
DISPLAY="$DISP" ffmpeg -y -f x11grab -video_size 1920x1080 -framerate 15 \
  -i "$DISP" -t "$DUR" -c:v libx264 -pix_fmt yuv420p "$OUT"
[ -n "${APP_PID:-}" ] && kill "$APP_PID" 2>/dev/null || true
echo "terekam: $OUT"
