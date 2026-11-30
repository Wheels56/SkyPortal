// Network thread: Wi-Fi bring-up, TCP server for the PC app, UDP discovery.
// Socket ioctls follow libogc's network_wii.c and Dolphin's IOS/Network.
#include <string.h>

#include "../../../firmware/src/link.h"
#include "sky.h"

enum {
  SO_ACCEPT = 1,
  SO_BIND = 2,
  SO_CLOSE = 3,
  SO_SETSOCKOPT = 9,
  SO_LISTEN = 10,
  SO_POLL = 11,
  SOV_RECVFROM = 12,
  SOV_SENDTO = 13,
  SO_SOCKET = 15,
  SO_GETHOSTID = 16,
  SO_STARTUP = 0x1F,
};
#define AF_INET 2
#define SOCK_STREAM 1
#define SOCK_DGRAM 2
#define SOL_SOCKET 0xFFFF
#define SO_REUSEADDR 0x0004
#define SO_KEEPALIVE 0x0008
#define IPPROTO_TCP 6
#define TCP_NODELAY 1
#define TCP_MAXSEG 2
// Small TCP segments: on a weak Wii Wi-Fi link large packets are lost far
// more often than small ones (measured ~55% at 1400 bytes vs ~5% at 32), and
// each loss stalls TCP for seconds. 256-byte segments keep a figure (1 KB)
// flowing in a few small packets instead of one big one.
#define SKY_SEGMENT 256
#define POLL_IN 0x0003   // RDNORM | RDBAND
#define POLL_ERR 0x0020
#define POLL_HUP 0x0040
#define POLL_NVAL 0x0080

typedef struct {
  s32 socket;
  u32 events;
  u32 revents;
} pollsd;

static s32 s_top = -1;
static s32 s_queue = -1;
static u32 s_queue_storage[8] ALIGNED(32);
static u32 s_ip;
static bool s_full_restart;       // next round: close /dev/net/ip/top and bring Wi-Fi up again
static volatile u32 s_net_gen;     // bumped on every full restart (send thread reopens its handle)
// The game is exiting: the Wii's shutdown asks the network service (KD) to stop, and that waits
// for every socket user to clean up; one that never does leaves the Wii on a black screen. So
// when the game lets go of the portal (Shutdown, or its last handle closed), everything network-
// related is released. Not at once: games also close and re-attach the portal while playing (when
// a figure arrives, for instance), so the release waits LEAVE_GRACE_MS and is called off if the
// game comes back in the meantime. A real exit just waits that much longer.
#define LEAVE_GRACE_MS 1500
static volatile bool s_leave_pending;
static volatile u32 s_leave_at;
static volatile bool s_released;  // the network is handed back (the send thread drops its handle)
void net_release(void) {
  if (!s_leave_pending) {
    s_leave_at = g_now_ms;
    s_leave_pending = true;
  }
}
void net_resume(void) { s_leave_pending = false; }
static bool leaving(void) { return s_leave_pending && (u32)(g_now_ms - s_leave_at) >= LEAVE_GRACE_MS; }

// IPC buffers (32-byte aligned, flushed/invalidated around every call)
static u32 s_params[16] ALIGNED(32);
static u8 s_addr[32] ALIGNED(32);
static pollsd s_poll[4] ALIGNED(32);
static u8 s_io[1024] ALIGNED(32);
static u8 s_kd[32] ALIGNED(32);

static void sleep_ms(u32 ms) {
  u32 msg;
  while (os_message_queue_receive(s_queue, &msg, 1) == 0) {
  }
  for (u32 t = 0; t < ms; t += 10) os_message_queue_receive(s_queue, &msg, 0);
}

// Cache handling for buffers the network software fills. It copies into them with this same ARM
// CPU, so the new bytes can still be in the data cache when the call returns: discarding the
// cache *afterwards* (as for memory the PowerPC writes) throws them away, and we would read the
// previous message instead (what made requests get the answer to the one before). So: write back
// and discard *before* the call (covers a writer that goes straight to memory too), never after.
static void out_ready(void* p, u32 len) {
  os_sync_after_write(p, (s32)len);
  os_sync_before_read(p, (s32)len);
}

