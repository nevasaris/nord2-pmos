/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Just enough of the kernel to run lvts_thermal.c in user space: simulated time,
 * registers, interrupt and works. Works, zone polling and the interrupt thread are
 * coroutines that switch where the driver sleeps and, in some tests, before spinlocks.
 */
#ifndef SIM_H
#define SIM_H
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef int64_t s64; typedef unsigned short umode_t; typedef u64 ktime_t;
#define __iomem
#define BIT(n) (1UL << (n))
#define GENMASK(h, l) ((u32)(((1ULL << ((h) + 1)) - 1) & ~((1ULL << (l)) - 1)))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define __stringify(x) #x
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define smp_store_release(p, v) (*(p) = (v))
#define smp_load_acquire(p) (*(p))
#define div_s64(a, b) ((s64)(a) / (b))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define IS_ERR(p) ((unsigned long)(p) >= (unsigned long)-4095)
#define PTR_ERR(p) ((long)(p))
#define GFP_KERNEL 0
#define kfree free

/* log: kept in a buffer so that tests can count messages */
extern char sim_log[1 << 20];
void sim_printk(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#define pr_debug(...) do { } while (0)
#define dev_dbg(dev, ...) do { } while (0)
/* %p prints differ per run, nothing here depends on them */
#define pr_crit sim_printk
#define pr_warn sim_printk
#define pr_emerg sim_printk
#define pr_info sim_printk
#define pr_notice sim_printk
#define dev_info(dev, ...) ((void)(dev), sim_printk(__VA_ARGS__))
#define dev_warn dev_info
#define dev_err dev_info
#define dev_crit dev_info
#define dev_err_probe(dev, err, ...) ((void)(dev), sim_printk(__VA_ARGS__), (int)(err))

/* time */
extern u64 sim_us;
void sim_sleep(u64 us);
#define usleep_range(a, b) sim_sleep(b)
#define msleep(ms) sim_sleep((ms) * 1000ULL)
#define udelay(us) sim_sleep(us)
#define mdelay(ms) (sim_us += (ms) * 1000ULL)
#define ktime_get_boottime() (sim_us)
#define ktime_to_ms(t) ((t) / 1000)
#define jiffies (sim_us / 1000 + 1)
#define msecs_to_jiffies(ms) ((unsigned long)(ms))
#define time_before(a, b) ((long)((a) - (b)) < 0)

/* registers */
u32 readl(const void *addr);
void writel(u32 value, void *addr);
#define readl_poll_timeout(addr, val, cond, sleep_us, timeout_us) ({ \
	u64 end_ = sim_us + (timeout_us); \
	for (;;) { \
		(val) = readl(addr); \
		if ((cond) || sim_us >= end_) \
			break; \
		sim_sleep(sleep_us); \
	} \
	(cond) ? 0 : -ETIMEDOUT; })

/*
 * Locks: sleeping with a spinlock held, or taking one twice, aborts. sim_preempt() may let
 * other tasks run just before a spinlock is taken, as real concurrency would.
 */
typedef struct { int held; } spinlock_t;
struct mutex { int held; };
extern int sim_spinlocks;
#define DEFINE_SPINLOCK(n) spinlock_t n
#define DEFINE_MUTEX(n) struct mutex n
void sim_preempt(void);
#define spin_lock(l) do { sim_preempt(); if ((l)->held++) { puts("FAIL recursive spinlock"); abort(); } sim_spinlocks++; } while (0)
#define spin_unlock(l) do { (l)->held--; sim_spinlocks--; } while (0)
#define lockdep_assert_held(l) do { if (!(l)->held) { puts("FAIL lock not held"); abort(); } } while (0)
#define mutex_lock(m) do { while ((m)->held) sim_sleep(10); (m)->held = 1; } while (0)
#define mutex_unlock(m) ((m)->held = 0)

struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(n) struct list_head n = { &n, &n }
static inline void list_add(struct list_head *e, struct list_head *h)
{
	e->next = h->next; e->prev = h; h->next->prev = e; h->next = e;
}
static inline void list_del(struct list_head *e) { e->prev->next = e->next; e->next->prev = e->prev; }
#define list_for_each_entry(p, h, m) \
	for (p = container_of((h)->next, __typeof__(*p), m); &p->m != (h); \
	     p = container_of(p->m.next, __typeof__(*p), m))

/* works */
struct work_struct { void (*func)(struct work_struct *w); };
struct delayed_work { struct work_struct work; u64 due; bool pending, running, cancel; int slot; };
#define to_delayed_work(w) container_of(w, struct delayed_work, work)
void sim_init_work(struct delayed_work *w, void (*f)(struct work_struct *));
#define INIT_DELAYED_WORK sim_init_work
extern int system_highpri_wq;
bool sim_queue(struct delayed_work *w, unsigned long delay);
#define queue_delayed_work(wq, w, d) sim_queue(w, d)
#define schedule_delayed_work(w, d) sim_queue(w, d)
void cancel_delayed_work_sync(struct delayed_work *w);
void emergency_restart(void);

