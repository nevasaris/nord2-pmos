// SPDX-License-Identifier: GPL-2.0-only
/*
 * Runs the "Boot A" driver, and with -DR3 the r3 driver it is based on, in the simulation of
 * ../driver_test.c.
 *   writes sticky|clear|slow EVENTS SEED
 *                          every register write with its simulated time: idle with this many
 *                          false events about 12 s apart, then heat. The valid bit stays set, or
 *                          is cleared by reading, with a new value every 0.7 ms, or only every
 *                          3 ms. Up to about 45 events the heat comes while Boot A is sampling.
 *                          One line of facts goes to stderr
 *   cases                  PASS/FAIL scenarios (Boot A only)
 *   data FILE P0..P6 STAY  write /sys/kernel/lvts_boot_a/data after a full run with these junk
 *                          rates (percent); STAY: percent of samples that repeat the previous
 */
#include "sim.h"
#include "sim_boot_a.h"
bool sim_no_memory;
int sim_module_refs;
struct notifier_block *sim_pm;

#define OLD
#define main driver_main
#include "../driver_test.c"
#undef main

/*
 * Measurement registers: a new conversion every round_us. Which ones are junk depends only on
 * the conversion, so both drivers see the same hardware. With clear_valid, reading one clears
 * its valid bit until the next conversion.
 */
static int junk[7], stay, round_us = 700, seed;
static bool clear_valid, dead[7], stuck[7];
static u64 consumed[2][4][4];

static unsigned int hash(u64 x)
{
	x ^= x >> 31; x *= 0x7fb5d329728ea185ULL;
	x ^= x >> 27; x *= 0x81dadef4bc2dd44dULL;
	return (x ^ x >> 33) >> 8 & 0xffffff;
}

static u32 conversions(int d, int c, int s)
{
	u64 n = sim_us / round_us, id = (n + seed * 1000003ULL) * 64 + d * 16 + c * 4 + s, slot;
	int t = GPU(d, c) ? gpu_temp : all_temp, i = 3 * d + c;
	bool bad;

	if (dead[i])
		return raw(t) & 0xffff;
	if (stuck[i])
		n = 1, id = 64 + s;
	/* the comparator is hardware, it does not read the register */
	if (clear_valid && !(current && current->fn == comparator_task)) {
		if (consumed[d][c][s] == n + 1)
			return raw(t) & 0xffff;
		consumed[d][c][s] = n + 1;
	}
	/* repeats are over the sampler's ticks, so that serial correlation shows in its data */
	slot = sim_us / 188000;
	while (stay && slot && (int)(hash(slot * 977 + i * 4 + s) % 100) < stay)
		slot--;
	bad = (int)(hash(stay ? (slot << 20) + i * 4 + s : id) % 1000) < junk[i] * 10;
	return bad ? ctrl(d, c)->calibration[s] | 0x10000 : raw(t + (int)(hash(id + 7) % 400) - 200);
}

static void setup(void)
{
	int d, c;

	sim_us = 14000000;	/* r3 loads about then */
	hw_reset_mode = 3;
	model = conversions;
	/* what a bootloader might leave */
	for (d = 0; d < DOMS; d++)
		for (c = 0; c < (d ? 4 : 3); c++) {
			REG(d, c, 0xe4) = 1;
			REG(d, c, 0x48) = 0x300;
			REG(d, c, 0x54) = 0x1700 + c;
			REG(d, c, 0xcc) = 0x2900;
			REG(d, c, 0xb0) = 0xabc0 + c;
		}
#ifndef R3
	works[nworks++] = &lvts_ba_work;
#endif
}

static bool quiet;
static void print_write(bool write, int d, int off, u32 value)
{
	if (write && !quiet)
		printf("%llu %d %03x %08x\n", (unsigned long long)sim_us, d, off, value);
}

static bool armed(int d) { return ((struct lvts_domain *)pdev[d].dev.drvdata)->hwp_armed; }
static bool sampling(void)
{
#ifdef R3
	return false;
#else
	return lvts_ba_state == LVTS_BA_SAMPLING;
#endif
}

