// Skylanders Portal of Power protocol emulation core.
//
// Pure C, no hardware dependencies: the same file is compiled into the
// Raspberry Pi Pico firmware and into a host-side library used by the tests.
//
// Protocol behaviour follows Dolphin's emulated portal
// (Source/Core/Core/IOS/USB/Emulated/Skylanders/Skylander.cpp), which is known
// to work with every Wii Skylanders game.
#ifndef PORTAL_H
#define PORTAL_H

#include <stdbool.h>
#include <stdint.h>

#define PORTAL_SLOTS 16
#define PORTAL_BLOCKS 64
#define PORTAL_BLOCK_SIZE 16
#define PORTAL_FIGURE_SIZE (PORTAL_BLOCKS * PORTAL_BLOCK_SIZE)
#define PORTAL_REPORT_SIZE 32

// 2-bit per-figure status values reported in the 'S' status report.
enum {
  FIG_NOT_PRESENT = 0,  // no figure
  FIG_PRESENT = 1,      // figure sitting on the portal
  FIG_REMOVING = 2,     // one-shot: figure was just lifted off
  FIG_ADDED = 3         // one-shot: figure was just placed
};

typedef struct {
  // Default 5 ms: the real portal streams status reports continuously.
  uint16_t status_interval_ms;
  // Minimum age of a command response before it is sent. Dolphin uses ~22 ms
  // (a real portal needs time to read the RFID tag); 0 = send immediately.
  uint16_t response_delay_ms;
} portal_config_t;

void portal_init(void);
void portal_set_config(const portal_config_t* cfg);
const portal_config_t* portal_get_config(void);

// A command (HID output report) from the game. len may be shorter than 32:
// the Wii sends SET_REPORT with only the meaningful bytes.
void portal_handle_command(const uint8_t* buf, uint16_t len);

// Produce the next 32-byte input report to send to the game, if any.
// Queued command responses take priority; otherwise a status report is
// produced every status_interval_ms. Returns true if out was filled.
bool portal_next_report(uint8_t out[PORTAL_REPORT_SIZE], uint32_t now_ms);

// Called when USB is (re)configured: drops queued responses.
void portal_reset_queue(void);

// Figure management (driven from the PC app).
bool portal_load(uint8_t slot, const uint8_t data[PORTAL_FIGURE_SIZE]);
bool portal_remove(uint8_t slot);
bool portal_slot_loaded(uint8_t slot);
const uint8_t* portal_figure_data(uint8_t slot);
bool portal_is_active(void);
uint32_t portal_status_bits(void);  // current (settled) 2-bit status of all slots

// Callbacks implemented by the integration layer (firmware or test host).
void portal_on_write(uint8_t slot, uint8_t block, const uint8_t data[PORTAL_BLOCK_SIZE]);
void portal_on_led(uint8_t side, uint8_t r, uint8_t g, uint8_t b);
void portal_on_active(bool active);
void portal_on_command(const uint8_t* buf, uint16_t len);

#endif
