// SPDX-License-Identifier: GPL-2.0-only
/*
 * Runs the whole patched lvts_thermal.c against simulated hardware (sim.h).
 *   driver_test SAMPLES  run the scenarios, one PASS/FAIL line each
 *   driver_test trace    register writes of every SoC other than MT6893 while probing
 *   driver_test missed   real 118 C on the GPU, 56 % bad reads: resets within 1 s of 400 runs
 * Built with -DOLD the last two also work on the driver before the patch.
 */
#include <stdarg.h>
#include <sys/wait.h>
#include <ucontext.h>
#include <unistd.h>
#include DT_IDS
#include DRIVER

/* ---- coroutines and time ---- */
#define TASKS 128
#define STACK (256 * 1024)
struct task { ucontext_t ctx; void (*fn)(void *); void *arg; u64 wake; bool used; char *stack; };
static struct task tasks[TASKS], *current;
static ucontext_t sched;
u64 sim_us;
char sim_log[1 << 20];
static size_t log_len;
int sim_spinlocks, sim_clk, system_highpri_wq;

#define DIE(...) do { printf("FAIL " __VA_ARGS__); puts(""); fflush(stdout); _exit(1); } while (0)

void sim_printk(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	if (log_len < sizeof(sim_log) - 1000)
		log_len += vsnprintf(sim_log + log_len, 1000, fmt, ap);
	va_end(ap);
}

static int logged(const char *text)
{
	const char *p = sim_log;
	int n = 0;

	while ((p = strstr(p, text))) {
		n++;
		p++;
	}
	return n;
}

static void entry(void)
{
	current->fn(current->arg);
	current->used = false;
	swapcontext(&current->ctx, &sched);
}

static struct task *spawn(void (*fn)(void *), void *arg, u64 wake)
{
	int i;

	for (i = 0; i < TASKS && tasks[i].used; i++)
		;
	if (i == TASKS)
		DIE("out of tasks");
	if (!tasks[i].stack)
		tasks[i].stack = malloc(STACK);
	tasks[i] = (struct task){ .fn = fn, .arg = arg, .wake = wake, .used = true, .stack = tasks[i].stack };
	getcontext(&tasks[i].ctx);
	tasks[i].ctx.uc_stack.ss_sp = tasks[i].stack;
	tasks[i].ctx.uc_stack.ss_size = STACK;
	makecontext(&tasks[i].ctx, entry, 0);
	return &tasks[i];
}

void sim_sleep(u64 us)
{
	if (sim_spinlocks)
		DIE("sleep with a spinlock held");
	if (!current)
		DIE("sleep outside a task");
	current->wake = sim_us + (us ? us : 1);
	swapcontext(&current->ctx, &sched);
}

static bool preempt;
void sim_preempt(void)
{
	if (preempt && current && !sim_spinlocks && rand() % 4 == 0)
		sim_sleep(rand() % 400);
}

/* ---- works ---- */
static struct delayed_work *works[32];
static int nworks;

void sim_init_work(struct delayed_work *w, void (*f)(struct work_struct *))
{
	memset(w, 0, sizeof(*w));
	w->work.func = f;
	works[nworks++] = w;
}

bool sim_queue(struct delayed_work *w, unsigned long delay)
{
	if (!w->work.func)
		DIE("work used before it was set up");
	if (w->pending || w->cancel)
		return false;
	w->pending = true;
	w->due = sim_us + delay * 1000;
	return true;
}

void cancel_delayed_work_sync(struct delayed_work *w)
{
	w->cancel = true;
	w->pending = false;
	while (w->running)
		sim_sleep(10);
	w->cancel = false;
}

static void run_work(void *arg)
{
	struct delayed_work *w = arg;

	w->work.func(&w->work);
	w->running = false;
}

/* ---- hardware ---- */
#define DOMS 2
static u32 regs[DOMS][0x1000 / 4], rgu[0x100 / 4];
void *sim_base, *sim_rgu = rgu;
const void *sim_match;
static struct platform_device pdev[DOMS];
static struct device_node node[DOMS];
static struct thermal_zone_device zones[DOMS][64];
static int nzones[DOMS];
static struct { irqreturn_t (*fn)(int, void *); void *data; bool off, running; } irq[DOMS];
static int probing;
static bool tracing, comparator, pm_noirq;
static int bad_access, rgu_on;
static u64 restart_at;

/* what the filtered measurement register of a sensor holds now */
typedef u32 (*model_fn)(int dom, int ctrl, int sensor);
static model_fn model;

#define GOLDEN 60
static u32 raw(int temp) { return 0x10000 | (u32)((GOLDEN * 500 + 250460LL - temp) * 16384 / 250460); }
static u32 cal(int s) { return 0x10000 | (s & 1 ? 0x8960 : 0x8a93); }

static int locate(const void *addr, int *off)
{
	int d;

	for (d = 0; d < DOMS; d++)
		if (addr >= (void *)regs[d] && addr < (void *)(regs[d] + ARRAY_SIZE(regs[d]))) {
			*off = (int)((const char *)addr - (const char *)regs[d]);
			return d;
		}
	return -1;
}

static void check_access(int d, int off)
{
	if ((off & 0xff) != 0xe4 && (!sim_clk || !regs[d][(off & ~0xff) / 4 + 0xe4 / 4]))
		bad_access++;
}

u32 readl(const void *addr)
{
	int off, d = locate(addr, &off), r;

	if (d < 0)
		return *(const u32 *)addr;
	check_access(d, off);
	r = off & 0xff;
	if (r == 0x4c)
		return BIT(7);
	if (r >= 0x90 && r <= 0x9c)
		return model(d, off >> 8, (r - 0x90) / 4);
	if (r >= 0xa0 && r <= 0xac)
		return tracing ? model(d, off >> 8, (r - 0xa0) / 4) : 0;
	return regs[d][off / 4];
}

