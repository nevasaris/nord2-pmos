/* Runs the real denniz_i2c0_diag.c on a simulated controller. Prints nothing when all is well. */
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef long ktime_t;
#define __init
#define __exit
#define __iomem
#define PAGE_SIZE 4096
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define I2C_M_RD 1
#define I2C_LOCK_ROOT_ADAPTER 1
#define module_param(n, t, m)
#define module_param_cb(n, o, a, m)
#define MODULE_PARM_DESC(n, t)
#define MODULE_DESCRIPTION(t)
#define MODULE_LICENSE(t)
#define module_init(f)
#define module_exit(f)
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define pr_info(...) (void)snprintf(line, sizeof(line), __VA_ARGS__)
#define pr_err pr_info
#define scnprintf snprintf

struct kernel_param { int unused; };
struct kernel_param_ops { int (*get)(char *, const struct kernel_param *); };
struct device { void *driver; };
struct i2c_client { struct device dev; };
struct i2c_msg { u16 addr, flags, len; u8 *buf; };
struct i2c_adapter;
struct i2c_algorithm { int (*xfer)(struct i2c_adapter *, struct i2c_msg *, int); int (*functionality)(void); };
struct i2c_adapter { const struct i2c_algorithm *algo; };
struct clk { int prepared, enabled; };
struct device_node { int refs; };

static char line[256];
static u16 regs[128];
static int locks, writes, wrong, node_refs, adapter_refs, clk_refs, maps, device_refs;
static long now;
static struct clk the_clock;
static struct device_node bus_node, touch_node;
static struct i2c_client touch;
static bool denniz = true, fails_next, sticky = true;
static unsigned long source_hz = 124800000;
static u32 dt_div = 5;

#define CHECK(c) do { if (!(c)) { printf("line %d: %s\n", __LINE__, #c); wrong++; } } while (0)

static u16 readw(void *p) { CHECK(the_clock.enabled > 0 && locks == 1); return regs[((char *)p - (char *)regs) / 2]; }
static void writew(u16 v, void *p)
{
	CHECK(the_clock.enabled > 0 && locks == 1);
	CHECK((char *)p - (char *)regs == 0x48);
	writes++;
	if (sticky)
		regs[0x24] = v & 0x00ff; /* Denniz i2c0 drops the upper byte. */
}
static int clk_prepare(struct clk *c) { c->prepared++; return 0; }
static void clk_unprepare(struct clk *c) { c->prepared--; }
static int clk_enable(struct clk *c) { CHECK(c->prepared); c->enabled++; return 0; }
static void clk_disable(struct clk *c) { c->enabled--; }
static unsigned long clk_get_rate(struct clk *c) { (void)c; return source_hz; }
static struct clk *of_clk_get(struct device_node *n, int i) { CHECK(n == &bus_node && !i); clk_refs++; return &the_clock; }
static void clk_put(struct clk *c) { (void)c; clk_refs--; }
static void *of_iomap(struct device_node *n, int i) { CHECK(n == &bus_node && !i); maps++; return regs; }
static void iounmap(void *p) { (void)p; maps--; }
static bool of_machine_is_compatible(const char *s) { return denniz && !strcmp(s, "oneplus,denniz"); }
static struct device_node *of_find_node_by_path(const char *s) { CHECK(!strcmp(s, "/i2c0@11015000")); node_refs++; return &bus_node; }
static struct device_node *of_get_child_by_name(struct device_node *n, const char *s)
{
	CHECK(n == &bus_node && !strcmp(s, "touchscreen"));
	node_refs++;
	return &touch_node;
}
static void of_node_put(struct device_node *n) { (void)n; node_refs--; }
static int of_property_read_u32(struct device_node *n, const char *s, u32 *v) { (void)n; CHECK(!strcmp(s, "clock-div")); *v = dt_div; return 0; }
static struct i2c_client *of_find_i2c_device_by_node(struct device_node *n) { (void)n; device_refs++; return &touch; }
static void put_device(struct device *d) { (void)d; device_refs--; }
static void i2c_lock_bus(struct i2c_adapter *a, int f) { (void)a; (void)f; locks++; }
static void i2c_unlock_bus(struct i2c_adapter *a, int f) { (void)a; (void)f; locks--; }
static ktime_t ktime_get(void) { return now; }
static int ktime_us_delta(ktime_t a, ktime_t b) { return a - b; }

