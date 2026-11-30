// SkyPortal IOS module: a virtual Skylanders Portal of Power inside a d2x cIOS.
//
// The main thread is the resource manager for /dev/usb/hid (HID v4): it runs
// the portal protocol (shared with the Pico firmware: firmware/src/portal.c)
// and the PC link protocol (firmware/src/link.c). A network thread carries the
// link protocol over TCP so the SkyPortal PC app can drive it over Wi-Fi.
#include <stdarg.h>
#include <string.h>

#include "../../../firmware/src/link.h"
#include "../../../firmware/src/portal.h"
#include "hid4.h"
#include "sky.h"

// --- shared rings -----------------------------------------------------------
static u8 s_rx_buf[4096];
static u8 s_tx_buf[8192];
static u8 s_logq_buf[2048];
ring_t g_rx = {s_rx_buf, sizeof(s_rx_buf), 0, 0};
ring_t g_tx = {s_tx_buf, sizeof(s_tx_buf), 0, 0};
ring_t g_logq = {s_logq_buf, sizeof(s_logq_buf), 0, 0};
volatile u32 g_client_epoch;
volatile u32 g_now_ms;
s32 g_main_queue = -1;
s32 g_main_thread = -1;

static u32 s_queue_storage[64] ALIGNED(32);
static u32 s_open_count;  // handles open on /dev/usb/hid (the game may hold several)
static u32 s_tick_cookie;
static u32 s_now_ms;
static u8 s_net_stack[0x3000] ALIGNED(32);

// Recent log lines, replayed to the PC when it connects.
static char s_history[3072];
static u32 s_history_len;

static void history_add(const char* line) {
  u32 n = (u32)strlen(line) + 1;
  if (n > sizeof(s_history)) return;
  while (s_history_len + n > sizeof(s_history)) {  // drop oldest line
    u32 first = (u32)strlen(s_history) + 1;
    memmove(s_history, s_history + first, s_history_len - first);
    s_history_len -= first;
  }
  memcpy(s_history + s_history_len, line, n);
  s_history_len += n;
}

static void emit_log_main(const char* line) {
  history_add(line);
  link_send_log(line);
}

void sky_log(const char* fmt, ...) {
  char line[160];
  va_list ap;
  va_start(ap, fmt);
  sky_format(line, sizeof(line), fmt, ap);
  va_end(ap);
  svc_write(line);  // USB Gecko, if present
  svc_write("\n");
  if (os_get_thread_id() == g_main_thread) {
    emit_log_main(line);
  } else {
    ring_write(&g_logq, line, (u32)strlen(line) + 1);
  }
}

// --- platform hooks used by hid4.c ------------------------------------------
void plat_reply(ipcmessage* msg, s32 result) { os_message_queue_ack(msg, result); }
void plat_inval(void* p, u32 len) { os_sync_before_read(p, (s32)len); }
void plat_flush(void* p, u32 len) { os_sync_after_write(p, (s32)len); }
// HIDv4 request blocks carry PPC virtual addresses (0x8/0x9/0xC/0xD...);
// translate to physical and copy with MLOAD's privileged, cache-aware memcpy.
static inline void* ppc_phys(u32 a) { return (void*)(a & 0x1FFFFFFF); }
void plat_ppc_read(void* dst, u32 ppc_addr, u32 len) { swi_umemcpy(dst, ppc_phys(ppc_addr), (s32)len); }
void plat_ppc_write(u32 ppc_addr, const void* src, u32 len) {
  swi_memcpy(ppc_phys(ppc_addr), src, (s32)len);
}

void plat_game_leaving(void) { net_release(); }
void plat_game_back(void) { net_resume(); }

// --- link.c glue --------------------------------------------------------------
bool link_tx(const uint8_t* data, uint16_t len) { return ring_write(&g_tx, data, len) == len; }
uint16_t link_tx_free(void) {
  u32 f = ring_free(&g_tx);
  return (uint16_t)(f > 0xFFFF ? 0xFFFF : f);
}
uint8_t link_usb_state(void) { return hid4_game_attached() ? USB_STATE_MOUNTED : USB_STATE_DETACHED; }