static void writes(int events)
{
	int before, mcu, ap;
	bool active;
	u64 heat;

	static const int real[7] = { 55, 0, 73, 0, 63, 55, 12 };
	int i;

	memcpy(junk, real, sizeof(junk));
	setup();
	on_access = print_write;
	boot();
	for (i = 0; i < events; i++) {
		run_ms(11000 + hash(i + seed * 1000) % 3000);
		event(hash(i + 99) % 2, hash(i + 999) % 3);
	}
	run_ms(8000 + hash(seed) % 1000);	/* an event switches stage 3 off for 5 s */
	before = zone_errors;
	mcu = armed(0);
	ap = armed(1);
	active = sampling();
	heat = sim_us;
	comparator = true;
	gpu_temp = 118000;
	run_ms(120000);
	printf("restart at %llu\n", (unsigned long long)restart_at);
	fprintf(stderr, "{\"zone_errors\": %d, \"armed\": [%d, %d], \"sampling_at_heat\": %d, "
		"\"sampling_at_end\": %d, \"heat_us\": %llu, \"restart_us\": %llu, \"events\": %d}\n",
		before, mcu, ap, active, sampling(), (unsigned long long)heat, (unsigned long long)restart_at,
		logged("stage 3 (hardware reset) temperature reached"));
}

#ifndef R3
static int sampler_writes, sampler_reads, reads_at_tick[2];
static bool in_sampler(void) { return lvts_ba_work.running; }
static void watch(bool write, int d, int off, u32 value)
{
	(void)value;
	if (write && in_sampler())
		sampler_writes++;
	if (!write && d >= 0 && (off & 0xff) >= 0xb0 && (off & 0xff) <= 0xbc)
		sampler_reads++;	/* only the sampler reads RDATA */
}

static u32 count(void) { return lvts_ba->count; }
static bool both_armed(void)
{
	return ((struct lvts_domain *)pdev[0].dev.drvdata)->hwp_armed &&
	       ((struct lvts_domain *)pdev[1].dev.drvdata)->hwp_armed;
}

static bool full_run(void)
{
	u64 start;
	int reads;

	junk[2] = 73;
	setup();
	on_access = watch;
	boot();
	EXPECT(lvts_ba_state == LVTS_BA_WAITING && sim_module_refs == 1);
	EXPECT(sim_pm->notifier_call(sim_pm, PM_SUSPEND_PREPARE, NULL) == notifier_from_errno(-EBUSY));
	while (lvts_ba_state == LVTS_BA_WAITING)
		run_ms(100);
	EXPECT(both_armed() && count() <= 1);
	start = sim_us;
	EXPECT(sim_pm->notifier_call(sim_pm, PM_SUSPEND_PREPARE, NULL) == notifier_from_errno(-EBUSY));
	while (lvts_ba_state == LVTS_BA_SAMPLING)
		run_ms(100);
	EXPECT(sim_us - start >= 599000000ULL && sim_us - start < 601000000ULL);
	EXPECT(lvts_ba_state == LVTS_BA_DONE && count() >= 3185 && count() <= LVTS_BA_TICKS);
	EXPECT(!lvts_ba->missed && !sampler_writes);
	/* bounded: four RDATA reads per controller and tick */
	EXPECT(sampler_reads == (int)count() * 28);
	EXPECT(sim_pm->notifier_call(sim_pm, PM_SUSPEND_PREPARE, NULL) == NOTIFY_DONE);
	reads = sampler_reads;
	run_ms(3600000);
	EXPECT(sampler_reads == reads && !lvts_ba_work.pending && lvts_ba_state == LVTS_BA_DONE);
	EXPECT(!restart_at && !bad_access);
	return true;
}

/* the first snapshot shows the bootloader's values, before any write */
static int first_write[2], snapshot_reads[2], accesses;
static void order(bool write, int d, int off, u32 value)
{
	(void)off; (void)value;
	accesses++;
	if (d < 0)
		return;
	if (write && !first_write[d])
		first_write[d] = accesses;
	if (!write && !first_write[d])
		snapshot_reads[d]++;
}

