# ZMK Dongle Battery Desktop

A Windows and macOS desktop app for viewing the battery levels of the left and
right halves of a ZMK split keyboard. The USB dongle is powered by the host and
relays battery-history data from both keyboard halves over BLE.

The app reads the dongle over USB serial using ZMK Studio RPC. It does not read
the dongle's battery level. Reported values are the latest battery-history
entries recorded by each keyboard half, not live voltage measurements.

## Features

- Windows and macOS support through a cross-platform USB serial library.
- Left/right battery cards with vector outlines for Corne, Sweep, Lily58, Sofle,
  and a generic split layout.
- A custom polling interval. The default is 60 minutes; choose any number of
  minutes or hours instead of a fixed set of presets.
- Manual refresh and optional system-tray operation.
- USB serial port selection when multiple devices are present.

## Firmware requirements

The dongle must run a ZMK build that supports the custom Studio RPC protocol
and exposes the `zmk__battery_history` subsystem. The dongle and both keyboard
halves must have the battery-history module enabled; the halves relay their
history through the dongle.

The original implementation documents the expected firmware configuration and
module at [ericklv/zmk-dongle-battery-dux-shell](https://github.com/ericklv/zmk-dongle-battery-dux-shell#requirements).
The app cannot enable this firmware feature on an already-built keyboard.

## Run from source

Requires Python 3.10 or newer.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS:
source .venv/bin/activate
python -m pip install -e .
python -m zmk_dongle_battery
```

Select the USB serial port exposed by the dongle, choose the keyboard layout,
and press **Refresh**. The app remembers the selected layout and polling
interval. If the dongle is not listed, use **Rescan** after connecting it.

Close the window to keep the app available in the system tray; use the tray
menu's **Quit** action to exit. If another program (such as ZMK Studio) has the
serial port open, close it before refreshing.

## Build standalone apps

PyInstaller can package the app on its target operating system:

```bash
python -m pip install -e ".[build]"
pyinstaller --noconfirm --clean --windowed --name ZmkDongleBattery \
  src/zmk_dongle_battery/__main__.py
```

Build on Windows for a Windows executable and on macOS for a macOS app bundle.
The GitHub Actions workflow builds both platforms and tests the protocol code.

## Development

```bash
python -m pip install -e ".[test]"
pytest
```

## Keyboard outlines and attribution

Corne, Sofle, and Lily58 outline data is adapted from the outline definitions
in the original Dux Shell widget. Sweep's simplified outline is traced from
the Sweep v2.2 plate edge-cut design. See
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) and `licenses/` for source
and license notices. Keyboard outlines are illustrative and are not intended
as manufacturing files.

## License

This project is distributed under the GNU Affero General Public License
version 3 or later. See [`LICENSE`](LICENSE).
