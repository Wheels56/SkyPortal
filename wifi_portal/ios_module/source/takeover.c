// Make sure IOS routes "/dev/usb/hid" to this module instead of Nintendo's
// USB HID driver, without depending on per-IOS-version addresses:
//
//  1. main() registered "/dev/usb/hid" on our queue at start-up.
//  2. Self-test: open /dev/usb/hid and send a private ping ioctl. If our
//     handler answers, we already own the name (done).
//  3. Otherwise rename every copy of the string "/dev/usb/hid" in IOS memory
//     (kernel device table and Nintendo's module) to "/dev/usb/hiN", using
//     MLOAD's privileged memcpy, register our name again and re-test.
//     Nintendo's driver stays reachable as /dev/usb/hiN; nothing else changes.
//
// Every step is logged to the PC app (and USB Gecko, if present).
#include <string.h>

#include "hid4.h"
#include "sky.h"

static const char kName[] = "/dev/usb/hid";
#define NAME_LEN 13  // including the NUL
#define CHUNK 2048

static u8 s_scan[CHUNK + 32] ALIGNED(32);

static bool selftest(const char* when) {
  s32 fd = os_open(kName, 0);
  if (fd < 0) {
    sky_log("takeover: %s: open %s failed (%d)", when, kName, fd);
    return false;
  }
  s32 r = os_ioctl(fd, SKY_IOCTL_PING, 0, 0, 0, 0);
  os_close(fd);
  bool ours = r == SKY_PING_REPLY;
  sky_log("takeover: %s: ping -> %x (%s)", when, (u32)r, ours ? "ours" : "not ours");
  return ours;
}

static bool in_own_window(u32 a) {
  return a >= (u32)__sky_start && a < (u32)__sky_end;
}

// Rename copies of `name` (n bytes including the NUL) in [start, end) by replacing its last
// character with 'N'. Returns how many were patched. (s_scan holds CHUNK + up to 31 bytes.)
static u32 rename_in_range(const char* name, u32 n, u32 start, u32 end) {
  u32 patched = 0;
  sky_log("takeover: %s: scanning %08x-%08x", name, start, end);
  for (u32 base = start; base < end; base += CHUNK) {
    if (in_own_window(base) || in_own_window(base + CHUNK + n - 1)) continue;
    u32 len = CHUNK + n - 1;
    if (base + len > end) len = end - base;
    if (len < n) break;
    swi_memcpy(s_scan, (void*)base, (s32)len);  // read through the cache (no invalidate)
    for (u32 i = 0; i + n <= len; i++) {
      if (s_scan[i] != '/' || memcmp(s_scan + i, name, n) != 0) continue;
      u32 at = base + i;
      if (i >= CHUNK) continue;  // will be seen in the next chunk
      static const char repl = 'N';
      swi_memcpy((void*)(at + n - 2), &repl, 1);  // e.g. "/dev/usb/hid" -> "/dev/usb/hiN"
      patched++;
      sky_log("takeover: renamed copy at %08x", at);
    }
  }
  return patched;
}

static const struct {
  u32 start, end;
  const char* what;
} kRanges[] = {
    {0x13400000, 0x14000000, "IOS MEM2"},
    {0xFFFE0000, 0xFFFFFF00, "kernel SRAM"},
};

void takeover_run(void) {
  if (selftest("startup")) {
    sky_log("takeover: OK, portal is registered directly");
    return;
  }
  for (u32 r = 0; r < sizeof(kRanges) / sizeof(kRanges[0]); r++) {
    u32 n = rename_in_range(kName, NAME_LEN, kRanges[r].start, kRanges[r].end);
    s32 reg = os_device_register(kName, g_main_queue);
    sky_log("takeover: %s: %u copies renamed, register -> %d", kRanges[r].what, n, reg);
    if (selftest(kRanges[r].what)) {
      sky_log("takeover: OK, Nintendo's HID driver moved to /dev/usb/hiN");
      return;
    }
  }
  sky_log("takeover: FAILED - games will still talk to Nintendo's HID driver");
}
