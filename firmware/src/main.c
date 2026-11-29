// Skylanders Portal of Power bridge for Raspberry Pi Pico / Pico 2.
//
//   Pico micro-USB  --->  Wii USB port (the Wii sees a real Portal of Power)
//   Pico GP0 (TX)   --->  RX of a 3.3 V USB-serial adapter plugged into the PC
//   Pico GP1 (RX)   <---  TX of the adapter
//   Pico GND        ----  GND of the adapter
//
// The PC app (pc_app/) sends figure dumps over the serial link; the bridge
// answers the game on its own, so USB timing never depends on the PC.
#include <string.h>

#include "hardware/irq.h"
#include "hardware/uart.h"
#include "link.h"
#include "pico/stdlib.h"
#include "portal.h"
#include "tusb.h"
#include "usb_portal.h"

#define LINK_UART uart0
#define LINK_BAUD 115200
#define LINK_TX_PIN 0
#define LINK_RX_PIN 1

#define RX_RING 2048  // must be a power of two
#define TX_RING 4096  // must be a power of two

static volatile uint8_t s_rx[RX_RING];
static volatile uint16_t s_rx_head, s_rx_tail;
static uint8_t s_tx[TX_RING];
static uint16_t s_tx_head, s_tx_tail;
static uint8_t s_usb_state = USB_STATE_DETACHED;

static void on_uart_rx(void) {
  while (uart_is_readable(LINK_UART)) {
    uint8_t b = (uint8_t)uart_getc(LINK_UART);
    uint16_t next = (uint16_t)((s_rx_head + 1) & (RX_RING - 1));
    if (next != s_rx_tail) {
      s_rx[s_rx_head] = b;
      s_rx_head = next;
    }
  }
}

uint16_t link_tx_free(void) {
  return (uint16_t)(TX_RING - 1 - ((s_tx_head - s_tx_tail) & (TX_RING - 1)));
}

bool link_tx(const uint8_t* data, uint16_t len) {
  if (link_tx_free() < len) return false;
  for (uint16_t i = 0; i < len; i++) {
    s_tx[s_tx_head] = data[i];
    s_tx_head = (uint16_t)((s_tx_head + 1) & (TX_RING - 1));
  }
  return true;
}

uint8_t link_usb_state(void) { return s_usb_state; }

static void set_usb_state(uint8_t st) {
  if (st == s_usb_state) return;
  s_usb_state = st;
  link_send_usb_state(st);
}

void tud_mount_cb(void) { set_usb_state(USB_STATE_MOUNTED); }
void tud_umount_cb(void) { set_usb_state(USB_STATE_DETACHED); }
void tud_suspend_cb(bool remote_wakeup_en) {
  (void)remote_wakeup_en;
  set_usb_state(USB_STATE_SUSPENDED);
}
void tud_resume_cb(void) { set_usb_state(tud_mounted() ? USB_STATE_MOUNTED : USB_STATE_DETACHED); }

static void uart_service(void) {
  // Drain received bytes into the frame parser.
  while (s_rx_tail != s_rx_head) {
    uint8_t b = s_rx[s_rx_tail];
    s_rx_tail = (uint16_t)((s_rx_tail + 1) & (RX_RING - 1));
    link_rx_byte(b);
  }
  // Non-blocking transmit: never stall the USB loop on the slow serial link.
  while (s_tx_tail != s_tx_head && uart_is_writable(LINK_UART)) {
    uart_get_hw(LINK_UART)->dr = s_tx[s_tx_tail];
    s_tx_tail = (uint16_t)((s_tx_tail + 1) & (TX_RING - 1));
  }
}

static void led_service(uint32_t now) {
#ifdef PICO_DEFAULT_LED_PIN
  bool on;
  if (s_usb_state == USB_STATE_MOUNTED && portal_is_active()) on = true;  // game is using portal
  else if (s_usb_state == USB_STATE_MOUNTED) on = (now / 500) & 1;        // plugged into Wii
  else on = (now % 2000) < 80;                                            // waiting for USB
  gpio_put(PICO_DEFAULT_LED_PIN, on);
#else
  (void)now;
#endif
}

int main(void) {
#ifdef PICO_DEFAULT_LED_PIN
  gpio_init(PICO_DEFAULT_LED_PIN);
  gpio_set_dir(PICO_DEFAULT_LED_PIN, GPIO_OUT);
#endif

  uart_init(LINK_UART, LINK_BAUD);
  gpio_set_function(LINK_TX_PIN, GPIO_FUNC_UART);
  gpio_set_function(LINK_RX_PIN, GPIO_FUNC_UART);
  gpio_pull_up(LINK_RX_PIN);  // keep the line idle if no adapter is attached
  uart_set_fifo_enabled(LINK_UART, true);
  irq_set_exclusive_handler(UART0_IRQ, on_uart_rx);
  irq_set_enabled(UART0_IRQ, true);
  uart_set_irq_enables(LINK_UART, true, false);

  portal_init();
  link_init();
  tusb_init();

  link_send_boot();

  while (true) {
    uint32_t now = to_ms_since_boot(get_absolute_time());
    tud_task();
    usb_portal_task(now);
    uart_service();
    led_service(now);
  }
}
