// Framed serial protocol between the PC app and the bridge. See link.h.
#include "link.h"

#include <string.h>

#include "portal.h"

enum { RX_SYNC1, RX_SYNC2, RX_TYPE, RX_LEN1, RX_LEN2, RX_PAYLOAD, RX_CRC };

static uint8_t s_state = RX_SYNC1;
static uint8_t s_type;
static uint16_t s_len, s_pos;
static uint8_t s_payload[LINK_MAX_PAYLOAD];
static bool s_log_cmds;

uint8_t link_crc8(const uint8_t* data, uint16_t len, uint8_t crc) {
  for (uint16_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (int b = 0; b < 8; b++) crc = (uint8_t)((crc & 0x80) ? (crc << 1) ^ 0x07 : crc << 1);
  }
  return crc;
}

void link_init(void) {
  s_state = RX_SYNC1;
  s_log_cmds = false;
}

void link_send_frame(uint8_t type, const uint8_t* payload, uint16_t len) {
  uint8_t hdr[5] = {0xA5, 0x5A, type, (uint8_t)len, (uint8_t)(len >> 8)};
  uint8_t crc = link_crc8(&hdr[2], 3, 0);
  crc = link_crc8(payload, len, crc);
  // Never emit a partial frame: check room for the whole thing first.
  if (link_tx_free() < (uint16_t)(len + 6)) return;
  link_tx(hdr, 5);
  if (len) link_tx(payload, len);
  link_tx(&crc, 1);
}

static void send_ack(uint8_t req, uint8_t slot, bool ok) {
  uint8_t p[3] = {req, slot, ok ? 1 : 0};
  link_send_frame(MSG_ACK, p, 3);
}

static void send_error(uint8_t req, uint8_t code) {
  uint8_t p[2] = {req, code};
  link_send_frame(MSG_ERROR, p, 2);
}

void link_send_boot(void) {
  uint8_t p[3] = {LINK_PROTO_VERSION, LINK_FW_MAJOR, LINK_FW_MINOR};
  link_send_frame(MSG_EV_BOOT, p, 3);
}

void link_send_usb_state(uint8_t state) { link_send_frame(MSG_EV_USB, &state, 1); }

void link_send_log(const char* text) {
  uint16_t n = 0;
  while (text[n] && n < 200) n++;
  link_send_frame(MSG_EV_LOG, (const uint8_t*)text, n);
}

static void handle_frame(uint8_t type, const uint8_t* p, uint16_t len) {
  switch (type) {
    case MSG_HELLO: {
      uint16_t mask = 0;
      for (int i = 0; i < PORTAL_SLOTS; i++)
        if (portal_slot_loaded((uint8_t)i)) mask |= (uint16_t)(1u << i);
      uint16_t ivl = portal_get_config()->status_interval_ms;
      uint8_t r[12] = {LINK_PROTO_VERSION, LINK_FW_MAJOR, LINK_FW_MINOR, PORTAL_SLOTS,
                       link_usb_state(), portal_is_active() ? 1 : 0, (uint8_t)ivl,
                       (uint8_t)(ivl >> 8), (uint8_t)mask, (uint8_t)(mask >> 8),
                       s_log_cmds ? 1 : 0, LINK_PLATFORM};
      link_send_frame(MSG_INFO, r, sizeof(r));
      break;
    }
    case MSG_LOAD:
      if (len != 1 + PORTAL_FIGURE_SIZE) { send_error(type, 1); break; }
      send_ack(type, p[0], portal_load(p[0], p + 1));
      break;
    case MSG_REMOVE:
      if (len != 1) { send_error(type, 1); break; }
      send_ack(type, p[0], portal_remove(p[0]));
      break;
    case MSG_READ: {
      if (len != 1 || p[0] >= PORTAL_SLOTS) { send_error(type, 1); break; }
      static uint8_t r[2 + PORTAL_FIGURE_SIZE];
      r[0] = p[0];
      r[1] = portal_slot_loaded(p[0]) ? 1 : 0;
      memcpy(r + 2, portal_figure_data(p[0]), PORTAL_FIGURE_SIZE);
      link_send_frame(MSG_FIGURE, r, sizeof(r));
      break;
    }
    case MSG_CONFIG: {
      if (len != 3) { send_error(type, 1); break; }
      portal_config_t cfg = *portal_get_config();  // keeps response_delay_ms
      cfg.status_interval_ms = (uint16_t)(p[0] | (p[1] << 8));
      portal_set_config(&cfg);
      s_log_cmds = p[2] != 0;
      send_ack(type, 0, true);
      break;
    }
    case MSG_CLEAR:
      for (uint8_t i = 0; i < PORTAL_SLOTS; i++) portal_remove(i);
      send_ack(type, 0, true);
      break;
    case MSG_PING:
      link_send_frame(MSG_PONG, p, len);
      break;
    default:
      send_error(type, 2);
      break;
  }
}

void link_rx_byte(uint8_t b) {
  switch (s_state) {
    case RX_SYNC1:
      if (b == 0xA5) s_state = RX_SYNC2;
      break;
    case RX_SYNC2:
      s_state = (b == 0x5A) ? RX_TYPE : (b == 0xA5 ? RX_SYNC2 : RX_SYNC1);
      break;
    case RX_TYPE:
      s_type = b;
      s_state = RX_LEN1;
      break;
    case RX_LEN1:
      s_len = b;
      s_state = RX_LEN2;
      break;
    case RX_LEN2:
      s_len |= (uint16_t)(b << 8);
      s_pos = 0;
      if (s_len > LINK_MAX_PAYLOAD) s_state = RX_SYNC1;
      else s_state = s_len ? RX_PAYLOAD : RX_CRC;
      break;
    case RX_PAYLOAD:
      s_payload[s_pos++] = b;
      if (s_pos >= s_len) s_state = RX_CRC;
      break;
    case RX_CRC: {
      uint8_t hdr[3] = {s_type, (uint8_t)s_len, (uint8_t)(s_len >> 8)};
      uint8_t crc = link_crc8(s_payload, s_len, link_crc8(hdr, 3, 0));
      s_state = RX_SYNC1;
      if (crc == b) handle_frame(s_type, s_payload, s_len);
      break;
    }
  }
}

// ---- portal callbacks forwarded to the PC ----

void portal_on_write(uint8_t slot, uint8_t block, const uint8_t data[PORTAL_BLOCK_SIZE]) {
  uint8_t p[2 + PORTAL_BLOCK_SIZE] = {slot, block};
  memcpy(p + 2, data, PORTAL_BLOCK_SIZE);
  link_send_frame(MSG_EV_WRITE, p, sizeof(p));
}

void portal_on_led(uint8_t side, uint8_t r, uint8_t g, uint8_t b) {
  uint8_t p[4] = {side, r, g, b};
  // LED updates can be very frequent; only send when there is plenty of room.
  if (link_tx_free() > 512) link_send_frame(MSG_EV_LED, p, 4);
}

void portal_on_active(bool active) {
  uint8_t a = active ? 1 : 0;
  link_send_frame(MSG_EV_ACTIVE, &a, 1);
}

void portal_on_command(const uint8_t* buf, uint16_t len) {
  if (!s_log_cmds) return;
  if (buf[0] == 'C' || buf[0] == 'L') return;  // light changes: many per second, no reply, just noise
  if (len > PORTAL_REPORT_SIZE) len = PORTAL_REPORT_SIZE;
  if (link_tx_free() > 1024) link_send_frame(MSG_EV_CMD, buf, len);
}
