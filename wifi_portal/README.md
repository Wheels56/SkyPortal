# SkyPortal Wi-Fi: a Portal of Power with no extra hardware

This version needs **no Raspberry Pi Pico and no cables**. The portal is
emulated **inside your Wii's system software** by a small add-on module, and
the SkyPortal app on your PC sends it figures over Wi-Fi.

```
SkyPortal.exe on your PC  ──── Wi-Fi ────►  Wii: custom cIOS 247 = d2x base 56 + SKYPORTAL module
   (pick figures, saves                       (the game sees a real Portal of Power
    land in your files)                        plugged into USB)
```

> **Status: working on a real Wii** (Skylanders: Spyro's Adventure, d2x-v11-beta3
> base 56). Other Wii Skylanders games use the same portal interface and are
> expected to work. Nothing here touches your System Menu or your existing
> cIOS slots 248-251.

## Files you need

From the project's **Releases** page:

| File | What it is |
|---|---|
| `SkyPortal.exe` | The PC app. It works with both the Wi-Fi module and the Pico bridge |
| `sd_card/apps/d2x-cios-installer/` (zip) | Files to merge onto your SD card for the d2x cIOS Installer |

To build them yourself, see [Rebuilding](#rebuilding).

## Requirements

- A Wii softmodded with **wii.hacks.guide**, which gives you the Homebrew Channel, the d2x cIOS Installer, USB Loader GX and d2x-v11-beta3 cIOS.
- The Wii connected to the **same Wi-Fi network** as your PC (*Wii Settings → Internet*).
- Your Skylanders games loading from **USB Loader GX**.
- This is for a regular Wii or Wii Family Edition. It is not for the Wii U's vWii or the Wii mini.

## 1. Install the SkyPortal cIOS (one time, about 5 minutes)

This installs one **extra** cIOS into the unused **slot 247**. Your slots 248, 249, 250 and 251 stay exactly as they are.

1. Put the Wii's SD card in your PC.
2. Copy the **contents** of the `sd_card` folder onto the root of the SD card and let it merge folders. This adds:
   - `apps\d2x-cios-installer\d2x-v11-beta3-sky\` (the normal d2x modules plus `SKYPORTAL.app`)
   - an updated `apps\d2x-cios-installer\ciosmaps.xml`. It is your original file, unchanged, plus one extra entry called `d2x-v11-beta3-sky`.
3. Make sure **`IOS56-64-v5661.wad`** is on the SD card, the same as when you followed the guide. If you deleted it, get it again with NUSGet exactly as wii.hacks.guide describes.
4. Put the SD card back in the Wii. Open the **Homebrew Channel**, then **d2x cIOS Installer**.
5. Choose:
   - `Select cIOS <d2x-v11-beta3-sky>`
   - `Select cIOS base <56>`
   - `Select cIOS slot <247>`
   - `Select cIOS revision <65535>`
6. Press A to install. When it finishes, exit to the Homebrew Channel.

## 2. Point your Skylanders games at cIOS 247

In **USB Loader GX**, do this for each Skylanders game:
select the game, open its **settings**, then **Game Load**, and set **Game IOS** to **247**.
Every other game keeps using your usual cIOS.

## 3. Play

1. On the PC, run **SkyPortal**.
2. In the connection list at the top choose **Wii over Wi-Fi (find automatically)**, then click **Connect**. If Windows Firewall asks, allow SkyPortal on **private networks**. The status shows *looking for the Wii…*. That's expected, because the module only runs while a game that uses cIOS 247 is running.
3. On the Wii, start the Skylanders game from USB Loader GX.
4. Within about 10 seconds the status pills show **Wii over Wi-Fi · module 2.0**, and *Game has the portal open* once the game starts using it. Open **Activity** at the bottom to see the log; lines starting with `Wii:` come from the Wii itself.
5. Put figures on the portal by dragging them from the collection (or from Explorer) onto it; drag one you don't own to create a blank figure. Drag a figure off the portal to take it off. Game saves are written back to your figure files, with backups in `backups\` next to each file.

When the game exits or restarts, the Wii reloads its system software, the connection drops, and the app reconnects by itself. Figures you placed are sent again automatically.

**If auto-find doesn't work** (some routers block broadcasts), open **⚙ → Wii connection…**, choose *Connect to this IP address* and type the address the Wii got. That address appears in the app log as `Wii: net: Wii IP address …` once it has connected, and it is also in your router's device list.

## If the Wi-Fi connection drops

Short drops are handled automatically. The app notices a dead link within a few
seconds, reconnects straight to the Wii's last address, and re-sends your
figures. The figures stay on the portal inside the Wii the whole time, so the
game doesn't notice. The status pill counts drops per session, and every drop
is written with its reason to the log file (⚙ → *Open log folder*).

Data goes over the link in small pieces of 256 bytes, because the Wii's Wi-Fi loses large packets far more often than small ones. If the module hears nothing from the app for 30 seconds, it restarts the Wii's Wi-Fi by itself.

If drops are frequent:
- **Use 2.4 GHz.** The Wii only supports 2.4 GHz 802.11b/g. If your router merges 2.4 and 5 GHz under one name, connections can be flaky.
- **Move the Wii closer to the router, or the router closer to the Wii.** The Wii's Wi-Fi antenna is weak.
- **Connect the PC by Ethernet** if you can. Only the Wii then has to be on Wi-Fi.
- **Turn off Wi-Fi power saving on the PC.** In Device Manager, open your Wi-Fi adapter's Properties, then Power Management, and untick "Allow the computer to turn off this device".
- **Use a Wii USB LAN adapter** for the most stable link. The module uses whatever network connection the Wii has set up.

## What to look for in the log

| Log line | Meaning |
|---|---|
| `Wii: takeover: OK, portal is registered directly` | The virtual portal owns `/dev/usb/hid` ✔ |
| `Wii: takeover: OK, Nintendo's HID driver moved to /dev/usb/hiN` | ✔ (got there by renaming Nintendo's driver) |
| `Wii: takeover: FAILED …` | The game will not see the portal. Send me the log |
| `Wii: net: Wii IP address …` | Wi-Fi is up |
| `Wi-Fi link to the Wii dropped after N s (reason)` | The app lost the link and is reconnecting. The reason tells you whether the Wii closed it or it went silent |
| `Wii: net: app connection lost after N s: …` | The Wii's side of a drop, with the network error it saw |
| `Game opened the portal` / `Game activated the portal` | The game is talking to the emulated portal ✔ |

