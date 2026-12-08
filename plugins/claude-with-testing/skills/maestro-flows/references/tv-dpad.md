# TV / STB (Android TV based set-top boxes)

- Connect: `adb connect <ip>:5555`, then `maestro --device <ip>:5555 test …`.
- There is no touch. Do **not** use `tapOn` (it may "work" on some boxes but does not reflect real users).
- Navigation keys:
  ```yaml
  - pressKey: Remote Dpad Down
  - pressKey: Remote Dpad Up
  - pressKey: Remote Dpad Left
  - pressKey: Remote Dpad Right
  - pressKey: Remote Dpad Center   # OK / select
  - pressKey: Back
  - pressKey: Home
  ```
  Media keys when the ticket is about playback: `Remote Media Play Pause`, `Remote Media Next`, `Remote Media Previous`, `Remote Media Fast Forward`, `Remote Media Rewind`, `Remote Media Stop`.
- After each move, prove where focus is: `assertVisible: { id: "...", focused: true }` (or the highlighted title text).
- Use `repeat: { times: N, commands: [ - pressKey: Remote Dpad Right ] }` for rails instead of long copy-pasted key lists.
- Playback: wait with `extendedWaitUntil` on the player UI, then assert the player is not showing an error; long playback checks belong in manual QA.
- Label TV bugs with the config `labels.tv` value (usually `STB`).
