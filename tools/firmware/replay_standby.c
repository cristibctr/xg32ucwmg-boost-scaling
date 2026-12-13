/* Offline checks on the stock 8051 firmware. This program only opens input files. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "emu8051.h"

static struct em8051 cpu;
static unsigned char code[65536], ram[65536], upper[128];
static unsigned char second_code[65536];
#ifdef NDEBUG
#error This program requires assertions.
#endif

static void load_cpu(const char *file, size_t expected_size)
{
    FILE *f = fopen(file, "rb");
    assert(f != NULL);
    memset(&cpu, 0, sizeof cpu);
    cpu.mCodeMem = code;
    cpu.mExtData = ram;
    cpu.mUpperData = upper;
    cpu.mCodeMemMaxIdx = cpu.mExtDataMaxIdx = 65535;
    reset(&cpu, true);
    assert(fread(code, 1, sizeof code, f) == expected_size);
    assert(fgetc(f) == EOF);
    fclose(f);
}

static void step(void) { cpu.op[code[cpu.mPC]](&cpu); }
static uint32_t be32(const unsigned char *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static void put32(unsigned char *p, uint32_t value)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = (unsigned char)(value >> (24 - 8 * i));
}

static void load_standby(const char *first, const char *second)
{
    load_cpu(first, 65536);
    FILE *f = fopen(second, "rb");
    assert(f && fread(second_code, 1, sizeof second_code, f) == sizeof second_code);
    assert(fgetc(f) == EOF);
    fclose(f);
    cpu.mSFR[REG_P1] &= 0x7f;
    cpu.mLowerData[0x28] = 0x0a;
    cpu.mSFR[REG_SP] = 0x60;
}

static unsigned char boot_shared[4096];
static unsigned data_length;

static void observe_usb_requests(struct em8051 *unused, uint16_t address, uint8_t value)
{
    (void)unused;
    /* Check for writes to the USB program's role and file request inputs. */
    assert(address != 0xf198 && address != 0xf19a);
    assert(address != 0xf191 && address != 0xf193);
    ram[address] = value;
}

/* Check all twelve ADC inputs and both digital key bits on the modeled cold start. */
static uint8_t observe_keypad(struct em8051 *unused, uint16_t address)
{
    (void)unused;
    assert(address != 0xf003 && !(address >= 0xf3c5 && address <= 0xf3cc));
    assert(address != 0xf3d5 && address != 0xf3d6 && address != 0xf5d5 && address != 0xf5d6);
    return ram[address];
}

static void observe_first_stage(struct em8051 *unused, uint16_t address, uint8_t value)
{
    /* USB program address bytes and request register used in the later stock
       USB startup paths. Check every write, including a write of zero. */
    assert(!(address >= 0xf168 && address <= 0xf16b));
    observe_usb_requests(unused, address, value);
}

/* Build a second table in the emulated flash. There is no physical write.
   Emulate two candidate placements with an unchanged first-stage program. */
