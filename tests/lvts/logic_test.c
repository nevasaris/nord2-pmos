// SPDX-License-Identifier: GPL-2.0-only
/* Offline tests of the production decision code, drivers/thermal/mediatek/lvts_hwp.h */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lvts_hwp.h"

#define THR 117000
#define CAL 0x8a93
#define REG(raw) (0x10000 | (raw))

static int failed;
#define CHECK(name, cond) do { \
	int ok_ = !!(cond); \
	printf("%s %s\n", ok_ ? "PASS" : "FAIL", name); \
	failed |= !ok_; \
} while (0)

/* same conversion as lvts_raw_to_temp_mt7988() with golden temp 60 */
static int to_temp(unsigned int raw) { return (int)(((long long)raw * -250460) >> 14) + 280460; }
static unsigned int to_raw(int temp) { return (unsigned int)((280460LL - temp) * 16384 / 250460); }

static enum lvts_hwp_class cls(unsigned int raw)
{
	return lvts_hwp_classify(REG(raw), CAL, to_temp(raw), THR);
}

/* the filter: sort, drop lowest and highest, average the rest */
static unsigned int filter(unsigned int a, unsigned int b, unsigned int c, unsigned int d)
{
	unsigned int v[4] = { a, b, c, d }, t;
	int i, j;

	for (i = 0; i < 4; i++)
		for (j = i + 1; j < 4; j++)
			if (v[j] < v[i])
				t = v[i], v[i] = v[j], v[j] = t;
	return (v[1] + v[2]) / 2;
}

typedef unsigned int (*source)(int sensor, int ms);

/* driver timing: windows of 20 sweeps 5 ms apart, 100 ms between windows */
static enum lvts_hwp_verdict run(source src, u8 mask, int limit_ms, int *ms)
{
	struct lvts_hwp_track t = { 0 };
	enum lvts_hwp_verdict v;
	int i, s;

	for (*ms = 0; *ms < limit_ms; *ms += 100)
		for (i = 0; i < LVTS_HWP_WINDOW; i++, *ms += 5) {
			enum lvts_hwp_class c[4] = { 0 };

			for (s = 0; s < 4; s++)
				c[s] = cls(src(s, *ms));
			v = lvts_hwp_sweep(&t, c, mask, 1000000 + *ms);
			if (v != LVTS_HWP_UNKNOWN)
				return v;
		}
	return LVTS_HWP_UNKNOWN;
}

static int level;
static unsigned int steady(int s, int ms) { (void)s; (void)ms; return to_raw(level); }
static unsigned int one_zero(int s, int ms) { return !s && !ms ? 0 : to_raw(30000); }
static unsigned int zeros(int s, int ms) { (void)s; (void)ms; return 0; }
static unsigned int echoes(int s, int ms) { (void)s; (void)ms; return CAL; }
static unsigned int random56(int s, int ms) { (void)s; (void)ms; return rand() % 100 < 56 ? CAL : to_raw(118000); }
static unsigned int split(int s, int ms) { (void)ms; return s ? to_raw(40000) : to_raw(118000); }
static unsigned int one_glitch(int s, int ms) { return !s && !ms ? 1 : to_raw(30000); }
static unsigned int hot_and_dead(int s, int ms) { (void)ms; return s ? CAL : to_raw(118000); }
static unsigned int cool_and_dead(int s, int ms) { (void)ms; return s ? CAL : to_raw(30000); }
static unsigned int false_cool(int s, int ms) { (void)s; (void)ms; return filter(0, 0, CAL, CAL); }

static int bad_until, good_until;
static unsigned int bursts(int s, int ms)
{
	(void)s;
	if (ms >= good_until) {
		bad_until = ms + rand() % 501;
		good_until = bad_until + 1 + rand() % 400;
	}
	return ms < bad_until ? CAL : to_raw(118000);
}

/* three hot samples, @gap ms apart, with only unusable ones in between */
static bool sparse_votes(int gap)
{
	struct lvts_hwp_track t = { 0 };
	enum lvts_hwp_verdict v = LVTS_HWP_UNKNOWN;
	int ms;

	for (ms = 0; ms <= 2 * gap && v == LVTS_HWP_UNKNOWN; ms += 100) {
		enum lvts_hwp_class c[4] = { ms % gap ? LVTS_HWP_ECHO : LVTS_HWP_HOT };

		v = lvts_hwp_sweep(&t, c, 1, 1000000 + ms);
	}
	return v == LVTS_HWP_IS_HOT;
}