// --- main loop ----------------------------------------------------------------
static void on_tick(void) {
  static u32 seen_epoch;
  static bool was_attached;
  u8 buf[256];
  u32 n;

  if (g_client_epoch != seen_epoch) {  // new PC connection: replay history
    seen_epoch = g_client_epoch;
    // (No MSG_EV_BOOT here: figures survive PC reconnects; the app syncs via HELLO.)
    for (u32 off = 0; off < s_history_len;) {
      link_send_log(s_history + off);
      off += (u32)strlen(s_history + off) + 1;
    }
  }
  while ((n = ring_read(&g_rx, buf, sizeof(buf))) != 0)
    for (u32 i = 0; i < n; i++) link_rx_byte(buf[i]);

  // Log lines from the network thread (NUL-terminated records).
  static char pending[160];
  static u32 plen;
  while (ring_read(&g_logq, buf, 1)) {
    if (plen < sizeof(pending) - 1) pending[plen++] = (char)buf[0];
    if (buf[0] == 0) {
      pending[sizeof(pending) - 1] = 0;
      emit_log_main(pending);
      plen = 0;
    }
  }

  bool attached = hid4_game_attached();
  if (attached != was_attached) {
    was_attached = attached;
    link_send_usb_state(attached ? USB_STATE_MOUNTED : USB_STATE_DETACHED);
    if (attached) sky_log("Game opened the portal");
  }
  hid4_pump(s_now_ms);
  if (g_tx_queue >= 0 && ring_used(&g_tx)) os_message_queue_send(g_tx_queue, 2, 1);  // wake the send thread
}

static u32 net_entry(void* arg) {
  (void)arg;
  net_thread_main();
  return 0;
}

int main(void) {
  g_main_thread = os_get_thread_id();
  portal_init();
  portal_config_t cfg = {.status_interval_ms = SKY_STATUS_INTERVAL_MS,
                         .response_delay_ms = SKY_RESPONSE_DELAY_MS};
  portal_set_config(&cfg);
  link_init();
  hid4_init();

  g_main_queue = os_message_queue_create(s_queue_storage, 64);
  s32 reg = os_device_register("/dev/usb/hid", g_main_queue);
  sky_log("SkyPortal %d.%d starting (mload v%x); register /dev/usb/hid -> %d", SKY_VERSION_MAJOR,
          SKY_VERSION_MINOR, swi_mload_version(), reg);
  os_create_timer(SKY_TICK_MS * 1000, SKY_TICK_MS * 1000, g_main_queue, (s32)&s_tick_cookie);

  s32 tid = os_thread_create(net_entry, 0, s_net_stack + sizeof(s_net_stack), sizeof(s_net_stack),
                             0x48, 0);  // = NET_THREAD_PRIO in net.c (<= this thread's)
  if (tid >= 0) os_thread_continue(tid);
  else sky_log("network thread failed: %d", tid);

  for (;;) {
    u32 msg;
    if (os_message_queue_receive(g_main_queue, &msg, 0) < 0) continue;
    if (msg == (u32)&s_tick_cookie) {
      s_now_ms += SKY_TICK_MS;
      g_now_ms = s_now_ms;
      on_tick();
      continue;
    }
    ipcmessage* m = (ipcmessage*)msg;
    switch (m->command) {
      case IOS_OPEN:
        if (sky_strcmp(m->open.device, "/dev/usb/hid") == 0) {
          s_open_count++;
          plat_game_back();  // (a close-and-reopen while playing is not an exit)
          plat_reply(m, 0);
        } else {
          plat_reply(m, IPC_ENOENT);
        }
        break;
      case IOS_CLOSE:
        if (s_open_count) s_open_count--;
        // Answer pending requests first, or the Wii hangs on exit. Only the last handle closing
        // means the game has let go (hid4_close also starts the network release).
        if (s_open_count == 0) hid4_close();
        plat_reply(m, 0);
        break;
      case IOS_IOCTL:
        hid4_ioctl(m, s_now_ms);
        break;
      default:
        plat_reply(m, IPC_EINVAL);
        break;
    }
  }
}