void writel(u32 value, void *addr)
{
	int off, d = locate(addr, &off);

	if (d < 0) {
		*(u32 *)addr = value;
		if (rgu[0x30 / 4] & BIT(18))
			rgu_on++;
		return;
	}
	check_access(d, off);
	if (tracing)
		printf("  %03x = %08x\n", off, value);
	if ((off & 0xff) == 0x10)
		regs[d][off / 4] &= ~value;
	else
		regs[d][off / 4] = value;
}

#define REG(d, c, r) regs[d][((c) << 6) + (r) / 4]
static void event(int d, int c) { REG(d, c, 0x10) |= BIT(31); }

/* stage 3 comparator: selected sensor against PROTTC, every 2 ms */
static void comparator_task(void *arg)
{
	int d, c;

	(void)arg;
	for (;; sim_sleep(2000))
		for (d = 0; comparator && sim_clk && d < DOMS; d++)
			for (c = 0; c < 4; c++) {
				u32 thr = REG(d, c, 0xcc), v;

				if (!thr || !REG(d, c, 0xe4))
					continue;
				v = model(d, c, (REG(d, c, 0xc0) >> 18) & 3);
				if ((v & BIT(16)) && (v & 0xffff) <= thr)
					event(d, c);
			}
}

static void irq_thread(void *arg)
{
	int d = (int)(long)arg;

	irq[d].fn(1, irq[d].data);
	irq[d].running = false;
}

int sim_request_irq(irqreturn_t (*h)(int, void *), void *data)
{
	irq[probing].fn = h;
	irq[probing].data = data;
	return 0;
}

static int irq_domain;	/* the domain a disable_irq() call is about */
void disable_irq(int n)
{
	(void)n;
	irq[irq_domain].off = true;
	while (irq[irq_domain].running)
		sim_sleep(10);
}

static void run_until(u64 end)
{
	for (;;) {
		u64 next = end;
		struct task *t = NULL;
		int i, c;

		for (i = 0; i < DOMS; i++)
			for (c = 0; c < 4; c++)
				if (irq[i].fn && !irq[i].off && !irq[i].running && !pm_noirq &&
				    (REG(i, c, 0x0c) & REG(i, c, 0x10))) {
					irq[i].running = true;
					spawn(irq_thread, (void *)(long)i, sim_us + 50);
				}
		for (i = 0; i < nworks; i++)
			if (works[i]->pending && !works[i]->running) {
				if (works[i]->due <= sim_us) {
					works[i]->pending = false;
					works[i]->running = true;
					spawn(run_work, works[i], sim_us);
				} else if (works[i]->due < next) {
					next = works[i]->due;
				}
			}
		for (i = 0; i < TASKS; i++)
			if (tasks[i].used && tasks[i].wake <= next && (!t || tasks[i].wake < t->wake)) {
				t = &tasks[i];
				next = t->wake;
			}
		if (next > sim_us)
			sim_us = next;
		if (t && t->wake <= sim_us) {
			current = t;
			swapcontext(&sched, &t->ctx);
			current = NULL;
			if (restart_at)
				return;
		} else if (sim_us >= end) {
			return;
		}
	}
}

static void run_ms(u64 ms) { run_until(sim_us + ms * 1000); }

void emergency_restart(void)
{
	restart_at = sim_us;
	swapcontext(&current->ctx, &sched);
}

/* ---- device stubs ---- */
int of_property_read_u32(struct device_node *np, const char *name, u32 *v)
{
	(void)np; (void)name;
	if (tracing)
		return -EINVAL;
	*v = 117000;
	return 0;
}

u8 *sim_efuse(size_t *len)
{
	u8 *e = calloc(1, 0x58);
	int i;

	/* one calibration word every four bytes; golden temperature in byte 3 (MT6893) */
	for (i = 0; i + 2 < 0x58; i += 4) {
		u32 w = cal(i / 4 + 1);

		e[i] = w & 0xff;
		e[i + 1] = w >> 8 & 0xff;
		e[i + 3] = GOLDEN;
	}
	e[0] = GOLDEN;
	*len = 0x58;
	return e;
}

struct thermal_zone_device *devm_thermal_of_zone_register(struct device *d, int id, void *priv,
							  const struct thermal_zone_device_ops *ops)
{
	struct thermal_zone_device *tz = &zones[probing][nzones[probing]++];

	(void)d;
	*tz = (struct thermal_zone_device){ .priv = priv, .ops = ops, .dom = probing, .id = id, .registered = true };
	return tz;
}

int thermal_zone_get_temp(struct thermal_zone_device *tz, int *t)
{
	int ret;

	mutex_lock(&tz->lock);
	ret = tz->ops->get_temp(tz, t);
	mutex_unlock(&tz->lock);
	return ret;
}

static bool polling = true;
static int zone_max = INT_MIN, zone_errors;
static void poll_task(void *arg)
{
	struct thermal_zone_device *tz = arg;
	int t;

	for (;; sim_sleep(tz->dom ? 1000000 : 250000)) {
		if (!polling)
			continue;
		if (thermal_zone_get_temp(tz, &t))
			zone_errors++;
		else if (t > zone_max)
			zone_max = t;
	}
}

static int call_ret;
static bool call_done;
static void call_probe(void *arg) { call_ret = lvts_probe(arg); call_done = true; }
static void sim_call(void (*fn)(void *), void *arg)
{
	call_done = false;
	spawn(fn, arg, sim_us);
	while (!call_done && !restart_at)
		run_ms(1);
}

static void probe(int d, const struct lvts_data *data)
{
	node[d].unused = 0;
	pdev[d].dev = (struct device){ .of_node = &node[d], .name = d ? "ap" : "mcu" };
	probing = d;
	sim_match = data;
	sim_base = regs[d];
	sim_call(call_probe, &pdev[d]);
	if (call_ret)
		DIE("probe: %d", call_ret);
}

