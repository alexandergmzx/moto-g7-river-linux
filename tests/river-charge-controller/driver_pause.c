/* SPDX-License-Identifier: MIT */
/*
 * The pauses added on branch river-charge-controller, on the simulated charger of
 * tests/river-charger/hw-deadman/. The complete driver, unchanged. One scenario per process.
 */
#define DEVICE_ATTR_RO(n) struct device_attribute dev_attr_##n = { n##_show, NULL, { #n } }
#define fallthrough __attribute__((__fallthrough__))
#define main shared_main
#include "scenarios.c"
#undef main

static bool paused_by(const char *why)
{
	struct device_attribute a = { 0 };
	char want[64], got[4096];

	river_last_pause_show(&pdev.dev, &a, got);
	snprintf(want, sizeof(want), "%s\n", why);
	return !strcmp(got, want);
}

/* The chip holds the charge: a pause, found by the check work or by a confirmation. */
static void held(int state, bool by_confirm)
{
	start();
	assert(paused_by("none"));
	state_override = state;
	if (by_confirm) {
		confirm("1");
		assert(rc == -ECANCELED && !pets);
	} else {
		advance(6000);
	}
	assert(OFF() && has("charging=0 latched=0 disable_failed=0") && paused_by("held by the chip"));
	advance(60000);
	assert(enables == 1);			/* nothing starts by itself */
	state_override = -1;
	confirm("1");
	assert(rc == 1 && enables == 2);
	confirm("0");
	assert(OFF() && paused_by("river_confirm 0"));
	unload();
}

/* The cable goes between the input check and the state read of one check. */
static int left;
static void cable_goes(u16 addr, u8 val, bool ok)
{
	rules_read(addr, val, ok);
	if (addr == 0x100d && left) {		/* read just before 0x1006 */
		left = 0;
		usb_present = 0;
	}
}
static void race(int state)
{
	start();
	state_override = state;
	left = 1;
	on_read = cable_goes;
	confirm("1");
	assert(!left && rc == -ENOLINK);
	assert(OFF() && has("latched=0") && paused_by("no USB input"));
	unload();
}
/* These stay stops for good. */
static void latches(int state)
{
	start();
	state_override = state;
	advance(6000);
	assert(STOPPED() && OFF());
	confirm("1");
	assert(rc == -EPERM && enables == 1);
	unload();
}
/* The second look at the input fails: a stop for good. */
static void blind(int state)
{
	start();
	state_override = state;
	/* one bus error, at each access of a confirmation in turn */
	for (int n = 1; n < 40 && !smb_local_is_latched(chip()); n++) {
		if (!chip()->local_charging) {
			state_override = -1;
			confirm("1");
			state_override = state;
		}
		fail_from = fail_to = accesses + n;
		confirm("1");
		fail_from = 0;
		assert(!(regs[0x042] & 1));
	}
	assert(STOPPED() && OFF());
	unload();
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
	on_write = rules_write;
	on_read = rules_read;
	switch (n) {
	case 0: held(0x40, false); break;
	case 1: held(0x46, false); break;
	case 2: held(0x40, true); break;
	case 3: held(0x46, true); break;
	case 4: race(0x40); break;
	case 5: race(0x46); break;
	case 6: race(0x47); break;
	case 7: latches(0x47); break;
	case 8: latches(0x45); break;
	case 9: blind(0x47); break;
	default: return 3;
	}
	return 0;
}