static void read_boot_shared(const char *file, uint32_t alternate_delta, unsigned markers, int missing)
{
    unsigned alternate = (markers & 2) != 0;
    load_cpu(file, 32768);
    memcpy(code + 0x7000, code + 0x6000, 192);
    for (unsigned i = 0; i < 13; ++i) {
        uint8_t *p = code + 0x7000 + i * 8;
        put32(p, be32(p) + alternate_delta);
    }
    if (missing)
        memset(code + 0x7000 + 8 * 4, 0xff, 8);
    memset(code + 0x7e00, 0xff, 512);
    code[0x7fff] = alternate ? 0xaa : 0;
    code[0x6fff] = markers & 1 ? 0xaa : 0;
    data_length = be32(code + 0x6000 + 8 * 3 + 4);
    assert(be32(code + 0x6000 + 8 * 3) == 0x222000 && data_length);
    assert(be32(code + 0x6000 + 8 * 4) == 0x246000);
    assert(cpu.mPC == 0);
    unsigned flash_position = 0, bytes_read = 0;
    cpu.xwrite = observe_first_stage;
    cpu.xread = observe_keypad;
    for (unsigned i = 0; i < 1000000 && cpu.mPC != 0x16ee; ++i) {
        if (cpu.mPC == 0x1435)
            ram[0xf0e5] &= ~1U; /* Storage transfer finished */
        if (cpu.mPC == 0x1643) {
            ram[0xf0e5] &= ~2U;
            flash_position = be32(cpu.mLowerData + 0x48);
            assert(flash_position == 0);
        }
        if (cpu.mPC == 0x1657) {
            assert(flash_position < 32768);
            ram[0xf1c0] = code[flash_position++];
            ++bytes_read;
        }
        if (cpu.mPC == 0x0ac3)
            cpu.op[0x22](&cpu);
        else
            step();
    }
    assert(bytes_read && cpu.mPC == 0x16ee && ram[0xf1d0] == 0x87);
    uint32_t delta = alternate ? alternate_delta : 0;
    uint32_t standby_address =
        ram[0xf1d3] | ((uint32_t)ram[0xf1d4] << 8) | ((uint32_t)ram[0xf1d5] << 16);
    assert(standby_address == 0x10000 + delta);
    memcpy(boot_shared, ram + 0x3000, sizeof boot_shared);
    assert(boot_shared[0] == 0 && boot_shared[1] == 1);
    assert(be32(boot_shared + 2) == 0x30000 + delta);
    assert(be32(boot_shared + 6) == 0xf1a2);
    assert(memcmp(boot_shared + 2, code + (alternate ? 0x7008 : 0x6008), 8) == 0);
}

static void advance_standby(unsigned *tick)
{
    int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
    if (!bank && cpu.mPC == 0x790f)
        ram[0xf0e5] &= ~2U; /* Storage transfer finished */
    if (cpu.mPC == 0x2dac) {
        cpu.mLowerData[0x57] = (unsigned char)(*tick >> 8);
        cpu.mLowerData[0x58] = (unsigned char)(*tick);
        ++*tick;
    }
    if (cpu.mPC == 0x0b78)
        cpu.op[0x22](&cpu); /* Skip diagnostic output */
    else
        cpu.op[cpu.mCodeMem[cpu.mPC]](&cpu);
}
static void check_standby_timer_after_crash(void)
{
    assert(cpu.mPC == 0x73fe && cpu.mInterruptActive == 0);
    assert((cpu.mSFR[REG_IE] & (IEMASK_EA | IEMASK_ET0)) == (IEMASK_EA | IEMASK_ET0));
    assert(cpu.mSFR[REG_TCON] & TCONMASK_TR0);
    unsigned counter = (cpu.mLowerData[0x57] << 8) | cpu.mLowerData[0x58];
    unsigned entered = 0, returned = 0;
    for (unsigned cycles = 0; cycles < 5000000 && returned < 24; ++cycles) {
        int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
        cpu.mCodeMem = bank ? second_code : code;
        uint16_t before = cpu.mPC;
        int was_active = cpu.mInterruptActive != 0;
        assert(was_active || (!bank && before == 0x73fe));
        if (!bank)
            assert(before != 0x852f && before != 0x4a2e);
        tick(&cpu);
        if (!was_active && cpu.mInterruptActive) {
            assert(cpu.mPC == ISR_TF0);
            ++entered;
        }
        if (was_active && !cpu.mInterruptActive) {
            assert(!bank && before == 0x2c3e && cpu.mPC == 0x73fe);
            ++returned;
        }
    }
    unsigned final_counter = (cpu.mLowerData[0x57] << 8) | cpu.mLowerData[0x58];
    assert(entered == 24 && returned == 24);
    assert(final_counter == ((counter + returned) & 0xffff));
}

