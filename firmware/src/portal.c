// Skylanders Portal of Power protocol emulation core. See portal.h.
#include "portal.h"

#include <string.h>

#define RESP_QUEUE_LEN 16
#define STATUS_QUEUE_LEN 4

typedef struct {
  uint8_t data[PORTAL_FIGURE_SIZE];
  bool loaded;
  uint8_t status;  // status as last reported
  uint8_t queue[STATUS_QUEUE_LEN];
  uint8_t qlen;
} slot_t;

static slot_t s_slots[PORTAL_SLOTS];
static bool s_active;
static uint8_t s_counter;
static portal_config_t s_cfg = {.status_interval_ms = 5, .response_delay_ms = 0};

static uint8_t s_resp[RESP_QUEUE_LEN][PORTAL_REPORT_SIZE];
static uint32_t s_resp_time[RESP_QUEUE_LEN];
static uint8_t s_resp_head, s_resp_count;
static uint32_t s_now;  // time of the latest portal_next_report() call

static uint32_t s_last_status_ms;
static bool s_status_now;

static void queue_status(slot_t* s, uint8_t st) {
  if (s->qlen < STATUS_QUEUE_LEN) {
    s->queue[s->qlen++] = st;
  } else {
    // Queue full: collapse to the final state, which is what matters.
    s->queue[STATUS_QUEUE_LEN - 1] = st;
  }
}

static void push_response(const uint8_t* bytes, uint8_t n) {
  if (s_resp_count >= RESP_QUEUE_LEN) return;  // game is not reading; drop
  uint8_t idx = (uint8_t)((s_resp_head + s_resp_count) % RESP_QUEUE_LEN);
  memset(s_resp[idx], 0, PORTAL_REPORT_SIZE);
  memcpy(s_resp[idx], bytes, n > PORTAL_REPORT_SIZE ? PORTAL_REPORT_SIZE : n);
  s_resp_time[idx] = s_now;
  s_resp_count++;
}

void portal_init(void) {
  memset(s_slots, 0, sizeof(s_slots));
  s_active = false;
  s_counter = 0;
  s_resp_head = s_resp_count = 0;
  s_last_status_ms = 0;
  s_status_now = false;
  s_now = 0;
  s_cfg.status_interval_ms = 5;
  s_cfg.response_delay_ms = 0;
}

void portal_set_config(const portal_config_t* cfg) {
  s_cfg = *cfg;
  if (s_cfg.status_interval_ms == 0) s_cfg.status_interval_ms = 1;
}

const portal_config_t* portal_get_config(void) { return &s_cfg; }

void portal_reset_queue(void) { s_resp_head = s_resp_count = 0; }

static void set_active(bool active) {
  if (active == s_active) return;
  if (active) {
    // Advertise every figure already on the portal as freshly placed.
    for (int i = 0; i < PORTAL_SLOTS; i++) {
      slot_t* s = &s_slots[i];
      if (s->status & 1) {
        queue_status(s, FIG_ADDED);
        queue_status(s, FIG_PRESENT);
      }
    }
  } else {
    for (int i = 0; i < PORTAL_SLOTS; i++) {
      slot_t* s = &s_slots[i];
      if (s->qlen) {
        s->status = s->queue[s->qlen - 1];
        s->qlen = 0;
      }
      s->status &= 1;
    }
  }
  s_active = active;
  portal_on_active(active);
}

void portal_handle_command(const uint8_t* in, uint16_t len) {
  uint8_t buf[PORTAL_REPORT_SIZE] = {0};
  if (len == 0) return;
  memcpy(buf, in, len > PORTAL_REPORT_SIZE ? PORTAL_REPORT_SIZE : len);
  portal_on_command(buf, len);

  switch (buf[0]) {
    case 'A': {  // Activate: {'A', 0|1}
      // Games send 'A' with 00 and 01 repeatedly while running. Like Dolphin
      // and RPCS3 (proven against every game), always treat it as "activate":
      // actually deactivating would re-announce every figure as newly placed
      // each time, and the game would keep restarting its figure reads.
      uint8_t r[] = {'A', buf[1], 0xFF, 0x77};
      push_response(r, sizeof(r));
      set_active(true);
      break;
    }
    case 'C':  // Single colour for the whole portal: {'C', r, g, b}. No reply.
      portal_on_led(0x01, buf[1], buf[2], buf[3]);
      break;
    case 'J': {  // Sided colour with fade: {'J', side, r, g, b, ms_lo, ms_hi}
      uint8_t r[] = {'J'};
      push_response(r, sizeof(r));
      portal_on_led(buf[1], buf[2], buf[3], buf[4]);
      break;
    }
    case 'L': {  // Light: {'L', pos(0 right,1 trap,2 left), r, g, b}. No reply.
      uint8_t side = buf[1] == 0x01 ? 0x03 : buf[1];
      portal_on_led(side, buf[2], buf[3], buf[4]);
      break;
    }
    case 'M': {  // Audio firmware version (Trap Team portal)
      uint8_t r[] = {'M', buf[1], 0x00, 0x19};
      push_response(r, sizeof(r));
      break;
    }
    case 'Q': {  // Query block: {'Q', 0x10|slot, block}
      uint8_t slot = buf[1] & 0x0F;
      uint8_t block = buf[2];
      uint8_t r[3 + PORTAL_BLOCK_SIZE] = {'Q', 0x01, block};
      if (block < PORTAL_BLOCKS && (s_slots[slot].status & FIG_PRESENT)) {
        r[1] = (uint8_t)(0x10 | slot);
        memcpy(&r[3], &s_slots[slot].data[block * PORTAL_BLOCK_SIZE], PORTAL_BLOCK_SIZE);
      }
      push_response(r, sizeof(r));
      break;
    }
    case 'R': {  // Ready / reset. Reply identifies the portal model.
      uint8_t r[] = {'R', 0x02, 0x1B};
      push_response(r, sizeof(r));
      break;
    }
    case 'S':  // Explicit status request: send one right away.
      s_status_now = true;
      break;
    case 'V':  // Unknown (Imaginators-era); no reply needed.
      break;
    case 'W': {  // Write block: {'W', 0x10|slot, block, 16 bytes}
      uint8_t slot = buf[1] & 0x0F;
      uint8_t block = buf[2];
      uint8_t r[3] = {'W', 0x01, block};
      if (block < PORTAL_BLOCKS && (s_slots[slot].status & FIG_PRESENT)) {
        r[1] = (uint8_t)(0x10 | slot);
        memcpy(&s_slots[slot].data[block * PORTAL_BLOCK_SIZE], &buf[3], PORTAL_BLOCK_SIZE);
        portal_on_write(slot, block, &buf[3]);
      }
      push_response(r, sizeof(r));
      break;
    }
    default:
      break;
  }
}

