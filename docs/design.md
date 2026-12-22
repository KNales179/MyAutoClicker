# Auto Clicker — design (2026-12-22)

## Why
Personal Windows auto clicker for games (mainly Roblox). Standard features, plus a
Hold mode that releases and re-presses on a timer, because Roblox "hold to claim"
prompts only count a hold that *starts* after the claim becomes available.

## Approaches
1. **Python + tkinter, packaged to one .exe with PyInstaller** — chosen. Python 3.11 already installed, no extra runtime, easy to tweak.
2. AutoHotkey script — needs AHK installed, clunky multi-mode settings UI.
3. C# WinForms — cleanest exe but requires installing the .NET SDK first.

## Features
- Mouse button: Left / Middle / Right
- Click type: Single / Double / Hold
- Speed (Single/Double): Fast mode slider 10–1000 ms, or Slow mode in seconds
- Hold settings: hold for X s, release for Y ms, repeat. Speed is disabled in Hold mode.
- Click number: Unlimited, or stop after N actions (a hold counts as one)
- Click location: wherever the cursor is, or fixed X/Y (F8 captures cursor position)
- Delay: pre-delay before starting; random extra 0..R ms per cycle; "emulate human click" (varied press length + small interval jitter)
- Global start/stop hotkey, F1–F12 except F8 (default F6), works while a game is focused
- Settings saved to %APPDATA%\AutoClicker\settings.json

## Implementation notes (builder's calls)
- Clicks via Win32 `SendInput`; global hotkeys by polling `GetAsyncKeyState` (no admin, no extra packages).
- Button is always released when stopping mid-hold.
- Settings are read when Start is pressed; changes apply on the next start.

## UI v2 (2026-12-22)
- I-Bell look from the portfolio (not v2): violet accent, bronze, square corners, ruled cards, light/dark.
- Segmented buttons instead of radio dots; a unit picker (ms/sec/min/hour) on every time field.
- Fast/Slow speed modes replaced by one "Click every [n] [unit]" field, since the unit covers both.

## Macro mode (2026-12-22)
- Clicker / Macro tabs. Macro = step list (Hold key, Tap key, Wait, Click), max 12 steps, reorder/delete.
- Repeat every N [unit], start-to-start; forever or N loops; optional start delay (default 3 s).
- Keys via SendInput scan codes; a held key is always released on stop.
- Bakery routine is the default step list (no preset button); 6 min default because money caps (10k) before the 9 min bake cycle ends.

## Not in scope (for now)
Record & Replay, Auto Scroll.
