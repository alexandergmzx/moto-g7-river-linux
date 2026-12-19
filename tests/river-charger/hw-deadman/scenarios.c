/* SPDX-License-Identifier: MIT */
/*
 * Runs the complete, unchanged qcom_smbx.c on a simulated charger: one scenario
 * per process. Built twice, from the source commit and from the branch (then
 * with -DNEW_DRIVER). See test_hw_deadman.py.
 */
#include "kstub.h"
#include DRIVER_SOURCE

static struct device parent;
static struct platform_device pdev = { .dev = { .parent = &parent }, .name = "charger" };
static char state[4096];
static bool deadman;		/* river_hw_deadman for this run */
static bool sweeping;		/* a fault is injected: results may differ, rules may not */
static bool blind_after_arming;	/* the timer control reads no more once armed */
static bool arming_error_lands;	/* arming reports an error but works; then no more writes reach it */
static int rc;

/* --- rules checked on every bus access while the dead-man is on --------------- */

static bool in_confirm, armed_ok, enable_reads_0, ever_armed;
static bool clean_unload;	/* unloaded with a working bus */
static int pets, arms, disarms, enables;

static struct smb_chip *chip(void) { return platform_get_drvdata(&pdev); }

static void rules_read(u16 addr, u8 val, bool ok)
{
	if (arming_error_lands && arms)
		fail_write[0x651] = true;
	if (addr == 0x1042)
		enable_reads_0 = ok && !(val & 1);
	if (addr == 0x1651)
		armed_ok = ok && val == 0x42;
}

static void rules_write(u16 addr, u8 old, u8 val)
{
	/* never written, with or without the dead-man */
	assert(addr < 0x1090 || addr > 0x10a3);
	assert(addr != 0x1653);
	if (addr == 0x1070)
		assert(val == 0x3c);		/* 4.20 V */
	if (addr == 0x1061)
		assert(val == 0x14);		/* 1 A */
	if (addr == 0x1370)
		assert(val == 0x0a);		/* 500 mA */
	if (addr == 0x1651)
		assert(!(val & 0x80));
	if (addr == 0x1042 && (val & 1)) {
		assert(in_confirm);
		enables++;
	}
	if (!deadman) {
		assert(addr != 0x1643);
		return;
	}

	if (addr == 0x1651) {
		assert(val == 0x42 || val == 0x00);
		if (val == 0x42) {
			assert(in_confirm && old == 0x00 && !(regs[0x042] & 1));
			ever_armed = true;
			fail_read[0x651] = blind_after_arming;
			arms++;
			if (arming_error_lands) {
				fail_lands = true;
				fail_from = fail_to = accesses + 1;
			}
		} else if (old & 0x03) {
			/* off only after the last read of charge enable said 0 */
			assert(enable_reads_0 && !(regs[0x042] & 1));
			disarms++;
		}
	}
	if (addr == 0x1042) {
		if (val & 1)
			assert(armed_ok && regs[0x651] == 0x42);
		enable_reads_0 = false;
	}
	if (addr == 0x1643) {
		assert(val == 1 && in_confirm && (regs[0x042] & 1));
		assert(chip()->local_charging && !smb_local_is_latched(chip()));
		pets++;
	}
}

/* --- actions ------------------------------------------------------------------- */

static void confirm(const char *v)
{
	struct device_attribute a = { 0 };

	out("t=%lld confirm %s\n", (long long)now, v);
	in_confirm = v[0] == '1';
	rc = (int)river_confirm_store(&pdev.dev, &a, v, 1);
	in_confirm = false;
	out("  -> %d\n", rc);
}
static const char *show(void)
{
	struct device_attribute a = { 0 };

	river_confirm_show(&pdev.dev, &a, state);
	out("  state: %s", state);
	return state;
}
static int load(void)
{
	stub_match = &pmi632_match_data;
	out("t=%lld load\n", (long long)now);
	rc = smb_probe(&pdev);
	out("  -> %d\n", rc);
	if (rc) {
		devres_release();
		platform_set_drvdata(&pdev, NULL);
		if (sweeping) {		/* refused: nothing left to run */
			assert(!arms && !enables);
			printf("end: refused, accesses=%d enable=%02x timer=%02x\n",
			       accesses, regs[0x042], regs[0x651]);
			exit(0);
		}
	}
	return rc;
}
static void unload(void)
{
	if (!chip())
		return;
	out("t=%lld unload\n", (long long)now);
	clean_unload = !fail_from || accesses >= fail_to;
	smb_remove(&pdev);
	devres_release();
	platform_set_drvdata(&pdev, NULL);
}
static void start(void)
{
	load();
	assert(!rc);
	advance(2000);
	confirm("1");
	show();
}
static bool has(const char *s) { return strstr(show(), s); }
#define EXPECT(x) do { if (!sweeping) assert(x); } while (0)
#define STOPPED() has("charging=0 latched=1 disable_failed=0")
#define OFF() (!(regs[0x042] & 1) && regs[0x651] == 0)

