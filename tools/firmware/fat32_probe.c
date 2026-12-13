/* Synthetic FAT32 test. Never opens a device. */
#define main run_reference
#include <replay_standby.c>
#undef main
#include <ctype.h>
#include <stdlib.h>
static unsigned BASE = 2048U, FATSZ = 16384U, total = 0;
#define FAT (BASE + 32U)

#define DATA (FAT + FATSZ * 2)
static unsigned spc = 8, first = 7, seen, miss, loc, reads, verbose = 1;
static const char *name = "XG32UCWMG.bin";
static void le32(uint8_t *p, unsigned n) {
  for (unsigned j = 0; j < 4; j++)
    p[j] = n >> (j * 8);
}
static unsigned rdle(uint8_t *p) {
  unsigned v = 0;
  for (unsigned i = 4; i; i--)
    v = (v << 8) | p[i - 1];
  return v;
}
static void le16(uint8_t *p, unsigned n) {
  p[0] = n;
  p[1] = n >> 8;
}
static unsigned nr(void) { return (length + spc * 512 - 1) / (spc * 512); }
static unsigned order(unsigned t) {
  return first + t + ((miss && t == nr() - 1) ? 23 : 0);
}
static unsigned lba(unsigned t) { return DATA + (order(t) - 2) * spc; }
/* One synthetic long-name entry (or a chain) and its matching short alias. */
static void directory(uint8_t *p, unsigned begin) {
  uint8_t entries[160] = {0};
  unsigned n = (strlen(name) + 12) / 13;
  uint8_t *s = entries + n * 32;
  assert(n >= 1 && n <= 4);
  memcpy(s, "XG32UC~1BIN", 11);
  const char *ext = strrchr(name, '.');
  assert(ext && strlen(ext) == 4);
  for (unsigned q = 0; q < 3; q++)
    s[8 + q] = (unsigned char)toupper((unsigned char)ext[1 + q]);
  s[11] = 0x20;
  le16(s + 20, first >> 16);
  le16(s + 26, first);
  le32(s + 28, length);
  unsigned char ck = 0;
  for (unsigned i = 0; i < 11; i++)
    ck = (ck >> 1) + (ck << 7) + s[i];
  unsigned at[] = {1, 3, 5, 7, 9, 14, 16, 18, 20, 22, 24, 28, 30};
  for (unsigned j = 0; j < n; j++) {
    uint8_t *q = s - 32 * (j + 1);
    q[0] = (j + 1) | (j + 1 == n ? 0x40 : 0);
    q[11] = 0x0f;
    q[13] = ck;
    for (unsigned i = 0; i < 13; i++) {
      unsigned ix = 13 * j + i;
      le16(q + at[i], ix > strlen(name) ? 0xffff : (unsigned char)name[ix]);
    }
  }
  for (unsigned i = 0; i < 16; i++) {
    unsigned ix = begin + i;
    if (ix < loc)
      p[32 * i] = 0xe5;
    else if (ix <= loc + n)
      memcpy(p + 32 * i, entries + 32 * (ix - loc), 32);
  }
}
/* Generate requested sectors on demand. No disk image is mounted. */
static void sector(uint8_t *p, unsigned block) {
  if (verbose && reads < 12)
    printf(" LBA %u", block);
  reads++;
  memset(p, 0, 512);
  if (block == 0 || block == BASE) {
    p[510] = 85;
    p[511] = 170;
  }

  if (block == 0) {
    p[450] = 0x0c;
    le32(p + 454, BASE);
    le32(p + 458, total);
  } else if (block == BASE) {
    memcpy(p,
           "\xeb\x58\x90"
           "MSDOS5.0",
           11);
    le16(p + 11, 512);
    p[13] = spc;
    le16(p + 14, 32);
    p[16] = 2;
    p[21] = 0xf8;
    le32(p + 28, BASE);
    le32(p + 32, total);
    le32(p + 36, FATSZ);
    le32(p + 44, 2);
    le16(p + 48, 1);
    le16(p + 50, 6);
    p[64] = 0x80;
    p[66] = 0x29;
    memcpy(p + 71, "NO NAME    FAT32   ", 19);
  } else if (block >= FAT && block < FAT + FATSZ) {
    unsigned index = (block - FAT) * 128;
    if (!index) {
      le32(p, 0x0ffffff8);
      le32(p + 4, 0xffffffff);
      le32(p + 8, 0x0fffffff);
    }
    for (unsigned t = 0; t < nr(); t++)
      if (order(t) - index < 128)
        le32(p + (order(t) - index) * 4,
             t + 1 == nr() ? 0x0fffffff : order(t + 1));
  } else if (block >= DATA && block < DATA + spc)
    directory(p, (block - DATA) * 16);
  else {
    printf("Unexpected sector %u\n", block);
    exit(2);
  }
}
/* Emulate the stock 8051 routines. Substitute memory for the controller's
   sector transfer and staging buffer. Exclude the clock and diagnostic output.
 */
