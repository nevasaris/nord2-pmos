// SPDX-License-Identifier: GPL-2.0-only
/* Run the actual r3 and Boot B drivers against the same six controls. */
#include "sim.h"
#include "sim_boot_a.h"
#define min(a,b) ((a) < (b) ? (a) : (b))
#define max(a,b) ((a) > (b) ? (a) : (b))
bool sim_no_memory;
int sim_module_refs;
struct notifier_block *sim_pm;
static bool fail_sysfs, fail_pm;
#undef sysfs_create_bin_file
#define sysfs_create_bin_file(k,a) fail_sysfs
#undef register_pm_notifier
#define register_pm_notifier(nb) (fail_pm ? -ENOMEM : (sim_pm = (nb), 0))
#define OLD
#define main driver_main
#define trace driver_trace
#include "../driver_test.c"
#undef trace
#undef main

static int rate[7], heat, trace, slot, commands, fail_cmd, seen_off, stuck, seed;
static u32 rc[2] = {2760, 2740}, last[7][4];
static const char *fault;
#define IS(x) (!strcmp(fault, x))
#define CHECK(x) do { if (!(x)) DIE("line %d %s: %s", __LINE__, fault, #x); } while (0)

static u32 sample(int d, int c, int s)
{
	int i = 3*d+c;
	u64 x = (sim_us / 700 + seed) * 127 + i*4+s;
	u32 v;

	x ^= x >> 17; x *= 0x7fb5d329728ea185ULL; x ^= x >> 31;
	v = raw(heat && i == 5 ? 118000 : 30000 + (int)(x % 400) - 200);
	if (i == 4 && stuck)
		v = raw(31000);
	else if ((int)((x >> 12) % 100) < rate[i])
		v = BIT(16) | REG(d, c, 0x54 + s * 4);
	return last[i][s] = v;
}

static u32 reply(int d, int c, int s, u32 v)
{
	u32 r = last[3*d+c][s] & 0xffff;

	if (!r)
		return GPU(d,c) && !s ? 0xf0000000 | rc[slot] : v;
	return 0xf0000000 | (REG(d,c,0x54 + s*4) * 16384 / r);
}

static void access_log(bool write, int d, int off, u32 value)
{
	if (!write)
		return;
	if (trace)
		printf("W %d %03x %08x\n", d, off, value);
#ifndef R3
	if (d >= 0 && (off & 255) == 0x50)
		CHECK(seen_off && !((rgu[12] | rgu[13]) & BIT(18)));
	if (d < 0 && off == 0x34)
		CHECK(!(rgu[12] & BIT(18)) && value == (0x44000000 | 0x3a00f0));
	if (d == 1 && off == 0x150 && !sim_no_memory && !fail_sysfs && !fail_pm) {
		CHECK(!REG(1,1,0) && !REG(1,1,12) && !REG(1,1,0xcc));
		commands++;
		if (value == 0x81030d01)
			slot = 1;
	}
#endif
}

static u32 read_value(int d, int off, u32 v)
{
	if (d < 0 && off == 0x34 && IS("irq_stuck"))
		return v | BIT(18);
	if (d < 0 && off == 0x30) {
		if (IS("global") || (IS("rgu") && REG(1,1,0xe4)))
			return v | BIT(18);
		if (!(v & BIT(18)))
			seen_off = 1;
	}
	if (d != 1 || off >> 8 != 1)
		return v;
	switch (off & 255) {
	case 0x3c: return IS("idle") ? 0x481 : v;
	case 0x50:
		if (IS("initial") || (commands && commands == fail_cmd))
			return BIT(24);
		if (IS("count") && v == 0x81030302)
			return BIT(25);
		return v & ~(BIT(24) | BIT(25));
	case 0x4c: return IS("id") ? 0x84 : v | 0x100;
	case 0x40: return IS("tssel") ? 0 : v;
	case 0x04: return IS("mon1") ? 0 : v;
	case 0x08: return IS("mon2") ? 0 : v;
	case 0x38: return IS("filter") ? 0 : v;
	case 0x54: return IS("back0") ? v ^ 1 : v;
	case 0x58: return IS("back1") ? v ^ 1 : v;
	case 0x48: return IS("scale") ? 0 : v;
	case 0: return IS("enable") && v ? 0 : v;
	default: return v;
	}
}

