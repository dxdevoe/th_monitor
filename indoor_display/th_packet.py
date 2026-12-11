# th_packet.py - ESP-NOW packet format shared by the outdoor sensor and the indoor display.
# Copy the SAME file to both boards.
#
# 11 bytes, little-endian:
#   magic    2s  b"TH"
#   version  B   PROTO_VERSION
#   flags    B   FLAG_* bits
#   seq      H   increments every wake (wraps at 65535); gaps = lost packets
#   temp     h   degrees C x 100
#   rh       H   %RH x 100
#   tries    B   send attempts needed for this packet (1 = first try)

import struct

MAGIC = b"TH"
PROTO_VERSION = 1
FMT = "<2sBBHhHB"
SIZE = struct.calcsize(FMT)

FLAG_SENSOR_ERROR = 0x01      # SHT45 read failed; temp/rh are not valid
FLAG_HEATER = 0x02            # heater pulse ran after the previous reading
FLAG_COLD_BOOT = 0x04         # first packet after power-on/reset (not a deep-sleep wake)
FLAG_CHANNEL_SCAN = 0x08      # the cached channel failed; a channel scan was needed


def encode(seq, temp_c, rh, flags=0, tries=1):
    if temp_c is None or rh is None:
        flags |= FLAG_SENSOR_ERROR
        t, h = 0, 0
    else:
        t = max(-32768, min(32767, int(round(temp_c * 100))))
        h = max(0, min(65535, int(round(rh * 100))))
    return struct.pack(FMT, MAGIC, PROTO_VERSION, flags & 0xFF, seq & 0xFFFF, t, h,
                       min(tries, 255))


def decode(msg):
    """Return a dict, or None if the packet is not ours / wrong version."""
    if len(msg) != SIZE:
        return None
    magic, ver, flags, seq, t, h, tries = struct.unpack(FMT, msg)
    if magic != MAGIC or ver != PROTO_VERSION:
        return None
    ok = not flags & FLAG_SENSOR_ERROR
    temp_c = t / 100 if ok else None
    return {
        "seq": seq,
        "flags": flags,
        "tries": tries,
        "temp_c": temp_c,
        "temp_f": temp_c * 9 / 5 + 32 if ok else None,
        "rh": h / 100 if ok else None,
    }
