# setup-vpn-full — Portable One-Click VPN & Telegram Bot Installer

Fresh-VPS installer: SSH/Dropbear, Xray (VMess/VLESS/Trojan/Shadowsocks), WS-bridge,
Nginx stream/HTTP, SlowDNS (multi-record) + UDP-Custom + UDPGW + ZiVPN, OpenVPN,
auto-SSL, dan bot Telegram sebagai panel kontrol.

## Fitur
- Support Ubuntu 20.04–24.04 & Debian 11–13, RAM 512MB+
- Tanpa hardcode token/admin/domain — semua diminta saat install
- Protokol: SSH/Dropbear, VMess, VLESS, Trojan, Shadowsocks, OpenVPN (UDP 1194)
- SlowDNS multi-record (UDP 5300 + redirect 53) + UDP-Custom (UDP 36712) + UDPGW (UDP 7300)
- ZiVPN (UDP 5667, redirect 6000–19999) — password otomatis ikut akun SSH
- Bot Telegram: buat akun, limit IP anti-false-lock 1 HP, kuota, speed limit,
  injeksi bug host, multi-server (VPS remote)
- Auto-heal service, live dashboard, backup self-portable

## Persyaratan
- VPS baru (fresh), akses **root**
- **Arsitektur amd64/x86_64**. Arm64 didukung sebagian: bot, SSH, Xray, Nginx,
  OpenVPN, dan ZiVPN terpasang, tetapi **SlowDNS, UDP-Custom, dan UDPGW tidak**
  karena binari arm64-nya tidak tersedia di upstream (semua 404). Installer
  melewati ketiganya dengan pesan jelas, tidak gagal senyap.
- Domain sudah diarahkan: **A record → IP VPS**, dan **NS delegasi** untuk SlowDNS
  (subdomain `ns-<domain>` harus menunjuk ke IP VPS yang sama)
- Bot Token Telegram (dari @BotFather)
- Admin ID Telegram (numerik, bukan @username)

## Cara pasang
```bash
# Di VPS baru, login sebagai root
wget -qO /root/setup-vpn-full.sh https://raw.githubusercontent.com/sunekugg/Tunlv3/main/setup-vpn-full.sh
bash /root/setup-vpn-full.sh
```

Installer akan menanyakan tiga hal:
```
Masukkan Bot Token Telegram : <token dari @BotFather>
Masukkan Admin ID Telegram  : <ID numerik admin>
Masukkan Domain VPS (A Rec) : <domain, contoh vpn.example.com>
```

Ketiganya wajib diisi — bila kosong installer berhenti. Setelah itu proses jalan
otomatis: pre-flight (cek DNS, IPv6, mirror apt), pasang semua paket & service,
terbitkan SSL, lalu aktifkan seluruh service. Durasi tergantung spek VPS.

## Setelah install
Installer mencetak ringkasan: domain, lokasi/ISP VPS, status tiap service, dan
public key SlowDNS. Bot Telegram langsung aktif — buka chat bot, kirim `/start`,
menu utama muncul.

Cek status service kapan saja:
```bash
systemctl status vpn-telegram-bot   # bot panel
systemctl status dropbear xray nginx vpn-ws-bridge vpn-proto-daemons
systemctl status slowdns udp-custom udpgw zivpn
```

Lihat log bot:
```bash
journalctl -u vpn-telegram-bot -f
```

## Lokasi file penting
| Path | Isi |
|---|---|
| `/etc/vpn-bot/config.env` | Bot token, admin ID, domain (chmod 600) |
| `/etc/vpn-bot/vpn_data.db` | Database akun & sesi (chmod 600) |
| `/etc/vpn-bot/bot.py` | Kode bot panel |
| `/etc/vpn-bot/vpn_engine.py` | Engine backend (akun SSH/Xray) |
| `/etc/slowdns/server.key` | Private key SlowDNS (chmod 600) |
| `/etc/slowdns/server.pub` | Public key SlowDNS (dipakai klien) |
| `/etc/zivpn/config.json` | Daftar password ZiVPN |
| `/usr/local/etc/xray/config.json` | Config Xray kanonik |

Mengubah token/domain: edit `/etc/vpn-bot/config.env`, lalu
`systemctl restart vpn-telegram-bot`.

## Port yang dibuka (ufw)
SSH/Dropbear (22, 90), web Xray & Nginx (80, 443, 444, 8080, 8443, 2052, 2053,
2082, 2083, 2095, 2096, 8880, 9080, 9088), SlowDNS 53 & 5300 (TCP/UDP),
OpenVPN 1194/udp, UDP-Custom 36712/udp, **UDPGW 7300/udp**, Squid 3128,
**ZiVPN 5667/udp + 6000–19999/udp**, dan rentang 7100–7600/tcp (OHP).

## SlowDNS
Installer memakai `slowdns-server` (multi-record) di UDP **:5300**, lalu iptables
me-redirect UDP 53 → 5300:

```
/usr/local/bin/slowdns-server -udp :5300 -privkey-file /etc/slowdns/server.key \
    -mtu 1232 ns-<domain> 127.0.0.1:10015
```