**If the Wii freezes or black-screens when the game starts**, hold the power button to turn it off. Then switch that game's Game IOS back to **249** in USB Loader GX and tell me what happened. A freeze is most likely during the takeover's memory scan. Nothing is written to the Wii's internal storage, so a power cycle fully recovers.

To **undo** everything, set the games back to IOS 249. Slot 247 can stay installed; it's unused unless a game is pointed at it.

## How it works

- **Why base 56:** the Skylanders games talk to the portal through IOS's **USB HID v4** interface (`/dev/usb/hid`), which IOS56 provides. Players also report that real portals only work with base-56 cIOS under USB loaders.
- **The SKYPORTAL module** (`ios_module/`) is an extra IOS module loaded alongside d2x's own, the same way Fakemote is installed:
  - `hid4.c` implements HID v4 for one device, a wired Portal of Power: VID 1430, PID 0150, the real descriptors, and Dolphin's behaviour including the ~22 ms reply delay.
  - `../firmware/src/portal.c` and `link.c`: the **same** portal-protocol and PC-link code the Pico firmware runs, byte-for-byte cross-tested against the app's simulator.
  - `takeover.c`: registers `/dev/usb/hid` and pings itself through the system to confirm the game will reach it. If Nintendo's HID driver still owns the name, it renames every copy of the string `"/dev/usb/hid"` in IOS memory to `"/dev/usb/hiN"`, using d2x MLOAD's privileged memcpy, then registers again and re-tests. This needs no version-specific addresses.
  - `net.c`: brings up Wi-Fi with the console's saved settings (the same calls as libogc's `net_init`). It serves the PC link on **TCP 30777** and answers discovery on **UDP 30778**.
- **Memory:** the module lives at `0x136DC000`–`0x13700000`. That gap sits between MLOAD's data and its heap, and no d2x-v11-beta3 module uses it (checked against the actual `.app` files).

## Rebuilding

```powershell
# module -> ..\release\SKYPORTAL.app (uses ..\tools\arm-gnu-toolchain-*)
python ios_module\build.py
# SD-card files (needs the extracted stock d2x-cios-installer folder)
python tools\make_installer.py <path>\apps\d2x-cios-installer ..\release\sd_card
# tests (PC app + simulator + C host test of the HID v4 layer; needs: pip install ziglang)
cd ..\pc_app; python -m unittest discover -s tests -v
```

`tools/mkiosmodule.py` converts the linked ELF into the IOS module format. It is a reimplementation of the community `stripios` tool.

## Credits

- **d2x cIOS** (davebaol, Waninkoko et al.): cios-lib syscall stubs (GPLv2+, see `ios_module/cios-lib/`) and the cIOS Installer this plugs into.
- **Fakemote** (xerpi): showed how to ship an extra module in a d2x cIOS.
- **Dolphin**: HID v4 and portal behaviour, figure database.
- **libogc**: Wii socket/network interface.
- **WiiBrew** contributors: `/dev/usb/hid` documentation.
