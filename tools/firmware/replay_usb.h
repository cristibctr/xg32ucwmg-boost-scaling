/* 8051 USB-stick path in the same emulator as replay_standby.c.
   All sectors, status flags, flash reads and ROM responses are synthetic. */
#define MAXFILE 0x360000
static uint8_t input[MAXFILE], staged[MAXFILE];
static unsigned length, blocks, writes;
/* Representative part ID from the loader's 16 MiB table. No chip probe. */
static const uint8_t id[3] = {0x20, 0x40, 0x18};
static void skip_call(void)
{
    assert(code[cpu.mPC] == 0x12);
    cpu.mPC += 3;
}
static void io_block(void)
{
    unsigned unit = be32(cpu.mLowerData + 4), addr = 32 * unit;
    unsigned buf = (cpu.mLowerData[2] << 8) | cpu.mLowerData[1];
    assert(buf <= sizeof ram - 32);
    assert(unit < length / 32 && cpu.mLowerData[0xf] == 1 && cpu.mLowerData[3] == 1);
    ++blocks;
    if (cpu.mPC == 0xba8a)
        ++writes;
    for (unsigned i = 0; i < 32; i++) {
        unsigned off = cpu.mLowerData[0x10] ? i : (i ^ 3);
        if (cpu.mPC == 0xb344)
            ram[buf + off] = staged[addr + i];
        else
            staged[addr + i] = ram[buf + off];
    }
    cpu.op[0x22](&cpu);
}

/* Stop at the end of the cluster loop. Do not infer update acceptance from transfer size. */
static unsigned check_layout(const char *file, unsigned spc, unsigned stride)
{
    unsigned fat = 0x1000, data = 0x8000, first = 7;
    unsigned span = spc * 512;
    load_cpu(file, 61888);
    memset(staged, 0xff, length);
    put32(ram + 0x44b, length);
    put32(ram + 0x728, first);
    put32(ram + 0x447, 0);
    put32(ram + 0x49a, fat);
    put32(ram + 0x747, data);
    ram[0x76c] = 2;
    ram[0x76d] = 0;
    ram[0x51e] = 0;
    ram[0x51f] = spc;
    cpu.mPC = 0x3e68;
    cpu.mSFR[REG_SP] = 0x60;
    unsigned nrclus = (length + spc * 512 - 1) / (spc * 512);
    static unsigned order[10000];
    assert(nrclus < 10000);
    /* In layouts 1 and 2, the last run consists of a single cluster. */
    for (unsigned t = 0; t < nrclus; t++) {
        unsigned jump = 0;
        switch (stride) {
        case 0:
            break;
        case 1:
            jump = t * 2;
            break;
        case 2:
            jump = (t >= nrclus - 1) * 23;
            break;
        case 3:
            jump = (t >= nrclus - 2) * 23;
            break;
        case 4:
            jump = (t >= nrclus / 2) * 45;
            break;
        case 5:
            jump = (t >= 1) * 51;
            break;
        case 6:
            jump = (t / 11) * 5;
            break;
        }
        order[t] = first + t + jump;
    }
    static unsigned table[32768];
    for (unsigned j = 0; j < 32768; j++)
        table[j] = 0x0fffffff;
    for (unsigned q = 0; q < nrclus - 1; q++) {
        assert(order[q] < 32768);
        table[order[q]] = order[q + 1];
    }
    unsigned fatreads = 0, transfers = 0, seen = 0;
    for (unsigned n = 0; n < 60000000; n++) {
        if (cpu.mPC == 0x467d)
            break;
        /* Serve FAT sectors and check each requested data sector in order. */
        if (cpu.mPC == 0xd5f2) {
            unsigned block = be32(cpu.mLowerData + 4),
                     buf = (cpu.mLowerData[2] << 8) | cpu.mLowerData[1];
            assert(be32(ram + 0x980) == 512);
            assert(buf == 0x528 && block >= fat && block < fat + 256);
            for (unsigned k = 0; k < 128; k++) {
                unsigned index = (block - fat) * 128 + k;
                unsigned next = table[index];
                for (unsigned j = 0; j < 4; j++)
                    ram[buf + 4 * k + j] = next >> (8 * j);
            }
            fatreads++;
            cpu.op[0x22](&cpu);
        } else if (cpu.mPC == 0xe18a) {
            unsigned block = be32(cpu.mLowerData + 4), sz = be32(ram + 0x97a),
                     off = be32(ram + 0x97e);
            assert(seen / span < nrclus && sz && sz <= 16384 && !(sz % 512) && seen == off);
            for (unsigned k = 0; k < sz / 512; k++) {
                unsigned p = seen + k * 512;
                assert((p / span) < nrclus);
                unsigned lba = data + (order[p / span] - 2) * spc + (p % span) / 512;
                assert(lba == block + k);
            }
            if (seen < length)
                memcpy(staged + off, input + seen, sz > length - seen ? length - seen : sz);
            seen += sz;
            transfers++;
            cpu.op[0x22](&cpu);
        } else
            step();
    }
    assert(cpu.mPC == 0x467d);
    assert(fatreads && transfers);
    unsigned isolated = order[nrclus - 1] != order[nrclus - 2] + 1;
    assert(seen == (nrclus - isolated) * span);
    assert(memcmp(staged, input, seen < length ? seen : length) == 0);
    return seen < length ? length - seen : 0;
}

