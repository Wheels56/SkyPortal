#ifndef USB_PORTAL_H
#define USB_PORTAL_H

#include <stdint.h>

// Call often from the main loop: pushes the next portal report to the Wii.
void usb_portal_task(uint32_t now_ms);

#endif