static void setup(void)
{
	sim_us = 14000000;
	hw_reset_mode = 3;
	model = sample;
	on_access = access_log;
	on_read_value = read_value;
	on_rdata = reply;
#ifndef R3
	works[nworks++] = &lvts_ba_work;
#endif
	if (IS("ref") || IS("fuse") || IS("golden")) {
		sim_efuse_replace = true;
		for (int i = 0; i < 22; i++)
			sim_efuse_words[i] = 35000;
		sim_efuse_top[0] = IS("golden") ? 0 : 60;
		sim_efuse_top[11] = IS("ref") ? 0 : 10;
		sim_efuse_top[12] = 190;
		if (IS("fuse"))
			sim_efuse_words[12] = 0;
	}
	if (IS("range")) rc[1] = 0xffffff;
	if (IS("fallback")) rc[0] = 0, rc[1] = 3500;
	if (IS("boundary")) rc[0] = 2920, rc[1] = 2921;
	rgu[13] = 0x3a00f0 | BIT(18);
	sim_no_memory = IS("memory");
	fail_sysfs = IS("sysfs");
	fail_pm = IS("pm");
	if (sim_no_memory || fail_sysfs || fail_pm)
		return;
	/* Inherited limits and stale interrupt must not survive GPU setup. */
	REG(1,1,0xcc) = 0x2900;
	REG(1,1,0x0c) = BIT(31);
	REG(1,1,0) = 0x203;
	event(1,1);
}

static int armed(int d) { return ((struct lvts_domain *)pdev[d].dev.drvdata)->hwp_armed; }

