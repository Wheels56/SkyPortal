// USB device side of the bridge: descriptors identical to a real wired
// Portal of Power (VID 0x1430 / PID 0x0150, "Activision" / "Spyro Porta"),
// plus a minimal HID class driver registered as a TinyUSB application driver.
//
// A custom driver (instead of TinyUSB's stock HID class) gives us the raw
// bytes of every SET_REPORT and interrupt-OUT transfer exactly as the game
// sent them, which is what the portal protocol needs.
#include <string.h>

#include "device/usbd_pvt.h"
#include "portal.h"
#include "tusb.h"
#include "usb_portal.h"

// ---------------------------------------------------------------------------
// Descriptors (byte-for-byte those of the real portal, as used by Dolphin)
// ---------------------------------------------------------------------------

static const tusb_desc_device_t s_desc_device = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = 0x00,
    .bDeviceSubClass = 0x00,
    .bDeviceProtocol = 0x00,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = 0x1430,
    .idProduct = 0x0150,
    .bcdDevice = 0x0100,
    .iManufacturer = 0x01,
    .iProduct = 0x02,
    .iSerialNumber = 0x00,
    .bNumConfigurations = 0x01,
};

static const uint8_t s_desc_hid_report[] = {
    0x06, 0x00, 0xFF,  // Usage Page (Vendor Defined 0xFF00)
    0x09, 0x01,        // Usage (0x01)
    0xA1, 0x01,        // Collection (Application)
    0x19, 0x01,        //   Usage Minimum (0x01)
    0x29, 0x40,        //   Usage Maximum (0x40)
    0x15, 0x00,        //   Logical Minimum (0)
    0x26, 0xFF, 0x00,  //   Logical Maximum (255)
    0x75, 0x08,        //   Report Size (8)
    0x95, 0x20,        //   Report Count (32)
    0x81, 0x00,        //   Input (Data,Array,Abs)
    0x19, 0x01,        //   Usage Minimum (0x01)
    0x29, 0x40,        //   Usage Maximum (0x40)
    0x91, 0x00,        //   Output (Data,Array,Abs)
    0xC0,              // End Collection
};

#define EP_IN 0x81
#define EP_OUT 0x02
#define EP_SIZE 64

static const uint8_t s_desc_config[] = {
    // Configuration: 41 bytes total, 1 interface, bus powered, 500 mA
    0x09, TUSB_DESC_CONFIGURATION, 0x29, 0x00, 0x01, 0x01, 0x00, 0x80, 0xFA,
    // Interface 0: HID, 2 endpoints
    0x09, TUSB_DESC_INTERFACE, 0x00, 0x00, 0x02, TUSB_CLASS_HID, 0x00, 0x00, 0x00,
    // HID descriptor: HID 1.11, 1 report descriptor of 29 bytes
    0x09, 0x21, 0x11, 0x01, 0x00, 0x01, 0x22, sizeof(s_desc_hid_report), 0x00,
    // Endpoint 0x81 interrupt IN, 64 bytes, 1 ms
    0x07, TUSB_DESC_ENDPOINT, EP_IN, TUSB_XFER_INTERRUPT, EP_SIZE, 0x00, 0x01,
    // Endpoint 0x02 interrupt OUT, 64 bytes, 1 ms
    0x07, TUSB_DESC_ENDPOINT, EP_OUT, TUSB_XFER_INTERRUPT, EP_SIZE, 0x00, 0x01,
};
_Static_assert(sizeof(s_desc_config) == 41, "config descriptor must be 41 bytes");
#define HID_DESC_OFFSET 18

uint8_t const* tud_descriptor_device_cb(void) { return (uint8_t const*)&s_desc_device; }

uint8_t const* tud_descriptor_configuration_cb(uint8_t index) {
  (void)index;
  return s_desc_config;
}

static uint16_t s_desc_str[32];