static bool snapshots(void)
{
	int c, clock = 0, scale = 8, edata = 9, prottc = 16;

	setup();
	REG(1, 2, 0xe4) = 0;	/* one controller left with its clock off */
	on_access = order;
	boot();
	EXPECT(snapshot_reads[0] == 3 * 20 && snapshot_reads[1] == 3 * 20 + 1);
	EXPECT(!bad_access);
	for (c = 0; c < 7; c++) {
		struct lvts_ba_snapshot *before = &lvts_ba->snapshot[LVTS_BA_BEFORE][c];
		struct lvts_ba_snapshot *after = &lvts_ba->snapshot[LVTS_BA_AFTER][c];

		EXPECT(before->ns && after->ns >= before->ns && before->rgu_mode == BIT(18));
		EXPECT(after->read == 0xfffff && after->value[clock] == 1);
		EXPECT(after->value[edata] == ctrl(c > 2, c > 2 ? c - 3 : c)->calibration[0]);
		if (c == 5) {
			EXPECT(before->read == 1 && !before->value[clock]);
			continue;
		}
		EXPECT(before->read == 0xfffff && before->value[scale] == 0x300);
		EXPECT(before->value[edata] == 0x1700 + (c > 2 ? c - 3 : c) && before->value[prottc] == 0x2900);
	}
	EXPECT(!lvts_ba->snapshot[LVTS_BA_START][0].ns);
	run_ms(40000);
	/* by then the driver has armed and switched the TOPRGU request off */
	EXPECT(!(lvts_ba->snapshot[LVTS_BA_START][0].rgu_mode & BIT(18)));
	EXPECT(lvts_ba->snapshot[LVTS_BA_START][4].value[prottc] == 0x29c4);
	return true;
}

/* stuck on one value, never valid, valid bit cleared by reading: always the same end */
static bool broken(void)
{
	u32 i, invalid = 0;

	clear_valid = true;
	round_us = 3000;
	dead[4] = true;
	stuck[2] = true;
	junk[2] = 100;
	setup();
	boot();
	run_ms(100000);
	EXPECT(lvts_ba_state == LVTS_BA_SAMPLING && !both_armed());	/* r3 has given up */
	run_ms(610000);
	EXPECT(lvts_ba_state == LVTS_BA_DONE && count() >= 3185 && !restart_at);
	for (i = 0; i < count(); i++)
		invalid += lvts_ba->record[i].msr[4][0] >= LVTS_BA_EVENT || !(lvts_ba->record[i].msr[4][0] & BIT(16));
	EXPECT(invalid == count());
	return true;
}

static bool starts_after_arming(void)
{
	/* too hot to arm: r3 tries six times, then gives up; sampling starts after that */
	all_temp = gpu_temp = 104000;
	setup();
	boot();
	run_ms(55000);
	EXPECT(lvts_ba_state == LVTS_BA_WAITING && !both_armed());
	run_ms(20000);
	EXPECT(lvts_ba_state == LVTS_BA_SAMPLING && !both_armed());
	EXPECT(ctrl(1, 1) && ((struct lvts_domain *)pdev[1].dev.drvdata)->hwp_tries == LVTS_HWP_TRIES);
	return true;
}

static bool one_domain(void)
{
	setup();
	probe(1, &mt6893_lvts_ap_data);
	run_ms(118000);
	EXPECT(lvts_ba_state == LVTS_BA_WAITING);
	run_ms(5000);
	EXPECT(lvts_ba_state == LVTS_BA_SAMPLING && count() > 5);
	EXPECT(lvts_ba->record[3].msr[0][0] == LVTS_BA_NO_SENSOR && lvts_ba->record[3].msr[4][0] >> 16 == 1);
	return true;
}

/* A stage 3 check gets the registers to itself, a zone read its own sensor */
static bool keeps_out(void)
{
	u32 i, events = 0, busy = 0, before;

	junk[4] = 63;
	setup();
	boot();
	run_ms(30000);
	before = count();
	for (i = 0; i < 3000; i++) {
		event(1, 1);
		run_ms(1 + i % 7);
		REG(1, 1, 0x0c) |= BIT(31);
	}
	for (i = before; i < count(); i++) {
		events += lvts_ba->record[i].msr[4][0] == LVTS_BA_EVENT;
		EXPECT(lvts_ba->record[i].msr[4][2] == LVTS_BA_NO_SENSOR);
		EXPECT(lvts_ba->record[i].msr[3][0] != LVTS_BA_EVENT);
	}
	EXPECT(events > 10);
	polling = false;
	run_ms(20);
	ctrl(0, 0)->sensors[1].ba_reading = true;
	before = count();
	run_ms(1000);
	for (i = before; i < count(); i++)
		busy += lvts_ba->record[i].msr[0][1] == LVTS_BA_ZONE_BUSY &&
			lvts_ba->record[i].msr[0][0] != LVTS_BA_ZONE_BUSY;
	EXPECT(busy == count() - before && busy >= 5);
	return true;
}