static void boot(void)
{
	int d, i;

	spawn(comparator_task, NULL, 0);
	rgu[0x30 / 4] = BIT(18);	/* as the bootloader leaves it */
	probe(0, &mt6893_lvts_mcu_data);
	probe(1, &mt6893_lvts_ap_data);
	rgu_on = 0;
	for (d = 0; d < DOMS; d++)
		for (i = 0; i < nzones[d]; i++)
			spawn(poll_task, &zones[d][i], sim_us + 1000 * (i + 10 * d));
}

static struct lvts_ctrl *ctrl(int d, int c)
{
	return &((struct lvts_domain *)pdev[d].dev.drvdata)->lvts_ctrl[c];
}

/* ---- sensor models ---- */
#define GPU(d, c) ((d) == 1 && (c) == 1)
static int gpu_temp = 30000, all_temp = 30000, bad_percent, only_sensor = -1;
static u64 bad_until, good_until;
static bool dead_gpu, zero_gpu, novalid_gpu, bursty;

static int snapshot[4];	/* original GPU0, GPU1 values, now and 1 ms later */
static u64 snapshot_at;

static u32 gpu_model(int d, int c, int s)
{
	int t = GPU(d, c) && (only_sensor < 0 || only_sensor == s) ? gpu_temp : all_temp;

	if (GPU(d, c)) {
		/* only two snapshots exist: repeat them in turn */
		if (snapshot_at && s < 2)
			return 0x10000 | snapshot[(sim_us - snapshot_at) / 1000 % 2 * 2 + s];
		if (zero_gpu)
			return 0x10000;
		if (novalid_gpu)
			return raw(t) & 0xffff;
		if (dead_gpu)
			return ctrl(1, 1)->calibration[s] | 0x10000;
		if (bursty) {
			if (sim_us >= good_until) {
				bad_until = sim_us + rand() % 500001;
				good_until = bad_until + 1000 + rand() % 400000;
			}
			if (sim_us < bad_until)
				return ctrl(1, 1)->calibration[s] | 0x10000;
		}
	}
	if (rand() % 100 < bad_percent && pdev[d].dev.drvdata)
		return ctrl(d, c)->calibration[s] | 0x10000;
	return raw(t);
}

/* ---- scenarios ---- */
#define EXPECT(cond) do { if (!(cond)) { printf("  line %d: %s\n", __LINE__, #cond); return false; } } while (0)

#ifndef OLD
static bool all_armed(void)
{
	int d, c;

	for (d = 0; d < DOMS; d++)
		for (c = 0; c < (d ? 4 : 3); c++)
			if (!ctrl(d, c)->hwp_armed || !(REG(d, c, 0x0c) & BIT(31)) || !REG(d, c, 0xcc))
				return false;
	return true;
}

/* never reset, all armed, TOPRGU request never switched on, no access with the clock off */
static bool healthy(void) { return !restart_at && all_armed() && !rgu_on && !bad_access; }

static bool registers(void)
{
	int d, c;

	boot();
	for (d = 0; d < DOMS; d++)
		for (c = 0; c < (d ? 4 : 3); c++) {
			EXPECT(REG(d, c, 0x38) == 0x492);
			EXPECT(REG(d, c, 0x04) == 0x10000c);
			EXPECT(REG(d, c, 0x08) == 0x10001);
		}
	EXPECT(hw_reset_mode == 3);
	run_ms(15000);
	EXPECT(healthy());
	EXPECT(!(rgu[0x30 / 4] & BIT(18)));
	return true;
}

/* rates of the live GPU dumps: about 55 % calibration words, an event every 165 s */
static bool idle_with_events(void)
{
	int i;

	bad_percent = 55;
	boot();
	run_ms(20000);
	for (i = 0; i < 40; i++) {
		event(1, 1);
		run_ms(165000);
		EXPECT(healthy());
	}
	EXPECT(ctrl(1, 1)->hwp_false == 40 && !ctrl(1, 1)->hwp_polled && !ctrl(1, 1)->hwp_degradations);
	EXPECT(zone_max < 31000);
	return true;
}

static const char *journal_path;
static bool journal(void)
{
	FILE *f = fopen(journal_path, "r");
	char line[256];
	int boot_no, n, hottest, events = 0, unreadable = 0;

	EXPECT(f);
	boot();
	run_ms(15000);
	while (fgets(line, sizeof(line), f)) {
		if (*line == '#')
			continue;
		EXPECT(sscanf(line, "%d %d %*s %*s %x %x %x %x %d", &boot_no, &n, &snapshot[0], &snapshot[1],
			      &snapshot[2], &snapshot[3], &hottest) == 7);
		snapshot_at = sim_us;
		event(1, 1);
		run_ms(10000);
		if (restart_at)
			printf("  boot %d event %d\n", boot_no, n);
		EXPECT(!restart_at);
		unreadable += ctrl(1, 1)->hwp_degraded;
		snapshot_at = 0;
		run_ms(155000);
		EXPECT(healthy() && !ctrl(1, 1)->hwp_polled);
		events++;
	}
	fclose(f);
	printf("INFO 1: %d original events replayed, %d of them unreadable for 10 s if only their two snapshots repeat\n",
	       events, unreadable);
	EXPECT(events == 485 && ctrl(1, 1)->hwp_false == 485);
	EXPECT(zone_max < 35000);
	return true;
}

static bool rearm_quickly(void)
{
	boot();
	run_ms(15000);
	event(1, 1);
	run_ms(1);
	EXPECT(!ctrl(1, 1)->hwp_armed);
	run_ms(20);
	EXPECT(healthy());
	EXPECT(!(REG(1, 1, 0x10) & BIT(31)));
	return true;
}