uint16_t const* tud_descriptor_string_cb(uint8_t index, uint16_t langid) {
  (void)langid;
  static const char* const strings[] = {NULL, "Activision", "Spyro Porta"};
  uint8_t n;
  if (index == 0) {
    s_desc_str[1] = 0x0409;
    n = 1;
  } else if (index < sizeof(strings) / sizeof(strings[0])) {
    const char* s = strings[index];
    n = (uint8_t)strlen(s);
    for (uint8_t i = 0; i < n; i++) s_desc_str[1 + i] = (uint8_t)s[i];
  } else {
    return NULL;
  }
  s_desc_str[0] = (uint16_t)((TUSB_DESC_STRING << 8) | (2 * n + 2));
  return s_desc_str;
}

// ---------------------------------------------------------------------------
// HID class driver
// ---------------------------------------------------------------------------

enum {
  HID_REQ_GET_REPORT = 0x01,
  HID_REQ_GET_IDLE = 0x02,
  HID_REQ_GET_PROTOCOL = 0x03,
  HID_REQ_SET_REPORT = 0x09,
  HID_REQ_SET_IDLE = 0x0A,
  HID_REQ_SET_PROTOCOL = 0x0B,
};

static uint8_t s_itf_num = 0xFF;
static uint8_t s_ep_in, s_ep_out;
static bool s_in_busy;
static uint8_t s_idle_rate, s_protocol = 1;
CFG_TUSB_MEM_ALIGN static uint8_t s_out_buf[EP_SIZE];
CFG_TUSB_MEM_ALIGN static uint8_t s_in_buf[PORTAL_REPORT_SIZE];
CFG_TUSB_MEM_ALIGN static uint8_t s_ctrl_buf[EP_SIZE];
static uint8_t s_last_report[PORTAL_REPORT_SIZE] = {'S'};

static void drv_init(void) {
  s_itf_num = 0xFF;
  s_in_busy = false;
}

static bool drv_deinit(void) { return true; }

static void drv_reset(uint8_t rhport) {
  (void)rhport;
  s_itf_num = 0xFF;
  s_in_busy = false;
}

static uint16_t drv_open(uint8_t rhport, tusb_desc_interface_t const* itf, uint16_t max_len) {
  if (itf->bInterfaceClass != TUSB_CLASS_HID) return 0;

  uint8_t const* p = (uint8_t const*)itf;
  uint8_t const* end = p + max_len;
  uint16_t used = 0;
  uint8_t eps = 0;
  p += tu_desc_len(p);
  used += sizeof(tusb_desc_interface_t);
  // Walk HID + endpoint descriptors belonging to this interface.
  while (p < end && tu_desc_type(p) != TUSB_DESC_INTERFACE) {
    if (tu_desc_type(p) == TUSB_DESC_ENDPOINT) {
      tusb_desc_endpoint_t const* ep = (tusb_desc_endpoint_t const*)p;
      if (!usbd_edpt_open(rhport, ep)) return 0;
      if (tu_edpt_dir(ep->bEndpointAddress) == TUSB_DIR_IN) s_ep_in = ep->bEndpointAddress;
      else s_ep_out = ep->bEndpointAddress;
      eps++;
    }
    used += tu_desc_len(p);
    p += tu_desc_len(p);
  }
  if (eps != 2) return 0;

  s_itf_num = itf->bInterfaceNumber;
  s_in_busy = false;
  portal_reset_queue();
  usbd_edpt_xfer(rhport, s_ep_out, s_out_buf, EP_SIZE);
  return used;
}