/* every mix of four raw samples (zero, calibration word, true value): hidden heat and false heat */
static void filter_mixes(int temp, int *cool, int *hot)
{
	const unsigned int kind[3] = { 0, CAL, to_raw(temp) };
	int i;

	for (*cool = *hot = i = 0; i < 81; i++) {
		unsigned int f = filter(kind[i % 3], kind[i / 3 % 3], kind[i / 9 % 3], kind[i / 27]);

		*cool += cls(f) == LVTS_HWP_COOL;
		*hot += cls(f) == LVTS_HWP_HOT;
	}
}

/* original register values from the phone, see the file */
static void journal(const char *path)
{
	FILE *f = fopen(path, "r");
	char line[256];
	unsigned int v[4];
	int boot, n, hottest, i, events = 0, usable = 0, echo = 0, bad = 0, given_up = 0;
	int kind[2][LVTS_HWP_CLASSES] = { 0 };
	struct lvts_hwp_false_log log = { 0 };
	long ms;

	CHECK("1: conversion matches the logged temperatures",
	      to_temp(0x3ff0) == 30244 && to_temp(0x8a93) == -261842 && to_temp(0x8960) == -257149);
	while (f && fgets(line, sizeof(line), f)) {
		if (*line == '#')
			continue;
		if (sscanf(line, "%d %d %ld %*s %x %x %x %x %d", &boot, &n, &ms, &v[0], &v[1], &v[2], &v[3], &hottest) != 8) {
			bad++;
			continue;
		}
		events++;
		/* boot 0 has the real times */
		if (!boot && !given_up && lvts_hwp_false_alarm(&log, ms))
			given_up = n;
		for (i = 0; i < 4; i++) {
			unsigned int cal = i & 1 ? 0x8960 : 0x8a93;
			enum lvts_hwp_class c = lvts_hwp_classify(REG(v[i]), cal, to_temp(v[i]), THR);

			kind[i & 1][c]++;
			usable += c == LVTS_HWP_COOL;
			echo += c == LVTS_HWP_ECHO;
			bad += c != LVTS_HWP_COOL && c != LVTS_HWP_ECHO;
		}
	}
	if (f)
		fclose(f);
	printf("INFO 1: %d original events, %d cool samples, %d calibration words, %d other\n",
	       events, usable, echo, bad);
	printf("INFO 1: calibration words: GPU0 %d, GPU1 %d of %d reads each\n",
	       kind[0][LVTS_HWP_ECHO], kind[1][LVTS_HWP_ECHO], 2 * events);
	printf("INFO 17: at the times in the journal, the comparator would be given up at event %d\n", given_up);
	CHECK("1: original journal samples, all cool or calibration words", events == 485 && !bad);
}