static bool dead_controller(bool *how, bool warm)
{
	boot();
	run_ms(15000);
	if (warm) {
		gpu_temp = 96000;
		run_ms(1500);
	}
	*how = true;
	event(1, 1);
	run_ms(4500);
	EXPECT(!restart_at);
	EXPECT(ctrl(1, 1)->hwp_checking && !ctrl(1, 1)->hwp_degraded && !ctrl(1, 1)->hwp_false);
	run_ms(1500);
	if (warm) {
		EXPECT(restart_at);
		return true;
	}
	EXPECT(!restart_at && ctrl(1, 1)->hwp_degraded);
	run_ms(60000);
	EXPECT(!restart_at && ctrl(1, 1)->hwp_degraded && logged("degraded") == 1);
	EXPECT(zone_max < 31000 && zone_errors);
	*how = false;
	run_ms(1000);
	EXPECT(!ctrl(1, 1)->hwp_degraded && healthy());
	return true;
}
static bool zeros(void) { return dead_controller(&zero_gpu, false); }
static bool echoes(void) { return dead_controller(&dead_gpu, false); }
static bool never_valid(void) { return dead_controller(&novalid_gpu, false); }
static bool dead_when_warm(void) { return dead_controller(&dead_gpu, true); }

static bool dead_then_soc_hot(void)
{
	boot();
	run_ms(15000);
	dead_gpu = true;
	event(1, 1);
	run_ms(8000);
	EXPECT(!restart_at && ctrl(1, 1)->hwp_degraded);
	all_temp = 96000;
	run_ms(1500);
	EXPECT(restart_at);
	return true;
}

/* no event: the comparator sees a calibration word as cold */
static bool dies_hot_without_event(void)
{
	boot();
	run_ms(15000);
	comparator = true;
	gpu_temp = 100000;
	run_ms(3000);
	EXPECT(!restart_at);
	dead_gpu = true;
	run_ms(9000);
	EXPECT(restart_at && !logged("stage 3 ap"));
	return true;
}

static bool dies_cool_without_event(void)
{
	boot();
	run_ms(15000);
	dead_gpu = true;
	run_ms(9000);
	EXPECT(!restart_at && ctrl(1, 1)->hwp_degraded && logged("degraded") == 1);
	EXPECT(ctrl(1, 1)->hwp_armed);
	dead_gpu = false;
	run_ms(2000);
	EXPECT(!ctrl(1, 1)->hwp_checking && !ctrl(1, 1)->hwp_false && healthy());
	return true;
}

/* 155 C for one sweep every 6 s and nothing usable in between, on a cool SoC */
static bool sparse_glitches(void)
{
	int i;

	boot();
	run_ms(15000);
	polling = false;
	for (i = 0; i < 20; i++) {
		/* a cool reading keeps the last good one from being evidence of its own */
		event(1, 1);
		gpu_temp = 155000;
		run_ms(3);
		gpu_temp = 30000;
		run_ms(8);
		dead_gpu = true;
		run_ms(4000);
		dead_gpu = false;
		run_ms(2000);
		EXPECT(!restart_at);
	}
	return true;
}

/*
 * A check started by a failed read is under way when heat and its one event arrive. Whatever
 * the moment, samples from before the event must not dismiss it.
 */
static bool event_meets_check(void)
{
	int us, status, missed = 0;

	for (us = 0; us < 20000; us += 20) {
		fflush(stdout);
		if (!fork()) {
			srand(us);
			boot();
			run_ms(15000);
			polling = false;
			run_ms(1100);
			preempt = true;
			lvts_hwp_start_check(ctrl(1, 1), 0);
			run_until(sim_us + us);
			gpu_temp = 118000;
			event(1, 1);
			run_ms(1000);
			_exit(!restart_at);
		}
		wait(&status);
		missed += !!status;
	}
	printf("INFO %d of 1000 offsets missed\n", missed);
	EXPECT(!missed);
	return true;
}

static bool degraded_then_hot(void)
{
	boot();
	run_ms(15000);
	dead_gpu = true;
	event(1, 1);
	run_ms(8000);
	dead_gpu = false;
	gpu_temp = 118000;
	run_ms(1000);
	EXPECT(restart_at);
	return true;
}

static bool heat(int seeds, bool burst, bool stage3, int limit_ms)
{
	int seed, fd[2], status, late = 0, missed = 0;
	u64 delay, worst = 0;

	for (seed = 0; seed < seeds; seed++) {
		if (pipe(fd))
			return false;
		if (!fork()) {
			srand(seed);
			bad_percent = burst ? 0 : 56;
			boot();
			run_ms(15000);
			bursty = burst;
			comparator = true;
			polling = !stage3;
			gpu_temp = 118000;
			delay = sim_us;
			if (stage3)
				event(1, 1);
			run_ms(60000);
			delay = restart_at ? restart_at - delay : 0;
			if (write(fd[1], &delay, sizeof(delay)) != sizeof(delay))
				_exit(1);
			_exit(0);
		}
		wait(&status);
		if (status || read(fd[0], &delay, sizeof(delay)) != sizeof(delay))
			return false;
		close(fd[0]);
		close(fd[1]);
		missed += !delay;
		late += delay > limit_ms * 1000ULL;
		worst = delay > worst ? delay : worst;
	}
	printf("INFO %d runs: %d missed, worst delay %llu ms\n", seeds, missed, (unsigned long long)worst / 1000);
	return !missed && !late;
}
static bool heat_random(void) { return heat(300, false, true, 1000); }
static bool heat_bursts(void) { return heat(300, true, true, 60000); }

/* the comparator watches GPU1 (sensor 1); GPU0 alone gets hot */
static bool heat_unselected(void)
{
	boot();
	run_ms(15000);
	comparator = true;
	only_sensor = 0;
	gpu_temp = 118000;
	run_ms(4000);
	EXPECT(restart_at && logged("zone polling") && !logged("stage 3 mcu") && !logged("stage 3 ap"));
	return true;
}

