// Host test for the IOS module's /dev/usb/hid v4 emulation (hid4.c) together
// with the real portal core. Simulates a game the way Dolphin's HIDv4 layer
// sees it: 32-byte big-endian request blocks with PPC pointers to buffers.
//
// Build/run: see run_tests.py
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../../firmware/src/portal.h"
#include "../ios_module/source/hid4.h"

// ---- fake platform -----------------------------------------------------------
static u8 ppc_mem[0x10000];  // PPC addresses 0x80000000.. map here (low 16 bits)
static ipcmessage* replied[200000];
static s32 results[200000];
static int nreplied;

void plat_reply(ipcmessage* msg, s32 result) {
  replied[nreplied] = msg;
  results[nreplied++] = result;
}
void plat_ppc_read(void* dst, u32 a, u32 len) { memcpy(dst, ppc_mem + (a & 0xFFFF), len); }
void plat_ppc_write(u32 a, const void* src, u32 len) { memcpy(ppc_mem + (a & 0xFFFF), src, len); }
void plat_inval(void* p, u32 len) {}
void plat_flush(void* p, u32 len) {}
static int s_leaving, s_back;
void plat_game_leaving(void) { s_leaving++; }
void plat_game_back(void) { s_back++; }
static int s_shutdowns;
void plat_game_shutdown(void) { s_shutdowns++; }
void portal_on_write(uint8_t slot, uint8_t block, const uint8_t* d) {}
void portal_on_led(uint8_t side, uint8_t r, uint8_t g, uint8_t b) {}
void portal_on_active(bool a) {}
void portal_on_command(const uint8_t* b, uint16_t l) {}

static int failures;
#define CHECK(c, ...)                                   \
  do {                                                  \
    if (!(c)) {                                         \
      failures++;                                       \
      printf("FAIL line %d: ", __LINE__);               \
      printf(__VA_ARGS__);                              \
      printf("\n");                                     \
    }                                                   \
  } while (0)