static void build_status(uint8_t out[PORTAL_REPORT_SIZE]) {
  uint32_t bits = 0;
  for (int i = PORTAL_SLOTS - 1; i >= 0; i--) {
    slot_t* s = &s_slots[i];
    if (s->qlen) {
      s->status = s->queue[0];
      memmove(s->queue, s->queue + 1, --s->qlen);
    }
    bits = (bits << 2) | (s->status & 3);
  }
  memset(out, 0, PORTAL_REPORT_SIZE);
  out[0] = 'S';
  out[1] = (uint8_t)bits;
  out[2] = (uint8_t)(bits >> 8);
  out[3] = (uint8_t)(bits >> 16);
  out[4] = (uint8_t)(bits >> 24);
  out[5] = s_counter++;
  out[6] = s_active ? 0x01 : 0x00;
}

bool portal_next_report(uint8_t out[PORTAL_REPORT_SIZE], uint32_t now_ms) {
  s_now = now_ms;
  if (s_resp_count) {
    if ((uint32_t)(now_ms - s_resp_time[s_resp_head]) < s_cfg.response_delay_ms) {
      return false;  // reply not "ready" yet; hold the status stream too, like Dolphin
    }
    memcpy(out, s_resp[s_resp_head], PORTAL_REPORT_SIZE);
    s_resp_head = (uint8_t)((s_resp_head + 1) % RESP_QUEUE_LEN);
    s_resp_count--;
    return true;
  }
  if (s_status_now || (uint32_t)(now_ms - s_last_status_ms) >= s_cfg.status_interval_ms) {
    s_status_now = false;
    s_last_status_ms = now_ms;
    build_status(out);
    return true;
  }
  return false;
}

bool portal_load(uint8_t slot, const uint8_t data[PORTAL_FIGURE_SIZE]) {
  if (slot >= PORTAL_SLOTS) return false;
  slot_t* s = &s_slots[slot];
  memcpy(s->data, data, PORTAL_FIGURE_SIZE);
  s->qlen = 0;
  if (s->loaded) {
    // Swapping figures in one slot: game must see a lift-off, then a placement.
    s->status = FIG_REMOVING;
    queue_status(s, FIG_REMOVING);
    queue_status(s, FIG_NOT_PRESENT);
  } else {
    s->status = FIG_ADDED;  // readable immediately, like Dolphin
  }
  s->loaded = true;
  queue_status(s, FIG_ADDED);
  queue_status(s, FIG_PRESENT);
  return true;
}

bool portal_remove(uint8_t slot) {
  if (slot >= PORTAL_SLOTS) return false;
  slot_t* s = &s_slots[slot];
  if (!s->loaded) return false;
  s->loaded = false;
  s->qlen = 0;
  s->status = FIG_REMOVING;  // unreadable immediately
  queue_status(s, FIG_REMOVING);
  queue_status(s, FIG_NOT_PRESENT);
  return true;
}

bool portal_slot_loaded(uint8_t slot) { return slot < PORTAL_SLOTS && s_slots[slot].loaded; }

const uint8_t* portal_figure_data(uint8_t slot) {
  return slot < PORTAL_SLOTS ? s_slots[slot].data : 0;
}

bool portal_is_active(void) { return s_active; }

uint32_t portal_status_bits(void) {
  uint32_t bits = 0;
  for (int i = PORTAL_SLOTS - 1; i >= 0; i--) bits = (bits << 2) | (s_slots[i].status & 3);
  return bits;
}