/* --- scenarios, run on both versions ---------------------------------------------- */

static void s_not_armed(void) { river_arm = false; EXPECT(load() == -ENODEV && !accesses); }

static void s_normal(void)
{
	start();
	EXPECT(regs[0x042] == 1 && regs[0x651] == (deadman ? 0x42 : 0));
	for (int i = 0; i < 6; i++) {
		advance(5000);
		confirm("1");
		EXPECT(rc == 1);
	}
	EXPECT(pets == (deadman ? 6 : 0) && enables == 1);
	confirm("0");
	EXPECT(OFF() && has("charging=0 latched=0"));
	advance(60000);
	EXPECT(enables == 1);		/* nothing starts by itself */
	confirm("1");
	EXPECT(enables == 2);
	advance(3000);
	unload();
	EXPECT(OFF());
}
static void s_timeout(void)
{
	start();
	advance(30000);
	EXPECT(STOPPED() && OFF() && !pets);
	confirm("1");
	EXPECT(rc == -EPERM && !pets && enables == 1);
	unload();
}
static void s_late_confirm(void)
{
	start();
	works_dead = true;
	advance(21000);
	confirm("1");
	EXPECT(rc == -ETIMEDOUT && !pets && OFF());
	works_dead = false;
	advance(10000);
	unload();
}
static void s_backstop(void)
{
	start();
	works_dead = true;
	advance(26000);
	EXPECT(!(regs[0x042] & 1));
	EXPECT(regs[0x651] == (deadman ? 0x42 : 0));	/* not read back yet: timer runs on */
	confirm("1");
	EXPECT(rc == -EPERM && !pets);
	works_dead = false;
	advance(1000);
	EXPECT(STOPPED() && OFF());
	unload();
}
static void failed_disable(bool *fault)
{
	start();
	*fault = true;
	advance(21000);
	EXPECT(has("charging=0 latched=1 disable_failed=1"));
	EXPECT(regs[0x651] == (deadman ? 0x42 : 0) && !disarms);
	confirm("1");
	EXPECT(rc == -EPERM && !pets);
	advance(20000);
	EXPECT(regs[0x651] == (deadman ? 0x42 : 0));
	*fault = false;
	advance(6000);
	EXPECT(STOPPED() && OFF());
	unload();
}
static void s_disable_write_fails(void) { failed_disable(&fail_write[0x042]); }
static void s_disable_no_effect(void) { failed_disable(&stuck[0x042]); }
static void s_enable_unreadable(void) { failed_disable(&fail_read[0x042]); }
static void s_unload_disable_fails(void)
{
	start();
	stuck[0x042] = true;
	unload();
	EXPECT((regs[0x042] & 1) && regs[0x651] == (deadman ? 0x42 : 0));
}
static void s_bark_irq(void)
{
	start();
	advance(7000);
	confirm("1");
	irqs[3].fn(3, irqs[3].data);
	EXPECT(STOPPED() && OFF());
	confirm("1");
	EXPECT(rc == -EPERM);
	advance(10000);
	unload();
}
static void s_cable(void)
{
	start();
	advance(2000);
	cable(0);
	irqs[1].fn(1, irqs[1].data);
	advance(6000);
	EXPECT(OFF() && has("latched=0"));
	cable(1);
	irqs[1].fn(1, irqs[1].data);
	advance(10000);
	EXPECT(enables == 1 && OFF());
	confirm("1");
	EXPECT(enables == 2);
	advance(5000);
	confirm("1");
	confirm("0");
	unload();
	EXPECT(OFF());
}
static void s_suspend(void)
{
	start();
	EXPECT(!smb_suspend(&pdev.dev) && STOPPED() && OFF());
	unload();
}
static void s_suspend_idle(void)
{
	load();
	EXPECT(!smb_suspend(&pdev.dev));
	confirm("1");
	confirm("0");
	EXPECT(!smb_suspend(&pdev.dev) && has("latched=0") && OFF());
	unload();
}
static void s_suspend_disable_fails(void)
{
	start();
	fail_write[0x042] = true;
	EXPECT(smb_suspend(&pdev.dev) == -EIO);
	EXPECT(regs[0x651] == (deadman ? 0x42 : 0));
	fail_write[0x042] = false;
	advance(6000);
	EXPECT(OFF());
	unload();
}
static void s_shutdown(void)
{
	start();
	smb_shutdown(&pdev);
	EXPECT(OFF());
}
static void s_panic(void)
{
	start();
	panic_notifier_list->notifier_call(panic_notifier_list, 0, NULL);
	EXPECT(!(regs[0x042] & 1));
	EXPECT(regs[0x651] == (deadman ? 0x42 : 0));	/* a crash leaves the timer running */
	hung = true;
}
static void s_oops(void)
{
	start();
	die_list->notifier_call(die_list, DIE_OOPS, NULL);
	advance(6000);
	EXPECT(STOPPED() && OFF());
	unload();
}
static void s_emergency_restart(void)
{
	struct sys_off_data d;

	start();
	d.cb_data = chip();
	sys_off_fn(&d);
	EXPECT(!(regs[0x042] & 1));
}
static void s_full(void)
{
	start();
	advance(6000);
	confirm("1");
	state_override = 0x45;
	advance(6000);
	EXPECT(STOPPED() && OFF());
	unload();
}
static void s_confirm_finds_fault(void)
{
	start();
	gauge_decic = 451;
	confirm("1");
	EXPECT(rc == -ERANGE && !pets && STOPPED() && OFF());
	unload();
}
static void s_hot(void) { start(); gauge_decic = 451; advance(6000); EXPECT(STOPPED() && OFF()); unload(); }
static void s_gauge_gone(void) { start(); gauge_gone = true; advance(6000); EXPECT(STOPPED() && OFF()); unload(); }
static void s_voltage(void) { start(); gauge_uv = 4250001; advance(6000); EXPECT(STOPPED() && OFF()); unload(); }
static void s_overvoltage_irq(void)
{
	start();
	regs[0x007] |= 2;
	irqs[0].fn(0, irqs[0].data);
	EXPECT(STOPPED() && OFF());
	unload();
}
static void s_limit_changed(void) { start(); regs[0x070] = 0x3d; advance(6000); EXPECT(STOPPED() && OFF()); unload(); }
static void s_enable_dropped(void) { start(); regs[0x042] = 0; advance(6000); EXPECT(STOPPED() && OFF()); unload(); }
static void s_enable_no_effect(void) { load(); stuck[0x042] = true; confirm("1"); EXPECT(rc == -EIO && OFF()); unload(); }
static void s_inherited_timer(void) { regs[0x651] = 0x42; EXPECT(load() == -EBUSY && regs[0x651] == 0x42); }
static void s_inherited_enable(void) { regs[0x042] = 1; EXPECT(load() == -EBUSY); }
static void s_timer_appears(void)
{
	load();
	regs[0x651] = 0x02;
	confirm("1");
	EXPECT(rc == -EBUSY && !enables && !arms);
	regs[0x651] = 0;
	unload();
}
static void s_baseline(void)
{
	static const u8 b[] = { 0x08, 0x02, 0, 0, 0x8f, 0, 0xc8, 0x3c, 0x14, 0x0a };

	river_baseline_n = ARRAY_SIZE(smb5_pmi632_init_seq) + ARRAY_SIZE(smb_local_extra_regs);
	memcpy(river_baseline, b, sizeof(b));
	start();
	confirm("0");
	unload();
	EXPECT(OFF() && regs[0x380] == 0xc8);
}

