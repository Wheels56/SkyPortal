// Shared state between the module's threads.
#ifndef SKY_H
#define SKY_H

#include "util.h"

#define SKY_VERSION_MAJOR 2
#define SKY_VERSION_MINOR 0

#define SKY_TCP_PORT 30777       // PC app connects here
#define SKY_UDP_PORT 30778       // discovery: PC broadcasts "SKYPORTAL?" here
#define SKY_TICK_MS 2            // main-thread tick
#define SKY_RESPONSE_DELAY_MS 22 // like Dolphin / a real portal
#define SKY_STATUS_INTERVAL_MS 10  // ~100 status reports/s; each one is an IPC reply to the game

extern ring_t g_rx;     // net thread -> main thread: bytes from the PC
extern ring_t g_tx;     // main thread -> net thread: bytes to the PC
extern ring_t g_logq;   // net thread -> main thread: log lines (NUL separated)
extern volatile u32 g_client_epoch;  // bumped by the net thread on each new PC connection
extern volatile u32 g_now_ms;        // main-thread clock (2 ms ticks)
extern s32 g_main_queue;
extern s32 g_tx_queue;              // wakes the network send thread
extern s32 g_main_thread;

// Module's own memory window (excluded from the takeover scan)
extern u8 __sky_start[], __sky_end[];

void net_thread_main(void);
void net_release(void);  // the game is exiting: close sockets, end KD socket use, close handles
void net_resume(void);   // the game is using the portal again: bring the network back
void net_game_shutdown(void);  // the game sent Shutdown: check the network once it comes back
void plat_game_id_check(const char* when);  // probe: log game ID changes

// Network status on the disc-slot light (MLOAD's LED calls), readable when the app can't connect:
// on = not connected to the app (starting Wi-Fi or waiting), off = connected. (It blinked before:
// see led_tick in main.c.)
enum { LED_OFF, LED_STARTING, LED_WAITING };
void sky_led(u32 mode);
void takeover_run(void);

#endif