static s32 ioctl_sync(s32 req, void* in, u32 inlen, void* out, u32 outlen) {
  if (in) os_sync_after_write(in, (s32)inlen);
  if (out) out_ready(out, outlen);
  return os_ioctl(s_top, req, in, (s32)inlen, out, (s32)outlen);
}

static void make_addr(u8* a, u32 ip, u16 port) {
  memset(a, 0, 28);
  a[0] = 8;
  a[1] = AF_INET;
  a[2] = (u8)(port >> 8);
  a[3] = (u8)port;
  a[4] = (u8)(ip >> 24);
  a[5] = (u8)(ip >> 16);
  a[6] = (u8)(ip >> 8);
  a[7] = (u8)ip;
}

static s32 so_socket(u32 type) {
  s_params[0] = AF_INET;
  s_params[1] = type;
  s_params[2] = 0;
  return ioctl_sync(SO_SOCKET, s_params, 12, 0, 0);
}

static s32 so_close(s32 s) {
  s_params[0] = (u32)s;
  return ioctl_sync(SO_CLOSE, s_params, 4, 0, 0);
}

static s32 so_setsockopt(s32 s, u32 level, u32 opt, u32 val) {
  memset(s_params, 0, 40);
  s_params[0] = (u32)s;
  s_params[1] = level;
  s_params[2] = opt;
  s_params[3] = 4;
  s_params[4] = val;
  return ioctl_sync(SO_SETSOCKOPT, s_params, 40, 0, 0);
}

static s32 so_bind(s32 s, u16 port) {
  memset(s_params, 0, 36);
  s_params[0] = (u32)s;
  s_params[1] = 1;  // has_name
  make_addr((u8*)&s_params[2], 0, port);
  return ioctl_sync(SO_BIND, s_params, 36, 0, 0);
}

static s32 so_listen(s32 s, u32 backlog) {
  s_params[0] = (u32)s;
  s_params[1] = backlog;
  return ioctl_sync(SO_LISTEN, s_params, 8, 0, 0);
}

static s32 so_accept(s32 s) {
  s_params[0] = (u32)s;
  memset(s_addr, 0, 8);
  s_addr[0] = 8;
  return ioctl_sync(SO_ACCEPT, s_params, 4, s_addr, 8);
}

static s32 so_poll(pollsd* fds, u32 n, u32 timeout_ms) {
  s_params[0] = 0;
  s_params[1] = timeout_ms;
  return ioctl_sync(SO_POLL, s_params, 8, fds, n * sizeof(pollsd));
}

static s32 so_recvfrom(s32 s, u8* buf, u32 len, u8* from) {
  ioctlv v[3];
  s_params[0] = (u32)s;
  s_params[1] = 0;
  v[0].data = s_params;
  v[0].len = 8;
  v[1].data = buf;
  v[1].len = len;
  v[2].data = from;
  v[2].len = from ? 8 : 0;
  if (from) {
    memset(from, 0, 8);
    from[0] = 8;
    out_ready(from, 8);
  }
  os_sync_after_write(s_params, 8);
  out_ready(buf, len);
  return os_ioctlv(s_top, SOV_RECVFROM, 1, 2, v);
}

static s32 so_sendto_on(s32 fd, u32* params, s32 s, const u8* buf, u32 len, const u8* to) {
  ioctlv v[2];
  memset(params, 0, 40);
  params[0] = (u32)s;
  params[1] = 0;
  params[2] = to ? 1 : 0;
  if (to) memcpy(&params[3], to, 8);
  v[0].data = (void*)buf;
  v[0].len = len;
  v[1].data = params;
  v[1].len = 40;
  os_sync_after_write((void*)buf, (s32)len);
  os_sync_after_write(params, 40);
  return os_ioctlv(fd, SOV_SENDTO, 2, 0, v);
}

static s32 so_sendto(s32 s, const u8* buf, u32 len, const u8* to) {
  return so_sendto_on(s_top, s_params, s, buf, len, to);
}

