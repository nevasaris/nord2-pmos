/*
 * Runs the real probe of edt-ft5x06.c on a simulated board and prints every step in order, with its time.
 * probe.inc is cut out of the driver by tests/test_ft3518.py; PATCHED tells which version it is.
 *
 * probe BOARD CHIP A8 [HIGH:LOW[:ERROR]]...   ID register values of successive read pairs; the last one repeats
 * Setting STEP makes that step fail (vcc, reset, input, irq).
 */
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int irqreturn_t;
typedef irqreturn_t (*irq_handler_t)(int, void *);
#define BIT(n) (1UL << (n))
#define GFP_KERNEL 0
#define module_param(name, type, mode)
#define MODULE_PARM_DESC(name, text)
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#ifndef EPROBE_DEFER
#define EPROBE_DEFER 517
#endif
#define clamp_val(v, lo, hi) ((v) < (lo) ? (lo) : (v) > (hi) ? (hi) : (v))
#define READ_ONCE(x) (x)
#define IRQF_TRIGGER_NONE 0
#define IRQF_TRIGGER_FALLING 2
#define IRQF_ONESHOT 0x2000
#define BUS_I2C 0x18
#define INPUT_MT_DIRECT 2
enum { ABS_MT_POSITION_X, ABS_MT_POSITION_Y };
enum gpiod_flags { GPIOD_OUT_LOW, GPIOD_OUT_HIGH };

struct device { struct device *parent; };
struct i2c_client { struct device dev; int irq; const char *name; void *data; };
struct i2c_device_id { const char *name; unsigned long driver_data; };
struct regmap { int unused; };
struct regmap_config { int reg_bits, val_bits; };
struct regulator { const char *name; int on; };
struct gpio_desc { const char *name; int active; };
struct mutex { int unused; };
struct touchscreen_properties { int unused; };
struct input_dev { const char *name; struct { int bustype; } id; struct device dev; int max[2]; };
struct attribute { const char *name; };
struct device_attribute { struct attribute attr; };
struct attribute_group { struct attribute **attrs; };
#define DEVICE_ATTR_RO(n) \
	struct device_attribute dev_attr_##n = { { #n } }; \
	static void *unused_##n __attribute__((unused)) = n##_show
#define strscpy(to, from, n) snprintf(to, n, "%s", from)

/* ---- the record ---- */
static long now;		/* usec */
static const char *failing;

static void step(const char *format, ...)
{
	va_list args;

	printf("%ld ", now);
	va_start(args, format);
	vprintf(format, args);
	va_end(args);
	putchar('\n');
}
static bool fails(const char *what) { return failing && !strcmp(failing, what); }
static void usleep_range(long min, long max) { (void)max; now += min; }
static void msleep(int ms) { now += ms * 1000L; }
#define dev_dbg(dev, ...) ((void)(dev))
#define dev_warn(dev, ...) ((void)(dev))
#define dev_err(dev, ...) ((void)(dev), printf("error: " __VA_ARGS__))
#define dev_info(dev, ...) ((void)(dev), printf("log: " __VA_ARGS__))
#define dev_err_probe(dev, error, ...) (dev_err(dev, __VA_ARGS__), (error))

/* ---- managed resources: released in reverse order, as the kernel does ---- */
static struct { void (*release)(void *); void *arg; } managed[32];
static int count;

static int devm_add_action_or_reset(struct device *dev, void (*release)(void *), void *arg)
{
	(void)dev;
	managed[count].release = release;
	managed[count++].arg = arg;
	return 0;
}
static void unwind(void) { while (count) { count--; managed[count].release(managed[count].arg); } }
static void *devm_kzalloc(struct device *dev, size_t n, int flags)
{
	void *p = calloc(1, n);

	(void)flags;
	devm_add_action_or_reset(dev, free, p);
	return p;
}

/* ---- the board ---- */
static bool denniz;
static struct regulator vcc = { "vcc", 0 }, iovcc = { "iovcc", 0 };
static struct gpio_desc reset = { "reset", -1 };
static long released;

static bool of_machine_is_compatible(const char *name) { return denniz && !strcmp(name, "oneplus,denniz"); }
static struct regulator *devm_regulator_get(struct device *dev, const char *name)
{
	(void)dev;
	return strcmp(name, "vcc") ? &iovcc : &vcc;
}
static int regulator_enable(struct regulator *r)
{
	if (fails(r->name)) {
		step("%s fails", r->name);
		return -EIO;
	}
	r->on++;
	step("%s on", r->name);
	return 0;
}
static int regulator_disable(struct regulator *r) { r->on--; step("%s off", r->name); return 0; }
static void gpiod_set_value_cansleep(struct gpio_desc *g, int active)
{
	if (!g)
		return;
	g->active = active;
	step("%s %s", g->name, active ? "active" : "released");
	if (!active)
		released = now;
}
static void put_gpio(void *g) { (void)g; step("reset pin given back, %s", reset.active ? "active" : "released"); }
static struct gpio_desc *devm_gpiod_get(struct device *dev, const char *name, enum gpiod_flags flags)
{
	if (strcmp(name, "reset"))
		return NULL;
	if (fails("reset")) {
		step("reset fails");
		return ERR_PTR(-EIO);
	}
	gpiod_set_value_cansleep(&reset, flags == GPIOD_OUT_HIGH);
	devm_add_action_or_reset(dev, put_gpio, NULL);
	return &reset;
}
#define devm_gpiod_get_optional devm_gpiod_get

/* ---- the chip ---- */
static struct regmap map;
static struct { int high, low, error; } ids[16];
static int id_count, id_at;
static u8 a8 = 0x48;