static bool heat_selected(void)
{
	boot();
	run_ms(15000);
	comparator = true;
	polling = false;
	only_sensor = 1;
	gpu_temp = 118000;
	run_ms(100);
	EXPECT(restart_at && logged("stage 3 and sensors"));
	return true;
}

static bool level(int temp, bool restart)
{
	boot();
	run_ms(15000);
	gpu_temp = temp;
	run_ms(1000);
	event(1, 1);
	run_ms(10000);
	EXPECT(!restart == !restart_at);
	EXPECT(restart || (healthy() && ctrl(1, 1)->hwp_false == 1));
	return true;
}
static bool level_101(void) { return level(101000, false); }
static bool level_111_9(void) { return level(111900, false); }
static bool level_112(void) { return level(112020, true); }
static bool level_150(void) { return level(150000, true); }

static bool single_glitch(void)
{
	int i;

	boot();
	run_ms(15000);
	for (i = 0; i < 20; i++) {
		/* 155 C, as from two zeros and two good samples, for one measurement */
		gpu_temp = 155000;
		event(1, 1);
		run_ms(3);
		gpu_temp = 30000;
		run_ms(100000);
		EXPECT(healthy());
	}
	return true;
}

/* one stuck measurement read many times in a row must not look like three */
static void read_burst(void *arg)
{
	int i, t;

	for (i = 0; i < 50; i++)
		thermal_zone_get_temp(arg, &t);
	call_done = true;
}
static bool fast_readers(void)
{
	boot();
	run_ms(15000);
	polling = false;
	gpu_temp = 155000;
	sim_call(read_burst, &zones[1][2]);
	EXPECT(!restart_at);
	return true;
}

static bool arm_late(void)
{
	all_temp = gpu_temp = 105000;
	boot();
	run_ms(300000);
	EXPECT(!restart_at && !ctrl(1, 1)->hwp_armed && !ctrl(1, 1)->hwp_false);
	all_temp = gpu_temp = 60000;
	run_ms(12000);
	EXPECT(healthy());
	return true;
}

static bool boot_hot(void)
{
	gpu_temp = 118000;
	boot();
	run_ms(4000);
	EXPECT(restart_at);
	return true;
}

static bool dead_from_boot(void)
{
	dead_gpu = true;
	boot();
	run_ms(120000);
	EXPECT(!restart_at && ctrl(1, 1)->hwp_degraded && !ctrl(1, 0)->hwp_degraded);
	EXPECT(ctrl(0, 0)->hwp_armed && !ctrl(1, 0)->hwp_armed);
	all_temp = 96000;	/* the CPUs still have a voice */
	run_ms(1500);
	EXPECT(restart_at);
	return true;
}

static bool event_during_check(void)
{
	boot();
	run_ms(15000);
	event(1, 1);
	run_ms(8);
	EXPECT(ctrl(1, 1)->hwp_checking);
	event(1, 1);
	run_ms(100);
	EXPECT(healthy() && ctrl(1, 1)->hwp_false == 2);
	return true;
}

static void call_suspend(void *arg) { lvts_suspend(arg); call_done = true; }
static void call_resume(void *arg) { lvts_resume(arg); call_done = true; }
static bool suspend_during_check(void)
{
	int d;

	boot();
	run_ms(15000);
	dead_gpu = true;
	event(1, 1);
	run_ms(8);
	EXPECT(ctrl(1, 1)->hwp_checking);
	polling = false;	/* the thermal core stops polling, then come the noirq callbacks */
	run_ms(20);
	pm_noirq = true;
	sim_call(call_suspend, &pdev[1].dev);
	for (d = 0; d < nworks; d++)
		if (works[d]->pending && works[d]->due < sim_us + 1)
			run_ms(1);
	/* the single simulated clock is shared: stop the other domain too */
	sim_clk = 1;
	sim_call(call_suspend, &pdev[0].dev);
	EXPECT(!sim_clk);
	run_ms(30000);
	EXPECT(!bad_access && !restart_at);
	EXPECT(!ctrl(1, 1)->hwp_armed && !ctrl(0, 0)->hwp_armed);

	dead_gpu = false;
	sim_call(call_resume, &pdev[0].dev);
	sim_call(call_resume, &pdev[1].dev);
	pm_noirq = false;
	polling = true;
	run_ms(3000);
	EXPECT(!ctrl(1, 1)->hwp_checking && healthy());
	return true;
}

static int cached_ret, cached_temp;
static void cached_read(void *arg)
{
	cached_ret = thermal_zone_get_temp(arg, &cached_temp);
	call_done = true;
}

static void core_resume(void *arg)
{
	int d, i, t;

	/* thermal_pm_notify(): every zone is read at once */
	for (d = 0; d < DOMS; d++)
		for (i = 0; i < nzones[d]; i++)
			thermal_zone_get_temp(&zones[d][i], &t);
	call_done = true;
}

/* suspend for @ms and resume, in the order of the PM core; zone polling stays as it was */
static void suspend_for(int ms)
{
	bool was_polling = polling;

	polling = false;
	run_ms(15);	/* reads under way end before the thermal core lets go */
	pm_noirq = true;
	sim_call(call_suspend, &pdev[1].dev);
	sim_clk = 1;
	sim_call(call_suspend, &pdev[0].dev);
	bad_access = 0;
	run_ms(ms);
	if (bad_access)
		DIE("register access while suspended");
	sim_call(call_resume, &pdev[0].dev);
	sim_call(call_resume, &pdev[1].dev);
	pm_noirq = false;
	polling = was_polling;
}

/*
 * lvts_suspend() waits for the window of samples under way. What can be left over: hot samples
 * of a window without a verdict, and cool ones of a degraded controller, which gets one sweep
 * per run.
 *
 * Two hot samples, a short suspend and one hot sample are not three samples of one check.
 */
