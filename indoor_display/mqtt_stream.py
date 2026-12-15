# mqtt_stream.py - umqtt.simple client that hands PUBLISH payloads to a callback
# as a stream instead of one big read.
#
# Why: umqtt.simple does sock.read(size) for the whole payload. With TLS on an
# ESP32-WROOM (~30-80 KB free heap) a 15-20 KB retained history message needs a
# contiguous buffer that often isn't there, and an SSL read may return fewer
# bytes than asked for. Here every read loops until complete, and large
# payloads are consumed in small chunks.

import struct
from umqtt.simple import MQTTClient


class StreamClient(MQTTClient):
    CHUNK = 512

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.stream_cb = None            # fn(topic, client, size); must consume exactly size bytes
        self.cb = lambda topic, msg: None   # unused; umqtt.subscribe() asserts it is set
        self._chunk = bytearray(self.CHUNK)

    def readn(self, n):
        """Read exactly n bytes (blocking)."""
        buf = bytearray(n)
        mv = memoryview(buf)
        got = 0
        while got < n:
            k = self.sock.readinto(mv[got:])
            if k is None:                # would block (shouldn't happen in blocking mode)
                continue
            if k == 0:
                raise OSError(-1)        # connection closed
            got += k
        return buf

    def chunks(self, n):
        """Yield memoryviews covering exactly n payload bytes, CHUNK at a time."""
        mv = memoryview(self._chunk)
        while n > 0:
            want = min(n, self.CHUNK)
            k = self.sock.readinto(mv[:want])
            if k is None:
                continue
            if k == 0:
                raise OSError(-1)
            n -= k
            yield mv[:k]

    def _remaining_len(self):
        n = sh = 0
        while True:
            b = self.readn(1)[0]
            n |= (b & 0x7F) << sh
            if not b & 0x80:
                return n
            sh += 7

    def wait_msg(self):
        res = self.sock.read(1)          # may be non-blocking (check_msg)
        if res is None:
            return None
        if res == b"":
            raise OSError(-1)
        self.sock.setblocking(True)
        op = res[0]
        if op == 0xD0:                   # PINGRESP
            self.readn(1)
            return None
        if op & 0xF0 != 0x30:            # not PUBLISH: caller reads the rest (SUBACK etc.)
            return op
        sz = self._remaining_len()
        tl = self.readn(2)
        topic = bytes(self.readn((tl[0] << 8) | tl[1]))
        sz -= len(topic) + 2
        pid = 0
        if op & 6:
            p = self.readn(2)
            pid = (p[0] << 8) | p[1]
            sz -= 2
        self.stream_cb(topic, self, sz)
        if op & 6 == 2:                  # QoS 1: PUBACK
            pkt = bytearray(b"\x40\x02\0\0")
            struct.pack_into("!H", pkt, 2, pid)
            self.sock.write(pkt)
        return op


class PointsParser:
    """Incremental parser for {"...": n, "points": [[a, b, ...], ...]}.

    feed() takes byte chunks; each inner list is passed to on_row(list) as it
    completes; top-level numeric fields end up in .fields. Values: numbers ->
    int/float, null -> None, true/false -> 1/0. Strings are only used as keys.
    """

    def __init__(self, on_row):
        self.on_row = on_row
        self.fields = {}
        self.depth = 0
        self.in_str = False
        self.s = bytearray()
        self.key = ""
        self.tok = bytearray()
        self.row = None

    def _flush(self):
        if not self.tok:
            return
        t = bytes(self.tok)
        self.tok = bytearray()
        if t == b"null":
            v = None
        elif t == b"true":
            v = 1
        elif t == b"false":
            v = 0
        else:
            try:
                v = float(t) if (b"." in t or b"e" in t or b"E" in t) else int(t)
            except ValueError:
                return
        if self.depth == 2 and self.row is not None:
            self.row.append(v)
        elif self.depth == 0:
            self.fields[self.key] = v

    def feed(self, chunk):
        for c in chunk:
            if self.in_str:
                if c == 0x22:                        # closing "
                    self.in_str = False
                else:
                    self.s.append(c)
            elif c == 0x22:                          # opening "
                self.in_str = True
                self.s = bytearray()
            elif c == 0x3A:                          # :
                self.key = self.s.decode()
            elif c == 0x5B:                          # [
                self.depth += 1
                if self.depth == 2:
                    self.row = []
            elif c == 0x5D:                          # ]
                self._flush()
                if self.depth == 2 and self.row is not None:
                    self.on_row(self.row)
                    self.row = None
                self.depth -= 1
            elif c in (0x2C, 0x7B, 0x7D, 0x20, 0x0A, 0x0D, 0x09):   # , { } whitespace
                self._flush()
            else:
                self.tok.append(c)