- Argumen `DOMAIN UPSTREAM` bersifat **posisional** — binary ini tidak punya flag
  `-domain`/`-upstream` (itu milik `vaydns-server`).
- `:5300` **hanya** boleh dipegang `slowdns.service`. `vpn-proto-daemons` tidak
  lagi ikut bind di sana; kalau dua proses berebut, slowdns-server mati dengan
  `bind: address already in use`.
- Klien HTTP Custom memakai wire format native (ClientID 2 byte). Jangan pakai
  `-dnstt-compat` (memaksa 8 byte → handshake gagal).

## UDPGW & UDP-Custom
- `udpgw` (`badvpn`) listen **UDP 7300**; ufw membuka `7300/udp`.
- `udp-custom` listen **UDP 36712**; rule NAT catch-all `1:65535 → 36712` dibuat
  **setelah** rule ZiVPN agar tidak menelannya.

## ZiVPN UDP (integrasi SSH)
ZiVPN (:5667) dipasang otomatis dan NAT-redirect UDP 6000–19999 ke sana. **Tanpa
menu terpisah** — username SSH otomatis jadi password ZiVPN:
- Buat akun SSH → ditambahkan ke `/etc/zivpn/config.json` → restart zivpn
- Hapus akun SSH / expired → dicabut dari config (array tak pernah kosong, minimal `zivpn`)
- Aplikasi UDP ZiVPN di HP cukup isi **Host/Domain server** + **Username SSH** sebagai password
- Output buat akun SSH tak berubah sama sekali

Khusus VPS lokal (master). ZiVPN tak dikelola di VPS remote.

## Troubleshooting
- **apt update gagal** — installer sudah menangani mirror internal provider yang mati
  (mis. mirrors.tencentyun.com → 169.254.0.3). Bila tetap gagal, cek DNS VPS.
- **Bot tak merespons** — `journalctl -u vpn-telegram-bot -f`, pastikan token benar.
- **SSL gagal terbit** — pastikan A record domain sudah menunjuk IP VPS sebelum install.
- **SlowDNS mati `bind: address already in use`** — ada proses lain memegang `:5300`.
  Cek `ss -ulnp | grep 5300`; biasanya `systemd-resolved` masih jalan atau
  `vpn-proto-daemons` versi lama.
- **SlowDNS timeout padahal service aktif** — pastikan NS `ns-<domain>` menunjuk IP
  VPS dan tidak ada listener di `:53` selain slowdns-server.
- **UDP-Custom / UDPGW / ZiVPN "TIDAK TERPASANG"** — unduhan gagal saat install,
  jalankan ulang installer.

## Uji
Semua test membaca isi repo (bukan state VPS), jadi jalan di mana saja:
```bash
python3 tests/test_installer.py               # 9 cek statis installer
node tests/test_arch_guard.js                 # guard amd64/arm64 tanpa install
python3 tests/diag_wireformat.py <host> <domain> [port]
python3 tests/diag_mtu.py <domain> [host] [port]
```
`diag_*` butuh server SlowDNS hidup dan memeriksa balasan DNS sungguhan.

## Update installer
```bash
cd /root && wget -qO setup-vpn-full.sh https://raw.githubusercontent.com/sunekugg/Tunlv3/main/setup-vpn-full.sh
bash /root/setup-vpn-full.sh
```
Installer aman dijalankan ulang (idempoten untuk config & service).

## Catatan teknis (riwayat perbaikan)
- ExecStart slowdns memakai flag `-domain`/`-upstream` yang tidak ada di binary
  `slowdns-server` → service crash-loop; kini argumen posisional.
- `vpn-proto-daemons` ikut bind UDP `:5300` → rebutan socket dengan slowdns-server;
  listener itu dihapus.
- ZiVPN hilang dari jalur installer padahal `vpn_engine` masih memanggil
  `zivpn_add_user()`; dipasang kembali + `ufw 5667/udp` & `6000:19999/udp`.
- `iptables -C -t nat -A ...` bukan sintaks sah; cek kini `-C PREROUTING` dengan
  rule yang di-INSERT posisi 1.
- `ufw allow 7300/tcp` padahal udpgw itu UDP → jadi `7300/udp`.
- `wget -qO` pada 404 menulis HTML; fetch ZiVPN sekarang memverifikasi header ELF.
- Salinan installer di `send_backup.py` disinkronkan dengan jalur live.
- Hapus 60+ fungsi duplikat (`vpn_engine.py`, `bot.py`) — handler lama yang menang
  (aiogram daftar pertama menang)
- Tambah `apply_global_speed_limit` yang hilang → crash saat set speed limit
- Remote nginx fallback: tambah grpc + http2 (gRPC remote VPS berfungsi)
- OpenVPN 2.5+ dinyatakan eksplisit `verify-client-cert require`
- Fitur akun trial & menu protokol ZiVPN dihapus dari bot (ZiVPN tetap via akun SSH)
- SSH banner `SSH-2.0-easyPro` tidak lagi diarahkan ke VMess TCP (fix SSL 443)
