# `.qa/config.yaml`

```yaml
jira:
  project: ANI              # Jira project key
  qa_status: "QA"           # status a ticket is in when QA picks it up
  pass_status: "DONE"       # target after all AC pass
  fail_status: "TO DO"      # target when something fails
apps:
  android: { appId: mn.example.app, artifact: builds/*.apk }
  ios:     { appId: mn.example.app, artifact: builds/*.ipa }
  tv:      { appId: mn.example.app.tv, artifact: builds/*-tv.apk, device: "192.168.1.50:5555", input: dpad }
labels: { android: Android, ios: iOS, tv: STB, auto: qa-auto }
security:
  block_pass_on: high       # critical | high | medium — findings at/above block pass_status
network:
  enabled: true             # capture HAR with mitmproxy during /qa-run
  port: 8080
storage:
  enabled: true             # snapshot app storage before/after /qa-run (debuggable builds)
```

## Creating it (`/qa-setup`)
1. Ask which Jira project the app belongs to; read one recent ticket in that project and list the statuses/transitions seen.
2. Ask the QA to pick `qa_status`, `pass_status`, `fail_status` from that list.
3. Ask for each platform's appId (or read it: `aapt dump badging` / `Info.plist CFBundleIdentifier` / `adb shell pm list packages`), artifact glob and TV device address.
4. Show the YAML, write it after approval. Platforms the app doesn't have are omitted.