static void check_standby_start(const char *first, const char *second, unsigned sample,
                                unsigned platform, uint32_t expected_main)
{
    load_standby(first, second);
    cpu.xwrite = observe_usb_requests;
    cpu.xread = observe_keypad;
    assert(cpu.mPC == 0);
    memcpy(ram + 0x3000, boot_shared, sizeof boot_shared);
    ram[0xf003] = 3;
    memset(ram + 0xf3c5, 0xff, 8);
    if (sample <= 0xff)
        ram[0xf3c5] = sample; /* Prior single-channel controls */
    else {
        ram[0xf3c9] = (uint8_t)(sample >> 8);
        ram[0xf3ca] = (uint8_t)sample;
    }
    ram[0xd511] = platform;
    unsigned tick = 100, scan = 0, launches = 0, heartbeats = 0;
    unsigned usb_loads = 0, crashes = 0;
    for (unsigned i = 0; i < 2500000; ++i) {
        int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
        cpu.mCodeMem = bank ? second_code : code;
        if (!bank && cpu.mPC == 0x73fe)
            break;
        if (bank && cpu.mPC == 0x5074 && !launches)
            ++scan;
        if (!bank && cpu.mPC == 0x852f)
            ++usb_loads;
        if (!bank && cpu.mPC == 0x7379)
            ++crashes;
        if (!bank && cpu.mPC == 0x4a2e) {
            assert(be32(ram + 0xa4ca) == expected_main && ram[0xd511] == platform);
            uint32_t launch_address = ram[0xf1db] | ((uint32_t)ram[0xf1dc] << 8) |
                                      ((uint32_t)ram[0xf1dd] << 16) | ((uint32_t)ram[0xf1de] << 24);
            assert(launch_address == expected_main);
            ++launches;
        }
        if (!bank && cpu.mPC == 0x729c) {
            if (heartbeats)
                tick += 100; /* Give the scheduler repeated turns without a reply */
            ++heartbeats;
        }
        advance_standby(&tick);
    }
    assert(cpu.mPC == 0x73fe && crashes == 1 && launches == 1 && ram[0xf00a] == 0x55);
    assert(!scan && !usb_loads && heartbeats > 10);
    // The standby CPU still has its global and both external interrupt enables set.
    // A stopped foreground loop alone cannot establish electrical silence.
    assert((cpu.mSFR[REG_IE] & 0x85) == 0x85);
    check_standby_timer_after_crash();
}

/* FAT directory size extraction and USB host size reply. These are isolated
   code paths. Other file-system operations and USB hardware are omitted. */
static void file_sizes(const char *file)
{
    unsigned lengths[] = {0x32bb80, 0x330000, 0x331b80, 0x340000, 0x12345678};
    for (unsigned j = 0; j < sizeof(lengths) / sizeof(lengths[0]); j++) {
        uint32_t n = lengths[j];
        load_cpu(file, 61888);
        cpu.mPC = 0x8bcf;
        cpu.mSFR[REG_SP] = 0x60;
        unsigned pos = 32 * 5;
        ram[0x954] = pos >> 8;
        ram[0x955] = pos;
        unsigned char *dir = ram + 0x528 + pos;
        memcpy(dir, "XG32UC~1BIN", 11);
        dir[11] = 0x20;
        for (unsigned k = 0; k < 4; k++)
            dir[28 + k] = (uint8_t)(n >> (8 * k));
        for (unsigned i = 0; i < 5000 && cpu.mPC != 0x8be4; i++)
            step();
        printf("directory %08x -> helper %08x PC %04x", n, be32(ram + 0x44b), cpu.mPC);
        assert(cpu.mPC == 0x8be4 && be32(ram + 0x44b) == n);
        cpu.mPC = 0x9ebb;
        cpu.mSFR[REG_SP] = 0x60;
        cpu.mLowerData[7] = 0x5a;
        for (unsigned i = 0; i < 5000 && cpu.mPC != 0xa0dd; i++)
            step();
        uint32_t response = 0;
        for (unsigned k = 0; k < 4; k++)
            response |= ((uint32_t)ram[0xf19b + k]) << (8 * k);
        printf(" -> 5A response %08x PC %04x\n", response, cpu.mPC);
        assert(cpu.mPC == 0xa0dd && response == n);
    }
}

