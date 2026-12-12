// /dev/usb/hid (v4) with one virtual Skylanders Portal of Power. See hid4.h.
#include "hid4.h"

#include <string.h>

#include "../../../firmware/src/portal.h"

#define MAX_PENDING_IN 8

static ipcmessage* s_devchange;  // pending GetDeviceChange
static bool s_changes_pending;    // first call returns immediately
static bool s_shut_down;
static ipcmessage* s_in_queue[MAX_PENDING_IN];
static u32 s_in_count;
static bool s_attached;

static inline u32 rd32(const u8* p) { return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3]; }
static inline u16 rd16(const u8* p) { return (u16)((p[0] << 8) | p[1]); }
static inline void wr32(u8* p, u32 v) {
  p[0] = (u8)(v >> 24); p[1] = (u8)(v >> 16); p[2] = (u8)(v >> 8); p[3] = (u8)v;
}

// Descriptors of a wired Portal of Power, each padded to 4 bytes, multi-byte
// fields big-endian (as IOS lays them out). 20+12+12+8+8 = 60 bytes.
static const u8 s_descriptors[60] = {
    // device (18 + 2 pad): USB 2.0, ep0 64, VID 1430 PID 0150, bcdDevice 1.00, strings 1/2/0
    0x12, 0x01, 0x02, 0x00, 0x00, 0x00, 0x00, 0x40, 0x14, 0x30, 0x01, 0x50, 0x01, 0x00, 0x01, 0x02,
    0x00, 0x01, 0x00, 0x00,
    // configuration (9 + 3 pad): total 0x29, 1 interface, bus powered, 500 mA
    0x09, 0x02, 0x00, 0x29, 0x01, 0x01, 0x00, 0x80, 0xFA, 0x00, 0x00, 0x00,
    // interface (9 + 3 pad): HID, 2 endpoints
    0x09, 0x04, 0x00, 0x00, 0x02, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    // endpoint 0x81 interrupt IN, 64 bytes, 1 ms
    0x07, 0x05, 0x81, 0x03, 0x00, 0x40, 0x01, 0x00,
    // endpoint 0x02 interrupt OUT, 64 bytes, 1 ms
    0x07, 0x05, 0x02, 0x03, 0x00, 0x40, 0x01, 0x00,
};

void hid4_build_device_list(u8* out) {
  wr32(out, HID4_ENTRY_SIZE);
  wr32(out + 4, HID4_DEVICE_ID);
  memcpy(out + 8, s_descriptors, sizeof(s_descriptors));
  wr32(out + HID4_ENTRY_SIZE, 0xFFFFFFFF);
}

void hid4_init(void) {
  s_devchange = 0;
  s_changes_pending = true;
  s_shut_down = false;
  s_in_count = 0;
  s_attached = false;
}

// Answer every interrupt-IN read still waiting for a report ("cancelled").
static void cancel_pending_in(void) {
  for (u32 i = 0; i < s_in_count; i++) plat_reply(s_in_queue[i], -7022);
  s_in_count = 0;
}

// Release a waiting GetDeviceChange the way Shutdown does.
static void release_devchange(void) {
  if (!s_devchange) return;
  ipcmessage* d = s_devchange;
  s_devchange = 0;
  u8* out = (u8*)d->ioctl.buffer_io;
  out[0] = out[1] = out[2] = out[3] = 0xFF;
  plat_flush(out, 4);
  plat_reply(d, -1);
}

// The game closed /dev/usb/hid (e.g. when exiting). Nothing it asked for may
// stay unanswered: the Wii waits for every outstanding request before it
// reloads its system software, so a forgotten request freezes the console.
void hid4_close(void) {
  cancel_pending_in();
  release_devchange();
  plat_game_leaving();
  s_changes_pending = true;  // a later open gets the device list straight away
  s_attached = false;
}

bool hid4_game_attached(void) { return s_attached; }
u32 hid4_pending_in(void) { return s_in_count; }

static void reply_devchange(void) {
  ipcmessage* m = s_devchange;
  s_devchange = 0;
  u8* out = (u8*)m->ioctl.buffer_io;
  memset(out, 0, m->ioctl.length_io);
  hid4_build_device_list(out);
  plat_flush(out, m->ioctl.length_io);
  plat_reply(m, IPC_OK);
}

// Request block layout (32 bytes): pad[16], s32 device_no @0x10,
// control {u8 bmRequestType, u8 bRequest, u16 wValue, u16 wIndex, u16 wLength} @0x14
// interrupt {u32 endpoint, u32 length} @0x14, u32 data (PPC virtual address) @0x1C.
static const u8* request_block(ipcmessage* m) {
  if (!m->ioctl.buffer_in || m->ioctl.length_in != 32) return 0;
  plat_inval(m->ioctl.buffer_in, 32);
  return (const u8*)m->ioctl.buffer_in;
}

static void handle_ctrl(ipcmessage* m, const u8* rq) {
  u8 type = rq[0x14], request = rq[0x15];
  u16 wlen = rd16(rq + 0x1A);
  u32 data = rd32(rq + 0x1C);
  if (type != 0x21) {  // only class requests to the interface, like Dolphin
    plat_reply(m, IPC_EINVAL);
    return;
  }
  if (request == 0x09) {  // SET_REPORT: a portal command
    u8 cmd[64];
    if (wlen == 0 || wlen > sizeof(cmd) || !data) {
      plat_reply(m, IPC_EINVAL);
      return;
    }
    plat_ppc_read(cmd, data, wlen);
    portal_handle_command(cmd, wlen);
    plat_reply(m, (s32)wlen + 8);  // IOS counts the 8-byte setup packet
    return;
  }
  if (request == 0x0A || request == 0x0B) {  // SET_IDLE / SET_PROTOCOL
    plat_reply(m, 8);
    return;
  }
  plat_reply(m, IPC_EINVAL);
}

