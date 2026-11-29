cmake_minimum_required(VERSION 3.13)

# PICO_SDK_PATH and PICO_BOARD (pico, pico_w, pico2, ...) can be overridden.
if(NOT DEFINED PICO_SDK_PATH AND NOT DEFINED ENV{PICO_SDK_PATH})
  set(PICO_SDK_PATH ${CMAKE_CURRENT_LIST_DIR}/../tools/pico-sdk)
endif()
if(NOT DEFINED PICO_BOARD)
  set(PICO_BOARD pico)
endif()

include(pico_sdk_import.cmake)
project(skyportal_bridge C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(skyportal_bridge
  src/main.c
  src/portal.c
  src/link.c
  src/usb_portal.c
)
target_include_directories(skyportal_bridge PRIVATE src)
target_compile_options(skyportal_bridge PRIVATE -Wall -Wextra -Wno-unused-parameter)
target_link_libraries(skyportal_bridge PRIVATE pico_stdlib hardware_uart hardware_irq tinyusb_device)

# UART0 is our PC link, USB is the portal: no stdio on either.
pico_enable_stdio_uart(skyportal_bridge 0)
pico_enable_stdio_usb(skyportal_bridge 0)
pico_add_extra_outputs(skyportal_bridge)
