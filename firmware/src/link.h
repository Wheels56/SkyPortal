// Framed serial protocol between the PC app and the bridge.
//
// Frame:  A5 5A <type> <len lo> <len hi> <payload ...> <crc8>
// crc8 is CRC-8 (poly 0x07, init 0x00) over type, len and payload.
// The PC app implements the same format in pc_app/skyportal/link.py.
#ifndef LINK_H
#define LINK_H

#include <stdbool.h>
#include <stdint.h>

#define LINK_PROTO_VERSION 1
#ifndef LINK_FW_MAJOR
#define LINK_FW_MAJOR 1
#endif
#ifndef LINK_FW_MINOR
#define LINK_FW_MINOR 0
#endif
// Which kind of bridge this is (reported in MSG_INFO).
#ifndef LINK_PLATFORM
#define LINK_PLATFORM 0  // 0 = Raspberry Pi Pico over serial, 1 = Wii IOS module over Wi-Fi
#endif
#define LINK_MAX_PAYLOAD 1100

// PC -> bridge requests
enum {
  MSG_HELLO = 0x01,   // {}                        -> MSG_INFO
  MSG_LOAD = 0x02,    // {slot, 1024 bytes}        -> MSG_ACK
  MSG_REMOVE = 0x03,  // {slot}                    -> MSG_ACK
  MSG_READ = 0x04,    // {slot}                    -> MSG_FIGURE
  MSG_CONFIG = 0x05,  // {interval lo, hi, log}    -> MSG_ACK
  MSG_CLEAR = 0x06,   // {}                        -> MSG_ACK
  MSG_PING = 0x07,    // {any}                     -> MSG_PONG (echo)
};

// bridge -> PC replies and events
enum {
  MSG_INFO = 0x81,    // {proto, fw maj, fw min, slots, usb state, active, ivl lo, ivl hi, mask lo, mask hi, log, platform}
  MSG_ACK = 0x82,     // {request type, slot, ok}
  MSG_FIGURE = 0x84,  // {slot, loaded, 1024 bytes}
  MSG_PONG = 0x87,
  MSG_EV_WRITE = 0x90,   // {slot, block, 16 bytes}  game wrote to a figure
  MSG_EV_LED = 0x91,     // {side, r, g, b}          side: 0 right, 1 both, 2 left, 3 trap
  MSG_EV_USB = 0x92,     // {state}                  see usb states below
  MSG_EV_ACTIVE = 0x93,  // {active}
  MSG_EV_CMD = 0x94,     // {raw command bytes}      only when logging is on
  MSG_EV_BOOT = 0x95,    // {proto, fw maj, fw min}  bridge (re)started; figures are empty
  MSG_EV_LOG = 0x96,     // {utf-8 text}             diagnostic message from the bridge
  MSG_ERROR = 0xEE,      // {request type, code}
};

enum { USB_STATE_DETACHED = 0, USB_STATE_MOUNTED = 1, USB_STATE_SUSPENDED = 2 };

void link_init(void);
void link_rx_byte(uint8_t b);  // feed bytes received from the PC
void link_send_boot(void);
void link_send_usb_state(uint8_t state);
void link_send_log(const char* text);
void link_send_frame(uint8_t type, const uint8_t* payload, uint16_t len);

// Glue-provided:
bool link_tx(const uint8_t* data, uint16_t len);  // queue bytes to the PC; false if no room
uint16_t link_tx_free(void);
uint8_t link_usb_state(void);

uint8_t link_crc8(const uint8_t* data, uint16_t len, uint8_t crc);

#endif
