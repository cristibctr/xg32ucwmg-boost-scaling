/* Stock standby keyboard and command receiver in emu8051.
   replay_recovery.py independently checks the SPARC sender.
   The cold-start test in replay_standby.c enters through reset.
   These warm-wake tests enter at the two calls to the scanner. */
static uint8_t wake_records[2][60];
static unsigned key_reads[3];

static uint8_t observe_wake_inputs(struct em8051 *unused, uint16_t address)
{
    (void)unused;
    if (address == 0xf003)
        ++key_reads[0];
    if (address == 0xf3c9)
        ++key_reads[1];
    if (address == 0xf3ca)
        ++key_reads[2];
    return ram[address];
}

static void install_keys(const char *first, const char *second, unsigned variant)
{
    load_standby(first, second);
    memcpy(ram + 0x3000, boot_shared, sizeof boot_shared);
    cpu.xwrite = observe_usb_requests;
    unsigned clock = 100;
    /* The main processor posts 60 bytes as four messages. The standby
       receiver at 3F5E interprets the commands. Only the transport is omitted. */
    for (unsigned j = 0; j < 4; ++j) {
        unsigned n = (j == 3) ? 12 : 16;
        cpu.mSFR[REG_SP] = 0x90;
        cpu.mLowerData[1] = 0;
        cpu.mLowerData[2] = 0x81;
        cpu.mLowerData[3] = 1;
        put32(ram + 0x8100, (j << 24) | (n << 16) | 8);
        memset(ram + 0x8104, 0, 16);
        memcpy(ram + 0x8104, wake_records[variant] + 16 * j, n);
        cpu.mPC = 0x3f5e;
        unsigned returned = 0;
        for (int k = 0; k < 20000; k++) {
            int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
            cpu.mCodeMem = bank ? second_code : code;
            if (!bank && cpu.mSFR[REG_SP] == 0x90 && code[cpu.mPC] == 0x22) {
                returned = 1;
                break;
            }
            advance_standby(&clock);
        }
        assert(returned && memcmp(ram + 0xa671, wake_records[variant], j * 16 + n) == 0);
    }
    cpu.xread = observe_wake_inputs;
}

/* Model two released digital inputs and a prior key release. Feed the two
   analog inputs in channel order. The firmware chooses the scan order. */
static void prepare_scan(unsigned ch5, unsigned ch6, unsigned delay)
{
    memset(key_reads, 0, sizeof key_reads);
    memset(ram + 0xf230, 0, 3);
    ram[0xf003] = 3;
    ram[0xf3c9] = ch5;
    ram[0xf3ca] = ch6;
    ram[0xa6ad] = 1;
    ram[0xa66f] = ram[0xa670] = 0;
    cpu.mLowerData[0x57] = delay >> 8;
    cpu.mLowerData[0x58] = delay;
}

/* Other wake sources are inactive. Simulated UART output is skipped. */
static void wake_step(unsigned *clock)
{
    int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
    uint16_t p = cpu.mPC;
    assert(bank || p != 0x852f); /* No default USB coprocessor load. */
    if (bank && p == 0x579f) {
        cpu.mLowerData[7] = 0;
        cpu.op[0x22](&cpu);
    } else if (!bank && (p == 0x1cf8 || p == 0x1d78 || p == 0x1d83 || p == 0x1dbf || p == 0x1dcb)) {
        if (p == 0x1cf8)
            cpu.mLowerData[7] = 0xe;
        if (p == 0x1d78 || p == 0x1dcb)
            cpu.mSFR[REG_PSW] &= 0x7f;
        if (p == 0x1d83)
            cpu.mLowerData[7] = 0xff;
        if (p == 0x1dbf)
            cpu.mLowerData[7] = 0;
        skip_call();
    } else
        advance_standby(clock);
}

static unsigned one_scan(unsigned ch5, unsigned ch6)
{
    unsigned clock = 6000;
    prepare_scan(ch5, ch6, clock);
    cpu.mPC = 0x2589;
    for (unsigned i = 0; i < 20000; i++) {
        int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
        cpu.mCodeMem = bank ? second_code : code;
        if (!bank && cpu.mSFR[REG_SP] == 0x90 && code[cpu.mPC] == 0x22)
            return cpu.mLowerData[7];
        wake_step(&clock);
    }
    assert(0);
    return 0;
}