static bool net_startup(void) {
  // NWC24 / KD startup brings the interface up with the console's saved Wi-Fi
  // settings (same sequence as libogc's net_init).
  s32 fd = os_open("/dev/net/kd/request", 0);
  if (fd >= 0) {
    for (int i = 0; i < 50; i++) {
      out_ready(s_kd, 32);
      s32 r = os_ioctl(fd, 6, 0, 0, s_kd, 32);
      s32 res = (s32)((s_kd[0] << 24) | (s_kd[1] << 16) | (s_kd[2] << 8) | s_kd[3]);
      if (r == 0 && res == -29) {
        sleep_ms(100);
        continue;
      }
      sky_log("net: KD startup ioctl=%d result=%d", r, res);
      break;
    }
    os_close(fd);
  } else {
    sky_log("net: open /dev/net/kd/request failed: %d", fd);
  }

  for (int i = 0; i < 50 && s_top < 0; i++) {
    s_top = os_open("/dev/net/ip/top", 0);
    if (s_top < 0) sleep_ms(200);
  }
  if (s_top < 0) {
    sky_log("net: open /dev/net/ip/top failed: %d", s_top);
    return false;
  }
  s32 r = ioctl_sync(SO_STARTUP, 0, 0, 0, 0);
  sky_log("net: socket startup -> %d", r);
  for (int i = 0; i < 60; i++) {
    s_ip = (u32)ioctl_sync(SO_GETHOSTID, 0, 0, 0, 0);
    if (s_ip && s_ip != 0xFFFFFFFF) {
      sky_log("net: Wii IP address %u.%u.%u.%u (TCP port %u)", s_ip >> 24, (s_ip >> 16) & 255,
              (s_ip >> 8) & 255, s_ip & 255, SKY_TCP_PORT);
      return true;
    }
    sleep_ms(500);
  }
  sky_log("net: no IP address (is Wi-Fi set up in Wii Settings?)");
  return false;
}

static void handle_discovery(s32 udp) {
  static u8 from[8] ALIGNED(32);
  s32 n = so_recvfrom(udp, s_io, 64, from);
  if (n < 10 || memcmp(s_io, "SKYPORTAL?", 10) != 0) return;
  static u8 reply[24] ALIGNED(32);
  memcpy(reply, "SKYPORTAL!", 10);
  reply[10] = LINK_PROTO_VERSION;
  reply[11] = SKY_VERSION_MAJOR;
  reply[12] = SKY_VERSION_MINOR;
  reply[13] = 1;  // platform: Wii
  reply[14] = (u8)(s_ip >> 24);
  reply[15] = (u8)(s_ip >> 16);
  reply[16] = (u8)(s_ip >> 8);
  reply[17] = (u8)s_ip;
  reply[18] = (u8)(SKY_TCP_PORT >> 8);
  reply[19] = (u8)SKY_TCP_PORT;
  so_sendto(udp, reply, 20, from);
}

// IOS socket errors are negative errno values in IOS's own numbering
// (see Dolphin IOS/Network/Socket.h).
static const char* errname(s32 e) {
  switch (e) {
    case 0: return "closed by the app";
    case -6: return "EAGAIN";
    case -13: return "ECONNABORTED";
    case -15: return "ECONNRESET";
    case -27: return "EINTR";
    case -38: return "ENETDOWN";
    case -39: return "ENETRESET";
    case -40: return "ENETUNREACH";
    case -42: return "ENOBUFS";
    case -49: return "ENOMEM";
    case -56: return "ENOTCONN";
    case -66: return "EPIPE";
    case -76: return "ETIMEDOUT";
    case -8: return "IPC queue full";
    case -22: return "IPC out of memory";
    default: return "error";
  }
}

// Errors that just mean "not right now": retry instead of dropping the app.
static bool transient(s32 e) {
  return e == -6 || e == -27 || e == -42 || e == -49 || e == -8 || e == -22;
}

// --- send thread ---------------------------------------------------------
// Replies and events go out from their own thread, woken by the main thread
// the moment data is queued (and by a 20 ms timer as a backstop), so sending
// never waits for the receive side's poll() to return. It uses its own
// /dev/net/ip/top handle and buffers.
s32 g_tx_queue = -1;
static volatile s32 s_client = -1;     // current app connection (set by the net thread)
static volatile s32 s_tx_error = 1;    // 1 = fine, else the error the last send hit
static u32 s_tx_queue_storage[16] ALIGNED(32);
static u32 s_tx_params[16] ALIGNED(32);
static u8 s_tx_buf[1024] ALIGNED(32);
static u8 s_tx_stack[0x1000] ALIGNED(32);
static s32 s_tx_top = -1;
static bool s_tx_thread_ok;            // false: the net thread sends inline instead