static void handle_us_string(ipcmessage* m, const u8* rq) {
  static const char* const strings[] = {0, "Activision", "Spyro Porta"};
  u8 index = rq[0x14];
  u32 data = rd32(rq + 0x1C);
  if (index == 0 || index > 2 || !data) {
    plat_reply(m, IPC_EINVAL);
    return;
  }
  const char* s = strings[index];
  u32 n = (u32)strlen(s);
  plat_ppc_write(data, s, n + 1);
  plat_reply(m, (s32)n);
}

void hid4_ioctl(ipcmessage* m, u32 now_ms) {
  switch (m->ioctl.command) {
    case SKY_IOCTL_PING:
      plat_reply(m, SKY_PING_REPLY);
      return;
    case HID4_GETVERSION:
      plat_reply(m, HID4_VERSION);
      return;
    case HID4_SET_SUSPEND:
      plat_reply(m, IPC_OK);  // not implemented in IOS either
      return;
    case HID4_GETDEVICECHANGE:
      if (!m->ioctl.buffer_io || m->ioctl.length_io != 0x600) {
        plat_reply(m, IPC_EINVAL);
        return;
      }
      if (s_devchange) plat_reply(s_devchange, IPC_EINVAL);  // replaced by a newer hook
      s_devchange = m;
      s_attached = true;
      plat_game_back();
      if (s_changes_pending || s_shut_down) {
        s_changes_pending = false;
        s_shut_down = false;
        reply_devchange();
      }
      return;
    case HID4_SHUTDOWN:
      if (s_devchange) {
        ipcmessage* d = s_devchange;
        s_devchange = 0;
        u8* out = (u8*)d->ioctl.buffer_io;
        wr32(out, 0xFFFFFFFF);
        plat_flush(out, 4);
        plat_reply(d, -1);
        s_shut_down = true;
      }
      cancel_pending_in();   // the device is going away: no read may be left waiting
      s_attached = false;
      plat_game_shutdown();  // (it may be a Reset: the game then boots again with us still here)
      plat_game_leaving();   // and the network is released before the Wii shuts down
      plat_reply(m, IPC_OK);
      return;
    case HID4_CANCELINTERRUPT: {
      if (!m->ioctl.buffer_in || m->ioctl.length_in != 8) {
        plat_reply(m, IPC_EINVAL);
        return;
      }
      plat_inval(m->ioctl.buffer_in, 8);
      const u8* in = (const u8*)m->ioctl.buffer_in;
      if (rd32(in) != HID4_DEVICE_ID) {
        plat_reply(m, IPC_ENOENT);
        return;
      }
      (void)in[4];  // endpoint: the only one that can be pending is interrupt IN
      cancel_pending_in();
      plat_reply(m, IPC_OK);
      return;
    }
    case HID4_CTRLMSG:
    case HID4_INTRMSG_IN:
    case HID4_INTRMSG_OUT:
    case HID4_GET_US_STRING: {
      const u8* rq = request_block(m);
      if (!rq) {
        plat_reply(m, IPC_EINVAL);
        return;
      }
      if ((s32)rd32(rq + 0x10) != HID4_DEVICE_ID) {
        plat_reply(m, IPC_ENOENT);
        return;
      }
      if (m->ioctl.command == HID4_CTRLMSG) {
        handle_ctrl(m, rq);
      } else if (m->ioctl.command == HID4_GET_US_STRING) {
        handle_us_string(m, rq);
      } else if (m->ioctl.command == HID4_INTRMSG_OUT) {
        u32 len = rd32(rq + 0x18), data = rd32(rq + 0x1C);
        if (len && len <= 32 && data) {  // longer packets are Trap Team speaker audio
          u8 cmd[32];
          plat_ppc_read(cmd, data, len);
          portal_handle_command(cmd, (u16)len);
        }
        plat_reply(m, (s32)len);
      } else {  // interrupt IN: answered when a report is due
        if (s_in_count >= MAX_PENDING_IN) {
          plat_reply(m, IPC_EINVAL);
          return;
        }
        s_in_queue[s_in_count++] = m;
        hid4_pump(now_ms);
      }
      return;
    }
    default:
      plat_reply(m, IPC_OK);  // unknown: IOS/Dolphin also just succeed
      return;
  }
}

void hid4_pump(u32 now_ms) {
  while (s_in_count) {
    u8 report[PORTAL_REPORT_SIZE];
    if (!portal_next_report(report, now_ms)) return;
    ipcmessage* m = s_in_queue[0];
    for (u32 i = 1; i < s_in_count; i++) s_in_queue[i - 1] = s_in_queue[i];
    s_in_count--;
    const u8* rq = (const u8*)m->ioctl.buffer_in;  // already invalidated on submit
    u32 len = rd32(rq + 0x18), data = rd32(rq + 0x1C);
    if (len > PORTAL_REPORT_SIZE) len = PORTAL_REPORT_SIZE;
    plat_ppc_write(data, report, len);
    plat_reply(m, (s32)len);
  }
}