/* Model the eight peripheral buffers with the main CPU silent. */
static const unsigned status[] = {0xf03c, 0xf044, 0xf08c, 0xf094, 0xf09e, 0xf0bb, 0xf143, 0xf017};
static unsigned port, tx_count, rx_count, first_rx;
static uint8_t tx[64];
static void capture(struct em8051 *u, uint16_t addr, uint8_t value)
{
    observe_usb_requests(u, addr, value);
    assert(addr < 0xf168 || addr > 0xf16b);
    if (addr == status[port] + 1)
        ram[addr - 1] &= (uint8_t)~value;
    if (addr == status[port] + 2) {
        assert(tx_count < 64);
        tx[tx_count++] = value;
    }
    if (addr >= 0xa0f4 && addr < 0xa1e4) {
        if (!rx_count)
            first_rx = addr;
        rx_count++;
    }
}
static void irq(uint8_t event, uint8_t data, unsigned read)
{
    assert(!cpu.mInterruptActive && cpu.mPC == 0x73fe);
    unsigned mask = (port % 2 ? TCONMASK_IE1 : TCONMASK_IE0);
    uint16_t isr = (port % 2 ? ISR_INT1 : ISR_INT0);
    ram[0xf020] = (port == 7) ? 0 : 1 << port;
    ram[0xf0a7] = (port == 7) ? 0x80 : 0;
    ram[status[port] - 2] = (uint8_t)(read ? 0x80 : 0);
    ram[status[port]] = event;
    ram[status[port] + 3] = data;
    cpu.xwrite = capture;
    cpu.mSFR[REG_TCON] |= mask;
    int entered = 0;
    for (unsigned cycles = 0; cycles < 20000; cycles++) {
        int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
        cpu.mCodeMem = bank ? second_code : code;
        uint16_t before = cpu.mPC;
        if (!bank)
            assert(before != 0x852f && before != 0x4a2e);
        if (!entered && before == isr) {
            assert(!bank && cpu.mInterruptActive);
            cpu.mSFR[REG_TCON] &= (uint8_t)~mask;
            entered = 1;
        }
        tick(&cpu);
        if (entered && !cpu.mInterruptActive) {
            assert(!bank && cpu.mPC == 0x73fe);
            break;
        }
    }
    assert(entered && cpu.mPC == 0x73fe && cpu.mInterruptActive == 0);
}
static void message(unsigned op, unsigned set, unsigned test_reply)
{
    uint8_t query[7] = {0x51, set ? 0x84 : 0x82, set ? 3 : 1, op, 0, 1, 0};
    unsigned bytes = set ? 7 : 5;
    query[bytes - 1] = 0x6e;
    for (unsigned i = 0; i < bytes - 1; i++)
        query[bytes - 1] ^= query[i];
    tx_count = rx_count = 0;
    irq(0x80, 0, 0);
    for (unsigned i = 0; i < bytes; i++)
        irq(0x20, query[i], 0);
    irq(0x10, 0, 0);
    assert(rx_count == bytes);
    for (unsigned i = 0; i < bytes; i++)
        assert(ram[first_rx + (port % 2 ? -1 : 1) * i] == query[i]);
    check_standby_timer_after_crash();
    if (test_reply) {
        unsigned pos = (port / 2) * 60;
        for (unsigned n = 0; n < 11; n++)
            ram[(port % 2 ? 0xa03d : 0xa002) + pos + (port % 2 ? -1 : 1) * n] = (uint8_t)(0x91 + n);
        cpu.mLowerData[0x32 + port] = (uint8_t)(port % 2 ? 49 : 10);
    }
    irq(0x80, 0, 1);
    for (unsigned i = 0; i < 10; i++)
        irq(0x40, 0, 1);
    irq(0x10, 0, 1);
    assert(tx_count == 11);
    printf("port %u %s %02x input %u bytes at %04x, %s", port, set ? "SET" : "GET", op, rx_count,
           first_rx, test_reply ? "synthetic" : "observed");
    for (unsigned i = 0; i < tx_count; i++)
        printf(" %02x", tx[i]);
    puts("");
    for (unsigned i = 0; i < 11; i++)
        assert(tx[i] == (test_reply ? 0x91 + i : 0));
}
#include "replay_usb.h"
#include "replay_keys.h"