/* --- scenarios for the dead-man only ------------------------------------------------ */

#ifdef NEW_DRIVER
static void d_long_charge(void)
{
	start();
	quiet = true;
	for (int i = 0; i < 720; i++) {		/* 1 h */
		advance(5000);
		confirm("1");
		assert(rc == 1 && !barked);
	}
	assert(pets == 720 && arms == 1 && has("hw_deadman=1 wdog_armed=1"));
	unload();
	assert(OFF());
}
/* Step 1 comes out wrong: a pet before the bark does nothing. */
static void d_pet_useless(void)
{
	pet_restarts = false;
	start();
	quiet = true;
	while (!barked && now < 300000) {
		advance(5000);
		confirm("1");
	}
	quiet = false;
	assert(barked && !bitten && STOPPED() && OFF());
	assert(now < 2000 + 128000 + 5010);
	confirm("1");
	assert(rc == -EPERM);
	unload();
}
/* The kernel hangs: only the chip is left. Model, not evidence about the chip. */
static void d_hang(void)
{
	s64 last;

	start();
	advance(5000);
	confirm("1");
	last = now;
	hung = true;
	bark_irq = NULL;
	while (charge_flows() && now < 600000)
		advance(100);
	assert(bitten && now - last <= 137000);
	printf("model: cut %lld ms after the last pet\n", (long long)(now - last));
}
static void d_stuck_enable_bite(void)
{
	start();
	stuck[0x042] = true;
	quiet = true;
	advance(21000);
	for (int i = 0; i < 100; i++) {
		confirm("1");
		assert(rc == -EPERM);
		advance(2000);
	}
	quiet = false;
	assert(bitten && !charge_flows() && !pets && !disarms && regs[0x651] == 0x42);
	stuck[0x042] = false;
	advance(6000);
	assert(STOPPED() && OFF());
	unload();
}
static void d_bark_disable_fails(void)
{
	start();
	fail_write[0x042] = true;
	irqs[3].fn(3, irqs[3].data);
	assert(regs[0x651] == 0x42 && has("latched=1 disable_failed=1"));
	irqs[3].fn(3, irqs[3].data);	/* a second bark changes nothing */
	assert(regs[0x651] == 0x42 && !pets);
	unload();
	assert(regs[0x651] == 0x42 && (regs[0x042] & 1));
}
static void d_wrong_timeouts(void) { regs[0x653] = 0x0f; assert(load() == -EIO && !arms && regs[0x070] == 0x3c); }
static void d_control_not_zero(void) { regs[0x651] = 0x40; assert(load() == -EIO && regs[0x651] == 0x40); }
static void d_baseline_armed(void)
{
	s_baseline();
	river_baseline[5] = 0x42;
	atomic_set(&smb_local_tripped, 0);	/* a new module load */
	nworks = ntimers = 0;
	assert(load() == -EINVAL);
}
static void arm_fails(bool *fault)
{
	load();
	*fault = true;
	confirm("1");
	assert(rc < 0 && !enables && has("charging=0 latched=1"));
	*fault = false;
	advance(6000);
	assert(OFF());
	confirm("1");
	assert(rc == -EPERM && !enables);
	unload();
	assert(OFF());
}
static void d_arm_write_fails(void) { arm_fails(&fail_write[0x651]); }
static void d_arm_no_effect(void) { arm_fails(&stuck[0x651]); }
static void d_timer_lost(void) { start(); regs[0x651] = 0; advance(6000); assert(STOPPED() && OFF() && !pets); unload(); }
static void d_timer_bit7(void) { start(); regs[0x651] = 0xc2; confirm("1"); assert(rc == -EIO && !pets && STOPPED() && OFF()); unload(); }
static void d_timeouts_changed(void) { start(); regs[0x653] = 0x8e; advance(6000); assert(STOPPED() && OFF()); unload(); }
static void d_pet_fails(void)
{
	start();
	advance(5000);
	fail_write[0x643] = true;
	confirm("1");
	assert(rc == -EIO && STOPPED() && OFF());
	unload();
}
/* The backstop, an oops or a panic stops without the lock while a confirmation is checked. */
static void trip(void)
{
	on_gauge = NULL;
	smb_local_clear_nolock(chip());
}
static void d_tripped_before_pet(void)
{
	start();
	advance(4000);
	on_gauge = trip;
	confirm("1");
	assert(rc == -EPERM && !pets && STOPPED() && OFF());
	unload();
}
static void d_arm_unreadable(void)
{
	load();
	blind_after_arming = true;
	confirm("1");
	assert(rc == -EIO && arms == 1 && !enables && has("charging=0 latched=1"));
	fail_read[0x651] = false;
	advance(6000);
	assert(OFF());
	unload();
}
/* A write that reports an error may have started the timer all the same. */
static void d_arm_error_lands(void)
{
	load();
	arming_error_lands = true;
	confirm("1");
	assert(rc == -EIO && !enables && regs[0x651] == 0x42);
	assert(has("charging=0 latched=1 disable_failed=0") && has("wdog_armed=1"));
	advance(6000);
	arming_error_lands = fail_write[0x651] = false;
	advance(6000);
	assert(OFF() && has("wdog_armed=0"));
	unload();
}
/* The stop comes from the check work itself, so nothing else is pending. */
static void d_timeout_disarm_fails(void)
{
	start();
	fail_write[0x651] = true;
	advance(21000);
	assert(has("charging=0 latched=1") && regs[0x651] == 0x42);
	fail_write[0x651] = false;
	advance(6000);
	assert(OFF());
	unload();
}
static void d_disarm_fails(void)
{
	start();
	fail_write[0x651] = true;
	confirm("0");
	assert(!(regs[0x042] & 1) && regs[0x651] == 0x42);
	assert(has("charging=0 latched=1 disable_failed=0") && has("wdog_armed=1"));
	confirm("1");
	assert(rc == -EPERM && enables == 1);
	advance(11000);
	fail_write[0x651] = false;
	advance(6000);
	assert(OFF() && has("wdog_armed=0"));
	unload();
	assert(OFF());
}
#endif

