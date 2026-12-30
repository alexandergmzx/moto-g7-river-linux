/* SPDX-License-Identifier: MIT */
/*
 * The current steps (river_current) in the complete driver, on the simulated charger of
 * tests/river-charger/hw-deadman/. River's battery node: 300 mA. One scenario per process.
 */
#define KSTUB_FCC_UA 300000
#include "driver_pause_only.c"		/* driver_pause.c with its main renamed, by test_step.py */

#define FCC regs[0x061]
#define ICL regs[0x370]
#define EFF regs[0x107]
#define SNK regs[0x506]
#define DIE regs[0x607]
#define ENABLED (regs[0x042] & 1)
#define BASE() (FCC == 0x06 && ICL == 0x0a)

static bool in_store, eff_lags;
static bool crossed;		/* a lock-free stop ran inside a step: what counts is how it ends */
static u8 most_fcc, most_icl;

/* What may never happen, at any write, whatever goes wrong */
static void watch(u16 addr, u8 old, u8 val)
{
	if (addr == 0x1061) {
		assert(val <= 0x3c && val <= ICL);	/* never more into the battery than comes in */
		if (val > old)
			assert(crossed || (in_store && ENABLED));
		if (val > most_fcc)
			most_fcc = val;
		return;
	}
	if (addr == 0x1370) {
		assert(val <= 0x3c);
		if (val > old)
			assert(crossed || (in_store && ENABLED));
		if (val > most_icl)
			most_icl = val;
		if (!eff_lags)
			EFF = val;
		return;
	}
	if (addr == 0x1070 && river_float_mv == 4330 && val == 0x49)
		return;
	if (addr == 0x1042 && (val & 1))
		assert(BASE());				/* every charge begins low */
	rules_write(addr, old, val);
}

static int step(const char *v)
{
	struct device_attribute a = { 0 };

	in_store = true;
	rc = (int)river_current_store(&pdev.dev, &a, v, strlen(v));
	in_store = false;
	return rc < 0 ? rc : rc == (int)strlen(v) ? 0 : 1;
}
static bool shows(const char *s)
{
	struct device_attribute a = { 0 };

	river_current_show(&pdev.dev, &a, state);
	return strstr(state, s);
}
/* MS of charging, confirmed as the controller does */
static void run(int ms)
{
	for (; ms > 0; ms -= 5000) {
		advance(ms < 5000 ? ms : 5000);
		confirm("1");
		assert(rc == 1);
	}
}
static const char *const steps[] = { "500\n", "1000\n", "1500\n", "2000\n", "3000\n" };
static const u8 fccs[] = { 0x0a, 0x14, 0x1e, 0x28, 0x3c }, icls[] = { 0x0e, 0x18, 0x22, 0x2c, 0x3c };
/* Charging at the first N steps */
static void climb(int n)
{
	start();
	assert(BASE() && ENABLED);
	for (int i = 0; i < n; i++) {
		if (i)
			run(10000);
		assert(!step(steps[i]));
		assert(FCC == fccs[i] && ICL == icls[i]);
	}
	run(6000);
	assert(ENABLED && !smb_local_is_latched(chip()));
}
static void stopped(void)
{
	assert(STOPPED() && OFF() && BASE());
	assert(step("500") == -EPERM);
	unload();
	assert(BASE() && !ENABLED);
}
static void low_and_on(void)
{
	advance(5100);
	assert(ENABLED && BASE() && shows("step=0") && !STOPPED());
	assert(step("500") == -ENODEV);
	run(10000);
	unload();
}
/* The cable goes right after the check has looked at the input, or the second write of a step */
static bool goes;
static void pull(u16 addr, u8 val, bool ok)
{
	rules_read(addr, val, ok);
	if (goes && addr == 0x1070) {
		goes = false;
		usb_present = 0;
	}
}
static void backstop_between(u16 addr, u8 old, u8 val)
{
	watch(addr, old, val);
	if (goes && addr == 0x1061) {
		goes = false;
		crossed = true;
		smb_local_clear_nolock(chip());
	}
}
static void plug(void) { irqs[1].fn(1, irqs[1].data); }

static void refused(unsigned int max, bool dm)
{
	river_current_max_ma = max;
	deadman = river_hw_deadman = dm;
	assert(load() == -EINVAL && !enables && !most_fcc && !most_icl && BASE());
}

