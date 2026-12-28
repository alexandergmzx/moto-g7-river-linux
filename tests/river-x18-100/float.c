/* SPDX-License-Identifier: MIT */
/*
 * The choice of the charging voltage (river_float_mv) in the complete driver, on the simulated
 * charger of tests/river-charger/hw-deadman/. One scenario per process.
 */
static int design_now = 4400000;	/* the battery description's maximum, uV */
#define KSTUB_DESIGN_UV design_now
#include "driver_pause_only.c"		/* driver_pause.c with its main renamed, by test_float.py */

#define FV regs[0x070]
static int chosen = 0x3c, highest;	/* highest: of everything ever written to the voltage register */
static void watch(u16 addr, u8 old, u8 val)
{
	if (addr != 0x1070) {
		rules_write(addr, old, val);
		return;
	}
	assert(val == 0x3c || val == chosen);
	assert(!(regs[0x042] & 1));		/* never changed during a charge */
	if (val > highest)
		highest = val;
}

/* Programs SEL, charges with it, stops at LIMIT, and puts 4.20 V back. */
static void charges(unsigned int mv, int sel, int limit)
{
	river_float_mv = mv;
	chosen = sel;
	gauge_uv = 4100000;
	start();
	assert(FV == sel && highest <= sel && enables == 1);
	gauge_uv = limit;
	advance(6000);
	confirm("1");
	assert(rc == 1 && !STOPPED());
	gauge_uv = limit + 1;
	advance(6000);
	assert(STOPPED() && OFF());
	unload();
	assert(FV == 0x3c && !(regs[0x042] & 1));
}

static void refused(unsigned int mv)
{
	river_float_mv = mv;
	assert(load() == -EINVAL);
	assert(FV == 0x3c && highest == 0 && !enables && !(regs[0x042] & 1));
}

/* River's hand-over values, as the driver logs them */
static void baseline(void)
{
	static const u8 b[] = { 0x08, 0x02, 0, 0, 0x8f, 0, 0xc8, 0x3c, 0x14, 0x0a };

	river_baseline_n = ARRAY_SIZE(smb5_pmi632_init_seq) + ARRAY_SIZE(smb_local_extra_regs);
	memcpy(river_baseline, b, sizeof(b));
}
/* What a hard end in a 4.37 V charge leaves behind */
static void left_behind(void)
{
	regs[0x070] = 0x4d;
	for (size_t i = 0; i < ARRAY_SIZE(smb5_pmi632_init_seq); i++) {
		int a = smb5_pmi632_init_seq[i].addr;

		regs[a] = (regs[a] & ~smb5_pmi632_init_seq[i].mask) | smb5_pmi632_init_seq[i].val;
	}
}

int main(int argc, char **argv)
{
	int n = atoi(argv[1]);

	assert(argc == 3);
	deadman = river_hw_deadman = argv[2][0] == '1';
	river_arm = true;
	regs[0x007] = 0x08; regs[0x051] = 0x2d; regs[0x061] = 0x14; regs[0x070] = 0x3c;
	regs[0x107] = 0x0a; regs[0x307] = 0x01; regs[0x308] = 0x01; regs[0x362] = 0x08;
	regs[0x370] = 0x0a; regs[0x380] = 0xc8; regs[0x611] = 0xff; regs[0x612] = 0xff;
	regs[0x613] = 0xdc; regs[0x653] = 0x8f;
	on_write = watch;
	on_read = rules_read;
	switch (n) {
	case 0: charges(0, 0x3c, 4250000); break;
	case 1: charges(4200, 0x3c, 4250000); break;
	case 2: charges(4370, 0x4d, 4400000); break;
	case 3: refused(4400); break;
	case 4: refused(4350); break;
	case 5: refused(4199); break;
	case 6: refused(4330000); break;
	case 7: refused(8589934); break;	/* overflows 32 bits as uV */
	case 8:					/* left from a hard end: gone after an orderly stop */
		regs[0x070] = 0x4d; highest = 0;
		charges(0, 0x3c, 4250000); break;
	case 9:
		regs[0x070] = 0x4d; highest = 0;
		charges(4370, 0x4d, 4400000); break;
	case 10:				/* somebody else changes it during the charge */
		river_float_mv = 4370; chosen = 0x4d; start(); regs[0x070] = 0x4e; advance(6000);
		assert(STOPPED() && OFF()); unload(); assert(FV == 0x3c); break;
	case 11:				/* held by the chip, then on again, still 4.37 V */
		river_float_mv = 4370; chosen = 0x4d; held(0x46, false); assert(FV == 0x3c && highest == 0x4d); break;
	case 12: baseline(); charges(4370, 0x4d, 4400000); break;
	case 13: left_behind(); baseline(); charges(4370, 0x4d, 4400000); break;
	case 14:				/* the raised value as a baseline: refused, nothing written */
		baseline(); river_baseline[7] = 0x4d; refused(4370); break;
	case 15:				/* leftovers and no baseline: refused, nothing written */
		left_behind(); river_float_mv = 4370;
		assert(load() == -EUCLEAN && !highest && FV == 0x4d && !enables); break;
	case 16:				/* an orderly shutdown */
		river_float_mv = 4370; chosen = 0x4d; start(); smb_shutdown(&pdev);
		assert(OFF() && FV == 0x3c); break;
	case 17:				/* a panic only switches off: 1070 has to be read afterwards */
		river_float_mv = 4370; chosen = 0x4d; start();
		panic_notifier_list->notifier_call(panic_notifier_list, 0, NULL);
		assert(!(regs[0x042] & 1)); break;
	case 18:				/* nobody confirms */
		river_float_mv = 4370; chosen = 0x4d; start(); advance(30000);
		assert(STOPPED() && OFF()); unload(); assert(FV == 0x3c); break;
	case 19:				/* another battery node than in the pre-check */
		battery.constant_charge_voltage_max_uv = 4300000; refused(4370); break;
	case 20: charges(4330, 0x49, 4380000); break;	/* the setting of the 92 % charge, as before */
	case 21: refused(4380); break;
	case 22:				/* a battery made for less */
		design_now = 4399000; refused(4370); break;
	default: return 3;
	}
	return 0;
}