static unsigned select_region(const char *file, unsigned markers)
{
    load_cpu(file, 61888);
    cpu.mPC = 0xd849;
    ram[0x107] = ram[0x108] = 0xee;
    unsigned reads = 0;
    for (unsigned i = 0; i < 1000 && cpu.mPC != 0xd8dc; ++i) {
        switch (cpu.mPC) {
        case 0xd84b: /* Peripheral setup */
        case 0xd88c: /* Set read address */
        case 0xd893: /* Delay */
            skip_call();
            break;
        case 0xd8a6: {
            unsigned region = ram[0x94b];
            assert(region == reads && region < 2);
            ram[0x94c] = markers & (1U << region) ? 0xaa : 0;
            ++reads;
            skip_call();
            break;
        }
        default:
            step();
        }
    }
    assert(cpu.mPC == 0xd8dc);
    unsigned expected = markers == 2 ? 1 : 0;
    assert(ram[0x107] == expected && ram[0x108] == 1 - expected);
    assert(reads == (markers & 1 ? 1 : 2));
    return expected;
}

int main(int argc, char **argv)
{
    assert(argc == 9);
    setbuf(stdout, NULL);
    check_disk_status(argv[8]);
    check_keys(argv[1], argv[3], argv[4], argv[7]);
    file_sizes(argv[2]);
    puts("Stock package");
    check_usb(argv[2], argv[5]);
    puts("Candidate package");
    check_usb(argv[2], argv[6]);
    for (unsigned i = 0; i < 2; ++i) {
        uint32_t delta = i ? 0x800000 : 0x780000;
        for (unsigned attempt = 0; attempt < 2; ++attempt) {
            read_boot_shared(argv[1], delta, 2, 0);
            check_standby_start(argv[3], argv[4], 0xff, 0, 0x246000 + delta);
        }
        read_boot_shared(argv[1], delta, 2, 1);
        check_standby_start(argv[3], argv[4], 0xff, 0, UINT32_MAX);
        /* Marker bit 0 selects the first table, bit 1 the second. Model the
           states between marker changes without assuming a real write succeeded. */
        for (unsigned markers = 0; markers < 4; ++markers) {
            unsigned updater = select_region(argv[2], markers);
            unsigned boot = (markers & 2) != 0;
            assert((updater != boot) == (markers == 3));
            read_boot_shared(argv[1], delta, markers, 0);
            uint32_t target = 0x246000 + boot * delta;
            check_standby_start(argv[3], argv[4], 0xff, 0, target);
            check_standby_start(argv[3], argv[4], 0x60, 0, target);
            printf("Marker mask %u, updater selects %u, boot selects %u. No keypad read.\n",
                   markers, updater, boot);
        }
        printf("Alternate displacement 0x%06x. No fallback in two cold starts. Controls passed.\n",
               delta);
    }
    for (unsigned region = 0; region < 2; ++region) {
        printf("DDC replay on region %u\n", region);
        read_boot_shared(argv[1], 0x800000, 1 << region, 0);
        for (port = 0; port < 8; ++port) {
            for (unsigned j = 0; j < 4; ++j) {
                check_standby_start(argv[3], argv[4], 0xff, 0, 0x246000 + region * 0x800000);
                message(j == 1 ? 0x10 : 0xdd, j == 2, j == 3);
            }
        }
    }
    puts("PASS. No updater reply in the silent-main model. All seeded replies transmitted.");
    return 0;
}