static bool drv_control_xfer_cb(uint8_t rhport, uint8_t stage, tusb_control_request_t const* req) {
  if (req->bmRequestType_bit.recipient != TUSB_REQ_RCPT_INTERFACE) return false;
  if (tu_u16_low(req->wIndex) != s_itf_num) return false;

  if (req->bmRequestType_bit.type == TUSB_REQ_TYPE_STANDARD) {
    if (req->bRequest != TUSB_REQ_GET_DESCRIPTOR || stage != CONTROL_STAGE_SETUP) {
      return stage != CONTROL_STAGE_SETUP;  // only GET_DESCRIPTOR is handled here
    }
    uint8_t type = tu_u16_high(req->wValue);
    if (type == 0x21) return tud_control_xfer(rhport, req, (void*)&s_desc_config[HID_DESC_OFFSET], 9);
    if (type == 0x22)
      return tud_control_xfer(rhport, req, (void*)s_desc_hid_report, sizeof(s_desc_hid_report));
    return false;
  }

  if (req->bmRequestType_bit.type != TUSB_REQ_TYPE_CLASS) return false;

  switch (req->bRequest) {
    case HID_REQ_SET_REPORT:
      if (stage == CONTROL_STAGE_SETUP) {
        uint16_t n = req->wLength > sizeof(s_ctrl_buf) ? sizeof(s_ctrl_buf) : req->wLength;
        return tud_control_xfer(rhport, req, s_ctrl_buf, n);
      }
      if (stage == CONTROL_STAGE_DATA) {
        uint16_t n = req->wLength > sizeof(s_ctrl_buf) ? sizeof(s_ctrl_buf) : req->wLength;
        portal_handle_command(s_ctrl_buf, n);
      }
      return true;
    case HID_REQ_GET_REPORT:
      if (stage == CONTROL_STAGE_SETUP) {
        memcpy(s_ctrl_buf, s_last_report, PORTAL_REPORT_SIZE);
        return tud_control_xfer(rhport, req, s_ctrl_buf, PORTAL_REPORT_SIZE);
      }
      return true;
    case HID_REQ_SET_IDLE:
      if (stage == CONTROL_STAGE_SETUP) {
        s_idle_rate = tu_u16_high(req->wValue);
        return tud_control_status(rhport, req);
      }
      return true;
    case HID_REQ_GET_IDLE:
      if (stage == CONTROL_STAGE_SETUP) return tud_control_xfer(rhport, req, &s_idle_rate, 1);
      return true;
    case HID_REQ_SET_PROTOCOL:
      if (stage == CONTROL_STAGE_SETUP) {
        s_protocol = (uint8_t)req->wValue;
        return tud_control_status(rhport, req);
      }
      return true;
    case HID_REQ_GET_PROTOCOL:
      if (stage == CONTROL_STAGE_SETUP) return tud_control_xfer(rhport, req, &s_protocol, 1);
      return true;
    default:
      return false;
  }
}

static bool drv_xfer_cb(uint8_t rhport, uint8_t ep_addr, xfer_result_t result, uint32_t xferred) {
  if (ep_addr == s_ep_out) {
    // Commands may also arrive on the interrupt OUT endpoint (<= 32 bytes).
    // Longer 64-byte packets are Trap Team speaker audio, which we ignore.
    if (result == XFER_RESULT_SUCCESS && xferred > 0 && xferred <= PORTAL_REPORT_SIZE)
      portal_handle_command(s_out_buf, (uint16_t)xferred);
    usbd_edpt_xfer(rhport, s_ep_out, s_out_buf, EP_SIZE);
  } else if (ep_addr == s_ep_in) {
    s_in_busy = false;
  }
  return true;
}

static const usbd_class_driver_t s_driver = {
    .name = "PORTAL",
    .init = drv_init,
    .deinit = drv_deinit,
    .reset = drv_reset,
    .open = drv_open,
    .control_xfer_cb = drv_control_xfer_cb,
    .xfer_cb = drv_xfer_cb,
    .sof = NULL,
};

usbd_class_driver_t const* usbd_app_driver_get_cb(uint8_t* driver_count) {
  *driver_count = 1;
  return &s_driver;
}

void usb_portal_task(uint32_t now_ms) {
  if (s_itf_num == 0xFF || !tud_mounted() || tud_suspended() || s_in_busy) return;
  const uint8_t rhport = 0;
  if (usbd_edpt_busy(rhport, s_ep_in)) return;
  if (!portal_next_report(s_in_buf, now_ms)) return;
  memcpy(s_last_report, s_in_buf, PORTAL_REPORT_SIZE);
  if (!usbd_edpt_claim(rhport, s_ep_in)) return;
  s_in_busy = true;
  if (!usbd_edpt_xfer(rhport, s_ep_in, s_in_buf, PORTAL_REPORT_SIZE)) {
    s_in_busy = false;
    usbd_edpt_release(rhport, s_ep_in);
  }
}