/* Execute the stock marker writer with emulated bus acknowledgments. Check
   the complete data span without sending or storing a device transaction. */
static void check_markers(unsigned current, unsigned nack_mask)
{
    assert(cpu.mPC == 0x6200);
    assert(ram[0x107] == current && ram[0x108] == 1 - current && ram[0x943] == 0x97);
    unsigned calls = 0, bytes = 0, results = 0;
    for (unsigned i = 0; i < 1000000 && cpu.mPC != 0x6209; ++i) {
        switch (cpu.mPC) {
        case 0xd717:
        case 0xd778: {
            unsigned region = calls ? current : 1 - current;
            unsigned address = (ram[0x94a] << 8) | ram[0x94b];
            assert(address == 0x6000 + region * 4096 + 3584);
            assert(calls == results && calls < 2);
            ++calls;
            bytes = 0;
            step();
            break;
        }
        case 0xb154: /* Marker writer's final 16 data bytes */
        case 0xb186: /* First 496 data bytes */
            assert(bytes == ((unsigned)ram[0x966] << 8 | ram[0x967]));
            assert(bytes < 512);
            assert(cpu.mLowerData[7] == (bytes == 511 ? (calls == 1 ? 0xaa : 0) : 0xff));
            ++bytes;
            step();
            break;
        case 0xdcf9: /* Peripheral acknowledgment sampled by the stock sender */
            assert(calls >= 1 && calls <= 2);
            if (nack_mask & (1U << (calls - 1))) cpu.mSFR[REG_P1] |= 0x40;
            else cpu.mSFR[REG_P1] &= ~0x40;
            step();
            break;
        case 0xd71a:
        case 0xd77b:
            assert(bytes == 512 && results < 2);
            assert(cpu.mLowerData[7] == ((nack_mask >> results) & 1));
            ++results;
            step();
            break;
        case 0xd71e:
        case 0xd77f:
            skip_call();
            break;
        case 0xf0be:
            cpu.op[0x22](&cpu); /* Skip the clock delay */
            break;
        default:
            step();
        }
    }
    assert(cpu.mPC == 0x6209 && calls == 2 && results == 2 && ram[0x943] == 0x99);
}


/* Feed each possible fixed status byte into the USB response loop. The
   flash engine is absent. This tests handling of a reply, not how it arises. */
static void response_paths(unsigned current)
{
    struct em8051 state = cpu;
    static uint8_t prior_ram[65536], prior_upper[128];
    memcpy(prior_ram, ram, sizeof ram);
    memcpy(prior_upper, upper, sizeof upper);
    unsigned pending = 0, error = 0, done = 0;
    for (unsigned status = 0; status < 256; ++status) {
        cpu = state;
        memcpy(ram, prior_ram, sizeof ram);
        memcpy(upper, prior_upper, sizeof upper);
        ram[0xf19a] = status;
        unsigned polls = 0;
        for (unsigned i = 0; i < 500; ++i) {
            if (cpu.mPC == 0x6200 || cpu.mPC == 0x63c8) break;
            if (cpu.mPC == 0x6191 && ++polls == 4) break;
            if (cpu.mPC == 0x61f2) {
                cpu.mLowerData[7] = 0;
                skip_call();
            } else step();
        }
        unsigned low = status & 7;
        if ((status & 0x8f) == 0x8f) {
            assert(cpu.mPC == 0x6200 && polls == 1 && ram[0x943] == 0x97);
            if (status == 0x8f) {
                struct em8051 accepted = cpu;
                for (unsigned mask = 0; mask < 4; ++mask) {
                    cpu = accepted;
                    memcpy(ram, prior_ram, sizeof ram);
                    memcpy(upper, prior_upper, sizeof upper);
                    ram[0xf19a] = status;
                    check_markers(current, mask);
                }
            }
            ++done;
        } else if (low >= 1 && low <= 4) {
            assert(cpu.mPC == 0x63c8 && polls == 2 && ram[0x943] == 0xc0 + low);
            ++error;
        } else {
            assert(cpu.mPC == 0x6191 && polls == 4 && ram[0x943] == 0x97);
            ++pending;
        }
    }
    assert(done == 8 && error == 128 && pending == 120);
    printf("Status replies %u commit, %u errors, %u pending. "
           "All four marker replies set completion.\n",
           done, error, pending);
}

