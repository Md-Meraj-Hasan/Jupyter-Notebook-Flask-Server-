#!/usr/bin/env python3
"""On-device acceptance test for the experimental NiceCoding Numba stack.

Expected environment:
  Android arm64-v8a, Python 3.10.x, NumPy 1.23.3,
  Numba 0.68.1, llvmlite 0.50.x, LLVM 22.x.
Run only after the experimental packages are installed in an APK.
"""
import platform
import sys

print("=" * 66)
print("NICECODING - NUMBA ANDROID ARM64 RUNTIME ACCEPTANCE TEST")
print("=" * 66)
print("Python:", sys.version.replace("\n", " "))
print("Platform:", sys.platform)
print("Machine:", platform.machine())

if platform.machine().lower() not in ("aarch64", "arm64"):
    raise SystemExit("FAIL: this acceptance test requires Android ARM64.")

try:
    import numpy as np
    import numba
    import llvmlite
    from llvmlite import binding as llvm
except Exception as exc:
    raise SystemExit("FAIL: package import: {!r}".format(exc))

print("NumPy:", np.__version__)
print("Numba:", numba.__version__)
print("llvmlite:", llvmlite.__version__)
print("LLVM:", ".".join(map(str, llvm.llvm_version_info)))

assert sys.version_info[:2] == (3, 10), "Expected Python 3.10"
assert np.__version__ == "1.23.3", "NumPy version changed unexpectedly"
assert numba.__version__ == "0.68.1", "Unexpected Numba version"
assert llvmlite.__version__.split(".")[:2] == ["0", "50"], "Expected llvmlite 0.50.x"
assert llvm.llvm_version_info[0] == 22, "Expected LLVM 22.x"

print("\n[1] Compile and execute a scalar JIT function")
@numba.njit
def scalar_work(x, y):
    total = 0
    for i in range(x):
        total += i * y
    return total

scalar_result = scalar_work(100, 3)
assert scalar_result == 14850, scalar_result
assert scalar_work(100, 3) == 14850
print("PASS: scalar JIT result =", scalar_result)

print("\n[2] Compile and execute NumPy array operations")
@numba.njit
def array_work(values):
    output = np.empty(values.size, dtype=np.float64)
    total = 0.0
    for i in range(values.size):
        output[i] = values[i] * values[i] + 2.0
        total += output[i]
    return output, total

source = np.arange(1, 1001, dtype=np.float64)
result, total = array_work(source)
expected = source * source + 2.0
assert np.allclose(result, expected)
assert abs(total - float(expected.sum())) < 1e-6
print("PASS: array JIT, NumPy interoperability and reduction")

print("\n[3] Confirm native compilation signatures")
assert scalar_work.nopython_signatures, "Scalar function did not compile in nopython mode"
assert array_work.nopython_signatures, "Array function did not compile in nopython mode"
print("PASS: nopython signatures present")

print("\n[4] Confirm compilation cache/runtime stability with repeat calls")
for _ in range(5):
    again, again_total = array_work(source)
    assert np.array_equal(again, result)
    assert again_total == total
print("PASS: repeated calls returned stable results")

print("\n" + "=" * 66)
print("RESULT: NUMBA ANDROID ARM64 RUNTIME TEST PASSED")
print("NumPy 1.23.3 + Numba 0.68.1 + llvmlite 0.50.x + LLVM 22.x")
print("=" * 66)