#define S(n) { #n, s_##n }
#define DM(n) { #n, d_##n }
static const struct { const char *name; void (*fn)(void); } both[] = {
	S(not_armed), S(normal), S(timeout), S(late_confirm), S(backstop),
	S(disable_write_fails), S(disable_no_effect), S(enable_unreadable),
	S(unload_disable_fails), S(bark_irq), S(cable), S(suspend), S(suspend_idle),
	S(suspend_disable_fails), S(shutdown), S(panic), S(oops), S(emergency_restart),
	S(full), S(confirm_finds_fault), S(hot), S(gauge_gone), S(voltage),
	S(overvoltage_irq), S(limit_changed), S(enable_dropped), S(enable_no_effect),
	S(inherited_timer), S(inherited_enable), S(timer_appears), S(baseline),
}, only_new[] = {
#ifdef NEW_DRIVER
	DM(long_charge), DM(pet_useless), DM(hang), DM(stuck_enable_bite),
	DM(bark_disable_fails), DM(wrong_timeouts), DM(control_not_zero),
	DM(baseline_armed), DM(arm_write_fails), DM(arm_no_effect), DM(timer_lost),
	DM(timer_bit7), DM(timeouts_changed), DM(pet_fails), DM(tripped_before_pet),
	DM(disarm_fails), DM(arm_unreadable), DM(timeout_disarm_fails),
	DM(arm_error_lands),
#endif
	{ 0 }
};