static void check_staging(const char *file, unsigned current)
{
    load_cpu(file, 61888);
    memcpy(staged, input, length);
    blocks = writes = 0;
    unsigned nr = input[10], base = 32, regs[16];
    assert(nr == 15 || nr == 16);
    for (unsigned i = 0; i < nr; i++) {
        assert(base + 32 < length);
        regs[i] = base;
        base += 32 + be32(input + base + 4);
    }
    assert(base <= length && be32(input + regs[nr - 1]) == 0x6000);
    cpu.mSFR[REG_SP] = 0x62;
    cpu.mLowerData[0x61] = 0x80;
    cpu.mLowerData[0x62] = 0x60;
    cpu.mPC = 0xa6f3;

    for (unsigned n = 0; n < 100000; n++) {
        if (cpu.mPC == 0x63c8)
            break;
        if (cpu.mPC == 0xb344)
            io_block();
        else if (cpu.mPC == 0x6de6)
            cpu.op[0x22](&cpu);
        else
            step();
    }
    assert(cpu.mPC == 0x63c8 && ram[0x943] == 0x97 && ram[0x101] == nr);
    for (unsigned i = 0; i < nr; i++)
        assert(be32(ram + 0x325 + i * 8) * 32 == regs[i]);
    assert(be32(ram + 0x102) == 0x6000 && ram[0x106] == 192);
    cpu.mPC = 0x6187;
    cpu.mSFR[REG_SP] = 0x60;
    unsigned launch = 0, staging = 0, reads = 0, ident = 0;
    for (unsigned n = 0; n < 2500000; n++) {
        if (cpu.mPC == 0x6191 || cpu.mPC == 0x63c8)
            break;
        switch (cpu.mPC) {
        /* Mock SPI identification and the two active region markers. */
        case 0x1f:
            memcpy(ram + 0x951, id, sizeof id);
            cpu.mLowerData[7] = 0;
            skip_call();
            break;
        case 0x7f:
        case 0x82:
            skip_call();
            break;
        case 0x9c:
            assert(ram[0x94b] < 3);
            cpu.mLowerData[7] = id[ram[0x94b]];
            skip_call();
            break;
        case 0xe670:
            ident++;
            step();
            break;
        case 0xd84b:
        case 0xd88c:
        case 0xd893:
            skip_call();
            break;
        case 0xd8a6:
            assert(ram[0x94b] == reads && reads < 2);
            ram[0x94c] = (current == reads++) ? 0xaa : 0;
            skip_call();
            break;
        case 0x5200:
            staging++;
            step();
            break;
        case 0x6de6:
            cpu.op[0x22](&cpu);
            break;
        case 0xb344:
        case 0xba8a:
            io_block();
            break;
        case 0xe10a: {
            unsigned off = cpu.mLowerData[7], dest = (cpu.mLowerData[2] << 8) | cpu.mLowerData[1];
            assert(off == 104 || off == 112);
            memcpy(ram + dest, input + regs[nr - 1] + 32 + off, 8);
            cpu.op[0x22](&cpu);
            break;
        }
        /* Model a successful handoff request. The ISP ROM is unavailable. */
        case 0xaaef:
        case 0xab9f:
        case 0xaba8:
        case 0xabad:
        case 0xabc2:
            cpu.mLowerData[7] = 0;
            skip_call();
            break;
        case 0xca56:
            assert(cpu.mLowerData[5] == 10);
            launch++;
            cpu.mLowerData[7] = 0;
            skip_call();
            break;
        default:
            step();
        }
    }

    assert(cpu.mPC == 0x6191 && launch == 1 && staging == 1 && ident == 1 && reads == 1 + current);
    assert(ram[0x107] == current && ram[0x108] == 1 - current && ram[0x317] == 0x40);
    assert(!ram[0x92b] && !be32(ram + 0x773) && writes && blocks > writes);
    /* Reconstruct the expected staging buffer. Nothing is written to a real chip. */
    unsigned delta = current ? 0 : 0x800000;
    uint32_t actual = 0, header = 0;
    for (unsigned i = 0; i < nr; i++) {
        uint8_t *p = staged + regs[i], *original = input + regs[i];
        unsigned last = i == nr - 1, bytes = be32(original + 4);
        uint32_t shift = last ? (delta ? 0x1000 : 0) : (i ? delta : 0);
        assert(be32(p) == be32(original) + shift);
        /* The loader rewrites the per-record policy byte. The
       second Leon2M record in MCM105 shifts the remaining entries. */
        static const uint8_t policy[] = {0,    0x40, 0x40, 4,    4,    4,    0x40, 0x20,
                                         0x40, 0x40, 0x40, 0x40, 0x20, 0x20, 4};
        assert(p[12] == policy[i - (nr == 16 && i >= 6)]);
        assert(memcmp(p + 4, original + 4, 8) == 0 && memcmp(p + 13, original + 13, 19) == 0);
        assert(be32(p) + bytes <= 0xdf8000);
        p += 32;
        original += 32;
        if (last) {
            assert(bytes == 192);
            for (unsigned k = 0; k < 13; k++) {
                assert(be32(p + 8 * k) == be32(original + 8 * k) + delta);
                assert(be32(p + 8 * k + 4) == be32(original + 8 * k + 4));
            }
            assert(memcmp(p + 104, original + 104, 88) == 0);
        } else
            assert(memcmp(p, original, bytes) == 0);
        uint32_t total = 0;
        for (unsigned j = 0; j < bytes; j++)
            total += p[j];
        actual = total & 65535;
        header = be32(staged + regs[i] + 8);
        assert(actual == ((header + (last && delta ? 13 * 0x80 : 0)) & 65535));
    }
    printf("Region %u to %u. Table sum in header %04x, after staging %04x. ROM execution omitted.\n",
           current, 1 - current, header, actual);
    response_paths(current);
}

