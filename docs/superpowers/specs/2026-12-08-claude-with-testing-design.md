# claude-with-testing — Дизайн (spec)

- Огноо: 2026-12-08
- Төлөв: Хянуулахаар хүлээж байна
- Хэрэглэгч: Mobile QA баг (Android, iOS, TV/STB)

## 1. Зорилго

QA инженер Claude Code дотроос дараах ажлыг нэг дор хийх plugin:

1. Jira ticket-ийн acceptance criteria (AC)-аас Maestro тест (flow) үүсгэх.
2. Тестийг Android, iOS (simulator), TV/STB дээр ажиллуулах.
3. Build (APK/IPA)-ийн аюулгүй байдлыг static болон runtime байдлаар шалгах. Static шалгалтад [REA](https://github.com/morluto/rea)-г ашиглана.
4. Үр дүнгээр Jira-д comment бичих, Bug үүсгэх, status шилжүүлэх. Энэ бүхнийг зөвхөн QA батласны дараа хийнэ.

**Хамрах хүрээнээс гадуур:** backend/API тест, web тест, iOS бодит төхөөрөмж, source code-ийн SAST, tvOS.

## 2. Хамаарал

| Хэрэгсэл | Зориулалт | Шалгах |
|---|---|---|
| Maestro CLI | Тест ажиллуулах | `maestro --version` |
| Java 17+ | Maestro, JADX | `java -version` |
| Android SDK `adb` | Android/STB төхөөрөмж, logcat | `adb version` |
| Xcode `xcrun simctl` | iOS simulator, log | зөвхөн macOS |
| Node.js 22.x (≥22.23.4) / 24.x (≥24.22.1) | REA MCP server | `node --version` |
| JADX (headless) | REA-ийн APK decompile | `rea doctor --provider jadx` |
| Jira Cloud | Atlassian remote MCP (OAuth) | `/mcp`-ээр холбогдсон эсэх |

Тэмдэглэл: энэ Mac дээр Node v24.20.0 суусан байгаа нь REA-гийн шаардлагаас (≥24.22.1) доогуур байна. Мөн Maestro суугаагүй байна. Эдгээрийг `/qa-setup` илрүүлж, засах командыг санал болгоно.

## 3. Бүтэц

```
claude-with-testing/                      ← Git marketplace repo
├─ .claude-plugin/marketplace.json
├─ README.md                              ← QA-д зориулсан, монгол хэлээр
├─ docs/superpowers/specs/…
└─ plugins/claude-with-testing/
   ├─ .claude-plugin/plugin.json
   ├─ .mcp.json                           ← atlassian (remote, OAuth) + rea (npx, pinned)
   ├─ commands/
   │  ├─ qa-setup.md
   │  ├─ qa-ticket-to-flow.md
   │  ├─ qa-run.md
   │  ├─ qa-security.md
   │  └─ qa-report.md
   ├─ skills/
   │  ├─ maestro-flows/SKILL.md (+ references/tv-dpad.md, selectors.md)
   │  ├─ jira-qa/SKILL.md (+ templates/bug.md, comment.md)
   │  └─ mobile-security/SKILL.md (+ references/checks.md, severity.md)
   ├─ agents/mobile-security-auditor.md
   └─ scripts/
      ├─ doctor.sh
      ├─ logcat-scan.sh                    ← stdin эсвэл файлаас regex-ээр хайна, JSON гаргана
      ├─ ios-static.sh                     ← IPA задлах, plist, entitlements, otool
      └─ tests/                            ← fixture + bats-гүй энгийн shell тест
```

### REA-г холбох арга
`.mcp.json` дотор `npx -y rea-agents@<X.Y.Z> mcp` гэсэн бичлэгээр хувилбарыг тогтмол (pin) холбоно. Хувилбарыг шинэчлэхдээ repo дотор PR-аар өөрчилнө. `/qa-setup` нь `~/.claude.json` эсвэл суусан plugin-уудын дунд өөр `rea` server байгаа эсэхийг шалгана. Хэрэв давхар байвал анхааруулна, учир нь хоёр server зэрэг асна. Plugin нь `rea setup`-ийг өөрөө хэзээ ч ажиллуулахгүй.

## 4. Тохиргоо — апп бүрийн repo дотор `.qa/config.yaml`

```yaml
jira:
  project: ANI
  qa_status: "QA"          # тест эхлэхээс өмнөх төлөв
  pass_status: "DONE"
  fail_status: "TO DO"
apps:
  android: { appId: mn.unitel.aniverse, artifact: builds/*.apk }
  ios:     { appId: mn.unitel.aniverse, artifact: builds/*.ipa }
  tv:      { appId: mn.unitel.aniverse.tv, artifact: builds/*-tv.apk, device: "192.168.1.50:5555", input: dpad }
labels: { android: Android, ios: iOS, tv: STB, auto: qa-auto }
security:
  block_pass_on: high      # энэ түвшнээс дээш илэрц байвал PASS status руу шилжүүлэхгүй
```

Jira-ийн workflow нь project бүрээр өөр (ANI: `TO DO/QA/DONE/ON HOLD`, LT: `DEVELOPMENT/Done` г.м.). Тиймээс статусын нэрийг кодонд бичихгүй. `/qa-setup` нь тухайн project-ийн transition-уудыг Jira-аас уншиж, QA-тай хамт энэ файлыг бөглөнө.

## 5. Командууд ба урсгал

### `/qa-setup`
`doctor.sh`-ийг ажиллуулна. Jira MCP холбогдсон эсэх, project-ийн status-уудыг шалгана. `.qa/config.yaml` байхгүй бол асуулт асууж үүсгэнэ. Юу ч автоматаар суулгахгүй, зөвхөн суулгах командыг санал болгоно.

### `/qa-ticket-to-flow <KEY> [--platform android|ios|tv|all]`
1. Ticket-ийн description, AC, хавсаргасан Figma/screenshot холбоосыг уншина.
2. AC бүрээр flow гаргана: `.maestro/<KEY>/<platform>/ac-<n>-<slug>.yaml`. Мөн `tags: [<KEY>, AC-<n>, <platform>]` нэмнэ.
3. Нийтлэг алхмуудыг `.maestro/_shared/`-ийн `runFlow`-оор дуудна.
4. Selector сонгох дараалал: `id` (testID/resource-id) → харагдах текст → координат. Координат ашигласан бол flow-д `# FRAGILE` тайлбар нэмнэ.
5. Хэрэв AC тодорхойгүй бол таамаглахгүй, QA-аас асууна.
6. Хэрэв төхөөрөмж холбогдсон бол `maestro hierarchy`-аар бодит id-уудыг шалгаад flow-г засна.

### `/qa-run <KEY|path> [--platform …]`
1. `maestro test --format junit --output qa-reports/<KEY>/<platform>/junit.xml --test-output-dir …` ажиллуулна.
2. Зэрэгцээд runtime log-ийг бичнэ:
   - Android/TV: `adb logcat --pid=<pid>`
   - iOS: `xcrun simctl spawn booted log stream --predicate 'process == "<exec>"'`
3. Ажиллаж дууссаны дараа `logcat-scan.sh`-ээр log-ийг шалгана (6.3-ыг үз).
4. Үр дүнг `qa-reports/<KEY>/summary.md`-д AC × платформ хүснэгт хэлбэрээр гаргана.
5. Хэрэв flow буруугаас (selector олдохгүй) унасан бол Bug гэж үзэхгүй, "flow засах шаардлагатай" гэж ангилна.

**TV/STB:** Эхлээд `adb connect <device>` хийнэ. Flow-д `tapOn` ашиглахгүй. Оронд нь `pressKey: Remote Dpad Up/Down/Left/Right/Center` болон `Back` ашиглаж, focus-ийг `assertVisible`-ээр шалгана.

### `/qa-security <apk|ipa|KEY>`
`mobile-security-auditor` subagent-аар ажиллана (6-р хэсгийг үз). Үр дүнг `qa-reports/<KEY>/security.md` болон `security.json`-д хадгална.

### `/qa-report <KEY>`
1. `summary.md` болон `security.json`-ийг уншина.
2. Ноорог бэлдэнэ: (a) comment, (b) Bug-уудын жагсаалт, (c) санал болгож буй status. Ноорог бүрийг QA-д харуулна.
3. QA тус бүрээр нь батална. Батлах сонголтууд: бүгдийг / сонгосныг / засаад / цуцлах.
4. Bug үүсгэхээс өмнө `project = X AND issuetype = Bug AND statusCategory != Done AND summary ~ "<түлхүүр үг>"` JQL-аар давхардал шалгана. Давхардал олдвол тухайн Bug-д comment нэмнэ.
5. Bug-ийг эх ticket-тэй "relates to" холбоосоор холбоно. Screenshot-уудыг хавсаргана.
6. Status-ыг тухайн ticket-ийн бодит transition-уудаас сонгоно. Нэр нь таарахгүй бол QA-аас асууна.

## 6. Аюулгүй байдлын шалгалт (mobile-security)

**Үндсэн дүрэм:**
- Зөвхөн компанийн өөрийн build-ийг шалгана (REA-гийн DISCLAIMER-ийн шаардлага).
- Олдсон нууц утгыг тайлан болон Jira-д **нууцалж** харуулна: эхний 4 тэмдэгтээс бусдыг `****` болгоно.
- Илэрц бүрт MASVS-ийн ангилал, нотлох баримт (файл/мөр/manifest элемент), засах зөвлөмж хавсаргана.

### 6.1 Android / TV (APK) — REA
| Шалгалт | REA хэрэгсэл | Severity |
|---|---|---|
| Release build-ийг debug сертификатаар гарын үсэг зурсан | inspect_apk_signature | Critical |
| Зөвхөн v1 гарын үсэг | inspect_apk_signature | Medium |
| `android:debuggable="true"` | manifest | Critical |
| `usesCleartextTraffic="true"` / NSC-д cleartext зөвшөөрсөн | manifest + res/xml | High |
| Permission-гүй exported activity/service/receiver/provider | manifest | High |
| `allowBackup="true"` | manifest | Medium |
| Hardcoded нууц (API key, AWS, Firebase, private key, JWT) | decompile + search | High (private key → Critical) |
| Бүх TLS-ийг хүлээн зөвшөөрсөн TrustManager / HostnameVerifier | search + decompile | Critical |
| WebView `addJavascriptInterface` + JS идэвхтэй | search | Medium |
| `http://` endpoint | search | Medium |
| Native .so-д PIE/NX/RELRO дутуу | inspect-binary-hardening | Low |
| minSdk < 24 | manifest | Low |
| Obfuscation байхгүй | class нэрс | Info |

### 6.2 iOS (IPA) — `ios-static.sh` + REA (Mach-O)
REA IPA-г тусгайлан дэмждэггүй. Тиймээс IPA-г задлаад `Payload/*.app`-ийг шалгана.

| Шалгалт | Хэрэгсэл | Severity |
|---|---|---|
| `get-task-allow = true` (debug build) | codesign -d --entitlements | Critical |
| `NSAllowsArbitraryLoads = true` | plutil | High |
| ATS exception domain-д HTTP зөвшөөрсөн | plutil | Medium |
| Hardcoded нууц (binary + plist + json) | strings + regex | High |
| PIE, stack canary, ARC дутуу | REA inspect-binary-hardening / otool | Low |
| Development provisioning profile | embedded.mobileprovision | Medium |

### 6.3 Runtime log (`logcat-scan.sh`, бүх платформ)
- **Илрүүлэх загварууд:** `Bearer <token>`, JWT (`eyJ…\.…\.…`), `password=`/`"password":`, OTP код, имэйл, Монгол утасны дугаар (`[6-9]\d{7}`), Luhn шалгалтыг давсан картын дугаар.
- **Severity:** token/password/картын дугаар → High, имэйл/утас → Medium.
- **Гаралт:** JSON массив `{rule, severity, line_no, masked_sample}`. Log-ийн бүтэн текстийг Jira руу хэзээ ч илгээхгүй.

### 6.4 Severity-ийн дүрэм
- **Critical / High:** Bug ноорог үүсгэнэ, PASS status руу шилжүүлэхийг блоклоно (`security.block_pass_on`).
- **Medium:** comment-д орно.
- **Low / Info:** зөвхөн тайланд орно.

## 7. Алдаа ба хязгаар
- **Хэрэгсэл дутуу:** тухайн шалгалтыг алгасаад тайланд "шалгагдаагүй, учир нь …" гэж бичнэ. Хэзээ ч чимээгүй PASS гэж тооцохгүй.
- **Jira-д бичих эрхгүй:** ноорогоо `qa-reports/<KEY>/jira-draft.md`-д хадгалаад QA-д мэдэгдэнэ.
- **Төхөөрөмж холбогдоогүй:** flow үүсгэх ажил үргэлжилнэ, run хэсгийг алгасна.
- **Хувилбар:** REA-гийн хувилбарыг pin хийнэ. Maestro-гийн хамгийн бага хувилбарыг README-д заана.

## 8. Plugin-ийг өөрийг нь тестлэх
- `claude plugin validate` — manifest, marketplace-ийг шалгана.
- `scripts/tests/`:
  - logcat-scan: fixture log-оос хүлээгдэж буй илэрцүүд гарч ирэх, нууцлалт ажиллах.
  - ios-static: жижиг fixture `.app` (plist + entitlements) дээр ажиллах.
- **Гар аргаар хийх smoke тест:** ANI project-ийн нэг ticket дээр бүх урсгалыг (ticket → flow → run → security → report) Jira-д бичихгүй горимоор турших.

## 9. Хэлний дүрэм
- QA-д харагдах бүх зүйл монгол хэлээр: командын гаралт, тайлан, Jira comment/Bug-ийн template, README.
- Skill болон agent-ийн дотоод заавар англиар бичигдэнэ (найдвартай ажиллуулахын тулд).

## 10. Нэмэлт: Network log ба Cache/Storage (2026-12-08)

QA-д харагддаггүй "арын хэсэг"-ийг ил гаргана. Шийдвэрүүд: mitmproxy-аар автоматаар барих + Charles/Proxyman-ийн HAR-ийг import хийх. Debug болон release build хоёуланг дэмжинэ, build-ийн төрлийг автоматаар тодорхойлно.

### 10.1 Network (HAR)
- **Барих (`/qa-run`, `network.enabled`):**
  - `mitmdump -p <port> --set hardump=qa-reports/<KEY>/<platform>/network.har`
  - Android/TV: `adb shell settings put global http_proxy <mac-ip>:<port>`. Emulator дээр `10.0.2.2:<port>`.
  - **Proxy-г заавал буцаана:** `adb shell settings put global http_proxy :0`. Энэ алхам алдаа гарсан ч ажиллах ёстой.
  - iOS simulator macOS-ийн proxy-г ашигладаг. `networksetup`-аар системийн тохиргоог өөрчлөхөөс өмнө QA-аас заавал зөвшөөрөл авна, дараа нь буцаана. Эсвэл QA өөрөө Proxyman-аар бичээд HAR import хийнэ.
- **CA сертификат:**
  - iOS simulator: `xcrun simctl keychain booted add-root-cert ~/.mitmproxy/mitmproxy-ca-cert.pem`
  - Android: QA өөрөө user CA суулгана (заавар README-д).
  - Release build user CA-д итгэдэггүй. Тиймээс HTTPS-ийн агуулга харагдахгүй, зөвхөн host болон CONNECT-ууд харагдана. Тайланд үүнийг "HTTPS агуулга харагдсангүй (release build)" гэж тэмдэглэнэ.
- **Шинжилгээ (`har_analyze.py`):**
  - Ерөнхий тоо: нийт хүсэлт, host тус бүрээр.
  - Алдаа: 4xx/5xx, хамгийн удаан хүсэлтүүд (> `slow_ms`, анхдагч утга 2000), том хариу (> 1 MB).
  - Давхардсан ижил GET (cache ажиллахгүй байгаагийн шинж).
  - Static resource-д cache header (`Cache-Control`/`ETag`/`Expires`) байхгүй.
  - Аюулгүй байдал: `http://` хүсэлт → High; URL query дотор token/нууц → High; request/response body-д нууц/PII (`secret_rules`) → High/Medium; `Set-Cookie` дээр `Secure`/`HttpOnly` дутуу → Medium.
- **Import:** `/qa-inspect --har <file.har>`. Charles, Proxyman, Chrome-оос export хийсэн HAR файлыг уншина.

### 10.2 Cache / Storage
- **Snapshot (`storage_snapshot.sh`):** `/qa-run`-ийн өмнө ба дараа ажиллана.
  - Android/TV: `adb exec-out run-as <pkg> tar c .` → `storage-<before|after>.tar`. Зөвхөн debuggable build дээр ажиллана. Release build бол алгасаад шалтгааныг нь бичнэ.
  - iOS simulator: `xcrun simctl get_app_container booted <bundle> data` → `Library/`, `Documents/`, `tmp/`-ийг хуулна.
- **Шинжилгээ (`storage_analyze.py`):**
  - Хэмжээ: хавтас тус бүрийн хэмжээ (cache, databases, shared_prefs, Preferences, Caches г.м.), хамгийн том файлууд.
  - Өөрчлөлт: before/after-ийн ялгаа (шинэ файл, өссөн хэмжээ).
  - Нууц/PII: SharedPreferences XML, plist, JSON дотор (`secret_rules`) → High (MASVS-STORAGE-1).
  - SQLite: хүснэгт, мөрийн тоо, text баганын эхний 200 мөрийг шалгана (`sqlite3` stdlib).
  - HTTP cache (OkHttp `journal`, iOS `Cache.db`) байгаа эсэх, хэмжээ.
  - **Logout шалгалт:** logout хийсний дараах snapshot-д token үлдсэн бол → High.
- Олдсон утгуудыг нууцална (§6-ийн адил). Файлын бүтэн агуулгыг тайлан болон Jira-д оруулахгүй.

### 10.3 Тайлан
`qa-reports/<KEY>/<platform>/network.json|md`, `storage.json|md`. Jira comment-д "Network / Cache" мөр нэмэгдэнэ. Аюулгүй байдлын илэрцүүд нь §6.4-ийн severity-ийн дүрмээр шийдэгдэнэ.

## 11. Бодит туршилтын сургамж (2026-12-08, Aniverse 1.0.0-432, ANI-117)

Plugin-ийг Android emulator дээр guest хэрэглэгчээр бүрэн ажиллуулахад илэрсэн зүйлс, тэдгээрийг хэрхэн засварласан:

| Илэрсэн зүйл | Засвар |
|---|---|
| REA 7.0.0-ийн APK decompile нь brew-ийн `jadx` биш, `REA_JADX_MCP_JAR` (jadx-headless-mcp 0.8.0)-ыг шаарддаг | `apk_static.py` (aapt2 + apksigner) үндсэн шалгалт болсон. REA-г гүнзгий шалгалтад ашиглана. Doctor-т `rea-jadx` шалгалт нэмсэн |
| Апп системийн proxy-г огт ашигладаггүй байсан тул HAR хоосон гарсан | `app_sockets.py` (`/proc/net` uid-аар). HAR хоосон үед "барьж чадсангүй" гэж тайлагнах дүрэм нэмсэн |
| Төхөөрөмжийн бүх log-ийг шалгахад Maestro-гийн driver "password: false" гэх мэт 3440 хуурамч илэрц үүсгэсэн | Log-ийг `--uid`-аар бичдэг болсон. `password` дүрэм boolean/null утгыг илэрц гэж үзэхгүй болсон |
| SQLite WAL горимд хүснэгтүүд хоосон харагдсан | DB-г `-wal`/`-shm`-тэй нь хуулж уншдаг болсон |
| Firebase SDK-ийн JWT-г High гэж тэмдэглэсэн | SDK файлуудыг Info болгосон |
| APK-ийн `http://` жагсаалтад string-ийн хэлтэрхий, сангийн хаягууд орсон | TLD-ийн жагсаалт болон сангийн хостын ignore жагсаалт нэмсэн |
| `extendedWaitUntil: notVisible` контент ачаалагдахаас өмнө шууд давж байсан | Flow-ийн дүрэм: эхлээд `optional` хүлээлт, дараа нь `assertNotVisible` |
| Maestro нь `~/.maestro/bin`-д суусан ч PATH-д байхгүй байсан | Doctor үүнийг илрүүлдэг болсон |
