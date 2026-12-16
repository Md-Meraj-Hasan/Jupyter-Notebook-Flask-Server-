#!/usr/bin/env python3
"""
NiceCoding Numba Android JIT precheck.
Run this on the Android device before attempting the large LLVM/llvmlite build.

This checks whether an ordinary app process can:
  1. allocate writable anonymous memory,
  2. change it to executable memory with mprotect,
  3. execute a tiny AArch64 function from that memory.

It does not install, remove, or modify any Python package.
"""
import ctypes
import os
import platform
import sys
import sysconfig

print("=" * 62)
print("NICECODING - NUMBA ANDROID JIT PRECHECK")
print("=" * 62)
print("Python:", sys.version.replace("\n", " "))
print("Platform:", sys.platform)
print("Machine:", platform.machine())
print("Android ABI:", os.environ.get("ANDROID_ABI", "not exposed"))
print("SOABI:", sysconfig.get_config_var("SOABI"))

if platform.machine().lower() not in ("aarch64", "arm64"):
    print("RESULT: NOT RUN - this test requires Android ARM64.")
    raise SystemExit(2)

# AArch64: mov w0, #42 ; ret
# Little-endian instruction bytes.
machine_code = bytes.fromhex("40 05 80 52 c0 03 5f d6")
page_size = getattr(os, "sysconf", lambda _x: 4096)("SC_PAGE_SIZE")
page_size = int(page_size) if isinstance(page_size, int) else 4096
page_size = max(page_size, 4096)

libc = ctypes.CDLL(None, use_errno=True)
libc.mmap.restype = ctypes.c_void_p
libc.mmap.argtypes = [
    ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_long
]
libc.mprotect.restype = ctypes.c_int
libc.mprotect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int]
libc.munmap.restype = ctypes.c_int
libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]

PROT_READ = 1
PROT_WRITE = 2
PROT_EXEC = 4
MAP_PRIVATE = 2
MAP_ANONYMOUS = 0x20

print("\n[1] Allocate writable memory")
address = libc.mmap(
    None, page_size, PROT_READ | PROT_WRITE,
    MAP_PRIVATE | MAP_ANONYMOUS, -1, 0
)
failed = ctypes.c_void_p(-1).value
if address is None or address == failed:
    err = ctypes.get_errno()
    print("FAIL: mmap RW:", os.strerror(err), "(errno", err, ")")
    print("RESULT: JIT MEMORY PRECHECK FAILED")
    raise SystemExit(1)
print("PASS: writable memory allocated")

try:
    print("\n[2] Write AArch64 test function")
    ctypes.memmove(address, machine_code, len(machine_code))
    print("PASS: machine code written")

    print("\n[3] Change memory from RW to RX (W^X transition)")
    if libc.mprotect(address, page_size, PROT_READ | PROT_EXEC) != 0:
        err = ctypes.get_errno()
        print("FAIL: mprotect RX:", os.strerror(err), "(errno", err, ")")
        print("RESULT: JIT MEMORY PRECHECK FAILED")
        raise SystemExit(1)
    print("PASS: memory is executable")

    print("\n[4] Execute generated AArch64 function")
    function_type = ctypes.CFUNCTYPE(ctypes.c_int)
    function = function_type(address)
    result = function()
    print("Returned value:", result)
    if result != 42:
        print("FAIL: unexpected machine-code result")
        print("RESULT: JIT MEMORY PRECHECK FAILED")
        raise SystemExit(1)
    print("PASS: generated native code executed")

    print("\n" + "=" * 62)
    print("RESULT: JIT MEMORY PRECHECK PASSED")
    print("This clears the Android executable-memory gate only.")
    print("It does not yet prove LLVM, llvmlite, or Numba compatibility.")
    print("=" * 62)
finally:
    libc.munmap(address, page_size)
