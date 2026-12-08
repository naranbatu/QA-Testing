#!/usr/bin/env bash
# Аппын дотоод storage-ийн хуулбар авах.
# Usage: storage_snapshot.sh android|ios <appId> <out_dir> [device_serial|sim_udid]
# Гаралт: "OK|<out_dir>" эсвэл "SKIP|<шалтгаан>" (exit 0). Буруу аргумент: exit 2.
# Android: зөвхөн debuggable build (run-as). iOS: зөвхөн simulator.
set -u

platform="${1:-}"; app="${2:-}"; out="${3:-}"; device="${4:-}"
if [ -z "$platform" ] || [ -z "$app" ] || [ -z "$out" ]; then
  echo "usage: storage_snapshot.sh android|ios <appId> <out_dir> [device]" >&2
  exit 2
fi

case "$platform" in
  android|tv)
    adb_cmd=(adb)
    [ -n "$device" ] && adb_cmd=(adb -s "$device")
    if ! "${adb_cmd[@]}" shell run-as "$app" true >/dev/null 2>&1; then
      echo "SKIP|run-as боломжгүй: build debuggable биш эсвэл апп суугаагүй ($app)"
      exit 0
    fi
    mkdir -p "$out"
    tarfile="$(mktemp -t qa-storage).tar"
    if ! "${adb_cmd[@]}" exec-out run-as "$app" tar cf - . > "$tarfile" 2>/dev/null \
       || ! tar xf "$tarfile" -C "$out" 2>/dev/null; then
      rm -f "$tarfile"
      echo "SKIP|storage татаж чадсангүй ($app)"
      exit 0
    fi
    rm -f "$tarfile"
    ;;
  ios)
    target="${device:-booted}"
    container="$(xcrun simctl get_app_container "$target" "$app" data 2>/dev/null)"
    if [ -z "$container" ] || [ ! -d "$container" ]; then
      echo "SKIP|Simulator дээр аппын container олдсонгүй ($app)"
      exit 0
    fi
    mkdir -p "$out"
    for d in Library Documents tmp; do
      [ -d "$container/$d" ] && cp -R "$container/$d" "$out/"
    done
    ;;
  *)
    echo "platform: android | tv | ios" >&2
    exit 2
    ;;
esac

echo "OK|$out"
exit 0
