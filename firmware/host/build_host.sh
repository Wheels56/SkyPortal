#!/bin/sh
# Builds firmware core (portal.c + link.c) as a host DLL for the test-suite.
cd "$(dirname "$0")" && python -m ziglang cc -O2 -shared -Wall -Wextra -Wno-unused-parameter \
  -I../src ../src/portal.c ../src/link.c host_shim.c -o portal_host.dll
