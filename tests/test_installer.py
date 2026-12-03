#!/usr/bin/env python3
"""Self-check installer: unit slowdns, ZiVPN, iptables, ufw, keseimbangan heredoc.

Menguji ISI setup-vpn-full.sh (bukan state VPS), jadi jalan di mana saja.
Fokus pada bug yang pernah/sempat membuat stack UDP mati:
  1. ExecStart slowdns pakai flag yang tak ada di binary (-domain/-upstream).
  2. proto-daemons ikut bind UDP :5300 -> rebutan socket, slowdns-server mati.
  3. ZiVPN hilang dari jalur installer padahal vpn_engine masih memanggilnya.
  4. iptables -C ditulis dengan "-A" (selalu gagal -> rule diduplikasi).
  5. udpgw listen UDP :7300 tapi ufw membuka TCP.
  6. Salinan installer di send_backup.py ketinggalan dari jalur live.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINES = open(os.path.join(ROOT, "setup-vpn-full.sh"), encoding="utf-8").read().split("\n")
SRC = "\n".join(LINES)


def heredoc_spans(lines):
    """[(start, end, tag)] 1-indexed untuk setiap heredoc; assert semua tertutup."""
    spans, stack = [], []
    for i, l in enumerate(lines, 1):
        if not stack:
            m = re.search(r"<<-?\s*'?\"?([A-Za-z_][A-Za-z0-9_]*)'?\"?", l)
            if m and "<<<" not in l:
                stack.append((m.group(1), i))
        elif l.strip() == stack[-1][0]:
            tag, start = stack.pop()
            spans.append((start, i, tag))
    assert not stack, f"heredoc tidak tertutup: {stack}"
    return spans


SPANS = heredoc_spans(LINES)


def python_body(dest):
    """Isi heredoc yang menulis file python `dest`."""
    for s, e, _ in SPANS:
        if any(f"> {dest}" in LINES[i - 1] for i in range(max(1, s - 20), s + 1)):
            return "\n".join(LINES[s:e - 1])
    raise AssertionError(f"blok heredoc untuk {dest} tidak ditemukan")


def test_heredocs_balanced():
    # 15 di badan + 11 di blok template (yang menghasilkan skrip mandiri)
    assert len(SPANS) >= 15, f"heredoc hilang: {len(SPANS)}"


def test_slowdns_execstart_uses_positional_args():
    """binary slowdns-server hanya terima `DOMAIN UPSTREAM`, bukan -domain/-upstream."""
    starts = [l for l in SRC.split("\n") if "slowdns-server -udp" in l and "ExecStart" in l]
    assert len(starts) == 3, f"harus ada 3 ExecStart (live, template, regen bot): {len(starts)}"
    for s in starts:
        assert " -domain " not in s, f"-domain tak dikenal binary: {s}"
        assert " -upstream " not in s, f"-upstream tak dikenal binary: {s}"
        assert re.search(r"ns-[\$\{]*[A-Za-z]+[\}]*\s+127\.0\.0\.1:\d+", s), f"argumen posisional hilang: {s}"


def test_proto_daemons_does_not_bind_5300():
    """:5300 milik slowdns; listener kedua bikin slowdns mati 'address already in use'."""
    body = python_body("/etc/vpn-bot/proto-daemons.py")
    compile(body, "proto-daemons.py", "exec")
    assert "DNSForwarderProtocol" not in body, "forwarder UDP :5300 masih ada"
    assert not re.search(r"local_addr=\([^)]*5300", body), "proto-daemons masih bind :5300"


def test_zivpn_installed():
    """vpn_engine memanggil zivpn_add_user() tiap buat akun SSH: installer wajib pasang."""
    for marker in ("/etc/zivpn/config.json", "zivpn.service", "systemctl enable --now zivpn",
                   "ufw allow 5667/udp", "ufw allow 6000:19999/udp"):
        assert SRC.count(marker) >= 2, f"{marker} harus ada di jalur live + template ({SRC.count(marker)})"
    assert "zivpn_add_user(username)" in python_body("/etc/vpn-bot/vpn_engine.py"), \
        "engine tak lagi sinkron password ZiVPN"


def test_iptables_check_mirrors_rule():
    """`iptables -C ... -A ...` bukan sintaks sah: cek harus sama dengan rule aslinya."""
    assert "iptables -C -t nat -A" not in SRC, "cek iptables masih memakai -A"
    assert SRC.count("iptables -t nat -C PREROUTING") == 2, "cek ZiVPN hilang"
    assert SRC.count("iptables -t nat -I PREROUTING 1") == 2, \
        "ZiVPN harus di-INSERT posisi 1 agar di atas catch-all 1:65535"


def test_udpgw_firewall_is_udp():
    assert "udpgw --listen-addr 0.0.0.0:7300" in SRC, "udpgw tak listen di 7300"
    assert "ufw allow 7300/tcp" not in SRC, "udpgw itu UDP, bukan TCP"
    assert SRC.count("ufw allow 7300/udp") == 2, "ufw 7300/udp hilang"


def test_arm64_udp_stack_guard():
    """Binari arm64 slowdns/udpgw/udp-custom tidak ada (404 upstream).
    Installer wajib melewatinya dengan pesan jelas, bukan gagal senyap."""
    assert SRC.count('UDP_STACK_OK=0') == 2, "guard arm64 hilang (harus 2 jalur)"
    assert SRC.count("belum tersedia") == 2, "pesan arm64 hilang"
    # ketiga unduhan harus dijaga guard
    for name in ("slowdns-server", "udpgw", "\"$UC_BIN\""):
        assert f'[[ "$UDP_STACK_OK" == "1" ]] && ! head -c4 /usr/local/bin/{name}' in SRC or \
               f'[[ "$UDP_STACK_OK" == "1" ]] && ! head -c4 {name}' in SRC, f"guard unduh {name} hilang"


def test_openvpn_firewall_is_udp():
    """server.conf memakai `proto udp`; ufw wajib membuka 1194/udp, bukan /tcp."""
    assert "proto udp" in SRC, "server.conf OpenVPN tidak memakai proto udp"
    assert "ufw allow 1194/tcp" not in SRC, "OpenVPN itu UDP, bukan TCP"
    assert SRC.count("ufw allow 1194/udp") == 2, "ufw 1194/udp hilang (harus 2 jalur)"


def test_zivpn_binary_rejects_html_on_404():
    """`wget -qO` pada 404 menulis HTML: harus diverifikasi ELF, bukan chmod buta."""
    idx = SRC.index("# --- ZiVPN UDP proxy")
    block = SRC[idx:idx + 2500]
    assert "\\x7fELF" in block, "fetch zivpn tidak memverifikasi ELF"


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"OK   {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}", file=sys.stderr)
    print(f"\n{len(tests) - failed}/{len(tests)} test pass.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