static bool late_ticks(void)
{
	setup();
	boot();
	run_ms(30000);
	EXPECT(lvts_ba_state == LVTS_BA_SAMPLING && !lvts_ba->missed);
	sim_us += 1000000;	/* the system was busy for a second */
	run_ms(1000);
	EXPECT(lvts_ba->missed == 5 || lvts_ba->missed == 4);
	run_ms(600000);
	EXPECT(lvts_ba_state == LVTS_BA_DONE && count() + lvts_ba->missed <= 3200);
	return true;
}

static bool no_memory(void)
{
	sim_no_memory = true;
	setup();
	boot();
	run_ms(30000);
	EXPECT(!lvts_ba && both_armed() && !zone_errors && !sim_module_refs && !lvts_ba_work.pending);
	return true;
}

static void call_remove(void *arg) { lvts_remove(arg); call_done = true; }
static bool unbound(void)
{
	setup();
	on_access = watch;
	boot();
	run_ms(60000);
	EXPECT(lvts_ba_state == LVTS_BA_SAMPLING);
	polling = false;
	run_ms(100);
	sim_call(call_remove, &pdev[1]);
	bad_access = sampler_reads = 0;
	run_ms(700000);
	EXPECT(!sampler_reads && !bad_access && lvts_ba_state == LVTS_BA_STOPPED);
	EXPECT(sim_pm->notifier_call(sim_pm, PM_SUSPEND_PREPARE, NULL) == NOTIFY_DONE);
	return true;
}

static bool other_soc(void)
{
	setup();
	probe(0, &mt8192_lvts_mcu_data);
	EXPECT(!lvts_ba && !lvts_ba_work.pending);
	return true;
}

static const struct { const char *name; bool (*fn)(void); } cases[] = {
	{ "full run: 10 min, bounded, no writes, suspend refused only meanwhile", full_run },
	{ "snapshots before the first write and after setup", snapshots },
	{ "never valid and stuck controllers", broken },
	{ "starts only after arming has ended", starts_after_arming },
	{ "one domain missing: starts after 2 min", one_domain },
	{ "stays off stage 3 checks and zone reads", keeps_out },
	{ "late ticks are skipped and counted", late_ticks },
	{ "no memory: plain r3", no_memory },
	{ "unbinding stops it", unbound },
	{ "other SoCs untouched", other_soc },
};

static int run_all(void)
{
	unsigned int i;
	int status, failed = 0;

	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		fflush(stdout);
		if (!fork()) {
			bool ok = cases[i].fn();

			printf("%s %s\n", ok ? "PASS" : "FAIL", cases[i].name);
			fflush(stdout);
			_exit(!ok);
		}
		wait(&status);
		if (WIFSIGNALED(status))
			printf("FAIL %s: signal %d\n", cases[i].name, WTERMSIG(status));
		failed |= status;
	}
	return !!failed;
}

static int data(char **argv)
{
	static char page[4096];
	loff_t at = 0;
	ssize_t n;
	FILE *f = fopen(argv[0], "wb");
	int i;

	for (i = 0; i < 7; i++)
		junk[i] = atoi(argv[1 + i]);
	stay = atoi(argv[8]);
	clear_valid = true;
	setup();
	boot();
	while (lvts_ba_state != LVTS_BA_DONE)
		run_ms(1000);
	while ((n = lvts_ba_data_attr.read(NULL, NULL, &lvts_ba_data_attr, page, at, sizeof(page))) > 0) {
		fwrite(page, 1, n, f);
		at += n;
	}
	return fclose(f) || at != (loff_t)lvts_ba_data_attr.size;
}
#endif

int main(int argc, char **argv)
{
	setvbuf(stdout, NULL, _IOLBF, 0);
	if (argc == 5 && !strcmp(argv[1], "writes")) {
		clear_valid = strcmp(argv[2], "sticky");
		if (!strcmp(argv[2], "slow"))
			round_us = 3000;
		seed = atoi(argv[4]);
		writes(atoi(argv[3]));
		return 0;
	}
#ifndef R3
	if (argc == 2 && !strcmp(argv[1], "cases"))
		return run_all();
	if (argc == 11 && !strcmp(argv[1], "data"))
		return data(argv + 2);
#endif
	return 2;
}
