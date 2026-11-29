// Minimal IOS (Starlet ARM) definitions for the SkyPortal module.
// Syscall numbers/layouts follow d2x cios-lib (GPLv2+), see ../cios-lib.
#ifndef SKY_IOS_H
#define SKY_IOS_H

#include <stdbool.h>
#include <stdint.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int8_t s8;
typedef int16_t s16;
typedef int32_t s32;

#define ALIGNED(n) __attribute__((aligned(n)))

// IPC commands delivered to a resource manager
#define IOS_OPEN 1
#define IOS_CLOSE 2
#define IOS_READ 3
#define IOS_WRITE 4
#define IOS_SEEK 5
#define IOS_IOCTL 6
#define IOS_IOCTLV 7

#define IPC_OK 0
#define IPC_EACCES -1
#define IPC_EEXIST -2
#define IPC_EINVAL -4
#define IPC_ENOENT -6
#define IPC_EQUEUEFULL -8
#define IPC_ENOMEM -22

typedef struct {
  void* data;
  u32 len;
} ioctlv;

typedef struct ipcmessage {
  u32 command;
  u32 result;
  u32 fd;
  union {
    struct {
      char* device;
      u32 mode;
      u32 resultfd;
    } open;
    struct {
      void* data;
      u32 length;
    } read, write;
    struct {
      s32 offset;
      s32 origin;
    } seek;
    struct {
      u32 command;
      u32* buffer_in;
      u32 length_in;
      u32* buffer_io;
      u32 length_io;
    } ioctl;
    struct {
      u32 command;
      u32 num_in;
      u32 num_io;
      ioctlv* vector;
    } ioctlv;
  };
} __attribute__((packed)) ipcmessage;

// --- kernel syscalls (cios-lib/syscalls.s) ---
s32 os_thread_create(u32 (*entry)(void* arg), void* arg, void* stack_top, u32 stacksize,
                     u32 priority, s32 autostart);
s32 os_thread_continue(s32 id);
s32 os_thread_cancel(s32 id, u32 return_value);
s32 os_get_thread_id(void);
s32 os_message_queue_create(void* ptr, u32 count);
s32 os_message_queue_receive(s32 queueid, u32* message, u32 flags);
s32 os_message_queue_send(s32 queueid, u32 message, s32 flags);
void os_message_queue_ack(void* message, s32 result);
s32 os_create_timer(s32 time_us, s32 repeat_time_us, s32 queueid, s32 message);
s32 os_device_register(const char* devicename, s32 queueid);
s32 os_open(const char* device, s32 mode);
s32 os_close(s32 fd);
s32 os_ioctl(s32 fd, s32 request, void* in, s32 bytes_in, void* out, s32 bytes_out);
s32 os_ioctlv(s32 fd, s32 request, s32 count_in, s32 count_io, ioctlv* vector);
void __os_sync_before_read(void* ptr, s32 size);
void __os_sync_after_write(void* ptr, s32 size);
#define os_sync_before_read __os_sync_before_read
#define os_sync_after_write __os_sync_after_write
void svc_write(const char* str);

// --- MLOAD privileged helpers (cios-lib/tools.s + swi) ---
s32 Swi_MLoad(u32 arg0, u32 arg1, u32 arg2, u32 arg3);
// Copy in supervisor mode with all domain permissions; flushes dst.
static inline void swi_memcpy(void* dst, const void* src, s32 len) {
  if (len > 0) Swi_MLoad(2, (u32)(uintptr_t)dst, (u32)(uintptr_t)src, (u32)len);
}
// Same, but invalidates src first (for reading memory written by the PPC).
static inline void swi_umemcpy(void* dst, const void* src, s32 len) {
  if (len > 0) Swi_MLoad(9, (u32)(uintptr_t)dst, (u32)(uintptr_t)src, (u32)len);
}
static inline u32 swi_mload_version(void) { return (u32)Swi_MLoad(19, 0, 0, 0); }

#endif
