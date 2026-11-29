// Freestanding C library pieces + helpers for the IOS module.
#include "util.h"

#include <stddef.h>

void* memcpy(void* dst, const void* src, size_t n) {
  u8* d = dst;
  const u8* s = src;
  while (n--) *d++ = *s++;
  return dst;
}

void* memmove(void* dst, const void* src, size_t n) {
  u8* d = dst;
  const u8* s = src;
  if (d < s) {
    while (n--) *d++ = *s++;
  } else {
    d += n;
    s += n;
    while (n--) *--d = *--s;
  }
  return dst;
}

void* memset(void* dst, int c, size_t n) {
  u8* d = dst;
  while (n--) *d++ = (u8)c;
  return dst;
}

int memcmp(const void* a, const void* b, size_t n) {
  const u8 *x = a, *y = b;
  for (; n; n--, x++, y++)
    if (*x != *y) return *x - *y;
  return 0;
}

size_t strlen(const char* s) {
  size_t n = 0;
  while (s[n]) n++;
  return n;
}

int sky_strcmp(const char* a, const char* b) {
  while (*a && *a == *b) a++, b++;
  return (u8)*a - (u8)*b;
}

u32 ring_write(ring_t* r, const void* data, u32 len) {
  if (ring_free(r) < len) return 0;
  const u8* p = data;
  u32 h = r->head;
  for (u32 i = 0; i < len; i++) {
    r->buf[h] = p[i];
    h = (h + 1) & (r->size - 1);
  }
  __asm__ volatile("" ::: "memory");
  r->head = h;
  return len;
}

u32 ring_read(ring_t* r, void* out, u32 max) {
  u8* p = out;
  u32 t = r->tail, n = 0;
  u32 h = r->head;
  __asm__ volatile("" ::: "memory");
  while (t != h && n < max) {
    p[n++] = r->buf[t];
    t = (t + 1) & (r->size - 1);
  }
  r->tail = t;
  return n;
}

void ring_clear_from_consumer(ring_t* r) { r->tail = r->head; }

// --- formatting (no division helpers needed) ---
static u32 put(char* out, u32 size, u32 pos, char c) {
  if (pos + 1 < size) out[pos] = c;
  return pos + 1;
}

static u32 put_udec(char* out, u32 size, u32 pos, u32 v) {
  static const u32 pow10[] = {1000000000u, 100000000u, 10000000u, 1000000u, 100000u,
                              10000u, 1000u, 100u, 10u, 1u};
  int started = 0;
  for (int i = 0; i < 10; i++) {
    u32 d = 0;
    while (v >= pow10[i]) {
      v -= pow10[i];
      d++;
    }
    if (d || started || i == 9) {
      pos = put(out, size, pos, (char)('0' + d));
      started = 1;
    }
  }
  return pos;
}

static u32 put_hex(char* out, u32 size, u32 pos, u32 v, int width) {
  static const char hex[] = "0123456789abcdef";
  int digits = 8;
  while (digits > 1 && !(v >> ((digits - 1) * 4))) digits--;
  if (width > digits) digits = width;
  for (int i = digits - 1; i >= 0; i--) pos = put(out, size, pos, hex[(v >> (i * 4)) & 15]);
  return pos;
}

u32 sky_format(char* out, u32 size, const char* fmt, __builtin_va_list ap) {
  u32 pos = 0;
  for (; *fmt; fmt++) {
    if (*fmt != '%') {
      pos = put(out, size, pos, *fmt);
      continue;
    }
    fmt++;
    int width = 0;
    if (*fmt == '0') fmt++;
    while (*fmt >= '0' && *fmt <= '9') width = width * 10 + (*fmt++ - '0');
    switch (*fmt) {
      case 's': {
        const char* s = __builtin_va_arg(ap, const char*);
        while (s && *s) pos = put(out, size, pos, *s++);
        break;
      }
      case 'd': {
        s32 v = __builtin_va_arg(ap, s32);
        if (v < 0) {
          pos = put(out, size, pos, '-');
          v = -v;
        }
        pos = put_udec(out, size, pos, (u32)v);
        break;
      }
      case 'u':
        pos = put_udec(out, size, pos, __builtin_va_arg(ap, u32));
        break;
      case 'x':
        pos = put_hex(out, size, pos, __builtin_va_arg(ap, u32), width);
        break;
      case 'c':
        pos = put(out, size, pos, (char)__builtin_va_arg(ap, int));
        break;
      case '%':
        pos = put(out, size, pos, '%');
        break;
      default:
        if (!*fmt) fmt--;
        break;
    }
  }
  if (size) out[pos < size ? pos : size - 1] = 0;
  return pos;
}

// Unsigned division helper normally supplied by libgcc (which IOS modules
// don't link). Plain shift-and-subtract.
unsigned int __aeabi_uidiv(unsigned int n, unsigned int d) {
  if (d == 0) return 0;
  unsigned int q = 0, bit = 1;
  while (d <= n && !(d & 0x80000000u)) {
    d <<= 1;
    bit <<= 1;
  }
  while (bit) {
    if (n >= d) {
      n -= d;
      q |= bit;
    }
    d >>= 1;
    bit >>= 1;
  }
  return q;
}
