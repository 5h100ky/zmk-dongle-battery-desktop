# ZMK Dongle Battery Desktop

A Windows and macOS app that reads the most recent battery-history entries
from both halves of a ZMK split keyboard through its USB dongle. The dongle
acts as the ZMK split central and relays the halves' data over BLE. The app
uses the dongle's USB serial port and custom ZMK Studio RPC; it does not
display the dongle's own battery level or measure live voltage.

It supports Corne, Sweep, Lily58, Sofle, and generic illustrative outlines,
manual refresh, adjustable polling, and an optional system tray.

## 1. Prepare the keyboard firmware

This application does **not** create or flash firmware. Standard ZMK firmware
alone is not sufficient. You need a working dongle-central split setup, a
compatible ZMK fork with custom Studio RPC, and the battery-history module on
the dongle **and** both halves. Start with the ZMK configuration repository
for your own hardware, and back it up before changing its manifest or flashing.

The following is an integration example, not a complete configuration for
every keyboard. See the [battery-history module](https://github.com/cormoran/zmk-module-battery-history)
and the [original implementation's firmware requirements](https://github.com/ericklv/zmk-dongle-battery-dux-shell#firmware).
The module and fork evolve: use mutually compatible revisions and pin tested
commits in your own configuration for reproducible builds.

### Add the module and compatible ZMK fork

Merge the following into your existing `config/west.yml` manifest. Keep your
other required remotes and projects, and replace the existing `zmk` project
entry rather than adding a second one:

```yaml
manifest:
  remotes:
    - name: cormoran
      url-base: https://github.com/cormoran
  projects:
    - name: zmk-module-battery-history
      remote: cormoran
      revision: main
    - name: zmk
      remote: cormoran
      revision: main+dya
      import:
        file: app/west.yml
  self:
    path: config
```

`main+dya` is an example custom-protocol fork revision documented by the
original implementation, not a guarantee of compatibility with future module
revisions. Resolve and pin a compatible pair before relying on a build.

### Configure all three firmware builds

Add these options to the configuration applied to **each** of the dongle,
left half, and right half:

```conf
CONFIG_ZMK_BATTERY_REPORTING=y
CONFIG_SETTINGS=y
CONFIG_ZMK_BATTERY_HISTORY=y
CONFIG_ZMK_SPLIT_RELAY_EVENT=y
```

Additionally, apply these options to the **dongle central**:

```conf
CONFIG_ZMK_STUDIO=y
CONFIG_ZMK_BATTERY_HISTORY_STUDIO_RPC=y
```

Put the options in the appropriate `.conf` files for your configuration. A
shared `config/<keyboard>.conf` may apply to all builds, while a
dongle-specific shield `.conf` can hold the Studio options; exact file names
and layering depend on your board/shield setup. Do not copy placeholder
names literally. Check the build's final `zephyr/.config` or build logs to
confirm the options actually took effect. The halves also need working
board-specific battery sensing and reporting; the module cannot add a
missing battery sensor.

Enable the `studio-rpc-usb-uart` snippet on the dongle build so it exposes
Studio over USB. For example, add `snippet` to the **existing dongle entry**
in your `build.yaml` (some configurations use `build.yml`):

```yaml
include:
  - board: <your-dongle-board>
    shield: <your-dongle-shield>
    snippet: studio-rpc-usb-uart
  - board: <your-left-board>
    shield: <your-left-shield>
  - board: <your-right-board>
    shield: <your-right-shield>
```

Preserve any other fields and shields required by your actual build. If Studio
locking is enabled and the dongle reports `unlock required`, use your
firmware's configured Studio unlock behavior before connecting; this app
does not unlock the dongle.

### Build, flash, and check

1. Commit and push your ZMK configuration and run its usual ZMK GitHub Actions
   build, or build locally using your existing ZMK/west setup. Inspect errors
   and Kconfig warnings; resolve dependency or revision incompatibilities
   instead of assuming the options were enabled.
2. Download the build artifacts and flash the matching dongle, left, and
   right firmware to their respective controllers using your board's normal
   bootloader procedure. Do not flash one board's image to another. See the
   [ZMK build and flash guide](https://zmk.dev/docs/user-setup).
3. Power both halves and establish their normal split connection to the
   dongle. Allow each half to record a battery-history entry. Plug the dongle
   into the computer with a **data-capable** USB cable.
4. Confirm the dongle exposes a USB serial port and that the app can read
   both halves as described below. A successful firmware build alone does not
   prove that the correct images were flashed or that BLE relay works.

History updates depend on the module's recording interval and thresholds.
Its `CONFIG_ZMK_BATTERY_SKIP_IF_USB_POWERED` option is enabled by default
when applicable, so charging over USB may leave the displayed entry stale.
Unplug the half and allow a new entry to be recorded; optionally configure
that option to `n` on the halves if recording while USB-powered is desired.
See the module's Kconfig for the options and defaults for your pinned revision.

## 2. Run on the computer

### Standalone app

If a build is available under [Releases](../../releases), download the ZIP for
your OS, extract it, and open `ZmkDongleBattery.exe` on Windows or
`ZmkDongleBattery.app` on macOS. Choose `macos-arm64` for Apple Silicon or
`macos-intel` for Intel Macs. Python is not required. The builds are unsigned
and not notarized, so Windows or macOS may display a security warning. If macOS
blocks the app, check Privacy & Security in System Settings.

If there is no release yet, after a successful **Build desktop apps** run,
download the ZIP from that run's **Artifacts** on GitHub Actions. Artifact
downloads require a GitHub login and expire after the retention period.
Builds are produced on each target OS; verify USB access on your own computer.

### Open in a browser

Open the [web battery monitor](https://5h100ky.github.io/zmk-dongle-battery-desktop/)
in current Chrome or Edge, choose **Connect USB dongle**, and select the dongle's
serial port. The static page is hosted on GitHub Pages and communicates directly
between your browser and the USB port you choose; serial data is not uploaded to
a server. If the site has not been published or Pages is not enabled for the
repository, you can open `index.html` from the downloaded artifact directly.
If the browser blocks local-file access, serve the `web/` directory from
localhost instead, for example with `python -m http.server 8000 --directory web`.
The browser will ask for permission to access the serial port.

The browser version automatically refreshes while the page is open and the dongle
is connected. It reads once after connecting, then uses the selected interval,
which defaults to 1 hour and supports 1–10,080 minutes or 1–596 hours. It has no
tray icon and cannot refresh in the background after the page is closed. Source 1
is the left half and source 2 is the right; values are the last entries saved by
the firmware, not live battery measurements. Use the standalone app for tray
indicators or background use.

### Run from source

Python 3.10 or newer is required. Download or clone this repository, then
open a terminal in its root directory. The following commands create an
isolated Python virtual environment **inside this repository** and use its
Python directly; activation is optional.

### Windows (PowerShell)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m zmk_dongle_battery
```

If `py -3` selects a Python older than 3.10, use a Python 3.10+ installation
explicitly. If the dongle does not appear as a COM port, check Device Manager,
the USB cable, the flashed firmware and the board/vendor's driver instructions.

### macOS (Terminal)

```sh
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m zmk_dongle_battery
```

Use a Python 3.10+ interpreter if `python3 --version` is older. To activate
the environment instead, run `source .venv/bin/activate`, then use `python`
and `python -m pip`; run `deactivate` when finished. No administrator
privileges should be needed to install into the virtual environment.

### macOS host with a virtual machine

A Python virtual environment is not a virtual machine and does not change USB
ownership. For Windows in Parallels, VMware, UTM, or another VM, install and
run the app **inside the guest** using the Windows instructions, and attach
the physical dongle's USB device to that guest using the VM's USB passthrough
controls. Merely sharing the keyboard as an input device is not sufficient:
the guest must see its Studio serial interface as a COM port. USB passthrough
availability and drivers depend on the VM and guest. The dongle generally
cannot be used by a host serial client and guest serial client at the same
time. Alternatively, leave the dongle attached to macOS and run the macOS
app on the host. A Linux guest is not a supported target of this app.

### Connect and use

1. Close ZMK Studio or any other program using the dongle's serial port.
2. Open the app, connect the dongle, and press **Rescan** if needed. Select
   its port (`COM...` on Windows, usually `/dev/cu.usbmodem...` on macOS).
   If several ports are listed, compare with the device disconnected.
3. Choose the illustrative layout and press **Refresh now**. The first read
   may take several seconds while the app retries dropped BLE relay entries.
4. Set the refresh interval in minutes or hours. The app saves the chosen
   layout, port, and interval. The limits are 1-10,080 minutes or 1-596
   hours. When a system tray is available, minimizing or closing hides the
   window there. The `L` and `R` icon numbers are the left and right battery
   percentages; `--` means no entry is available. The tray menu and tooltips
   also show the values. Choose **Open** from the tray menu to restore the
   window, and use **Quit** to exit. Without a tray, minimizing behaves
   normally and closing exits the app.

The app treats source 1 as left and source 2 as right. Source IDs identify
split peripherals, not an independently verified physical side: if the
halves appear reversed, check your firmware's split source assignment.
This app currently has no side-swap setting. A missing half is shown as
`--%`; values are the last entries received, not necessarily current levels.

### Troubleshooting

- **No port:** check the cable, power, USB data connection, Studio USB snippet,
  drivers, and, for a VM, passthrough to the machine running the app.
- **Port busy or no reply:** close other serial/Studio clients, select the
  dongle's port, and retry. Unlock Studio if your firmware requires it.
- **Battery history is not enabled:** check the dongle's module, custom ZMK
  fork, and Studio RPC Kconfig in the actual flashed build.
- **One or both halves missing:** wake and connect both halves to the dongle;
  check battery reporting, module and relay settings on all three devices.
  Wait for history to be recorded and retry. The app retries up to five times.
- **Level is stale after charging:** the latest history entry may predate
  charging; see the USB-powered recording option above. Failed refreshes leave
  the last displayed values in place and show an error in the status area.

## Build standalone apps

On the **target OS**, install the build extra and run PyInstaller from the
repository root (use `.\.venv\Scripts\python.exe` on Windows):

```sh
.venv/bin/python -m pip install -e ".[build]"
.venv/bin/python -m PyInstaller --noconfirm --clean --windowed --name ZmkDongleBattery src/zmk_dongle_battery/__main__.py
```

The output is under `dist/`. Build separately on Windows and macOS; a build on
one platform is not a cross-compiled binary for the other. Packaging and USB
access still need to be verified on each target machine.

The **Build desktop apps** GitHub Actions workflow produces ZIP artifacts for
each OS. Pushing a tag beginning with `v` creates a release with those ZIPs
after all three builds succeed. The generated apps are unsigned and not
notarized.

## Development

```sh
python -m pip install -e ".[test]"
python -m pytest
node --test tests/test_web_protocol.mjs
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
