// Host-side glue so portal.c + link.c can be loaded as a DLL by the tests.
#include <string.h>

#include "link.h"

#define TXN 65536
static unsigned char s_tx[TXN];
static unsigned s_n;
static unsigned char s_usb;

bool link_tx(const uint8_t* d, uint16_t len) {
  if (s_n + len > TXN) return false;
  memcpy(s_tx + s_n, d, len);
  s_n += len;
  return true;
}
uint16_t link_tx_free(void) { unsigned f = TXN - s_n; return (uint16_t)(f > 0xFFFF ? 0xFFFF : f); }
uint8_t link_usb_state(void) { return s_usb; }

void shim_set_usb_state(uint8_t st) { s_usb = st; link_send_usb_state(st); }
unsigned shim_tx_take(unsigned char* out, unsigned max) {
  unsigned n = s_n < max ? s_n : max;
  memcpy(out, s_tx, n);
  memmove(s_tx, s_tx + n, s_n - n);
  s_n -= n;
  return n;
}
void shim_rx(const unsigned char* d, unsigned n) { for (unsigned i = 0; i < n; i++) link_rx_byte(d[i]); }
