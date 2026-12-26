"""Puts one PNG above another, with plain Python: stack.py TOP BOTTOM OUT"""
import struct
import sys
import zlib


def read(path):
    data, at, head, body = open(path, "rb").read(), 8, None, b""
    while at < len(data):
        n, kind = struct.unpack(">I4s", data[at:at + 8])
        part = data[at + 8:at + 8 + n]
        head, body = (struct.unpack(">IIBBBBB", part), body) if kind == b"IHDR" else (head, body + part if kind == b"IDAT" else body)
        at += n + 12
    w, h, depth, color, *_ = head
    if depth != 8 or color not in (2, 6):
        sys.exit("only 8-bit color pictures")
    size, raw, rows, old = 3 if color == 2 else 4, zlib.decompress(body), [], None
    for y in range(h):
        line = bytearray(raw[y * (w * size + 1) + 1:(y + 1) * (w * size + 1)])
        how, old = raw[y * (w * size + 1)], old or bytearray(w * size)
        for i in range(len(line)):
            a, b, c = line[i - size] if i >= size else 0, old[i], old[i - size] if i >= size else 0
            if how == 1:
                line[i] = (line[i] + a) & 255
            elif how == 2:
                line[i] = (line[i] + b) & 255
            elif how == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif how == 4:
                p = a + b - c
                line[i] = (line[i] + min((a, b, c), key=lambda x: abs(p - x))) & 255
        rows.append(bytes(line) if size == 3 else bytes(v for i, v in enumerate(line) if i % 4 != 3))
        old = line
    while len(rows) > 40 and rows[-1].count(255) == len(rows[-1]):      # empty paper below
        rows.pop()
    return w, rows


(w1, a), (w2, b) = read(sys.argv[1]), read(sys.argv[2])
w = max(w1, w2)
rows = [r + b"\xff" * (3 * (w - len(r) // 3)) for r in a] + [b"\xff" * 3 * w] * 20 + [b"\x00" * 3 * w] * 6 + [b"\xff" * 3 * w] * 20 + [r + b"\xff" * (3 * (w - len(r) // 3)) for r in b]


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


open(sys.argv[3], "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, len(rows), 8, 2, 0, 0, 0)) +
                              chunk(b"IDAT", zlib.compress(b"".join(b"\x00" + r for r in rows))) + chunk(b"IEND", b""))