static void tx_wait(void) {  // brief pause before retrying a send
  u32 m;
  if (s_tx_thread_ok) os_message_queue_receive(g_tx_queue, &m, 0);  // next wake-up (<= 20 ms)
  else sleep_ms(5);
}

static s32 tx_send_all(s32 sock) {
  u32 avail = ring_used(&g_tx);
  while (avail) {
    u32 n = ring_read(&g_tx, s_tx_buf, avail > SKY_SEGMENT ? SKY_SEGMENT : avail);
    avail -= n;
    u32 off = 0;
    int retries = 0;
    while (off < n) {
      if (s_client != sock) return 1;  // connection replaced or closed meanwhile
      s32 r = so_sendto_on(s_tx_top, s_tx_params, sock, s_tx_buf + off, n - off, 0);
      if (r > 0) {
        off += (u32)r;
        retries = 0;
      } else if (transient(r) && ++retries < 150) {
        tx_wait();
      } else {
        return r == 0 ? -66 : r;
      }
    }
  }
  return 1;
}

static u32 tx_thread(void* arg) {
  (void)arg;
  int errors = 0;
  for (;;) {
    u32 m;
    if (os_message_queue_receive(g_tx_queue, &m, 0) < 0) {
      if (++errors > 50) {  // never spin: hand sending back to the net thread
        s_tx_thread_ok = false;
        os_thread_cancel(0, 0);
      }
      continue;
    }
    errors = 0;
    if (s_released) {  // the game has exited: send nothing, and let go of our handle
      ring_clear_from_consumer(&g_tx);
      if (s_tx_top >= 0 && s_tx_top != s_top) os_close(s_tx_top);
      s_tx_top = -1;
      continue;
    }
    s32 c = s_client;
    if (c < 0) {
      ring_clear_from_consumer(&g_tx);  // nobody to send to
      continue;
    }
    if (s_tx_error != 1 || !ring_used(&g_tx)) continue;
    static u32 gen;
    if (gen != s_net_gen && s_tx_top >= 0 && s_tx_top != s_top) os_close(s_tx_top), s_tx_top = -1;
    gen = s_net_gen;
    if (s_tx_top < 0) s_tx_top = os_open("/dev/net/ip/top", 0);
    if (s_tx_top < 0) s_tx_top = s_top;  // fall back to the shared handle
    s32 r = tx_send_all(c);
    if (r != 1) {
      if (s_client == c) s_tx_error = r;
      if (s_tx_top >= 0 && s_tx_top != s_top) os_close(s_tx_top);
      s_tx_top = -1;  // reopen next time (the network stack may have restarted)
    }
  }
  return 0;
}

// IOS only lets a thread create threads at or below its own priority, so the
// network threads run at the main thread's priority (they are blocked in
// socket calls almost all the time) and never wait behind it. If it can't start, the net thread sends.
#define NET_THREAD_PRIO 0x48  // same as the main thread (start.s)
#define TX_THREAD_PRIO 0x48
static void start_tx_thread(void) {
  s32 q = os_message_queue_create(s_tx_queue_storage, 16);
  s32 t = q >= 0 ? os_create_timer(20000, 20000, q, 1) : -1;
  s32 tid = (q >= 0 && t >= 0)
                ? os_thread_create(tx_thread, 0, s_tx_stack + sizeof(s_tx_stack), sizeof(s_tx_stack),
                                   TX_THREAD_PRIO, 0)
                : -1;
  if (tid >= 0) {
    g_tx_queue = q;
    s_tx_thread_ok = true;
    os_thread_continue(tid);
  } else {
    sky_log("net: send thread unavailable (queue %d, timer %d, thread %d); sending inline", q, t, tid);
  }
}