int main(int argc, char **argv)
{
	struct lvts_hwp_false_log log = { 0 };
	struct lvts_hwp_poll p = { 0 };
	int ms, i, worst, bad, cool, hot;
	enum lvts_hwp_verdict v;

	if (argc != 2)
		return 2;
	journal(argv[1]);

	CHECK("class: no valid bit", lvts_hwp_classify(to_raw(118000), CAL, 118000, THR) == LVTS_HWP_NOT_VALID);
	CHECK("class: zero is not 280 C", cls(0) == LVTS_HWP_ZERO);
	CHECK("class: calibration word", cls(CAL) == LVTS_HWP_ECHO);
	CHECK("class: other sensor's calibration word", cls(0x8960) == LVTS_HWP_COLD);
	CHECK("class: boundaries",
	      lvts_hwp_classify(REG(1), CAL, 101999, THR) == LVTS_HWP_COOL &&
	      lvts_hwp_classify(REG(1), CAL, 102000, THR) == LVTS_HWP_NEAR &&
	      lvts_hwp_classify(REG(1), CAL, 111999, THR) == LVTS_HWP_NEAR &&
	      lvts_hwp_classify(REG(1), CAL, 112000, THR) == LVTS_HWP_HOT &&
	      lvts_hwp_classify(REG(1), CAL, -40000, THR) == LVTS_HWP_COOL &&
	      lvts_hwp_classify(REG(1), CAL, -40001, THR) == LVTS_HWP_COLD);
	CHECK("class: no threshold, never hot", lvts_hwp_classify(REG(1), CAL, 200000, 0) == LVTS_HWP_COOL);

	CHECK("2: one zero", run(one_zero, 3, 1000, &ms) == LVTS_HWP_IS_COOL && ms <= 20);
	CHECK("3: only zeros", run(zeros, 3, 10000, &ms) == LVTS_HWP_UNKNOWN);
	CHECK("4: only calibration words", run(echoes, 3, 10000, &ms) == LVTS_HWP_UNKNOWN);

	for (worst = bad = i = 0; i < 10000; i++) {
		srand(i);
		v = run(random56, 3, 60000, &ms);
		bad += v != LVTS_HWP_IS_HOT || ms > 1000;
		worst = ms > worst ? ms : worst;
	}
	printf("INFO 5: 10000 seeds, worst delay %d ms\n", worst);
	CHECK("5: 56% bad reads at 118 C", !bad);

	for (worst = bad = i = 0; i < 10000; i++) {
		srand(i);
		bad_until = good_until = 0;
		v = run(bursts, 3, 60000, &ms);
		bad += v != LVTS_HWP_IS_HOT;
		worst = ms > worst ? ms : worst;
	}
	printf("INFO 6: 10000 seeds, worst delay %d ms\n", worst);
	CHECK("6: bursts of bad reads at 118 C", !bad);

	CHECK("7: one hot sensor", run(split, 3, 1000, &ms) == LVTS_HWP_IS_HOT);
	CHECK("7: one hot sensor, the other dead", run(hot_and_dead, 3, 1000, &ms) == LVTS_HWP_IS_HOT);
	CHECK("cool sensor, the other dead: not cool", run(cool_and_dead, 3, 10000, &ms) == LVTS_HWP_UNKNOWN);

	level = 111900;
	CHECK("9: 111.9 C", run(steady, 3, 1000, &ms) == LVTS_HWP_IS_COOL);
	level = 112020;	/* first raw step above 112 C */
	CHECK("9: 112 C", run(steady, 3, 1000, &ms) == LVTS_HWP_IS_HOT);
	level = 117000;
	CHECK("9: 117 C", run(steady, 3, 1000, &ms) == LVTS_HWP_IS_HOT);
	level = 101000;
	CHECK("10: 101 C", run(steady, 3, 1000, &ms) == LVTS_HWP_IS_COOL);
	level = 150000;
	CHECK("11: sustained above 130 C", run(steady, 3, 1000, &ms) == LVTS_HWP_IS_HOT);
	CHECK("11: single above 130 C", run(one_glitch, 3, 1000, &ms) == LVTS_HWP_IS_COOL && ms <= 220);

	CHECK("12: filtered, one zero", cls(filter(0, to_raw(30000), to_raw(30000), to_raw(30000))) == LVTS_HWP_COOL);
	CHECK("12: filtered, calibration words and 118 C",
	      !lvts_hwp_usable(cls(filter(CAL, CAL, to_raw(118000), to_raw(118000)))));
	filter_mixes(118000, &cool, &hot);
	/* 6 = the orders of two zeros and two calibration words */
	CHECK("12: that is the only mix that hides 118 C", cool == 6 && hot > 0);
	filter_mixes(30000, &cool, &hot);
	printf("INFO 12: at 30 C, %d of 81 mixes of zero, calibration word and true value read hot\n", hot);

	CHECK("votes: 4.9 s apart still count", sparse_votes(4900));
	CHECK("votes: 5.1 s apart do not", !sparse_votes(5100));

	/* Not a wanted result: heat hidden by the filter. Only the sampling can prevent this input. */
	v = run(false_cool, 3, 1000, &ms);
	printf("LIMIT 12: two zeros + two calibration words read %d mC and count as %s\n",
	       to_temp(filter(0, 0, CAL, CAL)), v == LVTS_HWP_IS_COOL ? "COOL (heat missed)" : "not cool");

	for (i = 0; i < 100; i++)
		if (lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 5000 + i % 10))
			break;
	CHECK("poll: many reads of one measurement", i == 100);
	CHECK("poll: three spaced hot reads", !lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 5250) &&
	      !lvts_hwp_poll_hot(&p, LVTS_HWP_ECHO, 5400) && lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 5500));
	memset(&p, 0, sizeof(p));
	lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 0);
	lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 250);
	lvts_hwp_poll_hot(&p, LVTS_HWP_COOL, 500);
	CHECK("poll: a cool read starts over", !lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 750));

	memset(&p, 0, sizeof(p));
	lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 10000);
	lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 11000);
	CHECK("poll: old votes expire", !lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 16001) &&
	      !lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 17000) && lvts_hwp_poll_hot(&p, LVTS_HWP_HOT, 18000));

	for (bad = i = 0; i < 9; i++)
		bad |= lvts_hwp_false_alarm(&log, i * 60000);
	CHECK("17: tenth false alarm in 10 min", !bad && lvts_hwp_false_alarm(&log, 599000));
	memset(&log, 0, sizeof(log));
	for (bad = i = 0; i < 1000; i++)
		bad |= lvts_hwp_false_alarm(&log, i * 165000ULL);
	CHECK("17: one every 165 s keeps the comparator", !bad);

	CHECK("blind limit", lvts_hwp_blind_hot(95000, THR) && !lvts_hwp_blind_hot(94999, THR) &&
	      lvts_hwp_blind_hot(50000, 55000) && !lvts_hwp_blind_hot(49999, 55000));
	return failed;
}