/* devices */
struct device_node { int unused; };
struct device { struct device_node *of_node; void *drvdata; const char *name; };
struct platform_device { struct device dev; };
struct resource { u64 start; };
struct kobject { int unused; };
struct attribute { const char *name; umode_t mode; };
struct device_attribute { struct attribute attr; ssize_t (*show)(struct device *, struct device_attribute *, char *); };
#define DEVICE_ATTR_RO(n) struct device_attribute dev_attr_##n = { { #n, 0444 }, n##_show }
struct attribute_group { struct attribute **attrs; umode_t (*is_visible)(struct kobject *, struct attribute *, int); };
#define __ATTRIBUTE_GROUPS(n) static const struct attribute_group *n##_groups[] = { &n##_group, NULL }
#define kobj_to_dev(k) ((struct device *)(k))
#define sysfs_emit_at(buf, at, ...) sprintf((buf) + (at), __VA_ARGS__)
#define dev_get_drvdata(d) ((d)->drvdata)
#define platform_get_drvdata(p) ((p)->dev.drvdata)
#define platform_set_drvdata(p, v) ((p)->dev.drvdata = (v))
#define dev_name(d) ((d)->name)
#define dev_of_node(d) ((d)->of_node)
#define devm_kzalloc(d, s, g) calloc(1, s)
#define devm_krealloc(d, p, s, g) realloc(p, s)
#define devm_kfree(d, p) free(p)
extern const void *sim_match;
extern void *sim_base, *sim_rgu;
extern int sim_clk;
#define of_device_get_match_data(d) (sim_match)
#define platform_get_mem_or_io(p, i) (&(struct resource){ 0 })
#define devm_platform_get_and_ioremap_resource(p, i, r) (sim_base)
#define devm_ioremap(d, s, n) (sim_rgu)
#define resource_size(r) 0x100
#define of_parse_phandle(n, name, i) (n)
#define of_node_put(n) do { } while (0)
#define of_address_to_resource(n, i, r) ((r)->start = 0, 0)
#define platform_get_irq(p, i) 1
struct clk; struct reset_control;
#define devm_clk_get_enabled(d, n) (sim_clk = 1, (struct clk *)&sim_clk)
#define clk_disable_unprepare(c) ((void)(c), sim_clk = 0)
#define clk_prepare_enable(c) ((void)(c), sim_clk = 1, 0)
#define devm_reset_control_get_optional_exclusive(d, n) ((struct reset_control *)NULL)
#define reset_control_assert(r) ((void)(r), 0)
#define reset_control_deassert(r) ((void)(r), 0)
int of_property_read_u32(struct device_node *np, const char *name, u32 *v);

struct nvmem_cell; struct property;
#define of_property_for_each_string(np, n, p, s) for (s = "calib", p = NULL; s; s = NULL)
#define of_nvmem_cell_get(np, n) ((struct nvmem_cell *)(n))
#define nvmem_cell_put(c) ((void)(c))
u8 *sim_efuse(size_t *len);
#define nvmem_cell_read(c, l) ((void)(c), sim_efuse(l))

/* interrupt and thermal zones */
typedef int irqreturn_t;
#define IRQ_NONE 0
#define IRQ_HANDLED 1
#define IRQF_ONESHOT 0
int sim_request_irq(irqreturn_t (*h)(int, void *), void *data);
#define devm_request_threaded_irq(d, irq, h, th, f, n, data) sim_request_irq(th, data)
void disable_irq(int irq);

struct thermal_zone_device { void *priv; const struct thermal_zone_device_ops *ops; struct mutex lock; int dom, id; bool registered; };
struct thermal_zone_device_ops {
	int (*get_temp)(struct thermal_zone_device *, int *);
	int (*set_trips)(struct thermal_zone_device *, int, int);
};
#define thermal_zone_device_priv(tz) ((tz)->priv)
#define thermal_zone_device_type(tz) "zone"
#define THERMAL_TRIP_VIOLATED 0
#define thermal_zone_device_update(tz, e) ((void)(tz))
int thermal_zone_get_temp(struct thermal_zone_device *tz, int *t);
struct thermal_zone_device *devm_thermal_of_zone_register(struct device *d, int id, void *priv,
							  const struct thermal_zone_device_ops *ops);
#define devm_thermal_add_hwmon_sysfs(d, tz) do { } while (0)

/* PM notifier (suspend veto) */
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
extern struct notifier_block *sim_pm;
#define register_pm_notifier(nb) (sim_pm = (nb), 0)
#define unregister_pm_notifier(nb) do { (void)(nb); } while (0)
#define PM_HIBERNATION_PREPARE 1
#define PM_SUSPEND_PREPARE 3
#define NOTIFY_DONE 0
#define notifier_from_errno(e) (0x8000 | (1 - (e)))

/* module boilerplate */
struct of_device_id { const char *compatible; const void *data; };
struct dev_pm_ops { int (*suspend)(struct device *); int (*resume)(struct device *); };
struct platform_driver {
	int (*probe)(struct platform_device *);
	void (*remove)(struct platform_device *);
	struct { const char *name; const struct of_device_id *of_match_table; const struct dev_pm_ops *pm;
		 const struct attribute_group **dev_groups; bool suppress_bind_attrs; } driver;
};
#define NOIRQ_SYSTEM_SLEEP_PM_OPS(s, r) .suspend = s, .resume = r
#define module_platform_driver(d) struct platform_driver *sim_driver = &d
#define module_param(n, t, p) struct sim_unused
#define MODULE_PARM_DESC(n, d) struct sim_unused
#define MODULE_DEVICE_TABLE(t, n) struct sim_unused
#define MODULE_AUTHOR(x) struct sim_unused
#define MODULE_DESCRIPTION(x) struct sim_unused
#define MODULE_LICENSE(x) struct sim_unused
#define THIS_MODULE ((void *)1)
extern int sim_pin_count;
static inline int try_module_get(void *m) { (void)m; sim_pin_count++; return 1; }
#endif