static void tx_inline(s32 client) {  // fallback when the send thread isn't running
  if (s_tx_thread_ok) return;
  if (client < 0) {
    ring_clear_from_consumer(&g_tx);  // nobody to send to (history is replayed on connect)
    return;
  }
  if (s_tx_error != 1 || !ring_used(&g_tx)) return;
  s_tx_top = s_top;
  s32 r = tx_send_all(client);
  if (r != 1) s_tx_error = r;
}

static s32 make_server(s32* lsock, s32* usock) {
  *lsock = so_socket(SOCK_STREAM);
  *usock = so_socket(SOCK_DGRAM);
  if (*lsock < 0 || *usock < 0) {
    sky_log("net: socket() failed: %d / %d", *lsock, *usock);
    return -1;
  }
  so_setsockopt(*lsock, SOL_SOCKET, SO_REUSEADDR, 1);
  // The MSS advertised to the PC comes from the listening socket.
  s32 mss = so_setsockopt(*lsock, IPPROTO_TCP, TCP_MAXSEG, SKY_SEGMENT);
  sky_log("net: small TCP segments (%u bytes): %s (%d)", SKY_SEGMENT, mss >= 0 ? "on" : "not supported", mss);
  s32 r1 = so_bind(*lsock, SKY_TCP_PORT), r2 = so_listen(*lsock, 1), r3 = so_bind(*usock, SKY_UDP_PORT);
  if (r1 < 0 || r2 < 0 || r3 < 0) {
    sky_log("net: bind/listen failed: %d %d %d", r1, r2, r3);
    return -1;
  }
  return 0;
}

static void serve(void) {
  s32 lsock = -1, usock = -1;
  if (make_server(&lsock, &usock) < 0) goto out;
  sky_log("net: waiting for the SkyPortal app");

  s32 client = -1;
  u32 connected_at = 0;
  // The app pings every 2 s while connected and searches every few seconds
  // while not. Hearing nothing for long means the Wii's own Wi-Fi has died
  // (it can, e.g. after a burst of large packets), so bring it up again.
  u32 last_heard = g_now_ms;
  int poll_errors = 0, recv_errors = 0;
  for (;;) {
    if (leaving()) {
      sky_log("net: the game is exiting; releasing the network");
      break;
    }
    u32 n = 0;
    s_poll[n].socket = lsock, s_poll[n].events = POLL_IN, s_poll[n++].revents = 0;
    s_poll[n].socket = usock, s_poll[n].events = POLL_IN, s_poll[n++].revents = 0;
    if (client >= 0) s_poll[n].socket = client, s_poll[n].events = POLL_IN, s_poll[n++].revents = 0;
    s32 r = so_poll(s_poll, n, 10);
    if (r < 0) {
      // Keep the app connected through short hiccups; only rebuild the
      // network after ~3 s of continuous failure.
      if (++poll_errors == 1) sky_log("net: poll error %d (%s); retrying", r, errname(r));
      if (poll_errors > 300) {
        sky_log("net: network unavailable for 3 s; restarting Wi-Fi");
        s_full_restart = true;
        break;
      }
      sleep_ms(10);
      continue;
    }
    if (poll_errors > 1) sky_log("net: network recovered after %d poll errors", poll_errors);
    poll_errors = 0;

    if (s_poll[0].revents & (POLL_ERR | POLL_NVAL)) {
      sky_log("net: listening socket failed (revents %x); recreating", s_poll[0].revents);
      break;
    }
    if (s_poll[0].revents & POLL_IN) {
      s32 c = so_accept(lsock);
      if (c >= 0) {
        if (client >= 0) {
          sky_log("net: app reconnected; replacing the old connection");
          s_client = -1;
          so_close(client);
        }
        client = c;
        recv_errors = 0;
        connected_at = g_now_ms;
        so_setsockopt(client, IPPROTO_TCP, TCP_NODELAY, 1);
        so_setsockopt(client, IPPROTO_TCP, TCP_MAXSEG, SKY_SEGMENT);
        so_setsockopt(client, SOL_SOCKET, SO_KEEPALIVE, 1);
        s_tx_error = 1;
        s_client = client;
        g_client_epoch++;
        sky_log("net: SkyPortal app connected");
      }
    }
    if (s_poll[1].revents & POLL_IN) {
      last_heard = g_now_ms;
      handle_discovery(usock);
    }
    if (s_poll[0].revents & POLL_IN) last_heard = g_now_ms;
    u32 quiet = g_now_ms - last_heard;
    if (quiet > (client >= 0 ? 20000u : 30000u)) {
      sky_log("net: nothing from the app for %u s; restarting Wi-Fi", quiet / 1000);
      s_full_restart = true;
      break;
    }

    s32 drop = 1;  // 1 = keep the connection
    if (client >= 0 && n == 3 && (s_poll[2].revents & (POLL_IN | POLL_ERR | POLL_HUP | POLL_NVAL))) {
      s32 got = so_recvfrom(client, s_io, sizeof(s_io), 0);
      if (got > 0) {
        recv_errors = 0;
        last_heard = g_now_ms;
        for (u32 off = 0; off < (u32)got;) {  // main thread drains every 2 ms
          off += ring_write(&g_rx, s_io + off, (u32)got - off > 256 ? 256 : (u32)got - off);
          if (off < (u32)got) sleep_ms(10);
        }
      } else if (transient(got) && ++recv_errors < 100) {
        sleep_ms(5);
      } else {
        drop = got;
      }
    }
    tx_inline(client);
    if (client >= 0 && drop == 1 && s_tx_error != 1) drop = s_tx_error;  // the send thread hit an error
    if (client >= 0 && drop != 1) {
      sky_log("net: app connection lost after %u s: %s (%d)", (g_now_ms - connected_at) / 1000,
              errname(drop), drop);
      s_client = -1;
      so_close(client);
      client = -1;
    }
  }
  s_client = -1;
  if (client >= 0) so_close(client);
out:
  if (lsock >= 0) so_close(lsock);
  if (usock >= 0) so_close(usock);
}