/* The controller's own driver: resets CLOCK_DIV after an error, as i2c-mt65xx does. */
static int transfers;
static int driver_xfer(struct i2c_adapter *a, struct i2c_msg *m, int n)
{
	(void)a; (void)m;
	CHECK(locks == 1);
	transfers++;
	now += regs[0x24] ? 95 : 19;
	if (fails_next) {
		fails_next = false;
		regs[0x24] = 0;
		return -ENXIO;
	}
	return n;
}
static const struct i2c_algorithm driver_algo = { driver_xfer, NULL };
static struct i2c_adapter the_adapter = { &driver_algo };
static struct i2c_adapter *of_get_i2c_adapter_by_node(struct device_node *n) { (void)n; adapter_refs++; return &the_adapter; }
static void i2c_put_adapter(struct i2c_adapter *a) { (void)a; adapter_refs--; }

#include "denniz_i2c0_diag.c"

static void board(void)
{
	memset(regs, 0, sizeof(regs));
	regs[0x10] = 0x1b;	/* as computed by the driver for 400 kHz, see test_real_bus_speed */
	regs[0x16] = 0x23;
	regs[0x14] = 0x1201;
	regs[0x1e] = 0x100a;
	writes = transfers = records = 0;
}
static void clean(void)
{
	CHECK(!locks && !the_clock.enabled && !the_clock.prepared && !node_refs && !adapter_refs && !clk_refs && !maps &&
	      !device_refs && the_adapter.algo == &driver_algo && !regs[0x24]);
}
static int transfer(void)
{
	u8 r = 0xa3, v = 0;
	struct i2c_msg m[2] = { { 0x38, 0, 1, &r }, { 0x38, I2C_M_RD, 1, &v } };
	int result;

	i2c_lock_bus(&the_adapter, 1);
	result = the_adapter.algo->xfer(&the_adapter, m, 2);
	i2c_unlock_bus(&the_adapter, 1);
	return result;
}
static void refused(int error, unsigned int want)
{
	div = want;
	CHECK(diag_init() == error);
	CHECK(!writes && !transfers);
	clean();
	div = 0;
}

int main(void)
{
	char text[PAGE_SIZE];

	board(); refused(-EINVAL, 4); refused(-EINVAL, 1);
	denniz = false; refused(-EINVAL, 5); denniz = true;
	touch.dev.driver = &touch; refused(-EBUSY, 5); refused(-EBUSY, 0); touch.dev.driver = NULL;
	dt_div = 1; refused(-ENODEV, 5); dt_div = 5;
	source_hz = 26000000; refused(-ENODEV, 5); source_hz = 624000000; refused(-ENODEV, 5); source_hz = 124800000;
	regs[0x10] = 0x13b; refused(-ENODEV, 5); board();

	/* Only looking changes nothing. */
	div = 0;
	CHECK(!diag_init());
	CHECK(transfer() == 2 && !writes && records == 1 && record[0].us == 19 && !record[0].div);
	diag_exit();
	CHECK(!writes);
	clean();

	board();
	div = 5;
	CHECK(!diag_init());
	CHECK(regs[0x24] == 0x0004 && writes == 1 && !transfers);
	CHECK(transfer() == 2 && writes == 1 && record[0].us == 95 && record[0].div == 0x0004);
	fails_next = true;
	CHECK(transfer() == -ENXIO && !regs[0x24]);
	CHECK(transfer() == 2 && regs[0x24] == 0x0004 && writes == 2);	/* set again */
	for (int i = 0; i < 200; i++)
		CHECK(transfer() == 2);
	CHECK(records == 64 && records_get(text, NULL) < PAGE_SIZE - 1);
	CHECK(!strncmp(text, "a3 w1 r1 95us div 0004 = 2\na3 w1 r1 95us div 0000 = -6\n", 55));
	CHECK(!the_clock.enabled);
	diag_exit();
	clean();

	/* A register that does not take the value. */
	board();
	sticky = false;
	div = 5;
	CHECK(diag_init() == -EIO);
	clean();
	return wrong != 0;
}