static void runpc(unsigned pc, unsigned end) {
  cpu.mPC = pc;
  cpu.mSFR[REG_SP] = 0x60;
  for (unsigned j = 0; j < 60000000; j++) {
    if (cpu.mPC == end ||
        (!end && cpu.mSFR[REG_SP] == 0x60 && code[cpu.mPC] == 0x22))
      return;
    if (cpu.mPC == 0xd5f2) {
      unsigned block = be32(cpu.mLowerData + 4),
               buf = cpu.mLowerData[2] << 8 | cpu.mLowerData[1];
      assert(be32(ram + 0x980) == 512 && buf == 0x528);
      sector(ram + buf, block);
      cpu.op[0x22](&cpu);
    } else if (cpu.mPC == 0x6de6)
      cpu.op[0x22](&cpu);
    else if (cpu.mPC == 0xe18a) {
      unsigned block = be32(cpu.mLowerData + 4), sz = be32(ram + 0x97a),
               off = be32(ram + 0x97e);
      assert(seen == off && sz && sz <= 16384 && !(sz % 512));
      for (unsigned k = 0; k < sz / 512; k++) {
        unsigned t = off / 512 + k;
        assert(t / spc < nr() && block + k == lba(t / spc) + t % spc);
      }
      if (off < length)
        memcpy(staged + off, input + off,
               sz > length - off ? length - off : sz);
      seen += sz;
      cpu.op[0x22](&cpu);
    } else if (cpu.mPC == 0xb344)
      io_block();
    else
      step();
  }
  printf("\n%04x wait at pc %04x sp %02x seen %u\n", pc, cpu.mPC,
         cpu.mSFR[REG_SP], seen);
  exit(4);
}
int main(int argc, char **argv) {
  setbuf(stdout, NULL);
  assert(argc >= 3 && argc <= 10);
  FILE *f = fopen(argv[2], "rb");
  assert(f);
  length = (unsigned)fread(input, 1, MAXFILE, f);
  assert(length && length < MAXFILE && !(length % 32) && fgetc(f) == EOF);
  fclose(f);
  if (argc > 3)
    spc = atoi(argv[3]);
  if (argc > 4)
    first = atoi(argv[4]);
  if (argc > 5)
    loc = atoi(argv[5]);
  if (argc > 6)
    miss = atoi(argv[6]);
  if (argc > 7)
    name = argv[7];
  if (argc > 8)
    BASE = (unsigned)strtoul(argv[8], NULL, 10);
  if (argc > 9)
    total = (unsigned)strtoul(argv[9], NULL, 10);
  assert(spc > 0 && spc <= 64 && !(spc & (spc - 1)) && first >= 3 &&
         strlen(name) <= 39);
  if (total)
    FATSZ = (total - 32 + 130 * spc + 1) / (128 * spc + 2);
  else
    total = FATSZ * 2 + 32 + spc * (128 * FATSZ - 32);
  assert(loc + (strlen(name) + 12) / 13 < 16 * spc &&
         lba(nr() - 1) + spc <= BASE + total);
  assert((total - 32 - 2 * FATSZ) / spc + 2 <= 128 * FATSZ);
  load_cpu(argv[1], 61888);
  memset(staged, 255, length);
  runpc(0x9216, 0);
  printf("\nFS %u FAT %u DATA %u root %u spc %u\n", ram[0x75e],
         be32(ram + 0x49a), be32(ram + 0x747), be32(ram + 0x75a), ram[0x51f]);
  assert(!ram[0x75e] && be32(ram + 0x49a) == FAT - BASE &&
         be32(ram + 0x747) == DATA - BASE && be32(ram + 0x447) == BASE &&
         ram[0x51f] == spc);
  /* Report ready and ask for the next directory name. */
  ram[0x943] = 0x96;
  ram[0x944] = 0x47;
  runpc(0x606c, 0x63c8);
  printf("\nstatus %02x name %.45s\n", ram[0x943], ram + 0x45f);
  if (ram[0x943] != 0x96)
    return 3;
  for (unsigned i = 0; i < 7; i++) {
    cpu.mLowerData[7] = 0x52 + i;
    runpc(0x9ebb, 0);
    for (unsigned k = 0; k < 6; k++)
      printf("%02x", ram[0xf19a + k]);
  }
  /* Read the given entry. The separate SPARC replay decides whether its
     name would result in a request. Stop before any programming command. */
  printf("\n");
  ram[0x944] = 0x46;
  runpc(0x606c, 0x63c8);
  printf("\nstatus %02x file %u len %u staged %u seen %u blocks %u\n",
         ram[0x943], be32(ram + 0x728), be32(ram + 0x44b), be32(ram + 0x447),
         seen, blocks);
  assert(memcmp(staged, input, seen > length ? length : seen) == 0);
  printf("staged equal through %u. sum ", seen > length ? length : seen);
  unsigned sum = 0;
  for (unsigned k = 0; k < length; k++)
    sum += staged[k];
  printf("%04x\n", sum & 0xffff);
  for (unsigned cmd = 0x5a; cmd < 0x5c; cmd++) {
    cpu.mLowerData[7] = cmd;
    runpc(0x9ebb, 0);
    printf(" %02x %08x", cmd, rdle(ram + 0xf19b));
  }
  printf("\n");
  return 0;
}