static struct regmap *regmap_init_i2c(struct i2c_client *c, const struct regmap_config *config)
{
	(void)c;
	(void)config;
	return &map;
}
static void regmap_exit(struct regmap *m) { (void)m; }
static int regmap_bulk_read(struct regmap *m, unsigned int r, void *out, size_t n)
{
	int at = id_at < id_count ? id_at : id_count - 1;

	(void)m;
	step("read %02x+%zu", r, n);
	if (!vcc.on || reset.active || now - released < 300000)
		printf("BROKEN: read before the chip can answer\n");
	memset(out, 0, n);
	if (r == 0xa3 && n == 1) {
		*(u8 *)out = ids[at].high;
		if (ids[at].error) {
			id_at++;
			return ids[at].error;
		}
	} else if (r == 0x9f && n == 1) {
		*(u8 *)out = ids[at].low;
		id_at++;
	} else if (r == 0xa8) {
		*(u8 *)out = a8;
	}
	return 0;
}
static int regmap_read(struct regmap *m, unsigned int r, unsigned int *v)
{
	u8 b;
	int error = regmap_bulk_read(m, r, &b, 1);

	if (!error)
		*v = b;
	return error;
}
static int regmap_write(struct regmap *m, unsigned int r, unsigned int v)
{
	(void)m;
	step("WRITE %02x %02x", r, v);
	return 0;
}

/* ---- the rest of the kernel ---- */
static const void *match;
static struct input_dev input;

static const void *device_get_match_data(struct device *dev) { (void)dev; return match; }
static const struct i2c_device_id *i2c_client_get_device_id(struct i2c_client *c) { (void)c; return NULL; }
static void i2c_set_clientdata(struct i2c_client *c, void *data) { c->data = data; }
static int device_property_read_u32(struct device *dev, const char *name, u32 *v)
{
	(void)dev;
	if (denniz && !strcmp(name, "denniz,usable-height")) {
		*v = 1680;
		return 0;
	}
	return -EINVAL;
}
static void mutex_init(struct mutex *m) { (void)m; }
static struct input_dev *devm_input_allocate_device(struct device *dev) { (void)dev; return &input; }
static void input_set_abs_params(struct input_dev *d, int axis, int min, int max, int fuzz, int flat)
{
	(void)min; (void)fuzz; (void)flat;
	d->max[axis] = max;
}
static int input_abs_get_max(struct input_dev *d, int axis) { return d->max[axis]; }
static void input_abs_set_max(struct input_dev *d, int axis, int max) { d->max[axis] = max; }
static void touchscreen_parse_properties(struct input_dev *d, bool mt, struct touchscreen_properties *p)
{
	(void)mt; (void)p;
	d->max[0] = 1079;
	d->max[1] = 2399;
}
static int input_mt_init_slots(struct input_dev *d, int slots, int flags)
{
	(void)d; (void)flags;
	step("%d slots", slots);
	return 0;
}
static int irq_get_trigger_type(int irq) { (void)irq; return IRQF_TRIGGER_FALLING; }
static void free_irq(void *arg) { (void)arg; step("irq given back"); }
static int devm_request_threaded_irq(struct device *dev, int irq, irq_handler_t hard, irq_handler_t thread,
				     unsigned long flags, const char *name, void *data)
{
	(void)irq; (void)hard; (void)thread; (void)name; (void)data;
	if (fails("irq")) {
		step("irq fails");
		return -EBUSY;
	}
	step("irq requested, flags %lx", flags);
	return devm_add_action_or_reset(dev, free_irq, NULL);
}
static void unregister_input(void *arg) { (void)arg; step("input gone"); }
static int input_register_device(struct input_dev *d)
{
	if (fails("input")) {
		step("input fails");
		return -ENOMEM;
	}
	step("input %s, %d x %d", d->name, d->max[0] + 1, d->max[1] + 1);
	return devm_add_action_or_reset(NULL, unregister_input, NULL);
}
static __attribute__((unused)) int sysfs_emit(char *buf, const char *format, ...)
{
	va_list args;
	int n;

	va_start(args, format);
	n = vsprintf(buf, format, args);
	va_end(args);
	return n;
}
static __attribute__((unused)) int devm_device_add_group(struct device *dev, const struct attribute_group *g)
{
	(void)dev;
	step("attribute %s", g->attrs[0]->name);
	return 0;
}

struct edt_ft5x06_ts_data;
static void edt_ft5x06_ts_prepare_debugfs(struct edt_ft5x06_ts_data *d) { (void)d; }
static irqreturn_t edt_ft5x06_ts_isr(int irq, void *d) { (void)irq; (void)d; return 0; }
static __attribute__((unused)) irqreturn_t edt_ft3518_isr(int irq, void *d) { (void)irq; (void)d; return 0; }

#include "probe.inc"

int main(int argc, char **argv)
{
	static struct i2c_client client = { .irq = 21, .name = "0-0038" };
	int error;

	denniz = !strcmp(argv[1], "oneplus,denniz");
	match = !strcmp(argv[2], "ft3518") ? &edt_ft3518_data : !strcmp(argv[2], "ft5452") ? &edt_ft5452_data :
		&edt_ft5506_data;
	a8 = strtol(argv[3], NULL, 16);
	for (int i = 4; i < argc; i++, id_count++) {
		char *at;

		ids[id_count].high = strtol(argv[i], &at, 16);
		ids[id_count].low = strtol(at + 1, &at, 16);
		ids[id_count].error = *at ? atoi(at + 1) : 0;
	}
	if (!id_count)
		id_count = 1;
	failing = getenv("STEP");

	error = edt_ft5x06_ts_probe(&client);
	step("probe returns %d", error);
	unwind();
	printf("end: vcc %d, iovcc %d, reset %s\n", vcc.on, iovcc.on, reset.active ? "active" : "released");
	return vcc.on || iovcc.on;
}