int main(int argc, char **argv)
{
	char buf[4096];
	fault = argv[1];
	trace = IS("writes");
	setup();
	if (trace)
		seed = atoi(argv[2]);
	if (IS("data"))
		for (int i = 0; i < 7; i++) rate[i] = atoi(argv[3+i]);
	if (IS("timeout")) fail_cmd = atoi(argv[2]);
#ifndef R3
	if (IS("global") || IS("irq_stuck") || IS("mode") || IS("threshold") || IS("mapping")) {
		if (IS("mode")) hw_reset_mode = 2;
		if (IS("threshold")) tracing = true; /* missing DT property */
		if (IS("mapping")) sim_rgu = NULL;
		rgu[12] = BIT(18);
		for (int d = 0; d < 2; d++) {
			probing = d;
			sim_base = regs[d];
			sim_match = d ? &mt6893_lvts_ap_data : &mt6893_lvts_mcu_data;
			pdev[d].dev.of_node = &node[d];
			sim_call(call_probe, &pdev[d]);
			CHECK(call_ret && !pdev[d].dev.drvdata && !nzones[d] && !irq[d].fn);
			CHECK(!lvts_ba && !sim_pm && !sim_module_refs && !commands);
			for (int c = 0; c < (d ? 4 : 3); c++) CHECK(!REG(d,c,0xe4));
		}
		return 0;
	}
#endif
	boot();
	CHECK(sim_us < 15000000);
	run_ms(30000);
	CHECK(armed(0) && armed(1) && !bad_access && !restart_at);
	for (int d = 0; d < 2; d++)
		for (int c = 0; c < (d ? 4 : 3); c++)
			if (!GPU(d,c))
				CHECK(REG(d,c,0xcc) == lvts_temp_to_raw(117000, ctrl(d,c)->lvts_data) &&
				      (REG(d,c,12) & BIT(31)));
#ifndef R3
	CHECK(lvts_suspend(&pdev[1].dev) == -EBUSY);
	CHECK((rgu[13] & 0xffffff) == 0x3a00f0);
	if (sim_no_memory || fail_sysfs || fail_pm) {
		CHECK(!lvts_ba && !sim_pm && !sim_module_refs && !ctrl(1,1)->bb_gpu);
		CHECK(nzones[0] + nzones[1] == 17 && ctrl(1,1)->sensors[0].tz && ctrl(1,1)->sensors[1].tz);
		CHECK(REG(1,1,0xcc) == 0x29c4 && (REG(1,1,12) & BIT(31)));
		CHECK(REG(1,1,0x54) == (cal(12) & 0xffff) && !REG(1,1,0x48));
		return 0;
	}
	CHECK(nzones[0] + nzones[1] == 15 && !ctrl(1,1)->sensors[0].tz && !ctrl(1,1)->sensors[1].tz);
	CHECK(!REG(1,1,12) && !REG(1,1,0xcc) && !REG(1,1,16));
	CHECK(sim_pm && sim_pm->notifier_call(sim_pm, PM_SUSPEND_PREPARE, NULL) == notifier_from_errno(-EBUSY));
	struct bb_trace *g = &lvts_ba->gpu;
	CHECK(lvts_ba_state == LVTS_BA_SAMPLING);
	state_show(NULL, NULL, buf);
	CHECK(strstr(buf,"start_mask=6f"));
	if (IS("timeout") || (!trace && !IS("data") && argc == 4)) {
		CHECK(!REG(1,1,0) && !ctrl(1,1)->valid_sensor_mask && strstr(buf,"ap1=abort"));
		if (fail_cmd) CHECK(commands == fail_cmd);
		else CHECK(g->step == atoi(argv[2]) && commands == atoi(argv[3]));
		if (IS("id")) {
			run_ms(620000);
			CHECK(lvts_ba_state == LVTS_BA_DONE && !restart_at && !REG(1,1,0));
			CHECK(sim_pm->notifier_call(sim_pm, PM_SUSPEND_PREPARE, NULL) == notifier_from_errno(-EBUSY));
		}
		return 0;
	}
	CHECK(g->step == 13 && g->id == 0x85 && g->ref == 2750);
	CHECK(strstr(buf,"ap1=ok step=13") && strstr(buf,"ref=2750") && strstr(buf,"frozen=0"));
	CHECK(REG(1,1,0) == 0x203 && REG(1,1,0x48) == 0x300);
	for (int j = 0; j < 2; j++) {
		bool fallback = IS("fallback") || (IS("boundary") && j);
		u32 chosen = fallback ? 2750 : rc[j];
		CHECK(g->fallback[j] == fallback && g->chosen[j] == chosen && g->measured[j] == rc[j]);
		CHECK(g->original[j] == (cal(12+j) & 0xffff));
		CHECK(g->edata[j] == (u64)chosen * g->original[j] >> 14);
		CHECK(g->back[j] == g->edata[j] && REG(1,1,0x54 + j*4) == g->edata[j]);
	}
	if (IS("trap")) {
		rate[4] = 100;
		CHECK(lvts_raw_to_temp(g->edata[0], ctrl(1,1)->lvts_data) > 117000);
		event(1,1); event(1,0); /* shared IRQ, including pending stage 3 on AP1 */
		comparator = true;
		run_ms(10000);
		CHECK(!restart_at && !REG(1,1,16) && !REG(1,1,12) && !REG(1,1,0xcc));
		CHECK(!ctrl(1,1)->hwp_spurious && ctrl(1,0)->hwp_spurious);
	}
	if (IS("stuck") || IS("data")) {
		stuck = IS("stuck");
		run_ms(620000);
		CHECK(lvts_ba_state == LVTS_BA_DONE && lvts_ba->count >= 3185 && !restart_at);
		state_show(NULL, NULL, buf);
		CHECK(sim_pm->notifier_call(sim_pm, PM_SUSPEND_PREPARE, NULL) == notifier_from_errno(-EBUSY));
		CHECK(sim_pm->notifier_call(sim_pm, PM_HIBERNATION_PREPARE, NULL) == notifier_from_errno(-EBUSY));
		if (stuck) CHECK(strstr(buf,"frozen=30000"));
		else {
			FILE *f = fopen(argv[2], "wb");
			CHECK(f && fwrite(lvts_ba, sizeof(*lvts_ba), 1, f) == 1 && !fclose(f));
		}
	}
#endif
	if (trace) {
		event(1,2);
		run_ms(8000);
		CHECK(ctrl(1,2)->hwp_spurious && !restart_at);
#ifndef R3
		CHECK(lvts_ba_state == LVTS_BA_SAMPLING);
#endif
		heat = comparator = true;
		run_ms(2000);
		CHECK(restart_at && armed(0) && armed(1));
		printf("zones %d restart 1 armed 1\n", nzones[0] + nzones[1]);
	}
	return 0;
}
