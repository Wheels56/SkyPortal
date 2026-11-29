#ifndef SKY_UTIL_H
#define SKY_UTIL_H

#include "ios.h"

// Single-producer / single-consumer byte ring (one thread writes, one reads).
typedef struct {
  u8* buf;
  u32 size;  // power of two
  volatile u32 head, tail;
} ring_t;

static inline u32 ring_used(const ring_t* r) { return (r->head - r->tail) & (r->size - 1); }
static inline u32 ring_free(const ring_t* r) { return r->size - 1 - ring_used(r); }
u32 ring_write(ring_t* r, const void* data, u32 len);  // all-or-nothing; returns len or 0
u32 ring_read(ring_t* r, void* out, u32 max);
void ring_clear_from_consumer(ring_t* r);

// Tiny formatter: %s %d %u %x %08x %c %%
u32 sky_format(char* out, u32 size, const char* fmt, __builtin_va_list ap);

int sky_strcmp(const char* a, const char* b);

// Logging (implemented in main.c): safe from any module thread.
void sky_log(const char* fmt, ...);

#endif
