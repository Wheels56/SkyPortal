// /dev/usb/hid version 4 resource manager presenting one virtual Portal of Power.
// Behaviour mirrors Dolphin's USB_HIDv4 + emulated Skylander portal.
#ifndef HID4_H
#define HID4_H

#include "ios.h"

// HIDv4 ioctls (Dolphin Core/IOS/USB/USBV4.h, WiiBrew /dev/usb/hid (v4))
enum {
  HID4_GETDEVICECHANGE = 0,
  HID4_SET_SUSPEND = 1,
  HID4_CTRLMSG = 2,
  HID4_INTRMSG_IN = 3,
  HID4_INTRMSG_OUT = 4,
  HID4_GET_US_STRING = 5,
  HID4_GETVERSION = 6,
  HID4_SHUTDOWN = 7,
  HID4_CANCELINTERRUPT = 8,
};
#define HID4_VERSION 0x40001

// Private ioctl used by the module to verify it really owns /dev/usb/hid.
#define SKY_IOCTL_PING 0x534B5900
#define SKY_PING_REPLY 0x534B59AA

#define HID4_DEVICE_ID 0
#define HID4_ENTRY_SIZE 0x44  // size of our device block in GetDeviceChange

void hid4_init(void);
// Handle an IOS_IOCTL message addressed to /dev/usb/hid. The message is
// always answered, either immediately or later from hid4_pump().
void hid4_ioctl(ipcmessage* msg, u32 now_ms);
// Complete pending interrupt-IN transfers when portal reports are due.
void hid4_pump(u32 now_ms);
// The game closed its handle: answer everything still pending (see hid4.c).
void hid4_close(void);
bool hid4_game_attached(void);  // the game has opened the portal
u32 hid4_pending_in(void);

// Platform hooks (Wii build: main.c; PC tests: host shim)
void plat_reply(ipcmessage* msg, s32 result);
void plat_ppc_read(void* dst, u32 ppc_addr, u32 len);
void plat_ppc_write(u32 ppc_addr, const void* src, u32 len);
void plat_inval(void* p, u32 len);  // before reading an IPC buffer
void plat_flush(void* p, u32 len);  // after writing an IPC buffer
// The game is letting go of the portal (Shutdown or close: it is exiting). The module must
// release the network now: the Wii's shutdown waits for every network user to finish.
void plat_game_leaving(void);
void plat_game_back(void);  // the game is using the portal again
void plat_game_shutdown(void);  // the game sent Shutdown (HOME Menu Reset, or exiting)

// Writes the 0x44-byte device block + 0xFFFFFFFF terminator (72 bytes).
void hid4_build_device_list(u8* out);

#endif
