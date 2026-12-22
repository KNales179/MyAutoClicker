# Auto Clicker

Double-click **Auto Clicker** (the shortcut in this folder) to open it. You can copy the shortcut to your desktop.

## Keys
- **F6** (changeable): start / stop. It works while the game is focused.
- **F8**: saves the current mouse position as the fixed click spot.

## Hold mode (for Roblox "hold to claim")
Holds the button for *Hold for* seconds, lets go for *Release for* ms, then holds again.
Set *Hold for* a little longer than the claim takes, so each new claim gets a fresh hold.

## Macro tab (key sequences)
A list of steps that runs in order, then repeats on a timer:
- **Hold key**: press a key (A–Z, 0–9, arrows, Space, Shift…) for a set time.
- **Tap key**: one quick press. **Wait**: pause.
- **Clear** (under the steps) removes every step after asking.
- **Click**: Left or Right click at a set X/Y. Press **◎** on the step, put the mouse on the spot, press **F8**.
- **Saved macros**: type a name, press **Save**. Pick one from **Saved** and press **Load**; **✕** deletes it.
- **Run every**: counted from the start of each run. The status shows `NEXT IN m:ss` while it waits.
- **Default steps** (first run): hold E 2.2s, D 2.5s to the tree, tap F, A 2.5s back, every 6 min.
  Money caps at 10k and you earn about 15k per 9 min, so the cap fills in about 6 min.

Start it standing on the money spot, with the game window focused (press F6 in-game).
Keys are sent as hardware scan codes, which games read more reliably.

## Record a macro instead of building it
1. Press **● Record** under the steps. The button says *READY · PRESS F8*. Go to the game and get ready.
2. Press **F8**: recording starts (bronze dot, `REC 0:05 · 12` in the status).
3. Do your routine: keys and Left/Right clicks are recorded with their timing.
4. Press **F8** again to stop. Choose: replace your steps, add after them, or throw it away.

Presses under 0.15 s become *Tap key*, longer ones *Hold key*; clicks become *Click* at that spot; the gaps
become *Wait* steps (under 30 ms are dropped). Steps play one at a time, so keys you pressed together
play one after the other. The start key (F6) does nothing while recording.

## Click style (human-like clicks)
- **Record my click style** (Macro tab, card 04): click a moving circle 20 times. It measures how long you
  hold the button, how long you pause after reaching a spot, and how fast you move. **Save my style**.
- With **Human-like clicks** on, macro Click steps glide to their spot on a slight curve at your speed,
  pause like you do, then hold the click for a time drawn from your own recorded clicks.
- Until you record, it uses typical human timing (hold ~98 ms, pause ~130 ms).

## Look
- Every time box has a unit picker: ms, sec, min or hour.
- The DARK / LIGHT button at the top right switches theme. The first time it opens, it follows Windows.
- The style borrows from the I-Bell portfolio brand: fonts in `fonts/` (Unbounded, Onest, Martian Mono, all SIL OFL licensed). They load for this app only; nothing gets installed.

## Notes
- Settings are saved to `%APPDATA%\AutoClicker\settings.json`. Changes apply the next time you press Start.
- If a game runs as administrator, run the clicker as administrator too, or its clicks won't reach the game.
- Tests: `python -m unittest test_clicker -v`

## Building the .exe
```
powershell -ExecutionPolicy Bypass -File build.ps1
```
Runs the tests, then makes `dist\AutoClicker.exe` (one file, about 18 MB, no Python needed; fonts and icon are inside).
Settings still live in `%APPDATA%\AutoClicker\`; debug screenshots go in a `debug` folder next to the .exe.

The .exe isn't code-signed. On first run, Windows SmartScreen shows "Windows protected your PC": click
**More info → Run anyway**. PCs with **Smart App Control** on block unsigned apps completely; there, run
`auto_clicker.py` with Python (the `Auto Clicker` shortcut) instead.

## Putting it on GitHub
Commit the source (the `.gitignore` keeps `dist/`, `build/`, `.venv/` and `debug/` out), then attach
`dist\AutoClicker.exe` to a **Release** (repo page → Releases → Draft a new release → drag the .exe in).
