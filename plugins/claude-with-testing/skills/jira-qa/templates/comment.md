**QA автомат тестийн үр дүн — {date}**
Build: {app_version} ({build_number})

| AC | Android | iOS | TV/STB |
|---|---|---|---|
| AC-1 {short} | ✅ PASS | ❌ FAIL ({bug_key}) | ➖ Тестлээгүй |

**Аюулгүй байдал:** Critical {n_critical} · High {n_high} · Medium {n_medium} · Low {n_low}
{top_findings_one_line_each}

**Network / Cache:** {network_storage_summary_or_"Цуглуулаагүй"}

Тайлан: `qa-reports/{key}/`
Санал болгож буй төлөв: **{target_status}**