static bool suspend_drops_hot_check_samples(void)
{
	struct lvts_hwp_track *track;

	boot();
	run_ms(15000);
	polling = false;
	track = &ctrl(1, 1)->hwp_track;
	event(1, 1);
	gpu_temp = 155000;
	run_ms(8);
	dead_gpu = true;
	run_ms(140);
	EXPECT(ctrl(1, 1)->hwp_checking && track->hot[0] == 2);
	suspend_for(300);
	dead_gpu = false;
	while (ctrl(1, 1)->samples[LVTS_HWP_HOT] < 6 && !restart_at)
		run_ms(1);
	EXPECT(!restart_at && track->hot[0] == 1);
	gpu_temp = 30000;
	run_ms(3000);
	EXPECT(healthy() && !ctrl(1, 1)->hwp_checking);
	return true;
}

/* Two cool samples, a short suspend and one (false) cool sample must not dismiss heat */
static bool suspend_drops_cool_check_samples(void)
{
	struct lvts_hwp_track *track;
	unsigned int cool;

	boot();
	run_ms(15000);
	polling = false;
	track = &ctrl(1, 1)->hwp_track;
	dead_gpu = true;
	event(1, 1);
	run_ms(6000);
	EXPECT(ctrl(1, 1)->hwp_degraded);
	dead_gpu = false;
	while (track->calm[0] < 2)
		run_ms(1);
	suspend_for(300);
	EXPECT(ctrl(1, 1)->hwp_checking);
	cool = ctrl(1, 1)->samples[LVTS_HWP_COOL];
	while (ctrl(1, 1)->samples[LVTS_HWP_COOL] == cool)
		run_ms(1);
	EXPECT(ctrl(1, 1)->hwp_checking && !ctrl(1, 1)->hwp_false);
	gpu_temp = 118000;
	run_ms(1000);
	EXPECT(restart_at);
	return true;
}

/*
 * Zone votes are kept on purpose. They cannot restart a cool phone: that takes a hot reading
 * after the resume, a cool one clears them, and their age includes the suspend.
 */
static bool suspend_keeps_zone_votes(void)
{
	struct lvts_sensor *gpu;
	int t;

	boot();
	run_ms(15000);
	gpu = &ctrl(1, 1)->sensors[0];
	gpu_temp = 155000;
	while (gpu->poll.hot < 2 && !restart_at)
		run_ms(10);
	EXPECT(!restart_at);
	gpu_temp = 30000;
	suspend_for(300);
	EXPECT(gpu->poll.hot == 2 && !restart_at);
	sim_call(core_resume, NULL);
	EXPECT(!restart_at && !gpu->poll.hot);

	run_ms(3000);	/* arming reads the zones too */
	EXPECT(healthy());
	gpu_temp = 155000;
	while (gpu->poll.hot < 2 && !restart_at)
		run_ms(10);
	EXPECT(!restart_at);
	polling = false;
	suspend_for(LVTS_HWP_VOTE_MS + 100);
	sim_call(core_resume, NULL);
	EXPECT(!restart_at && gpu->poll.hot == 1);
	return true;
}

/*
 * Why they are kept: awake for 600 ms at a time, before stage 3 is armed again, a GPU zone
 * gets one read per wake-up. Without the votes real heat would never be seen.
 */
static bool heat_across_short_wakeups(void)
{
	int i;

	boot();
	run_ms(15000);
	polling = false;
	gpu_temp = 118000;
	for (i = 0; i < 10 && !restart_at; i++) {
		suspend_for(300);
		sim_call(core_resume, NULL);
		if (!restart_at)
			run_ms(600);
	}
	EXPECT(restart_at && i == 3 && logged("zone polling"));
	return true;
}

/* unreadable since 100 C, awake for 2 s at a time: the 5 s must add up */
static bool unreadable_across_short_wakeups(void)
{
	int i;

	boot();
	run_ms(15000);
	gpu_temp = 100000;
	run_ms(3000);
	dead_gpu = true;
	run_ms(1500);
	EXPECT(!restart_at && ctrl(1, 1)->hwp_checking);
	for (i = 0; i < 10 && !restart_at; i++) {
		suspend_for(300);
		sim_call(core_resume, NULL);
		if (!restart_at)
			run_ms(2000);
	}
	EXPECT(restart_at && i <= 4);
	return true;
}

/* ...but not the suspended time: nothing could be measured then */
static bool long_suspend_is_not_unreadable_time(void)
{
	boot();
	run_ms(15000);
	event(1, 1);
	run_ms(3);
	dead_gpu = true;
	run_ms(1000);
	EXPECT(ctrl(1, 1)->hwp_checking);
	suspend_for(3600000);
	run_ms(1000);
	EXPECT(!restart_at && !ctrl(1, 1)->hwp_degraded);
	return true;
}

/* A reading from before a suspend is reported only while it is under 1 s old, and is no vote */
static bool cached_reading_across_suspend(void)
{
	struct lvts_sensor *gpu;
	int i, ret = 0;

	boot();
	run_ms(15000);
	gpu = &ctrl(1, 1)->sensors[0];
	gpu_temp = 113000;	/* hot, one vote */
	while (!gpu->poll.hot)
		run_ms(1);
	dead_gpu = true;
	for (i = 0; i < 2; i++) {
		suspend_for(i ? 1000 : 200);
		polling = false;
		cached_ret = -1;
		sim_call(cached_read, &zones[1][2]);
		ret = cached_ret;
		EXPECT(i ? ret == -EAGAIN : !ret && cached_temp > 112000);
		EXPECT(gpu->poll.hot == 1 && !restart_at);
	}
	/* arming is tried 1 s after the resume: never on such a reading */
	run_ms(1500);
	EXPECT(!ctrl(1, 1)->hwp_armed);
	return true;
}