static void all_inputs(void)
{
    unsigned none = 0, only5 = 0, only6 = 0;
    for (unsigned a = 0; a < 256; a++) {
        for (unsigned b = 0; b < 256; b++) {
            unsigned r = one_scan(a, b);
            unsigned key = b <= 248 ? 0x36 : a <= 248 ? 0x35 : 0;
            assert(r == (key != 0));
            assert(key_reads[0] == 2 && key_reads[2] == 1 && key_reads[1] == (b > 248));
            assert(ram[0xf230] == r && ram[0xf231] == key);
            assert(ram[0xf232] == (key == 0x36 ? b : key == 0x35 ? a : 0));
            if (key == 0x36)
                ++only6;
            else if (key == 0x35)
                ++only5;
            else
                ++none;
        }
    }
    assert(none == 49 && only5 == 1743 && only6 == 63744);
    printf("65536 analog pairs. No key %u, channel 5 %u, channel 6 %u. Only one key reported.\n",
           none, only5, only6);
}

static void attempt_wake(const char *first, const char *second, unsigned state,
                         unsigned buttons, unsigned reply, uint32_t expected)
{
    /* The direct caller in the main program passes table selector zero. */
    install_keys(first, second, 0);
    unsigned clock = 6000, loops = 0, scans = 0, launches = 0, crashes = 0, posted = 0, beats = 0;
    prepare_scan(buttons & 1 ? 0x20 : 0xff, buttons & 2 ? 0xc0 : 0xff, clock);
    ram[0xa7a1] = state;
    cpu.mPC = state ? 0x1db3 : 0x1cec;
    for (unsigned i = 0; i < 2500000; ++i) {
        int bank = (cpu.mSFR[REG_P1] >> 7) & 1;
        cpu.mCodeMem = bank ? second_code : code;
        uint16_t p = cpu.mPC;
        if (!bank && p == 0x73fe)
            break;
        if (!bank && p == 0x1c84) {
            if (!buttons || ++loops == 3)
                break;
            clock += 12000; /* Exceed the standby timeout between visits. */
        }
        if (bank && p == 0x5074)
            ++scans;
        if (!bank && p == 0x96c9) {
            assert(cpu.mLowerData[7] == (state ? 2 : 4));
            ++posted;
        }
        if (!bank && p == 0x4a2e) {
            assert(be32(ram + 0xa4ca) == expected);
            ++launches;
        }
        if (!bank && p == 0x729c) {
            if (beats && reply) {
                ram[0xf20c] = ram[0xf204];
                ram[0xf248] = ram[0xf240];
            }
            ++beats;
        }
        if (!bank && p == 0x7379)
            ++crashes;
        wake_step(&clock);
    }
    assert(scans == 1 && launches == !!buttons && posted == !!buttons);
    assert(crashes == (buttons && !reply));
    assert(beats == (!buttons ? 0 : reply ? 3 : 2));
    assert(cpu.mPC == (crashes ? 0x73fe : 0x1c84));
}

static void check_keys(const char *boot, const char *first, const char *second, const char *packets)
{
    FILE *f = fopen(packets, "rb");
    assert(f && fread(wake_records, 1, sizeof wake_records, f) == sizeof wake_records);
    assert(fgetc(f) == EOF);
    fclose(f);
    unsigned cases = 0;
    for (unsigned region = 0; region < 2; region++) {
        read_boot_shared(boot, 0x800000, 1 << region, 0);
        uint32_t expected = 0x246000 + region * 0x800000;
        for (unsigned state = 0; state < 2; state++)
            for (unsigned keys = 0; keys < 4; keys++)
                for (unsigned reply = 0; reply < 2; reply++) {
                    attempt_wake(first, second, state, keys, reply, expected);
                    ++cases;
                }
        unsigned platforms[] = {0, 0x1a, 0x20, 0xff};
        for (unsigned j = 0; j < 4; j++)
            check_standby_start(first, second, 0x20c0, platforms[j], expected);
    }
    for (unsigned i = 0; i < 2; ++i) {
        install_keys(first, second, i);
        all_inputs();
    }
    printf("PASS. %u warm wake tests, 8 cold starts with both buttons. No USB request.\n", cases);
}