/*
 * usage: prog list|list-new
 *        prog <scenario> <deadman 0|1> [<first failing access> <last failing access> <lands 0|1>]
 */
int main(int argc, char **argv)
{
	void (*fn)(void) = NULL;

	if (argc == 2) {
		if (!strcmp(argv[1], "list"))
			for (size_t i = 0; i < ARRAY_SIZE(both); i++)
				puts(both[i].name);
		else
			for (size_t i = 0; only_new[i].name; i++)
				puts(only_new[i].name);
		return 0;
	}
	assert(argc == 3 || argc == 6);
	for (size_t i = 0; i < ARRAY_SIZE(both); i++)
		if (!strcmp(argv[1], both[i].name))
			fn = both[i].fn;
	for (size_t i = 0; only_new[i].name; i++)
		if (!strcmp(argv[1], only_new[i].name))
			fn = only_new[i].fn;
	assert(fn);
	deadman = argv[2][0] == '1';
#ifdef NEW_DRIVER
	river_hw_deadman = deadman;
#else
	assert(!deadman);
#endif
	if (argc == 6) {
		fail_from = atoi(argv[3]);
		fail_to = atoi(argv[4]);
		fail_lands = argv[5][0] == '1';
		sweeping = true;
	}

	/*
	 * River's handover values where docs/research/river-charger-registers-2026-12-18.md
	 * has them; the rest only has to make sense to the driver.
	 */
	river_arm = true;
	regs[0x007] = 0x08;
	regs[0x051] = 0x2d;
	regs[0x061] = 0x14;
	regs[0x070] = 0x3c;
	regs[0x107] = 0x0a;
	regs[0x307] = 0x01;
	regs[0x308] = 0x01;
	regs[0x362] = 0x08;
	regs[0x370] = 0x0a;
	regs[0x380] = 0xc8;
	regs[0x611] = 0xff;
	regs[0x612] = 0xff;
	regs[0x613] = 0xdc;
	regs[0x651] = 0x00;
	regs[0x653] = 0x8f;
	on_write = rules_write;
	on_read = rules_read;

	fn();

	if (sweeping) {
		/* the bus works again, the module is unloaded: all off, or never was on */
		fail_from = 0;
		if (chip() && !hung)
			advance(6000);
		unload();
		if (deadman && ever_armed && (regs[0x042] & 1) && !hung)
			assert(regs[0x651] == 0x42);
		if (clean_unload && !stuck[0x042] && !fail_write[0x042])
			assert(OFF() || !ever_armed);
	}
	printf("end: accesses=%d enable=%02x timer=%02x arms=%d pets=%d disarms=%d\n",
	       accesses, regs[0x042], regs[0x651], arms, pets, disarms);
	return 0;
}
