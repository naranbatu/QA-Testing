#!/usr/bin/env bash
# mitmproxy-оор network log (HAR) барих. Android/TV төхөөрөмжийн proxy-г тохируулж, stop үед
# ӨМНӨХ утгыг нь заавал сэргээнэ.
#
# Usage:
#   network_capture.sh start android|tv|ios <har_out> [port] [device_serial]
#   network_capture.sh stop  android|tv|ios <har_out> [device_serial]
# Гаралт: OK|… / MANUAL|… / SKIP|… (exit 0). Буруу аргумент: exit 2.
set -u

action="${1:-}"; platform="${2:-}"; har="${3:-}"
if [ -z "$action" ] || [ -z "$platform" ] || [ -z "$har" ]; then
  echo "usage: network_capture.sh start|stop android|tv|ios <har_out> [port] [device]" >&2
  exit 2
fi
case "$platform" in android|tv|ios) ;; *) echo "platform: android | tv | ios" >&2; exit 2 ;; esac

state_dir="$(dirname "$har")/.capture"
mkdir -p "$state_dir"

adb_for() { if [ -n "$1" ]; then adb -s "$1" "${@:2}"; else adb "${@:2}"; fi; }

host_ip() {
  local serial="$1"
  case "$serial" in emulator-*) echo "10.0.2.2"; return ;; esac
  local ip=""
  for ifc in en0 en1 en2; do
    ip="$(ipconfig getifaddr "$ifc" 2>/dev/null)"
    [ -n "$ip" ] && break
  done
  [ -z "$ip" ] && ip="$(hostname -I 2>/dev/null | awk '{print $1}')"
  echo "$ip"
}

if [ "$action" = "start" ]; then
  port="${4:-8080}"; device="${5:-}"
  if ! command -v mitmdump >/dev/null 2>&1; then
    echo "SKIP|mitmdump суугаагүй (brew install mitmproxy). Network log барихгүй."
    exit 0
  fi
  mitmdump -q --listen-port "$port" --set "hardump=$har" >"$state_dir/mitmdump.log" 2>&1 &
  echo $! > "$state_dir/mitmdump.pid"
  sleep 1
  if ! kill -0 "$(cat "$state_dir/mitmdump.pid")" 2>/dev/null; then
    echo "SKIP|mitmdump эхэлсэнгүй (port $port завгүй?): $(tail -1 "$state_dir/mitmdump.log")"
    exit 0
  fi
  if [ "$platform" = "ios" ]; then
    echo "MANUAL|mitmdump :$port ажиллаж байна. Simulator нь macOS-ийн proxy-г ашигладаг: QA зөвшөөрвөл Wi-Fi proxy-г 127.0.0.1:$port болгоно (stop үед буцаана)."
    exit 0
  fi
  prev="$(adb_for "$device" shell settings get global http_proxy 2>/dev/null | tr -d '\r')"
  case "$prev" in ""|null) prev=":0" ;; esac
  echo "$prev" > "$state_dir/prev_proxy"
  ip="$(host_ip "$device")"
  adb_for "$device" shell settings put global http_proxy "$ip:$port"
  echo "OK|proxy $ip:$port → $har (өмнөх proxy: $prev)"
  exit 0
fi

if [ "$action" = "stop" ]; then
  device="${4:-}"
  if [ "$platform" != "ios" ]; then
    prev=":0"
    [ -f "$state_dir/prev_proxy" ] && prev="$(cat "$state_dir/prev_proxy")"
    adb_for "$device" shell settings put global http_proxy "$prev"
    rm -f "$state_dir/prev_proxy"
  fi
  if [ -f "$state_dir/mitmdump.pid" ]; then
    pid="$(cat "$state_dir/mitmdump.pid")"
    # Background процесс SIGINT-ийг үл тоодог тул TERM илгээнэ; mitmproxy TERM дээр HAR-аа бичээд гарна.
    kill -TERM "$pid" 2>/dev/null
    for _ in $(seq 1 50); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
    kill -0 "$pid" 2>/dev/null && kill -KILL "$pid" 2>/dev/null
    rm -f "$state_dir/mitmdump.pid"
  fi
  if [ -f "$har" ]; then
    echo "OK|$har"
  else
    echo "SKIP|HAR файл үүссэнгүй"
  fi
  exit 0
fi

echo "action: start | stop" >&2
exit 2
