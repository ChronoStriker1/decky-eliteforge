# EliteForge for Decky Loader (BC-250 / Linux)

Configure your **Xbox Elite Wireless Controller Series 2** directly inside Steam Game Mode on your AMD BC-250 (CachyOS), Steam Deck, or any Linux machine running Decky Loader — without needing Windows or the Xbox Accessories app.

Built from [ChronoStriker1/EliteForge](https://github.com/ChronoStriker1/EliteForge) (macOS) and its verified GIP/0x4D protocol notes derived from [lemonxah/xbelite2](https://github.com/lemonxah/xbelite2).

## Features

- **Read & write all 3 onboard controller profile slots** (Slots 1–3) over USB with full read-back verification and automatic reload.
- **Quick Paddle Editor right in the Quick Access Menu (QAM)** plus a **Full-Screen Game Mode Editor** (`/eliteforge`).
- **Remap all 4 back paddles** (`P1` Upper Right, `P2` Lower Right, `P3` Upper Left, `P4` Lower Left) — bind to any button, assign as Shift, or unmap them.
- **Remap A/B/X/Y, D-pad, LB/RB, LS/RS clicks**, plus **Shift button and full second (Shift) mapping layer**.
- **Trigger-to-keyboard key mappings** (HID usages, matching Xbox Accessories encoding).
- **Stick response curves & dead zones** (`Default`, `Aggressive`, `Instant`, `Delay`, `Smooth`, or custom 3-point curve fine-tuning, `0–40%` dead zone via first curve point, and Invert Y-axis per stick).
- **Trigger activation range sliders** (`0–100%` saturation per trigger, preserving stick saturation bytes).
- **4-motor vibration strength** (`Left Grip`, `Right Grip`, `Left Trigger`, `Right Trigger`) with live **Test Vibration**.
- **Xbox button LED color & brightness** with curated swatches, RGB sliders, and live **Color Preview**.
- **Profile Library** saved on-device with `.elitesetup` / `.eliteprofile` JSON import & export compatible with macOS EliteForge.
- **Controller Name** editing (up to 15 UTF-16 characters).
- **Live Input & Paddle Tester** (shows both processed `0x20` and raw `0x0C` sticks/triggers, active slot, and physical hair-trigger lock switch positions).
- **Stick & Trigger Health Check** (rest drift measurement, 72-sector 360° reach radar, and suggested dead zone).
- **Hardware Calibration (`0x1E`)** for Left Stick, Right Stick, Left Trigger, and Right Trigger using the Xbox Accessories app sequence.

## How USB access works in Game Mode

Hardware profiles can only be read and written over **USB** (the same requirement as Windows and macOS; Bluetooth does not expose the `0x4D` vendor commands).

Unlike macOS, Linux lets the backend detach `xpad` from interface 0 (`libusb-1.0.so.0` via Python `ctypes` — zero external Python packages required) and immediately reattach it without resetting the controller:

- **While editing profiles:** `xpad` stays attached so your Elite Series 2 navigates Steam Game Mode normally.
- **When reading, saving, testing vibration, or previewing LEDs:** EliteForge briefly detaches `xpad`, runs the USB command, and immediately reattaches `xpad` so Steam regains your controller automatically.
- **When saving while on Profile 1/2/3:** The Elite Series 2 only accepts writes on **Profile 0 (Default)** (no profile LED lit). EliteForge prompts you to press the controller's physical Profile button and automatically completes the save as soon as Default is selected.
- **During Live Input Test / Stick Check / Calibration:** EliteForge holds USB continuously. Hold **View + Menu for 1.5 seconds** at any time to immediately release the controller back to Steam (it also auto-releases when you leave the screen or after an idle watchdog timeout).

## Build & Package

```bash
pnpm install
pnpm run test:py     # 38 Python protocol, codec, session & backend tests
pnpm run typecheck   # TypeScript strict check
pnpm run package     # Builds dist/index.js and creates out/decky-eliteforge.zip
```

## Install on BC-250

### Option 1: Decky Loader UI ("Install Plugin from ZIP")
1. Enable Developer Mode in Decky Loader settings.
2. Copy `out/decky-eliteforge.zip` to your BC-250 and install it from Decky's **Install Plugin from ZIP** option.

### Option 2: SSH deploy script
```bash
scripts/install-bc250.sh BC250
```

## License & Credits

- Code is MIT licensed (see [LICENSE](LICENSE)).
- Controller silhouette and paddle geometry in `src/components/ControllerSvg.tsx` are derived from EliteForge's `ControllerArt.swift`, traced from ["Xbox One Elite Wireless Controller Series 2 (Model 1797)"](https://commons.wikimedia.org/wiki/File:Xbox_One_Elite_Wireless_Controller_Series_2_(Model_1797).jpg) and underside photo by mliu92 ([CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)).
- Protocol implementation builds on [ChronoStriker1/EliteForge](https://github.com/ChronoStriker1/EliteForge) and [lemonxah/xbelite2](https://github.com/lemonxah/xbelite2).
