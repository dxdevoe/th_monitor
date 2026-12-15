# build_mpy.py - precompile the display modules into mpy/ (run on a computer).
#
#   pip install mpy-cross==1.29.0      # must match the board's MicroPython version
#   python build_mpy.py
#
# Then commit the mpy/ folder. package.json installs main.py and config-free .mpy
# files; the board never compiles the program itself, which leaves enough RAM for TLS.
import os
import subprocess
import sys

MODULES = ("app", "shared", "views", "data", "nws", "ili9341", "touch", "mqtt_stream", "wifi")
here = os.path.dirname(os.path.abspath(__file__))
out = os.path.join(here, "mpy")
os.makedirs(out, exist_ok=True)
ver = subprocess.run([sys.executable, "-m", "mpy_cross", "--version"],
                     capture_output=True, text=True).stdout.strip()
print(ver)
for m in MODULES:
    src = os.path.join(here, m + ".py")
    dst = os.path.join(out, m + ".mpy")
    # -s: record just the file name, so tracebacks on the board show "shared.py", not
    # the path on the computer that built it
    subprocess.run([sys.executable, "-m", "mpy_cross", "-s", m + ".py", "-o", dst, src],
                   check=True)
    print("%-16s %6d -> %6d bytes" % (m + ".py", os.path.getsize(src), os.path.getsize(dst)))
