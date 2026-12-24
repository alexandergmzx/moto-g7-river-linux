/* SPDX-License-Identifier: MIT */
/*
 * The test driver of the chip-timer run (hold.patch) on the simulated charger of tests/river-charger/hw-deadman/.
 * The complete driver. One scenario per process. The model's bark is at 128 s, its bite at 136 s.
 */
#define DEVICE_ATTR_RO(n) struct device_attribute dev_attr_##n = { n##_show, NULL, { #n } }
#define fallthrough __attribute__((__fallthrough__))
#define dev_warn_once dev_warn
#define main shared_main
#include "scenarios.c"
#undef main

static s64 last;
static void held_start(void)
{
	start();
	for (int i = 0; i < 2; i++) {
		advance(5000);
		confirm("1");
		assert(rc == 1);
	}
	last = now;
	quiet = true;
}
/* Only the chip ends the current; the script's 0 then works as always. */
static void cutoff(void)
{
	held_start();
	advance(127000);
	assert(charge_flows() && !barked);
	advance(2000);
	assert(barked && charge_flows() && !STOPPED());
	advance(8000);
	assert(bitten && !charge_flows() && (regs[0x042] & 1) && !STOPPED() && regs[0x651] == 0x42);
	advance(12000);				/* the checks at state 7 stay held back */
	assert((regs[0x042] & 1) && !STOPPED());
	confirm("0");
	assert(OFF() && !STOPPED() && regs[0x651] == 0);
	unload();
}
/* The bite does nothing: the driver's own stop at 158 s, or the backstop at 163 s if its works are dead. */
static void no_cutoff(bool dead)
{
	bite_cuts = false;
	held_start();
	advance(140000);
	assert(charge_flows() && !STOPPED());
	works_dead = dead;
	advance(17900);
	assert(charge_flows());
	advance(dead ? 5200 : 200);
	assert(!charge_flows() && !(regs[0x042] & 1));
	works_dead = false;
	advance(6000);
	assert(STOPPED() && OFF());
	unload();
}
/* Every other stop acts as before, also after the bark. */
static void others(int what, s64 when)
{
	held_start();
	advance(when);
	switch (what) {
	case 0: gauge_decic = 451; break;
	case 1: gauge_uv = 4250001; break;
	case 2: regs[0x070] = 0x3d; break;
	case 3: regs[0x007] |= 2; break;
	case 4: state_override = 0x45; break;
	case 5: gauge_gone = true; break;
	case 6: cable(0); break;
	case 7: state_override = 0x47; break;	/* before the bark only */
	}
	advance(5100);
	assert(OFF() && (what == 6 || STOPPED()));
	unload();
}
static void too_long(void)
{
	river_test_hold_s = 100000;
	assert(smb_local_confirm_ms() == 160000);
	river_test_hold_s = 0;
	assert(smb_local_confirm_ms() == 20000);
	river_test_hold_s = 158;
	river_hw_deadman = false;
	assert(load() == -EINVAL && !accesses);
}

int main(int argc, char **argv)
{
	int n = atoi(argv[1]);

	assert(argc == 2);
	deadman = river_hw_deadman = true;
	river_arm = true;
	river_test_hold_s = 158;
	regs[0x007] = 0x08; regs[0x051] = 0x2d; regs[0x061] = 0x14; regs[0x070] = 0x3c;
	regs[0x107] = 0x0a; regs[0x307] = 0x01; regs[0x308] = 0x01; regs[0x362] = 0x08;
	regs[0x370] = 0x0a; regs[0x380] = 0xc8; regs[0x611] = 0xff; regs[0x612] = 0xff;
	regs[0x613] = 0xdc; regs[0x653] = 0x8f;
	if (n == 0) cutoff();
	else if (n == 1) no_cutoff(false);
	else if (n == 2) no_cutoff(true);
	else if (n == 3) too_long();
	else if (n < 12) others(n - 4, 60000);
	else if (n < 19) others(n - 12, 130000);
	else return 3;
	return 0;
}