// Hand the network back: sockets are already closed (serve() closes them on its way out); tell
// KD we're done with it (the matching call to the start-up in net_startup), and close our handle.
static void release_network(void) {
  s_client = -1;
  s_net_gen++;
  if (g_tx_queue >= 0) os_message_queue_send(g_tx_queue, 3, 1);  // the send thread drops its handle
  s32 fd = os_open("/dev/net/kd/request", 0);
  if (fd >= 0) {
    out_ready(s_kd, 32);
    s32 r = os_ioctl(fd, 7, 0, 0, s_kd, 32);  // NWC24 cleanup socket
    os_close(fd);
    sky_log("net: network released (KD cleanup %d)", r);
  }
  if (s_top >= 0) {
    os_close(s_top);
    s_top = -1;
  }
}

void net_thread_main(void) {
  s_queue = os_message_queue_create(s_queue_storage, 8);
  os_create_timer(10000, 10000, s_queue, 1);

  start_tx_thread();
  takeover_run();

  sleep_ms(500);
  for (;;) {
    if (leaving()) {
      release_network();
      s_released = true;
      while (s_leave_pending) sleep_ms(50);
      s_released = false;
      sky_log("net: the game is back; starting the network again");
      continue;
    }
    if (s_top >= 0 || net_startup()) serve();
    if (s_full_restart && s_top >= 0) {
      s_full_restart = false;
      s_net_gen++;
      os_close(s_top);
      s_top = -1;
      sleep_ms(1000);
      continue;  // net_startup() again: KD start-up, sockets, IP
    }
    // Rebuild sockets quickly; redo the full Wi-Fi start-up only if the
    // interface lost its address.
    if (s_top >= 0) {
      u32 ip = (u32)ioctl_sync(SO_GETHOSTID, 0, 0, 0, 0);
      if (!ip || ip == 0xFFFFFFFF) {
        sky_log("net: lost the IP address; restarting Wi-Fi");
        os_close(s_top);
        s_top = -1;
      } else if (ip != s_ip) {
        s_ip = ip;
        sky_log("net: Wii IP address is now %u.%u.%u.%u", ip >> 24, (ip >> 16) & 255, (ip >> 8) & 255,
                ip & 255);
      }
    }
    sleep_ms(s_top >= 0 ? 200 : 2000);
  }
}