static void be32(u8* p, u32 v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static u32 rbe32(const u8* p) { return (u32)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

static s32 last_result(ipcmessage* m) {
  for (int i = nreplied - 1; i >= 0; i--)
    if (replied[i] == m) return results[i];
  return 0x7FFFFFFF;  // not replied
}

static ipcmessage* ioctl_msg(u32 cmd, void* in, u32 inlen, void* out, u32 outlen) {
  ipcmessage* m = calloc(1, sizeof(ipcmessage));
  m->command = 6;
  m->ioctl.command = cmd;
  m->ioctl.buffer_in = in;
  m->ioctl.length_in = inlen;
  m->ioctl.buffer_io = out;
  m->ioctl.length_io = outlen;
  return m;
}

static u8* ctrl_block(u8 type, u8 req, u16 wlen, u32 data) {
  u8* b = calloc(1, 32);
  be32(b + 0x10, 0);
  b[0x14] = type;
  b[0x15] = req;
  b[0x1A] = wlen >> 8;
  b[0x1B] = wlen & 255;
  be32(b + 0x1C, data);
  return b;
}

static u8* intr_block(u32 ep, u32 len, u32 data) {
  u8* b = calloc(1, 32);
  be32(b + 0x14, ep);
  be32(b + 0x18, len);
  be32(b + 0x1C, data);
  return b;
}

static u32 now;

// Send a portal command via SET_REPORT and return the control result.
static s32 send_cmd(const u8* cmd, u16 len) {
  memcpy(ppc_mem + 0x1000, cmd, len);
  ipcmessage* m = ioctl_msg(HID4_CTRLMSG, ctrl_block(0x21, 0x09, len, 0x80001000), 32, 0, 0);
  hid4_ioctl(m, now);
  return last_result(m);
}

// Submit an interrupt IN read and advance time until it completes.
static const u8* read_report(void) {
  ipcmessage* m = ioctl_msg(HID4_INTRMSG_IN, intr_block(0x81, 32, 0x90002000), 32, 0, 0);
  memset(ppc_mem + 0x2000, 0xCC, 32);
  hid4_ioctl(m, now);
  for (int i = 0; i < 100 && last_result(m) == 0x7FFFFFFF; i++) {
    now += 2;
    hid4_pump(now);
  }
  CHECK(last_result(m) == 32, "interrupt IN result %d", (int)last_result(m));
  return ppc_mem + 0x2000;
}

static const u8* read_reply(char c) {
  for (int i = 0; i < 50; i++) {
    const u8* r = read_report();
    if (r[0] == (u8)c) return r;
  }
  CHECK(0, "no '%c' reply", c);
  return ppc_mem + 0x2000;
}

int main(void) {
  portal_init();
  portal_config_t cfg = {.status_interval_ms = 2, .response_delay_ms = 22};
  portal_set_config(&cfg);
  hid4_init();

  // GetVersion
  ipcmessage* m = ioctl_msg(HID4_GETVERSION, 0, 0, calloc(1, 32), 32);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == 0x40001, "version %x", last_result(m));

  // Private ping used by the takeover self-test
  m = ioctl_msg(SKY_IOCTL_PING, 0, 0, 0, 0);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == SKY_PING_REPLY, "ping");

  // First GetDeviceChange returns immediately with our portal
  u8* list = calloc(1, 0x600);
  m = ioctl_msg(HID4_GETDEVICECHANGE, 0, 0, list, 0x600);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == 0, "devchange result %d", last_result(m));
  CHECK(rbe32(list) == 0x44 && rbe32(list + 4) == 0, "entry header");
  CHECK(list[8] == 0x12 && list[9] == 1 && rbe32(list + 16) == 0x14300150, "device descriptor VID/PID");
  CHECK(list[28] == 9 && list[29] == 2 && list[40] == 9 && list[41] == 4, "config/interface");
  CHECK(list[52] == 7 && list[54] == 0x81 && list[60] == 7 && list[62] == 0x02, "endpoints");
  CHECK(rbe32(list + 0x44) == 0xFFFFFFFF, "terminator");
  CHECK(hid4_game_attached(), "attached");

  // Second GetDeviceChange blocks; Shutdown releases it with -1
  u8* list2 = calloc(1, 0x600);
  ipcmessage* hook = ioctl_msg(HID4_GETDEVICECHANGE, 0, 0, list2, 0x600);
  hid4_ioctl(hook, now);
  CHECK(last_result(hook) == 0x7FFFFFFF, "second devchange must block");

  // String descriptors
  u8* sb = calloc(1, 32);
  sb[0x14] = 2;
  be32(sb + 0x1C, 0x80003000);
  m = ioctl_msg(HID4_GET_US_STRING, sb, 32, 0, 0);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == 11 && !strcmp((char*)ppc_mem + 0x3000, "Spyro Porta"), "product string");

  // Wrong device number
  u8* bad = ctrl_block(0x21, 0x09, 2, 0x80001000);
  be32(bad + 0x10, 5);
  m = ioctl_msg(HID4_CTRLMSG, bad, 32, 0, 0);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == IPC_ENOENT, "bad device -> ENOENT");

  // Non-class control request is rejected (Dolphin behaviour)
  m = ioctl_msg(HID4_CTRLMSG, ctrl_block(0x80, 0x06, 18, 0x80001000), 32, 0, 0);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == IPC_EINVAL, "GET_DESCRIPTOR via ctrl -> EINVAL");

  // Game session: Ready, Activate, status, read a figure, write, query errors
  u8 fig[1024];
  for (int i = 0; i < 1024; i++) fig[i] = (u8)(i * 7 + 3);
  portal_load(3, fig);

  CHECK(send_cmd((const u8*)"R", 2) == 10, "R ctrl result");
  u32 t0 = now;
  const u8* r = read_reply('R');
  CHECK(r[1] == 0x02 && r[2] == 0x1B, "R reply");
  CHECK(now - t0 >= 22, "reply delayed >= 22ms (got %u)", now - t0);

  CHECK(send_cmd((const u8*)"A\x01", 2) == 10, "A ctrl result");
  r = read_reply('A');
  CHECK(r[1] == 1 && r[2] == 0xFF && r[3] == 0x77, "A reply");

  bool saw_added = false;
  for (int i = 0; i < 10 && !saw_added; i++) {
    r = read_report();
    if (r[0] == 'S' && ((rbe32((const u8[]){r[4], r[3], r[2], r[1]}) >> 6) & 3) == 3) saw_added = true;
  }
  CHECK(saw_added, "status shows slot 3 ADDED");
  CHECK(r[6] == 1, "status active flag");

  u8 got[1024];
  for (int blk = 0; blk < 64; blk++) {
    u8 q[3] = {'Q', 0x13, (u8)blk};
    CHECK(send_cmd(q, 3) == 11, "Q ctrl result");
    r = read_reply('Q');
    CHECK(r[1] == 0x13 && r[2] == blk, "Q header blk %d", blk);
    memcpy(got + blk * 16, r + 3, 16);
  }
  CHECK(memcmp(got, fig, 1024) == 0, "figure read back intact");

  u8 w[19] = {'W', 0x13, 8};
  memset(w + 3, 0xAB, 16);
  CHECK(send_cmd(w, 19) == 27, "W ctrl result");
  r = read_reply('W');
  CHECK(r[1] == 0x13 && r[2] == 8, "W reply");
  CHECK(portal_figure_data(3)[8 * 16] == 0xAB, "write landed in figure");

  u8 q2[3] = {'Q', 0x14, 0};
  send_cmd(q2, 3);
  r = read_reply('Q');
  CHECK(r[1] == 0x01, "empty slot -> error");

  // Commands on the interrupt OUT endpoint work too; audio is ignored.
  memcpy(ppc_mem + 0x4000, "C\x10\x20\x30", 4);
  m = ioctl_msg(HID4_INTRMSG_OUT, intr_block(0x02, 4, 0x80004000), 32, 0, 0);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == 4, "OUT result");
  m = ioctl_msg(HID4_INTRMSG_OUT, intr_block(0x02, 64, 0x80004000), 32, 0, 0);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == 64, "audio packet acknowledged");

  // CancelInterrupt completes a pending IN read with -7022
  ipcmessage* pend = ioctl_msg(HID4_INTRMSG_IN, intr_block(0x81, 32, 0x90002000), 32, 0, 0);
  send_cmd((const u8*)"M\x01", 2);  // queue a delayed reply so the read stays pending
  hid4_ioctl(pend, now);
  CHECK(last_result(pend) == 0x7FFFFFFF || last_result(pend) == 32, "IN pending or served");
  if (last_result(pend) == 0x7FFFFFFF) {
    u8 cin[8] = {0, 0, 0, 0, 0x81};
    m = ioctl_msg(HID4_CANCELINTERRUPT, cin, 8, 0, 0);
    hid4_ioctl(m, now);
    CHECK(last_result(pend) == -7022 && last_result(m) == 0, "cancel");
  }

  m = ioctl_msg(HID4_SHUTDOWN, 0, 0, 0, 0);
  hid4_ioctl(m, now);
  CHECK(last_result(hook) == -1 && rbe32(list2) == 0xFFFFFFFF, "shutdown releases devchange hook");
  CHECK(last_result(m) == 0, "shutdown result");
  CHECK(s_leaving == 1, "shutdown releases the network (the Wii waits for it on exit)");
  CHECK(s_shutdowns == 1, "shutdown is reported, so a Reset can be told apart from a close");

  // After shutdown, GetDeviceChange answers immediately again
  m = ioctl_msg(HID4_GETDEVICECHANGE, 0, 0, calloc(1, 0x600), 0x600);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == 0, "devchange after shutdown");
  CHECK(s_back >= 1, "the game coming back brings the network back");

  // Game exit: it closes /dev/usb/hid with a device-change hook and a report
  // read still pending. Both must be answered, or the console hangs on exit.
  u8* hook_buf = calloc(1, 0x600);
  ipcmessage* exit_hook = ioctl_msg(HID4_GETDEVICECHANGE, 0, 0, hook_buf, 0x600);
  hid4_ioctl(exit_hook, now);
  CHECK(last_result(exit_hook) == 0x7FFFFFFF, "hook pending before exit");
  send_cmd((const u8*)"M\x01", 2);  // a delayed reply keeps the next read waiting
  ipcmessage* exit_in = ioctl_msg(HID4_INTRMSG_IN, intr_block(0x81, 32, 0x90005000), 32, 0, 0);
  memset(ppc_mem + 0x5000, 0xCC, 32);
  hid4_ioctl(exit_in, now);
  CHECK(last_result(exit_in) == 0x7FFFFFFF, "read pending before exit");
  hid4_close();
  CHECK(last_result(exit_hook) == -1 && rbe32(hook_buf) == 0xFFFFFFFF, "close releases the hook");
  CHECK(last_result(exit_in) == -7022, "close cancels the pending read");
  CHECK(hid4_pending_in() == 0 && !hid4_game_attached(), "nothing left pending after close");
  CHECK(s_leaving == 2, "close releases the network too");
  for (int i = 0; i < 50; i++) {
    now += 2;
    hid4_pump(now);
  }
  CHECK(ppc_mem[0x5000] == 0xCC, "no writes into game memory after close");
  // Re-opening later (next game) works again straight away.
  m = ioctl_msg(HID4_GETDEVICECHANGE, 0, 0, calloc(1, 0x600), 0x600);
  hid4_ioctl(m, now);
  CHECK(last_result(m) == 0, "device list available again after reopen");

  printf(failures ? "hid4_test: %d FAILURES\n" : "hid4_test: all checks passed\n", failures);
  return failures ? 1 : 0;
}
