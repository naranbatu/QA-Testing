#!/usr/bin/env bash
# QA орчны шалгалт. Мөр бүр: STATUS|tool|found|hint  (STATUS: OK MISSING OLD WARN SKIP)
# Сүүлийн мөр: SUMMARY|ok=N|problems=M. Юу ч суулгахгүй, үргэлж exit 0.
set -u

ok=0
problems=0

report() { # status tool found hint
  printf '%s|%s|%s|%s\n' "$1" "$2" "$3" "$4"
  case "$1" in
    OK|SKIP) ok=$((ok + 1)) ;;
    *) problems=$((problems + 1)) ;;
  esac
}

# version_ge A B  -> true when A >= B (dotted numeric)
version_ge() {
  local IFS=.
  local -a a=($1) b=($2)
  local i x y
  for i in 0 1 2; do
    x=${a[i]:-0}; y=${b[i]:-0}
    ((10#$x > 10#$y)) && return 0
    ((10#$x < 10#$y)) && return 1
  done
  return 0
}

have() { command -v "$1" >/dev/null 2>&1; }

# Maestro (суулгагч нь ~/.maestro/bin-д тавьж зөвхөн shell rc-д PATH нэмдэг)
if have maestro; then
  report OK maestro "$(maestro --version 2>/dev/null | head -1)" ""
elif [ -x "$HOME/.maestro/bin/maestro" ]; then
  report OK maestro "$("$HOME/.maestro/bin/maestro" --version 2>/dev/null | tail -1)" "PATH-д алга: \$HOME/.maestro/bin/maestro-г бүтэн замаар дуудна"
else
  report MISSING maestro "" "curl -fsSL https://get.maestro.mobile.dev | bash"
fi

# Java >= 17
java_out=""
have java && java_out="$(java -version 2>&1 | head -1)"
java_ver="$(printf '%s' "$java_out" | sed -n 's/.*version "\([^"]*\)".*/\1/p')"
if [ -z "$java_ver" ]; then
  report MISSING java "" "brew install --cask temurin@17"
else
  major="${java_ver%%.*}"
  [ "$major" = "1" ] && major="$(printf '%s' "$java_ver" | cut -d. -f2)"
  if [ "${major:-0}" -ge 17 ] 2>/dev/null; then
    report OK java "$java_ver" ""
  else
    report OLD java "$java_ver" "Java 17+ хэрэгтэй: brew install --cask temurin@17"
  fi
fi

# adb
if have adb; then
  report OK adb "$(adb version 2>/dev/null | head -1)" ""
else
  report MISSING adb "" "Android SDK platform-tools суулгаад PATH-д нэмнэ үү"
fi

# xcrun (iOS simulator) — зөвхөн macOS
if [ "$(uname -s)" = "Darwin" ]; then
  if have xcrun && xcrun simctl help >/dev/null 2>&1; then
    report OK xcrun "simctl" ""
  else
    report MISSING xcrun "" "Xcode суулгаад: sudo xcode-select -s /Applications/Xcode.app"
  fi
else
  report SKIP xcrun "" "iOS шалгалт зөвхөн macOS дээр"
fi

# Node.js — REA: 22.x>=22.23.4, 24.x>=24.22.1, >=26.12.1
if have node; then
  nv="$(node --version 2>/dev/null)"; nv="${nv#v}"
  nmajor="${nv%%.*}"
  node_ok=1
  case "$nmajor" in
    22) version_ge "$nv" 22.23.4 || node_ok=0 ;;
    24) version_ge "$nv" 24.22.1 || node_ok=0 ;;
    26) version_ge "$nv" 26.12.1 || node_ok=0 ;;
    *) [ "${nmajor:-0}" -gt 26 ] 2>/dev/null || node_ok=0 ;;
  esac
  if [ "$node_ok" = 1 ]; then
    report OK node "$nv" ""
  else
    report OLD node "$nv" "REA-д Node 22.23.4+, 24.22.1+ эсвэл 26.12.1+ хэрэгтэй"
  fi
else
  report MISSING node "" "brew install node@24"
fi

have npx && report OK npx "" "" || report MISSING npx "" "Node.js-тэй хамт суудаг"
have python3 && report OK python3 "$(python3 --version 2>&1)" "" || report MISSING python3 "" "xcode-select --install"

# JADX (REA-ийн APK decompile) — заавал биш
if have jadx; then
  report OK jadx "$(jadx --version 2>/dev/null | head -1)" ""
else
  report WARN jadx "" "APK decompile-д хэрэгтэй: brew install jadx"
fi

# REA-ийн APK decompile нь jadx-headless-mcp JAR шаардана (brew jadx биш)
if [ -n "${REA_JADX_MCP_JAR:-}" ] && [ -f "$REA_JADX_MCP_JAR" ]; then
  report OK rea-jadx "$REA_JADX_MCP_JAR" ""
else
  report WARN rea-jadx "" "REA decompile-д REA_JADX_MCP_JAR хэрэгтэй (jadx-headless-mcp 0.8.0, SHA-256 4b9a01c2…). Байхгүй бол apk_static.py ашиглана"
fi

# mitmproxy (network log) — заавал биш
if have mitmdump; then
  report OK mitmdump "$(mitmdump --version 2>/dev/null | head -1)" ""
else
  report WARN mitmdump "" "Network log-д хэрэгтэй: brew install mitmproxy"
fi

# Давхар REA server
dup=""
if [ -f "$HOME/.claude.json" ] && have python3; then
  dup="$(python3 -I -c 'import json,sys
try:
    d=json.load(open(sys.argv[1]))
except Exception:
    sys.exit(0)
print("yes" if "rea" in (d.get("mcpServers") or {}) else "")' "$HOME/.claude.json")"
fi
if [ -z "$dup" ] && [ -f "$HOME/.claude/plugins/installed_plugins.json" ] \
   && grep -q '"rea@' "$HOME/.claude/plugins/installed_plugins.json"; then
  dup="yes"
fi
if [ -n "$dup" ]; then
  report WARN rea-duplicate "" "REA өөр газар бүртгэлтэй: хоёр server асна. 'rea uninstall' эсвэл rea plugin-ийг disable хийнэ үү"
fi

printf 'SUMMARY|ok=%s|problems=%s\n' "$ok" "$problems"
exit 0