/* One bus error, at access N of a step up or down: low and off, or as asked */
static void faulty_step(const char *to, int before, bool lands)
{
	for (int n = 1; n < 60; n++) {
		int s;

		climb(before);
		run(10000);
		fail_lands = lands;
		fail_from = fail_to = accesses + n;
		s = step(to);
		if (accesses < fail_to) {		/* past the last access */
			fail_from = 0;
			assert(!s && n > 10);
			unload();
			return;
		}
		fail_from = 0;
		advance(6000);
		if (ENABLED) {				/* refused, nothing raised */
			assert(!STOPPED());
			assert(chip()->local_fcc_sel == FCC && chip()->local_icl_ua / 50000 == ICL);
		} else {
			assert(OFF() && BASE());
		}
		unload();
		assert(BASE() && !ENABLED);
		atomic_set(&smb_local_tripped, 0);
		nworks = ntimers = 0;
	}
	assert(!"never got past the last access");
}

int main(int argc, char **argv)
{
	static const struct { u8 apsd, type, snk, opt, in; int want; } sources[] = {
		{ 1, 0x08, 0x02, 0x08, 0x10, 0 },	/* DCP, 3 A */
		{ 1, 0x02, 0x02, 0x08, 0x10, 0 },	/* OCP, 3 A: the MC-681N */
		{ 1, 0x02, 0x22, 0x08, 0x10, 0 },	/* more bits beside the offer */
		{ 1, 0x01, 0x02, 0x08, 0x10, -ENODEV },	/* a PC with a 3 A port */
		{ 1, 0x04, 0x02, 0x08, 0x10, -ENODEV },	/* CDP */
		{ 1, 0x10, 0x02, 0x08, 0x10, -ENODEV },	/* float */
		{ 1, 0x00, 0x02, 0x08, 0x10, -ENODEV },
		{ 0, 0x08, 0x02, 0x08, 0x10, -ENODEV },	/* detection not done */
		{ 1, 0x08, 0x04, 0x08, 0x10, -ENODEV },	/* 1.5 A */
		{ 1, 0x02, 0x08, 0x08, 0x10, -ENODEV },	/* default current */
		{ 1, 0x08, 0x00, 0x08, 0x10, -ENODEV },
		{ 1, 0x08, 0x02, 0x0c, 0x10, -EIO },	/* Quick Charge on */
		{ 1, 0x08, 0x02, 0x08, 0x18, -EIO },	/* overvoltage */
	};
	int n = atoi(argv[1]);

	assert(argc == 3);
	deadman = river_hw_deadman = argv[2][0] == '1';
	river_arm = true;
	river_current_max_ma = 3000;
	battery.constant_charge_current_max_ua = 300000;
	regs[0x007] = 0x08; regs[0x051] = 0x2d; FCC = 0x06; regs[0x070] = 0x3c;
	EFF = 0x0a; regs[0x307] = 0x01; regs[0x308] = 0x02; regs[0x310] = 0x10; regs[0x362] = 0x08;
	ICL = 0x0a; regs[0x380] = 0xc8; SNK = 0x02; regs[0x611] = 0xff; regs[0x612] = 0xff;
	regs[0x613] = 0xdc; regs[0x653] = 0x8f; regs[0x670] = 0x03; regs[0x282] = 0xc5;
	source_goes = true;
	on_write = watch;
	on_read = rules_read;
	quiet = true;
	if (!deadman && n)
		return 0;		/* the steps need the dead-man: scenario 16 */
	switch (n) {
	case 0:				/* not asked for: as before, at any charger */
		river_current_max_ma = 0;
		start(); run(20000);
		assert(step("500") == -EPERM && step("0") == -EPERM && BASE() && ENABLED);
		assert(shows("step=0 max=0 fcc=06 icl_set=0a icl=0a"));
		assert(most_fcc <= 0x06 && most_icl <= 0x0a);
		unload(); break;
	case 1:				/* all the way up, and down again */
		climb(5);
		assert(shows("step=3000 max=3000 fcc=3c icl_set=3c icl=3c"));
		run(60000);
		assert(!step("3000") && !step("1000") && FCC == 0x14 && ICL == 0x18);
		run(5000);
		assert(!step("0") && BASE() && ENABLED);
		run(20000);
		assert(enables == 1);
		unload(); assert(BASE() && OFF()); break;
	case 2:				/* values and pace */
		river_current_max_ma = 1000;
		start();
		assert(step("1000") == -EINVAL && step("700") == -EINVAL && step("") == -EINVAL);
		assert(step("-500") == -EINVAL && step("500 mA") == -EINVAL && BASE());
		assert(!step("500"));
		assert(step("1000") == -EAGAIN && FCC == 0x0a);
		run(5000);
		assert(step("1000") == -EAGAIN && FCC == 0x0a);
		run(5000);
		assert(!step("1000"));
		run(20000);
		assert(step("1500") == -EINVAL && step("700") == -EINVAL && FCC == 0x14 && ENABLED);
		unload(); break;
	case 3:				/* only during a charge */
		load();
		advance(2000);
		assert(step("500") == -ENOTCONN && step("0") == -ENOTCONN);
		confirm("1"); assert(!step("500"));
		confirm("0"); assert(OFF() && BASE() && step("500") == -ENOTCONN);
		confirm("1"); assert(ENABLED && BASE() && enables == 2);
		run(5000);
		assert(BASE());
		unload(); break;
	case 4:				/* which source */
		start();
		for (size_t i = 0; i < ARRAY_SIZE(sources); i++) {
			run(10000);
			regs[0x307] = sources[i].apsd; regs[0x308] = sources[i].type; SNK = sources[i].snk;
			regs[0x362] = sources[i].opt; regs[0x310] = sources[i].in;
			assert(step("500") == sources[i].want);
			assert(sources[i].want ? BASE() : FCC == 0x0a);
			assert(ENABLED);
			regs[0x307] = 1; regs[0x308] = 2; SNK = 2; regs[0x362] = 8; regs[0x310] = 0x10;
			assert(!step("0") && BASE());
		}
		unload(); break;
	case 5: climb(3); SNK = 0x04; low_and_on(); break;		/* another source: low, as without steps */
	case 6: climb(3); regs[0x308] = 0x01; low_and_on(); break;
	case 7: climb(3); regs[0x310] = 0x18; advance(6000); stopped(); break;
	case 8: climb(5); DIE = 0x03; run(10000); DIE = 0x04; advance(6000); stopped(); break;
	case 9: climb(1); DIE = 0x08; advance(6000); stopped(); break;
	case 10:			/* more into the battery than asked for */
		climb(2);
		gauge_ua = 1200000; run(10000);
		gauge_ua = 1200001; advance(6000); stopped(); break;
	case 11:			/* right after a step down the old current is no fault */
		climb(4);
		gauge_ua = 2000000; eff_lags = true;
		assert(!step("500") && FCC == 0x0a && EFF == 0x2c);
		confirm("1"); assert(rc == 1);
		advance(4000); confirm("1"); assert(rc == 1 && ENABLED);
		gauge_ua = 480000;
		advance(6000); stopped(); break;		/* but the effective limit stays high */
	case 12:			/* the same by the gauge alone */
		climb(4);
		gauge_ua = 2000000;
		assert(!step("500")); confirm("1"); assert(rc == 1);
		advance(11000); stopped(); break;
	case 13:			/* cold */
		start();
		gauge_decic = 149; assert(step("500") == -ERANGE && BASE() && ENABLED);
		gauge_decic = 150; assert(!step("500")); run(10000);
		gauge_decic = 149; advance(6000); stopped(); break;
	case 14:			/* 4.25 V: down to 2 A by itself, and not up again */
		river_float_mv = 4330;
		load(); advance(2000); confirm("1");
		for (int i = 0; i < 5; i++) {
			assert(!step(steps[i]));
			run(10000);
		}
		gauge_uv = 4250000; run(10000); assert(FCC == 0x3c);
		gauge_uv = 4250001; advance(5000);
		assert(ENABLED && FCC == 0x28 && ICL == 0x2c && shows("step=2000"));
		run(20000);
		assert(step("3000") == -ERANGE && FCC == 0x28 && ENABLED);
		unload(); assert(BASE() && regs[0x070] == 0x3c); break;
	case 15:			/* the cable: low at once, before the next charger is known */
		climb(5);
		plug();
		assert(BASE() && ENABLED && shows("step=0"));
		regs[0x308] = 0x01;
		run(20000);
		assert(BASE() && step("500") == -ENODEV);
		unload(); break;
	case 16:
		refused(3000, false); refused(700, true); refused(3001, true); refused(4000, true); refused(3, true); break;
	case 17:			/* cable out */
		climb(5); cable(0); plug(); advance(6000);
		assert(OFF() && BASE() && !STOPPED());
		cable(1); plug(); advance(6000);
		confirm("1"); assert(ENABLED && BASE()); unload(); break;
	case 18:			/* nobody confirms; a step is no confirmation */
		climb(2); advance(9000);
		assert(!step("500")); advance(12000); stopped(); break;
	case 19:			/* too late for a step */
		climb(2); works_dead = true; advance(21000);
		assert(step("1500") == -ETIMEDOUT); works_dead = false; stopped(); break;
	case 20:			/* a panic goes low too */
		climb(5);
		panic_notifier_list->notifier_call(panic_notifier_list, 0, NULL);
		assert(!ENABLED && BASE()); break;
	case 21:			/* the backstop, with the check stuck */
		climb(5); works_dead = true; advance(26000);
		assert(!ENABLED && BASE()); break;
	case 22: climb(5); smb_shutdown(&pdev); assert(OFF() && BASE()); break;
	case 23: climb(5); unload(); assert(OFF() && BASE()); break;
	case 24:			/* suspend */
		climb(5); stub_driver->driver.pm->suspend(&pdev.dev); assert(OFF() && BASE()); break;
	case 25:			/* somebody else changes a limit */
		climb(3); FCC = 0x20; advance(6000); stopped(); break;
	case 26: climb(3); ICL = 0x23; advance(6000); stopped(); break;
	case 27:			/* a limit that does not take the value */
		climb(1); run(10000); stuck[0x370] = true;
		assert(step("1000") == -EIO && OFF()); stuck[0x370] = false; break;
	case 28:
		climb(1); run(10000); stuck[0x061] = true;
		assert(step("1000") == -EIO && OFF() && ICL == 0x0a); stuck[0x061] = false; break;
	case 29:			/* the charger is already at its limit */
		climb(2); run(10000); EFF = 0x12;
		assert(step("1500") == -EBUSY && FCC == 0x14 && ENABLED);
		run(10000); unload(); break;
	case 30:			/* the gauge fails: never a step */
		start(); on_gauge = NULL; gauge_fails = true;
		assert(step("500") < 0 && BASE()); break;
	case 31: faulty_step("1500", 2, false); break;
	case 32: faulty_step("1500", 2, true); break;
	case 33: faulty_step("500", 3, false); break;
	case 34: faulty_step("500", 3, true); break;
	case 35:			/* charge enable cannot be cleared: at least low */
		climb(5); stuck[0x042] = true; DIE = 0x08; advance(6000);
		assert(ENABLED && BASE() && has("disable_failed=1"));
		stuck[0x042] = false; advance(6000); assert(OFF()); break;
	case 36:			/* the cable goes in the middle of a check: a pause, no stop */
		climb(3); goes = true; on_read = pull; advance(6000);
		assert(!goes && OFF() && BASE() && !STOPPED() && has("latched=0"));
		cable(1); plug(); advance(6000);
		confirm("1"); assert(rc == 1 && ENABLED && BASE()); unload(); break;
	case 37:			/* the source unread for a moment */
		climb(3); regs[0x307] = 0; advance(5100); assert(ENABLED && BASE());
		regs[0x307] = 1; run(10000); assert(!step("500") && FCC == 0x0a); unload(); break;
	case 38:			/* a limit that cannot be read back in a pause: no new charge */
		climb(4); fail_read[0x061] = true; confirm("0");
		assert(!ENABLED && BASE() && STOPPED());
		fail_read[0x061] = false;
		confirm("1"); assert(rc == -EPERM && enables == 1); break;
	case 39:			/* one bus error at each access of a pause */
	case 40:			/* of a plug event */
	case 41:			/* of the step down at 4.25 V */
		for (int k = 1; k < 80; k++) {
			gauge_uv = 4050000;
			river_float_mv = 4330;
			climb(5); run(10000);
			if (n == 41)
				gauge_uv = 4250001;
			fail_from = fail_to = accesses + k;
			if (n == 39) confirm("0"); else if (n == 40) plug(); else { advance(5000); }
			bool past = accesses < fail_to;
			fail_from = 0;
			if (n == 41 && !past)		/* off, or at 2 A */
				assert(ENABLED ? FCC == 0x28 && ICL == 0x2c : BASE());
			if (n == 40)
				assert(BASE());
			gauge_uv = 4050000;
			if (!ENABLED) {
				confirm("1");
				assert(rc < 0 || (BASE() && shows("step=0")));
			}
			unload(); assert(BASE() && !ENABLED);
			atomic_set(&smb_local_tripped, 0); nworks = ntimers = 0;
			if (past) return k > 4 ? 0 : 4;
		}
		return 5;
	case 42:			/* raised limits left by a hard end: not put back */
		on_write = NULL; FCC = 0x3c; ICL = 0x3c; regs[0x362] = 0x0c;
		load(); assert(!rc && BASE());
		unload(); assert(FCC == 0x14 && ICL == 0x0a); break;
	case 43:			/* a stop at the charger leaves Quick Charge off; the last one without cable puts it back */
		regs[0x362] = 0x0c; climb(2); assert(!(regs[0x362] & 4));
		DIE = 0x08; advance(6000); assert(STOPPED() && OFF() && BASE() && !(regs[0x362] & 4));
		cable(0); unload(); assert(regs[0x362] == 0x0c); break;
	case 44:			/* the chip does not watch its heat */
		start();
		regs[0x670] = 0x02; assert(step("500") == -EIO && BASE() && ENABLED);
		regs[0x670] = 0x03; regs[0x282] = 0xc1; assert(step("500") == -EIO && BASE());
		regs[0x282] = 0xc5; DIE = 0x04; assert(step("500") == -EIO && BASE());
		DIE = 0; assert(!step("500")); run(10000);
		regs[0x670] = 0x01; advance(6000); stopped(); break;
	case 45:			/* far too much current right after a step up: at once */
		climb(1); run(10000); assert(!step("1000"));
		gauge_ua = 1300000; advance(5100); stopped(); break;
	case 46:			/* a step soon after the cable: the late work leaves its limit alone */
		start(); run(10000); plug(); advance(500);
		assert(!step("500")); run(15000);
		assert(ICL == 0x0e && !step("1000") && FCC == 0x14); unload(); break;
	case 47:			/* a stop without the lock in the middle of a step */
		climb(2); run(10000); goes = true; on_write = backstop_between;
		assert(step("1500") == -EPERM); on_write = watch; stopped(); break;
	case 48:			/* and in the middle of the step down at 4.25 V */
		river_float_mv = 4330; climb(5); run(10000);
		gauge_uv = 4250001; goes = true; on_write = backstop_between; advance(5000);
		assert(!goes && !ENABLED && BASE() && STOPPED()); break;
	case 49:			/* restart */
		climb(5); { struct sys_off_data d = { chip() }; sys_off_fn(&d); } assert(!ENABLED && BASE()); break;
	case 50:			/* oops */
		climb(5); die_list->notifier_call(die_list, DIE_OOPS, NULL); assert(!ENABLED && BASE()); break;
	case 51:			/* the current alone does not read */
		climb(1); no_current = true; advance(6000); stopped(); break;
	case 52:			/* a plug event that cannot take the step back */
		climb(5); stuck[0x061] = true; plug();
		assert(!ENABLED && has("latched=1")); stuck[0x061] = false; unload(); assert(BASE()); break;
	case 53:			/* neither off nor less into the battery: at least less from the charger */
		climb(5); stuck[0x042] = stuck[0x061] = true; DIE = 0x08; advance(6000);
		assert(ENABLED && FCC == 0x3c && ICL == 0x0a); break;
	case 54:			/* a stop while the input restarts: the plug is in, Quick Charge stays off */
		regs[0x362] = 0x0c; climb(2); input_restarts = true;
		irqs[3].fn(3, irqs[3].data);
		assert(STOPPED() && OFF() && !(regs[0x362] & 4));
		input_restarts = false; cable(0); unload(); assert(regs[0x362] == 0x0c); break;
	case 55:			/* the late work finds a PC */
		start(); run(10000); plug(); advance(500); assert(!step("500"));
		regs[0x308] = 0x01; advance(1200); assert(BASE() && ENABLED && !STOPPED()); unload(); break;
	case 56:			/* one bad read in a pause is made good: no stop, and the next charge starts low */
		climb(4); for (int k = 1; k < 9; k++) {
			fail_from = fail_to = accesses + k; confirm("0"); fail_from = 0;
			assert(OFF() && BASE());
			if (smb_local_is_latched(chip())) return 4;
			confirm("1"); assert(rc == 1 && BASE()); assert(!step("500")); }
		unload(); break;
	case 57:			/* the source is gone and the step cannot be taken back */
		climb(3); regs[0x307] = 0; stuck[0x061] = true; advance(5100);
		assert(!ENABLED && has("latched=1")); break;
	case 58:			/* down twice at once: the gauge may still show the highest */
		climb(5); gauge_ua = 2900000;
		assert(!step("2000")); confirm("1"); assert(rc == 1);
		advance(1000); assert(!step("1500")); confirm("1"); assert(rc == 1 && ENABLED);
		gauge_ua = 1400000; run(10000); unload(); break;
	case 59:			/* a step left over, however that came about: no charge starts */
		start(); confirm("0"); chip()->local_step_ma = 500; confirm("1");
		assert(rc < 0 && enables == 1 && STOPPED()); break;
	default: return 3;
	}
	return 0;
}