static void check_usb(const char *file, const char *package)
{
    FILE *f = fopen(package, "rb");
    assert(f);
    length = (unsigned)fread(input, 1, MAXFILE, f);
    assert(length && length < MAXFILE && !(length % 32) && fgetc(f) == EOF);
    fclose(f);

    unsigned incomplete = 0;
    for (unsigned spc = 1; spc <= 64; spc *= 2) {
        for (unsigned stride = 0; stride <= 6; stride++) {
            unsigned missing = check_layout(file, spc, stride);
            if (missing)
                incomplete++;
            if (stride == 0)
                assert(!missing);
            if (stride == 2)
                printf(
                    "File %06x. %u sectors per cluster. Isolated final cluster skipped %u bytes.\n",
                    length, spc, missing);
        }
    }
    printf("49 file layouts. %u incomplete. Contiguous transfers complete.\n", incomplete);
    for (unsigned current = 0; current < 2; current++)
        check_staging(file, current);
}

/* This USB device program is embedded in the main image. It is separate
   from the flash-drive host. Run only the finish flag and status publisher. */
static void disk_steps(uint16_t start, uint16_t end)
{
    cpu.mPC = start;
    for (unsigned i = 0; cpu.mPC != end && i < 500; ++i)
        step();
    assert(cpu.mPC == end && cpu.mSFR[REG_SP] == 0x60);
}

static void check_disk_status(const char *file)
{
    load_cpu(file, 0x93f0);
    cpu.mSFR[REG_SP] = 0x60;
    const unsigned status[] = {0x81, 0xd1, 0xd0, 0xd1};
    for (unsigned port = 0; port < 2; ++port) {
        for (unsigned busy = 0; busy < 2; ++busy) {
            for (unsigned flags = 0; flags < 4; ++flags) {
                ram[0xccb + port] = busy ? 0x97 : 0;
                ram[0xf190 + 2 * port] = 0;
                ram[0x56e + port] = flags;
                if (flags == 2) {
                    ram[0x56e + port] = 0;
                    ram[0x10a] = port;
                    disk_steps(0x4d16, 0x4d27);
                    assert(ram[0x56e + port] == 2);
                }
                disk_steps(port ? 0x6ce6 : 0x6ca0, port ? 0x6d1b : 0x6cd4);
                assert(ram[0xf190 + 2 * port] == (busy ? 0x97 : status[flags]));
            }
        }
    }
    puts("PASS. 16 USB device status cases, including transfer finish on both ports.");
}
