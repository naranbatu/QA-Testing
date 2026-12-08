# Selector priority

1. **id** — Android `resource-id` / React Native `testID` / iOS `accessibilityIdentifier`.
   ```yaml
   - tapOn:
       id: "login_button"
   ```
2. **Visible text** — exact or regex; prefer stable strings (not prices, dates, counters).
   ```yaml
   - tapOn: "Нэвтрэх"
   - assertVisible:
       text: "Сайн байна уу.*"
   ```
   Apps are localized (mn/en). If the ticket names a language, set it first; otherwise prefer ids.
3. **Relative** — when only a neighbour is stable: `below:`, `rightOf:`, `childOf:`.
4. **Coordinates (last resort)** — `point: "50%,90%"` with `# FRAGILE: <reason>`.

If ids are missing on important elements, note it in the run summary as a testability request for developers.
