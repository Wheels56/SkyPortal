"""Build SKYPORTAL.app (the cIOS module).

usage: python build.py            (uses ..\\..\\tools\\arm-gnu-toolchain-...\\bin)
Output: build/skyportal.elf, ../../release/SKYPORTAL.app (the project-wide release folder)
"""
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FW = os.path.join(ROOT, "firmware", "src")


def find_gcc() -> str:
    hits = glob.glob(os.path.join(ROOT, "tools", "arm-gnu-toolchain-*", "bin", "arm-none-eabi-gcc*"))
    for h in hits:
        if os.path.basename(h) in ("arm-none-eabi-gcc.exe", "arm-none-eabi-gcc"):
            return h
    return "arm-none-eabi-gcc"


def main() -> int:
    gcc = find_gcc()
    build = os.path.join(HERE, "build")
    os.makedirs(build, exist_ok=True)
    arch = ["-mcpu=arm926ej-s", "-mthumb", "-mthumb-interwork", "-mbig-endian", "-mfloat-abi=soft"]
    cflags = arch + ["-Os", "-std=gnu11", "-ffreestanding", "-fno-builtin", "-fomit-frame-pointer",
                     "-ffunction-sections", "-fdata-sections", "-fno-common", "-fno-strict-aliasing", "-fno-jump-tables",
                     "-Wall", "-Wextra", "-Wno-unused-parameter",
                     "-DLINK_FW_MAJOR=2", "-DLINK_FW_MINOR=0", "-DLINK_PLATFORM=1",
                     "-I", os.path.join(HERE, "source"), "-I", FW]
    sources = [os.path.join(HERE, "source", f) for f in
               ("main.c", "hid4.c", "net.c", "takeover.c", "util.c")]
    sources += [os.path.join(FW, "portal.c"), os.path.join(FW, "link.c")]
    asm = [os.path.join(HERE, "source", "start.s"),
           os.path.join(HERE, "cios-lib", "syscalls.s"),
           os.path.join(HERE, "cios-lib", "tools.s")]
    objs = []
    for src in sources + asm:
        obj = os.path.join(build, os.path.splitext(os.path.basename(src))[0] + ".o")
        extra = [] if src.endswith(".c") else ["-x", "assembler-with-cpp"]
        cmd = [gcc] + cflags + extra + ["-c", src, "-o", obj]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.stdout or r.stderr:
            print(r.stdout + r.stderr)
        if r.returncode:
            return r.returncode
        objs.append(obj)
    elf = os.path.join(build, "skyportal.elf")
    cmd = [gcc] + arch + ["-nostartfiles", "-nostdlib", "-static",
                          "-Wl,-T," + os.path.join(HERE, "link.ld"),
                          "-Wl,--gc-sections", "-Wl,-Map," + os.path.join(build, "skyportal.map"),
                          "-o", elf] + objs
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.stdout or r.stderr:
        print(r.stdout + r.stderr)
    if r.returncode:
        return r.returncode
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    import mkiosmodule

    out = os.path.join(HERE, "..", "..", "release", "SKYPORTAL.app")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    data = mkiosmodule.convert(open(elf, "rb").read())
    open(out, "wb").write(data)
    print(f"built {os.path.abspath(out)} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
