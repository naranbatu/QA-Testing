# claude-with-testing — Mobile QA plugin (Claude Code)

QA инженерүүдэд зориулсан Claude Code plugin. Платформ: **Android, iOS (simulator), TV/STB**.

- **Jira → Maestro:** ticket-ийн acceptance criteria-аас тест (flow) автоматаар бичнэ.
- **Тест ажиллуулах:** Android, iOS, TV/STB дээр ажиллуулж, screenshot, log, JUnit тайлан цуглуулна.
- **Арын хэсгийг харах:** QA-д харагддаггүй **network** хүсэлтүүд (алдаа, удаан, давхардсан, cache-гүй хүсэлт) болон **cache/storage** (SharedPreferences, SQLite, plist, HTTP cache, logout-ийн дараа token үлдсэн эсэх) шалгана.
- **Аюулгүй байдал:** APK-г [REA](https://github.com/morluto/rea)-аар, IPA-г тусгай скриптээр шалгана. Ажиллах үеийн log, network, storage-оос token/PII алдагдсан эсэхийг хайна (OWASP MASVS).
- **Jira тайлан:** comment, Bug, status-ыг **ноорог → таны батлалт → илгээх** дарааллаар хийнэ. Таны зөвшөөрөлгүйгээр Jira-д юу ч бичихгүй.

## 1. Шаардлагатай хэрэгслүүд

| Хэрэгсэл | Яагаад | Суулгах |
|---|---|---|
| Claude Code | Plugin ажиллах орчин | https://claude.com/claude-code |
| Maestro | Тест ажиллуулах | `curl -fsSL https://get.maestro.mobile.dev \| bash` |
| Java 17+ | Maestro, JADX | `brew install --cask temurin@17` |
| Android platform-tools (`adb`) | Android/TV төхөөрөмж | Android Studio → SDK Manager |
| Xcode | iOS simulator | App Store |
| Node.js 24.22.1+ (эсвэл 22.23.4+) | REA | `brew install node@24` |
| JADX | APK decompile (REA) | `brew install jadx` |
| mitmproxy | Network log | `brew install mitmproxy` |

`/qa-setup` команд эдгээрийг шалгаад дутууг нь хэлнэ. Өөрөө юу ч суулгахгүй.

## 2. Суулгах

Claude Code дотор:

```
/plugin marketplace add naranbatu/QA-Testing
/plugin install claude-with-testing@qa-testing
```

Дараа нь Claude Code-оо дахин эхлүүлээд Jira руу нэвтэрнэ:

```
/mcp
```
→ `atlassian`-ийг сонгоод **өөрийн** Atlassian бүртгэлээр нэвтэрнэ (OAuth). Token хадгалах шаардлагагүй. Jira-д ямар эрхтэй байгаа нь таны бүртгэлээс хамаарна.

Хэрэв claude.ai-ийн **Atlassian** connector аль хэдийн холбогдсон бол plugin түүнийг ашиглана. Энэ тохиолдолд `/mcp` дотор plugin-ий `atlassian` server тусдаа харагдахгүй, энэ нь хэвийн.

**Шинэчлэх** (шинэ хувилбар гарахад):
```
claude plugin marketplace update qa-testing
claude plugin update claude-with-testing@qa-testing
```
Дараа нь Claude Code-оо дахин эхлүүлнэ.

> ⚠️ Хэрэв REA-г тусад нь (`npx rea-agents setup` эсвэл `rea@rea` plugin-оор) суулгасан бол хоёр REA server зэрэг асна. Үүнийг `/qa-setup` анхааруулна.

## 3. Апп бүрийн тохиргоо

Аппын repo дотор `/qa-setup ANI` ажиллуулахад `.qa/config.yaml` асуулт асууж байж үүснэ:

```yaml
jira: { project: ANI, qa_status: "QA", pass_status: "DONE", fail_status: "TO DO" }
apps:
  android: { appId: mn.example.app, artifact: builds/*.apk }
  ios:     { appId: mn.example.app, artifact: builds/*.ipa }
  tv:      { appId: mn.example.app.tv, artifact: builds/*-tv.apk, device: "192.168.1.50:5555", input: dpad }
labels: { android: Android, ios: iOS, tv: STB, auto: qa-auto }
security: { block_pass_on: high }
network: { enabled: true, port: 8080 }
storage: { enabled: true }
```

`qa-reports/`-ийг аппын `.gitignore`-д нэмнэ үү. Тайланд хэрэглэгчийн өгөгдөл орсон байж болно.

## 4. Командууд — ердийн ажлын урсгал

| Команд | Юу хийх |
|---|---|
| `/qa-setup [PROJECT]` | Хэрэгслүүд, Jira холболтыг шалгаж, `.qa/config.yaml` үүсгэнэ |
| `/qa-ticket-to-flow ANI-123` | AC бүрээс `.maestro/ANI-123/<platform>/*.yaml` flow бичнэ |
| `/qa-run ANI-123 --platform android` | Тест ажиллуулж, log, network, storage цуглуулна. Тайлан: `qa-reports/ANI-123/` |
| `/qa-security builds/app.apk` | Build-ийн аюулгүй байдлын шалгалт → `security.md` |
| `/qa-inspect --har capture.har` | Charles/Proxyman/Chrome-оос авсан HAR, эсвэл storage хавтсыг шинжилнэ |
| `/qa-report ANI-123` | Jira comment, Bug, status-ын ноорог → батлах → илгээх |

Жишээ:
```
/qa-ticket-to-flow ANI-123
/qa-run ANI-123
/qa-security ANI-123
/qa-report ANI-123
```

Энгийн үгээр асууж болно: "ANI-123-ыг STB дээр тестлээд network алдаа байгаа эсэхийг хар".

## 5. Network ба cache-ийн тухай

| | Debug/staging build | Release build |
|---|---|---|
| Android/TV storage | ✅ Бүрэн | ❌ Харагдахгүй (run-as ажиллахгүй) |
| iOS simulator storage | ✅ | ✅ |
| HTTPS агуулга | ✅ (апп user CA-д итгэдэг бол) | ❌ Зөвхөн host нэрс |

Нэг удаагийн тохиргоо (CA сертификат суулгах): `plugins/claude-with-testing/skills/app-internals/references/proxy-setup.md`.
Тест дууссаны дараа, алдаа гарсан ч гэсэн plugin төхөөрөмжийн proxy-г **өмнөх утга руу нь буцаана**. Гараар буцаах бол: `adb shell settings put global http_proxy :0`.

## 6. Аюулгүй ажиллах дүрэм

- Зөвхөн компанийн өөрийн апп, тест хийхээр ирсэн build-ийг шалгана.
- Олдсон нууц утгыг үргэлж далдална (`eyJh****`). Бүтэн log, HAR, storage-ийг Jira-д хавсаргахгүй.
- Jira-д бичих бүх үйлдлийг **та баталсны дараа** л хийнэ.
- mitmproxy CA-г зөвхөн тестийн төхөөрөмжид суулгана. Хувийн утсанд суулгахгүй.

## 7. Алдаа засах

| Асуудал | Шийдэл |
|---|---|
| `OLD\|node` | REA-д Node 24.22.1+ хэрэгтэй: `brew upgrade node` |
| `WARN\|jadx` / `WARN\|rea-jadx` | REA-гийн APK decompile хийхэд `jadx-headless-mcp` 0.8.0 JAR хэрэгтэй: татаж аваад SHA-256 (`4b9a01c2…`)-ийг шалгаж, `export REA_JADX_MCP_JAR=/бүтэн/зам.jar` тохируулна. Энэ байхгүй ч `apk_static.py` manifest, сертификат, нууц түлхүүрийн үндсэн шалгалтыг хийнэ |
| `OK\|maestro` дээр "PATH-д алга" | Шинэ terminal нээх эсвэл `export PATH="$PATH:$HOME/.maestro/bin"` |
| Network HAR хоосон (0 хүсэлт), гэвч апп онлайн | Апп системийн proxy-г ашигладаггүй (Ktor CIO, `NO_PROXY` г.м.). Тайланд `sockets.json`-оос холбогдсон IP/host-ууд гарна. HTTPS-ийг харахын тулд хөгжүүлэгчдээс debug build-д proxy дэмжлэг нэмүүлнэ |
| `WARN\|rea-duplicate` | `rea uninstall` эсвэл `/plugin disable rea@rea` |
| Төхөөрөмжийн интернэт тасарсан | `adb shell settings put global http_proxy :0` |
| HTTPS харагдахгүй (debug build) | Хөгжүүлэгчээс `network_security_config`-д debug-overrides нэмүүлэх (proxy-setup.md) |
| Jira-д бичиж чадахгүй | Ноорог `qa-reports/<KEY>/jira-draft.md`-д хадгалагдана. Jira-ийн эрхээ шалгана уу |

## Хөгжүүлэгчдэд

```bash
python3 -m unittest discover -s plugins/claude-with-testing/scripts/tests -v
claude plugin validate --strict .
claude plugin validate --strict plugins/claude-with-testing
```
Дизайн: `docs/superpowers/specs/`, төлөвлөгөө: `docs/superpowers/plans/`. REA-гийн хувилбар `plugins/claude-with-testing/.mcp.json`-д тогтмол (pin) байгаа (`rea-agents@7.0.0`).
