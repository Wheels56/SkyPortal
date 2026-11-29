# USB version: Raspberry Pi Pico bridge

This version works with **any Wii, no modding needed**. A Raspberry Pi Pico
plugs into the Wii and acts as the Portal of Power, and SkyPortal on your PC
drives it over a USB-serial adapter.

```
  ┌──────────┐   USB serial    ┌──────────────────┐   micro-USB   ┌─────┐
  │  PC app  │ ──────────────► │ Raspberry Pi Pico│ ────────────► │ Wii │
  │SkyPortal │ ◄────────────── │  (bridge, looks  │ ◄──────────── │     │
  └──────────┘  (3 wires via   │  like a portal)  │               └─────┘
                 a USB-serial  └──────────────────┘
                 adapter)
```

## Why the extra hardware?

A PC's USB ports can only act as a USB **host**. The Wii is a host too, so it
needs a USB **device** plugged into it. Two hosts can't talk over a plain
cable, and connecting a USB-A-to-USB-A cable between them can even damage a
port. The Pico can act as a USB device, so it does that job.

To the Wii, the Pico is indistinguishable from a wired Portal of Power: same
USB IDs (`1430:0150`), names and descriptors. It runs the full portal protocol
itself, so the game never waits on the PC. The PC app only tells it which
figures are on the portal and saves what the game writes.

(Don't want extra hardware? If your Wii is softmodded, use the
[Wi-Fi version](../wifi_portal/README.md) instead.)

## What you need (about $10–15)

| Part | Notes |
|---|---|
| Raspberry Pi **Pico** (or Pico H, Pico W, Pico 2) | Pico H has the pins pre-soldered |
| **USB-to-serial adapter, 3.3 V** | CP2102, CH340 or FT232 boards all work. Set any 5V/3.3V jumper to **3.3 V**. A second Pico running Raspberry Pi's [debugprobe](https://github.com/raspberrypi/debugprobe) firmware works too |
| 3 jumper wires (female-female for header pins) | |
| Micro-USB cable (Pico → Wii), cable for the adapter (→ PC) | |

## 1. Flash the bridge firmware

1. Download `skyportal_bridge_pico.uf2` (or `skyportal_bridge_pico2.uf2` for a Pico 2) from the project's **Releases** page, or build it yourself (see the main README).
2. Hold the **BOOTSEL** button on the Pico and plug it into your PC. A drive called `RPI-RP2` (or `RP2350`) appears.
3. Drag the `.uf2` file onto that drive. The drive disappears and the firmware is installed. You only need to do this once.

## 2. Wire the Pico to the USB-serial adapter

| Pico pin | | Adapter pin |
|---|---|---|
| pin 1 — **GP0** (TX) | → | **RXD** |
| pin 2 — **GP1** (RX) | ← | **TXD** |
| pin 3 — **GND** | — | **GND** |

**Do not connect** the adapter's VCC / 3V3 / 5V pin. The Pico is powered by the Wii.

*Using a debugprobe Pico as the adapter:* probe GP4 → bridge GP1, probe GP5 ← bridge GP0, GND to GND.

## 3. Connect

1. Plug the Pico into **either USB port on the back of the Wii**, with no real portal plugged in.
2. Plug the adapter into your PC.
3. Run **SkyPortal**. In the connection list at the top, pick the adapter's COM port, then click **Connect**.
4. The status pills should read *Pico bridge · firmware …* and, once the Wii is on, *Plugged into the Wii*.

The Pico's LED shows the state at a glance:
- short blip every 2 s: waiting for the Wii
- slow blink: plugged into the Wii
- solid: a game is using the portal

## Troubleshooting

- **"No reply from bridge"**: TX and RX are probably swapped, or GND is missing. The Pico must also be powered, so it has to be plugged into the Wii (or any USB port).
- **Connected, but "Not plugged into the Wii"**: Try the other Wii USB port and a different micro-USB cable. Some cables are charge-only.
- **The game doesn't see figures**: Under ⚙, turn on *Log game commands* and open *Activity* to watch the game talk to the portal. You can also try a different *Status report interval*.
- If SkyPortal is closed while you play, the bridge keeps answering the game from its own memory. Saves made during that time are copied into your files the next time the app connects. They are lost if the Wii is powered off first.

## Status

The protocol follows Dolphin's portal emulation, and the firmware's protocol
core is cross-tested byte-for-byte against the PC app's simulator. The
Pico version has been compiled and tested on a PC but not yet on a real Wii.
The same protocol core is used by the [Wi-Fi version](../wifi_portal/README.md),
which has been confirmed working on a real Wii.