static void call_remove(void *arg) { lvts_remove(arg); call_done = true; }
static bool remove_during_check(void)
{
	boot();
	run_ms(15000);
	dead_gpu = true;
	event(1, 1);
	run_ms(8);
	polling = false;
	run_ms(20);
	event(1, 1);
	irq_domain = 1;
	sim_call(call_remove, &pdev[1]);
	event(1, 0);
	/* an ordinary threshold interrupt too: the handler must not run any more */
	REG(1, 0, 0x0c) |= BIT(3);
	REG(1, 0, 0x10) |= BIT(3);
	polling = true;	/* the zones outlive lvts_remove(); reads fail and must start nothing */
	bad_access = 0;
	run_ms(100);
	EXPECT(!irq[1].running && irq[1].off);
	for (int i = 0; i < nworks; i++)
		EXPECT(works[i]->work.func != lvts_hwp_check_work || !works[i]->pending ||
		       container_of(works[i], struct lvts_ctrl, hwp_check)->domain == pdev[0].dev.drvdata);
	polling = false;
	run_ms(5000);	/* zone reads still under way finish */
	bad_access = 0;
	run_ms(30000);
	EXPECT(!bad_access && !restart_at);
	EXPECT(ctrl(0, 0)->hwp_armed);
	return true;
}

/* zone reads fail and start checks while lvts_remove() or lvts_suspend() runs */
static bool stop_races(void)
{
	int seed, status, i, bad = 0;

	for (seed = 0; seed < 600; seed++) {
		fflush(stdout);
		if (!fork()) {
			bool left = false;

			srand(seed);
			boot();
			run_ms(15000);
			dead_gpu = true;
			preempt = true;
			run_ms(rand() % 2500);
			irq_domain = 1;
			sim_call(seed & 1 ? call_suspend : call_remove, seed & 1 ? (void *)&pdev[1].dev : &pdev[1]);
			sim_clk = 1;
			run_ms(1500);
			for (i = 0; i < nworks; i++)
				if (works[i]->work.func == lvts_hwp_check_work && (works[i]->pending || works[i]->running) &&
				    container_of(works[i], struct lvts_ctrl, hwp_check)->domain == pdev[1].dev.drvdata)
					left = true;
			_exit(left || ctrl(1, 1)->hwp_armed || restart_at);
		}
		wait(&status);
		bad += !!status;
	}
	printf("INFO %d of 600 runs left something running\n", bad);
	EXPECT(!bad);
	return true;
}

/* random events, bad reads, suspends and task switches; then heat must still restart */
static bool stress(void)
{
	int seed, status, i, bad = 0;

	for (seed = 0; seed < 300; seed++) {
		fflush(stdout);
		if (!fork()) {
			srand(seed);
			preempt = true;
			boot();
			run_ms(15000);
			for (i = 0; i < 9 && !restart_at; i++) {
				bad_percent = rand() % 90;
				if (rand() % 3)
					event(1, 1);
				run_ms(rand() % 200);
				dead_gpu = rand() % 4 == 0;
				if (rand() % 3 == 0) {
					polling = false;
					run_ms(20);
					pm_noirq = true;
					sim_call(call_suspend, &pdev[1].dev);
					sim_call(call_suspend, &pdev[0].dev);
					bad_access = 0;
					run_ms(5000);
					if (bad_access)
						_exit(2);
					sim_call(call_resume, &pdev[0].dev);
					sim_call(call_resume, &pdev[1].dev);
					pm_noirq = false;
					polling = true;
				}
				run_ms(rand() % 3000);
			}
			dead_gpu = false;
			bad_percent = 0;
			run_ms(15000);
			if (restart_at || !(all_armed() || ctrl(1, 1)->hwp_polled) || rgu_on)
				_exit(3);
			polling = false;
			comparator = true;
			bad_percent = 56;
			gpu_temp = 118000;
			run_ms(2000);
			_exit(restart_at ? 0 : 4);
		}
		wait(&status);
		if (status && !bad++)
			printf("INFO first failure: seed %d, code %d\n", seed, WEXITSTATUS(status));
	}
	printf("INFO %d of 300 runs failed\n", bad);
	EXPECT(!bad);
	return true;
}

static bool false_alarm_limit(void)
{
	int i;

	boot();
	run_ms(15000);
	for (i = 0; i < 10; i++) {
		EXPECT(!ctrl(1, 1)->hwp_polled);
		event(1, 1);
		run_ms(50000);
	}
	EXPECT(ctrl(1, 1)->hwp_polled && !ctrl(1, 1)->hwp_armed && ctrl(1, 0)->hwp_armed);
	event(1, 1);
	run_ms(60000);
	EXPECT(ctrl(1, 1)->hwp_false == 10 && logged("comparator off") == 1 && !restart_at);
	polling = false;
	gpu_temp = 118000;
	run_ms(500);
	EXPECT(restart_at && logged("sensor check"));
	return true;
}

/* hw_reset_mode 1 only logs, whatever the sensors say */
static bool mode_1(void)
{
	hw_reset_mode = 1;
	boot();
	run_ms(15000);
	comparator = true;
	gpu_temp = 118000;
	run_ms(10000);
	EXPECT(!restart_at && logged("stage 3 (hardware reset) temperature reached") == 1);
	return true;
}

/* mode 2 is not used, but must still hand over to the hardware as before */
static bool mode_2(void)
{
	hw_reset_mode = 2;
	boot();
	run_ms(15000);
	EXPECT(rgu_on && (rgu[0x30 / 4] & BIT(18)) && all_armed());
	return true;
}

static bool mode_3_test_threshold(void)
{
	hw_reset_temp = 55000;
	boot();
	run_ms(15000);
	EXPECT(healthy());
	gpu_temp = 49000;
	run_ms(5000);
	EXPECT(!restart_at);
	gpu_temp = 51000;
	run_ms(4000);
	EXPECT(restart_at);
	return true;
}

