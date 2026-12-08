# Proxy & CA one-time setup (mitmproxy)

1. Install: `brew install mitmproxy`. Run `mitmdump` once and stop it: this creates `~/.mitmproxy/mitmproxy-ca-cert.pem`.
2. Mac and device must be on the same network (STB/phone Wi-Fi = Mac Wi-Fi). Emulators use `10.0.2.2` automatically.

## Android phone / TV-STB (debug/staging builds)
- The app must trust user CAs in debug — `res/xml/network_security_config.xml`:
  ```xml
  <network-security-config>
    <debug-overrides><trust-anchors><certificates src="user"/></trust-anchors></debug-overrides>
  </network-security-config>
  ```
  If HTTPS shows only CONNECT tunnels on a debug build, ask developers to add this (debug only).
- Install the CA: `adb push ~/.mitmproxy/mitmproxy-ca-cert.cer /sdcard/Download/` → Settings → Security → Encryption & credentials → Install a certificate → CA certificate. On STBs without that menu, use an emulator/phone for network checks or ask developers for a build with the cert bundled in `res/raw` (debug only).
- Certificate pinning in the app blocks interception even on debug builds; report "pinning идэвхтэй" as Info (that is good for production).

## iOS simulator
`xcrun simctl keychain booted add-root-cert ~/.mitmproxy/mitmproxy-ca-cert.pem` (affects only that simulator).

## Safety
- The scripts restore the device proxy to its previous value on stop. Manual reset if needed: `adb shell settings put global http_proxy :0`.
- Never install the mitmproxy CA on personal phones used for banking; use test devices.
