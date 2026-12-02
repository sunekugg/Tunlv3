#!/usr/bin/env python3
"""Diagnosa throughput SlowDNS: ukur ukuran respons maksimum yang lolos.

Throughput SlowDNS = (payload per respons DNS) x (respons/detik).
Kalau respons terpotong kecil, kecepatan drop drastis walau RTT bagus.
Kirim query dengan EDNS bufsize besar lalu bandingkan ukuran balasan.

Server harus jalan di mesin itu. Default 127.0.0.1:53, domain dari argumen:
    python3 tests/diag_mtu.py ns-contoh.example.com [host] [port] [clientid_bytes]
"""
import os
import socket
import sys


def qname(d: str) -> bytes:
    """Encode nama DNS; tiap label maks 63 byte (batas protokol)."""
    out = b""
    for label in d.rstrip(".").split("."):
        raw = label.encode()
        for i in range(0, len(raw), 63):
            chunk = raw[i:i + 63]
            out += bytes([len(chunk)]) + chunk
    return out + b"\x00"


def build(clientid: bytes, payload: bytes, domain: str, bufsize: int) -> bytes:
    """Query TXT dengan EDNS0 bufsize, isi payload agar server balas data."""
    hdr = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x01"
    q = hdr + qname(f"{payload.hex()}.{clientid.hex()}.{domain}") + b"\x00\x10\x00\x01"
    opt = b"\x00\x00\x29" + bufsize.to_bytes(2, "big") + b"\x00\x00\x00\x00\x00\x00"
    return q + opt


def probe(host: str, port: int, domain: str, bufsize: int, cid_size: int = 2) -> tuple[int, int]:
    cid = os.urandom(cid_size)
    payload = os.urandom(200)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(4)
    try:
        s.sendto(build(cid, payload, domain, bufsize), (host, port))
        data, _ = s.recvfrom(8192)
        return len(data), data[3] & 0x0F
    except (socket.timeout, OSError):
        return -1, -1
    finally:
        s.close()


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    domain = sys.argv[1]
    host = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 53
    cid_size = int(sys.argv[4]) if len(sys.argv) > 4 else 2

    sizes = {}
    for bufsize in (512, 1232, 1400, 4096):
        size, rcode = probe(host, port, domain, bufsize, cid_size)
        sizes[bufsize] = size
        state = f"{size} byte" if size != -1 else "diam (tak ada balasan)"
        print(f"  EDNS {bufsize:5d} -> {state:22s} rcode {rcode}")

    if sizes[512] == -1:
        print(f"\nServer {host}:{port} tidak membalas. Cek slowdns.service aktif "
              f"dan domain NS cocok.", file=sys.stderr)
        return 1
    if sizes[4096] < sizes[512]:
        print(f"\nINFO balasan EDNS 4096 ({sizes[4096]}) < EDNS 512 ({sizes[512]}): "
              f"resolver perantara memotong.", file=sys.stderr)
        return 1
    print(f"\nOK   bufsize besar tidak dipotong ({sizes[4096]} byte)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