static bool status_file(void)
{
	static char buf[4096];

	boot();
	run_ms(15000);
	EXPECT(lvts_attr_visible((struct kobject *)&pdev[1].dev, &dev_attr_hwp_status.attr, 0) == 0444);
	EXPECT(hwp_status_show(&pdev[1].dev, NULL, buf) > 0);
	EXPECT(strstr(buf, "ctrl3 armed=1 checking=0 degraded=0 polled=0 false_alarms=0"));
	return true;
}

static const struct { const char *name; bool (*fn)(void); } cases[] = {
	{ "sampling registers, armed, TOPRGU request off", registers },
	{ "1/2: 30 C, 55% calibration words, false event every 165 s", idle_with_events },
	{ "1: original journal events", journal },
	{ "false event: armed again within 20 ms", rearm_quickly },
	{ "3: continuous zeros", zeros },
	{ "4: continuous calibration words", echoes },
	{ "13: valid bit never set", never_valid },
	{ "unreadable after 96 C", dead_when_warm },
	{ "unreadable at 100 C, no event", dies_hot_without_event },
	{ "unreadable at 30 C, no event", dies_cool_without_event },
	{ "sparse 155 C glitches", sparse_glitches },
	{ "heat event at any moment of a running check", event_meets_check },
	{ "degraded, then heat elsewhere", dead_then_soc_hot },
	{ "degraded, then readable and hot", degraded_then_hot },
	{ "5: 118 C, 56% calibration words, within 1 s", heat_random },
	{ "6: 118 C, bad bursts up to 500 ms", heat_bursts },
	{ "7: 118 C on the selected sensor only", heat_selected },
	{ "8: 118 C on the other sensor only", heat_unselected },
	{ "9: 111.9 C steady", level_111_9 },
	{ "9: 112 C steady", level_112 },
	{ "10: 101 C steady with an event", level_101 },
	{ "11: 150 C sustained", level_150 },
	{ "11: single 155 C measurements", single_glitch },
	{ "many reads of one 155 C measurement", fast_readers },
	{ "14: 105 C for 5 min, then cooling", arm_late },
	{ "118 C at boot, before arming", boot_hot },
	{ "GPU unreadable from boot", dead_from_boot },
	{ "15: event during a check", event_during_check },
	{ "16: suspend and resume during a check", suspend_during_check },
	{ "suspend: hot check samples are dropped", suspend_drops_hot_check_samples },
	{ "suspend: cool check samples are dropped", suspend_drops_cool_check_samples },
	{ "suspend: zone votes are kept, and safe", suspend_keeps_zone_votes },
	{ "suspend: 118 C across 600 ms wake-ups", heat_across_short_wakeups },
	{ "suspend: unreadable at 100 C across 2 s wake-ups", unreadable_across_short_wakeups },
	{ "suspend: an hour asleep is not unreadable time", long_suspend_is_not_unreadable_time },
	{ "suspend: cached reading", cached_reading_across_suspend },
	{ "16: removal during a check", remove_during_check },
	{ "16: failing reads during suspend and removal", stop_races },
	{ "random events, bad reads, suspends and task switches", stress },
	{ "17: ten false alarms in 10 min", false_alarm_limit },
	{ "mode 1 never resets", mode_1 },
	{ "mode 2 unchanged", mode_2 },
	{ "55 C test threshold", mode_3_test_threshold },
	{ "hwp_status", status_file },
};

static int run_cases(void)
{
	unsigned int i;
	int status, failed = 0;

	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		fflush(stdout);
		if (!fork()) {
			bool ok;

			model = gpu_model;
			srand(1);
			ok = cases[i].fn();
			printf("%s %s\n", ok ? "PASS" : "FAIL", cases[i].name);
			if (!ok && getenv("LVTS_LOG"))
				fputs(sim_log, stdout);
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
#endif

static u32 trace_model(int d, int c, int s) { (void)d; (void)c; return s == 1 ? 0x10000 : s == 2 ? 0x18a93 : raw(40000); }

static void read_zones(void *arg)
{
	int i, t = 0, ret;

	(void)arg;
	for (i = 0; i < nzones[0]; i++) {
		ret = thermal_zone_get_temp(&zones[0][i], &t);
		printf("  zone %d: %d %d\n", zones[0][i].id, ret, t);
	}
	call_done = true;
}

static void trace(void)
{
	const struct of_device_id *m;

	model = trace_model;
	tracing = true;
	for (m = lvts_of_match; m->compatible; m++) {
		if (strstr(m->compatible, "mt6893"))
			continue;
		printf("%s\n", m->compatible);
		memset(regs, 0, sizeof(regs));
		nzones[0] = 0;
		probe(0, m->data);
		/* the pinned kernel has no conversion for MT7987 */
		if (((const struct lvts_data *)m->data)->ops)
			sim_call(read_zones, NULL);
	}
}

static int missed_heat(void)
{
	int seed, status, reset = 0;

	for (seed = 0; seed < 400; seed++) {
		if (!fork()) {
			model = gpu_model;
			hw_reset_mode = 3;
			srand(seed);
			boot();
			run_ms(15000);
			bad_percent = 56;
			only_sensor = 1;
			gpu_temp = 118000;
			polling = false;
			event(1, 1);
			run_ms(1000);
			_exit(!!restart_at);
		}
		wait(&status);
		reset += WIFEXITED(status) && WEXITSTATUS(status);
	}
	printf("%d\n", reset);
	return 0;
}

int main(int argc, char **argv)
{
	setvbuf(stdout, NULL, _IOLBF, 0);
	if (argc > 1 && !strcmp(argv[1], "trace")) {
		trace();
		return 0;
	}
	if (argc > 1 && !strcmp(argv[1], "missed"))
		return missed_heat();
#ifndef OLD
	if (argc < 2)
		return 2;
	journal_path = argv[1];
	return run_cases();
#else
	return 2;
#endif
}
