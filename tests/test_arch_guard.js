// Uji logika guard arsitektur tanpa menjalankan installer penuh.
// Meniru blok yang dipakai setup-vpn-full.sh, lalu memastikan:
//   amd64 -> ketiga komponen tetap diunduh
//   arm64 -> ketiga komponen dilewati + pesan jelas
const { execSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const SRC = fs.readFileSync(path.join(__dirname, '..', 'setup-vpn-full.sh'), 'utf8');

// Ambil blok guard apa adanya dari installer supaya yang diuji bukan salinan.
function extractGuards() {
  const archLine = 'UDP_STACK_OK=1';
  const idx = SRC.indexOf(archLine);
  if (idx < 0) throw new Error('blok guard tidak ditemukan');
  const start = SRC.lastIndexOf('case "$ARCH_X"', idx);
  const end = SRC.indexOf('fi\n', SRC.indexOf('UDP_STACK_OK=0', idx)) + 3;
  return SRC.slice(start, end);
}

let fails = 0;
const check = (name, cond, extra = '') => {
  if (cond) return console.log(`OK   ${name}`);
  fails++;
  console.log(`FAIL ${name} ${extra}`);
};

const guard = extractGuards();
check('blok guard ter-ekstrak', guard.includes('UDP_STACK_OK=0') && guard.includes('belum tersedia'));

// --- simulasi kedua arsitektur, tanpa menyentuh disk sistem -----------------
function sim(arch) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'arch-'));
  const script = `
set -u
ARCH_X="${arch}"
${guard}
echo "XARCH=$XARCH"
echo "UDP_STACK_OK=$UDP_STACK_OK"
# unduhan slowdns diganti pencatat, bukan wget sungguhan
FETCHED=""
if [[ "$UDP_STACK_OK" == "1" ]] && ! head -c4 /nonexistent 2>/dev/null | grep -q x; then
    FETCHED="slowdns-server udpgw udp-custom"
fi
echo "FETCHED=[$FETCHED]"
`;
  const f = path.join(dir, 'sim.sh');
  fs.writeFileSync(f, script);
  const out = execSync(`bash ${JSON.stringify(f)} 2>&1`, { encoding: 'utf8' });
  fs.rmSync(dir, { recursive: true, force: true });
  return out;
}

const amd = sim('x86_64');
check('amd64: XARCH=amd64', amd.includes('XARCH=amd64'), amd.trim());
check('amd64: UDP_STACK_OK=1', amd.includes('UDP_STACK_OK=1'), amd.trim());
check('amd64: ketiga binari tetap diunduh', amd.includes('FETCHED=[slowdns-server udpgw udp-custom]'), amd.trim());
check('amd64: tidak ada peringatan arm64', !amd.includes('belum tersedia'), amd.trim());

const arm = sim('aarch64');
check('arm64: XARCH=arm64', arm.includes('XARCH=arm64'), arm.trim());
check('arm64: UDP_STACK_OK=0', arm.includes('UDP_STACK_OK=0'), arm.trim());
check('arm64: unduhan dilewati', arm.includes('FETCHED=[]'), arm.trim());
check('arm64: pesan jelas muncul', arm.includes('belum tersedia'), arm.trim());

console.log(fails ? `\n${fails} GAGAL` : '\nGUARD ARSITEKTUR PASS');
process.exit(fails ? 1 : 0);
