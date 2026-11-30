# SkyPortal

**A Skylanders Portal of Power for the Wii, driven from your PC.**

Keep your figures as dump files and put them on a virtual portal from a
desktop app. The game reads them and saves progress back to them, exactly as
it does with real figures.

![SkyPortal running on a real Wii: a figure is dragged onto the portal in the app and appears in Spyro's Adventure](docs/demo.gif)

*On a real Wii over Wi-Fi: drag a figure onto the portal and it's in the game.*

![SkyPortal](docs/screenshot.png)

## Two ways to connect

| | **Wi-Fi** | **USB** |
|---|---|---|
| Extra hardware | none | Raspberry Pi Pico + 3.3 V USB-serial adapter (~$10–15) |
| Wii | softmodded (Homebrew Channel + d2x cIOS) | any Wii |
| How it works | an extra **cIOS module** emulates the portal *inside* the Wii; the app talks to it over your network | the Pico plugs into the Wii and *is* the portal; the app drives it over USB serial |
| Guide | [wifi_portal/README.md](wifi_portal/README.md) | [docs/PICO_BRIDGE.md](docs/PICO_BRIDGE.md) |
| Status | working on a real Wii (Spyro's Adventure) | built and tested on PC, not yet on hardware |

Both versions run the same portal-protocol code (`firmware/src/portal.c`),
which follows Dolphin's proven emulation of the real portal.

## The app

- **A portal for two players.** Player 1's Skylander stands in the middle of the portal; drag a second one on and
  they stand side by side (Player 1 left, Player 2 right). **Dragging is the only way on and off:** drag a figure
  from the collection (or from Explorer) onto the portal to place it, and drag it off the portal to take it off.
  Drag across the portal to swap players.
- **One connection button** in the top bar shows what's connected, and its menu chooses how (Wii over Wi-Fi, a Pico on a COM port, or the demo).
- **A second, smaller portal for traps, items and vehicles,** on the next island. Switching the collection's tab pans the view across to it and back; drop a trap, item or vehicle anywhere and it goes there (up to three at once).
- **Collection grid** in two halves, *Skylanders* and *Traps, items & vehicles* (switching halves pans to the matching portal), with filters modelled on Dolphin's Skylanders Manager. Each character has one tile; choosing one with several versions (Series 2, Legendary, LightCore, chase variants...) lists them to pick from. Filter by game, element and figure type, and search by name or file. Figures on the portal glow in their element's colour. Untick *Only figures I have* to browse all 597 figures (Spyro's Adventure to Imaginators); dragging one you don't have onto the portal offers to create a **blank figure** for it.
- **Figure bar.** Under the portal, the selected figure's saved data, decoded from the tag: gold, level, play time and nickname, plus how often the game saved to it this session.
- **Safe saving.** Every save the game makes goes straight into the figure's file. The original is backed up to `backups/` the first time it changes in a session.
- **Wi-Fi auto-discovery and reconnect.** The Wii reloads its system software whenever a game starts or exits; the app reconnects by itself and re-sends your figures.
- **Demo mode** runs a simulated portal and game, so you can try everything without a Wii. It never writes to your files.

**Day and night** (the sun/moon button in the top bar cross-fades between them): the stage is a 3D scene made
in Blender. The portal, a ring wall of weathered stone with ten darker buttresses capped by steel points around a
milky-white platform with a moulded swirl, stands on a grassy floating island with layered cliffs and trees,
among more islands over a sea of clouds, by day or under a starry night sky. The platform takes the element
colour of the Skylander on it; with two on it, it splits down the middle with a soft blend between their colours.

Figures are shown as original stand-ins, also made in Blender: a stone base carrying the element medallion, with
a glowing crystal piece whose shape says what kind of figure it is (Skylander, Giant, Mini, Swapper, Trap, Trap
Master, Vehicle, Item or Trophy). No Skylanders artwork or game assets are used. The Blender scripts are in
`pc_app/tools/blender/` (`build_portal.py`, `build_scene.py`, `build_icons.py`, `render_stage.py`).

| Day | Night |
|---|---|
| ![](docs/themes/day-two-players.png) | ![](docs/themes/night-two-players.png) |

The layout and controls are the same in every look. Design guidance came from
[impeccable](https://github.com/pbakaus/impeccable) (Apache 2.0) and [tasteskill](https://github.com/Leonxlnx/taste-skill)
(MIT); their guidance files are in `.claude/skills/`. The element glyphs are drawn in code; the stage and the figure and element art are rendered from the Blender scripts (`pc_app/skyportal/ui/stage/` and `art/`). The bundled photographs (skies from
[Poly Haven](https://polyhaven.com), rock, grass, soil, moss and metal from [ambientCG](https://ambientcg.com)) are
public domain (CC0), listed in `pc_app/skyportal/ui/photos/SOURCES.md`. The bundled fonts are Lilita One,
Nunito, Bungee and IM FELL English (SIL Open Font License) and Luckiest Guy (Apache 2.0), see `pc_app/skyportal/ui/fonts/`. `python tools/make_screenshot.py`
re-renders the screenshot from demo mode with blank figures.
If your figure folder has element emblem images, SkyPortal uses them instead (⚙ → *Element icons*). It looks for files named like `Skylanders Imaginators\Fire\FireSymbolSkylanders.png`, or you can choose any folder with `Fire.png`, `Water.png` and so on. These images stay on your PC and are never part of the project.

## Before you start

> **Read this first.** SkyPortal's Wi-Fi version installs an extra cIOS on your Wii. That's a routine
> homebrew step, but as with any cIOS install, have a way back before you begin.

- **A softmodded Wii with a safety net:** follow [wii.hacks.guide](https://wii.hacks.guide) all the way through, including **BootMii** (with a **NAND backup** saved somewhere off the SD card) and **Priiloader**.
- **A regular Wii or Wii Family Edition.** Not the Wii U's vWii, and not the Wii mini (it has no Wi-Fi).
- **What it changes:** one new cIOS in the unused **slot 247**. Your System Menu and your existing cIOS slots 248–251 are not touched, and nothing else is written to the Wii. To undo it, point your games back at IOS 249; slot 247 does nothing unless a game is set to use it.
- **Network:** the Wii and the PC on the same network, with the Wii on **2.4 GHz** Wi-Fi (it can't use 5 GHz).
- **Your games** loading from **USB Loader GX** (so you can choose each game's IOS).
- **Figures:** dumps of figures you own (`.sky`, `.bin`, `.dmp` or `.dump`), or blank figures the app creates. SkyPortal never includes or downloads figure data.
- **Windows 10 or 11** for `SkyPortal.exe`. It isn't code-signed, so SmartScreen may warn: choose *More info → Run anyway*. (On Linux or macOS, run it from source; see below.)

**What's been tested:** the Wi-Fi version on a real Wii with *Skylanders: Spyro's Adventure*. The other Wii Skylanders games use the same portal interface and are expected to work, but haven't been confirmed yet; reports are very welcome. The USB (Pico) version is built and tested on a PC but not yet on hardware.

## Getting it

Download `SkyPortal.exe` (Windows) and the files for your connection type from
the **Releases** page, then follow the guide for
[Wi-Fi](wifi_portal/README.md) or [USB](docs/PICO_BRIDGE.md).

You need dumps of figures you own (`.sky`, `.bin` or `.dmp`; the format Dolphin
and RPCS3 use), or you can create blank figures in the app. **Figure dumps and
Nintendo IOS files are not included and must never be committed to this
repository.**

## Troubleshooting

Start with the log: open **Activity** at the bottom of the app (lines starting with `Wii:` come from the
Wii itself), or **⚙ → Open log folder** for the full log file. The [Wi-Fi guide](wifi_portal/README.md#what-to-look-for-in-the-log)
explains the important lines.

**The app says "Looking for the Wii…" and never connects**
- The module only runs while a game is running on **cIOS 247**. Start the game from USB Loader GX first, and check its *Game IOS* is set to **247**.
- Allow SkyPortal through Windows Firewall on **private networks**. If you clicked "Cancel" at the prompt, allow it in *Windows Security → Firewall → Allow an app*.
- Check the PC and the Wii are on the same network (not a guest network, which usually blocks devices from seeing each other).
- Some routers block the broadcast SkyPortal uses to find the Wii. Use **⚙ → Wii connection… → Connect to this IP address** with the Wii's address from your router's device list.

**The game asks you to connect the portal, or doesn't react to figures**
- Check the game's *Game IOS* is **247**, and that the cIOS was installed with **base 56** (other bases don't have the USB interface the games use).
- In the log, look for `Wii: takeover: OK…`. If you see `takeover: FAILED`, please open an issue with the log.
- Make sure the figure is actually on the portal in the app (it stands on the platform, and the platform glows in its element's colour).

**The Wii freezes or shows a black screen when the game starts**
Hold the power button to turn it off; this is fully recoverable, since nothing is written to the Wii's storage. Set the game's *Game IOS* back to **249**, and please open an issue with what happened and the log.

**The connection keeps dropping**
Short drops reconnect on their own and your figures are sent again. If it happens often, see [If the Wi-Fi connection drops](wifi_portal/README.md#if-the-wi-fi-connection-drops) (use 2.4 GHz, move the Wii closer to the router, put the PC on Ethernet, or use a Wii USB LAN adapter).

**A figure shows as "Unknown figure" or "(variant ….)"**
SkyPortal identifies figures by the ID and variant stored in the dump. "Unknown" means the ID isn't in the catalogue; a variant number in brackets means a print the catalogue doesn't list, shown as its character's plainest version. Both still work in the game. If the log warns about a **bad header checksum**, the dump itself is damaged and the game may reject it.

**My saves didn't appear in the figure file**
Saves are written to the figure file as the game makes them, and the original is backed up to `backups\` next to it the first time it changes. Check the file isn't read-only (for example in a synced or protected folder), and that you weren't in **demo mode**, which never writes to your files.

**Reporting a problem**
Open an [issue](../../issues) with: your Wii model, the game, the cIOS slot and base, your connection type (Wi-Fi or Pico), what happened, and the log file from **⚙ → Open log folder**. Please don't attach figure dumps.

## Building from source

Requirements: Python 3.10+, Windows (the app also runs on Linux/macOS from source).

```powershell
# PC app
cd pc_app
python -m pip install -r requirements.txt
python SkyPortal.pyw

# tests (the C host tests also need: python -m pip install ziglang)
python -m unittest discover -s tests -v

# Windows exe
python -m pip install pyinstaller
python -m PyInstaller --onefile --windowed --name SkyPortal --icon assets/skyportal.ico `
  --add-data "skyportal/figure_db.json;skyportal" --add-data "skyportal/THIRD_PARTY.md;skyportal" `
  --add-data "skyportal/ui/fonts;skyportal/ui/fonts" --add-data "skyportal/ui/photos;skyportal/ui/photos" `
  --add-data "skyportal/ui/art;skyportal/ui/art" --add-data "skyportal/ui/stage;skyportal/ui/stage" SkyPortal.pyw
```

Firmware and the Wii module need an Arm GCC toolchain. Put the
[Arm GNU Toolchain](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads)
(13.x, `arm-none-eabi`) in `tools/`.

- **Pico firmware:** also needs [pico-sdk](https://github.com/raspberrypi/pico-sdk) 2.1.1 (with the tinyusb submodule) in `tools/pico-sdk`, [picotool](https://github.com/raspberrypi/pico-sdk-tools/releases) in `tools/picotool`, and `pip install cmake ninja`. Then run `powershell -File firmware\build_firmware.ps1`.
- **Wii cIOS module:** run `python wifi_portal\ios_module\build.py`. The SD-card installer files are generated from the stock d2x cIOS Installer with `wifi_portal\tools\make_installer.py` (see the [Wi-Fi guide](wifi_portal/README.md)).

## Project layout

```
pc_app/skyportal/        the PC app (Python, PySide6/Qt)
  controller.py          app logic: connections, slots, saving, sync
  ui/                    Qt interface: portal view, collection, figure card, theme, artwork
  figures.py             figure dumps, IDs and variants, trap contents, creating blank figures
  figstats.py            decoding saved data (AES, as in Dolphin)
  link.py                bridge protocol client (serial + Wi-Fi), Wii discovery
  sim.py                 simulated bridge / Wii / game (demo mode + tests)
  figure_db.json         the figure catalogue (from Core of Light; see THIRD_PARTY.md)
  ui/stage/, ui/art/     the stage and figure/element art rendered in Blender
pc_app/tools/blender/    the Blender scripts that build the portal, islands, icons and stage
firmware/src/            Raspberry Pi Pico firmware (C, pico-sdk + TinyUSB)
  portal.c, link.c       portal protocol + PC link (shared with the Wii module)
wifi_portal/ios_module/  the SKYPORTAL cIOS module (C, ARM, runs inside IOS56)
wifi_portal/tools/       ELF -> IOS module converter, SD-card installer generator
docs/                    guides and screenshot
```

## How it works (short version)

- **Wii ↔ portal:** USB HID. The game sends commands (`A C J L M Q R S V W`) as SET_REPORT requests and reads 32-byte replies and `S` status reports from the interrupt endpoint.
  - The Pico provides this as a real USB device.
  - The cIOS module provides it as IOS's `/dev/usb/hid` (HID v4) interface, which games on IOS56 use.
- **App ↔ bridge:** a small framed protocol, `A5 5A type len payload crc8`, documented in `firmware/src/link.h`. It runs over 115200-baud serial for the Pico and over TCP port 30777 for the Wii, with UDP 30778 for discovery.

## Credits

- [Dolphin](https://github.com/dolphin-emu/dolphin): portal protocol behaviour, HID v4 behaviour, figure database, figure data layout (GPL-2.0-or-later)
- [Skylanders: Core of Light](https://github.com/tsapZ/SkylandersCoreOfLight) and [skylanders-portal](https://github.com/tsapZ/skylanders-portal) (MIT): the figure catalogue (648 figures, Imaginators included), how each variant is identified, and reading which villain a trap holds; see `pc_app/skyportal/THIRD_PARTY.md`
- [d2x cIOS](https://github.com/davebaol/d2x-cios): cios-lib syscall stubs (GPLv2+), and the cIOS this module plugs into
- [Fakemote](https://github.com/xerpi/fakemote): showed how to ship an extra module in a d2x cIOS
- [libogc](https://github.com/devkitPro/libogc): the Wii's IOS socket interface
- [WiiBrew](https://wiibrew.org): `/dev/usb/hid` documentation
- [PicoWPortal](https://github.com/pop-emu/PicoWPortal): an earlier Pico W portal emulator
- [RPCS3](https://github.com/RPCS3/rpcs3): portal-manager UI ideas
- [Dè PerPortal](https://github.com/Il-Mazu/De-PerPortal): starting point for the visual style (coin tokens, type pairing)
- [tasteskill](https://github.com/Leonxlnx/taste-skill) (Leonxlnx, MIT): interface design guidance
- [impeccable](https://github.com/pbakaus/impeccable) (Paul Bakaus, Apache 2.0): interface design guidance
- [Poly Haven](https://polyhaven.com) and [ambientCG](https://ambientcg.com): CC0 sky photographs and material textures
- [Lilita One](https://fonts.google.com/specimen/Lilita+One) (Juan Montoreano) and [Nunito](https://github.com/googlefonts/nunito) (The Nunito Project Authors): fonts, SIL Open Font License 1.1

## License

SkyPortal is released under the [GNU General Public License v3.0 or later](LICENSE).
It includes code derived from GPL-2.0-or-later projects (Dolphin, d2x).

Skylanders is a trademark of Activision. Wii is a trademark of Nintendo. This
project is not affiliated with or endorsed by either company, and it ships no
game, figure or console data.
