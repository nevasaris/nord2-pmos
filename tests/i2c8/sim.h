/*
 * Just enough kernel to run the whole i2c-mt65xx.c in user space, on a simulated controller, DMA channel and I2C chip.
 * Every register access is written to the trace. The multi-channel controller starts with what the phone showed on
 * 2026-12-29 (docs/PHONE-TEST-CHECKLIST.md 19d): it ignores a transfer set up in the base bank, and the AP bank holds a
 * complete status, address 0x35 and the arbitration bit from an earlier transfer.
 */
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t dma_addr_t;
typedef int irqreturn_t;
#define __iomem
#define IRQ_HANDLED 1
#define EPROBE_DEFER 517
#define EOPNOTSUPP_ 95
#define GFP_KERNEL 0
#define HZ 250
#define BIT(n) (1UL << (n))
#define GENMASK(h, l) (((~0u) << (l)) & (~0u >> (31 - (h))))
#define DIV_ROUND_UP(a, b) (((a) + (b) - 1) / (b))
#define HZ_PER_GHZ 1000000000UL
#define div_u64(a, b) ((a) / (b))
#define DMA_BIT_MASK(n) ((1ULL << (n)) - 1)
#define lower_32_bits(n) ((u32)(n))
#define upper_32_bits(n) ((u32)((n) >> 32))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define THIS_MODULE NULL
#define IORESOURCE_MEM 0
#define IRQF_NO_SUSPEND 0
#define IRQF_TRIGGER_NONE 0
#define MODULE_DEVICE_TABLE(a, b)
#define MODULE_LICENSE(x)
#define MODULE_DESCRIPTION(x)
#define MODULE_AUTHOR(x)
#define NOIRQ_SYSTEM_SLEEP_PM_OPS(s, r) .suspend_noirq = s, .resume_noirq = r
#define pm_sleep_ptr(p) (p)
#define strscpy(d, s, n) snprintf(d, n, "%s", s)
#define dev_dbg(dev, ...) do { if (0) printf(__VA_ARGS__); (void)(dev); } while (0)
#define dev_err(dev, ...) ((void)(dev), say("LOG " __VA_ARGS__))
#define dev_warn(dev, ...) ((void)(dev), say("LOG " __VA_ARGS__))
#define dev_err_probe(dev, err, ...) (dev_err(dev, __VA_ARGS__), (err))

struct clk { unsigned long rate; };
struct clk_bulk_data { const char *id; struct clk *clk; };
struct regulator;
struct device_node { bool fifo_only, bank; u32 div; };
struct device { struct device_node *of_node; struct device *parent; void *data; };
struct resource { unsigned long start, end; };
struct platform_device { struct device dev; struct resource res; void *data; };
struct dev_pm_ops { int (*suspend_noirq)(struct device *), (*resume_noirq)(struct device *); };
struct of_device_id { const char *compatible; const void *data; };
struct platform_driver {
	int (*probe)(struct platform_device *);
	void (*remove)(struct platform_device *);
	struct { const char *name; const struct dev_pm_ops *pm; const struct of_device_id *of_match_table; } driver;
};
struct completion { bool done; };
struct i2c_timings { int scl_int_delay_ns; };
struct i2c_msg { u16 addr, flags, len; u8 *buf; };
struct i2c_adapter;
struct i2c_algorithm { int (*xfer)(struct i2c_adapter *, struct i2c_msg *, int); u32 (*functionality)(struct i2c_adapter *); };
struct i2c_adapter_quirks { u32 flags; int max_num_msgs; u16 max_write_len, max_read_len, max_comb_1st_msg_len, max_comb_2nd_msg_len; };
struct i2c_adapter {
	void *owner; const struct i2c_algorithm *algo; struct device dev; int timeout, retries; char name[48];
	struct regulator *bus_regulator; const struct i2c_adapter_quirks *quirks; void *data;
};
#define I2C_M_RD 1
#define I2C_AQ_COMB_WRITE_THEN_READ 0xf
#define I2C_AQ_NO_ZERO_LEN 0x30
#define I2C_FUNC_I2C 1
#define I2C_FUNC_SMBUS_EMUL 6
#define I2C_FUNC_SMBUS_QUICK 2
#define I2C_MAX_STANDARD_MODE_FREQ 100000
#define I2C_MAX_FAST_MODE_FREQ 400000
#define I2C_MAX_FAST_MODE_PLUS_FREQ 1000000
#define I2C_MAX_HIGH_SPEED_MODE_FREQ 3400000

static void say(const char *format, ...)
{
	va_list args;

	va_start(args, format);
	vprintf(format, args);
	va_end(args);
	if (format[strlen(format) - 1] != '\n')
		putchar('\n');
}

/* ---- hardware ---- */
static u8 i2c_mem[0x1000], dma_mem[0x180];
static u8 ram[0x10000];			/* DMA address = RAM_BUS + offset */
#define RAM_BUS 0x1f0000000ULL		/* above 4 GiB, so the upper address register matters */
static size_t ram_used;
static bool channels;			/* the controller has channel banks */
static enum { FINE, SILENT, STUCK, ARBITER } line;
static u8 chip_addr, chip[8192];	/* one chip: 8 bit register address, then data */
static u8 fifo[64];
static int fifo_in, fifo_out;
static bool irq_ready;			/* the driver has asked for the interrupt */
static irqreturn_t (*irq_handler)(int, void *);
static void *irq_data;
static int in_irq, transfers;
static struct completion *pending;

#define R16(off) (*(u16 *)(i2c_mem + (off)))
#define D32(off) (*(u32 *)(dma_mem + (off)))
#define BANK(off) (channels ? 0x100 + (off) : (off))

static void irq_check(void)
{
	u16 on = R16(BANK(0xc)) & R16(BANK(0x8));

	if (channels && !(R16(0x140) & 1))
		return;
	while (irq_ready && on && !in_irq) {
		in_irq = 1;
		say("IRQ %x", on);
		irq_handler(0, irq_data);
		in_irq = 0;
		on = R16(BANK(0xc)) & R16(BANK(0x8));
	}
}

static u8 *bus_ram(u32 low, u32 high, int len)
{
	uint64_t at = ((uint64_t)high << 32 | low) - RAM_BUS;

	if (at + len > sizeof(ram)) {
		say("BAD DMA address");
		exit(1);
	}
	return ram + at;
}

static void transact(void)
{
	u16 control = R16(BANK(0x10)), addr = R16(BANK(0x4)), len = R16(BANK(0x14)), aux = R16(BANK(0x44));
	int count = R16(BANK(0x18)), rx = 0, tx = 0;
	bool dma = control & 4, both = control & 0x10;
	u8 *out, *in, sent[8192];

	transfers++;
	fifo_out = 0;
	if (line == SILENT)
		return;
	if (line == ARBITER) {		/* waits until the arbiter is told to go on */
		line = FINE;
		R16(BANK(0x24)) = 2;
		return;
	}
	if (line == STUCK) {
		R16(BANK(0xc)) |= 0x20;
		return;
	}
	R16(BANK(0x24)) &= ~1;
	if (addr >> 1 != chip_addr) {
		R16(BANK(0xc)) |= 2 | 1;
		return;
	}
	if (both) {
		tx = len;
		rx = aux;
	} else if (addr & 1) {
		rx = len;
	} else {
		tx = len;
	}
	say("BUS %02x tx %d rx %d count %d %s", addr >> 1, tx, rx, count, dma ? "dma" : "fifo");
	if (dma && (!D32(8) || (tx && D32(0x24) != (u32)tx) || (rx && D32(0x28) != (u32)rx)))
		return;			/* waits for the DMA for ever */
	if (!dma && (tx > 8 || rx > 8 || fifo_in != tx))
		return;
	out = tx ? dma ? bus_ram(D32(0x1c), D32(0x54), tx) : fifo : NULL;
	if (tx)
		memcpy(sent, out, tx);
	if (tx)
		memcpy(chip + sent[0], sent + 1, tx - 1);
	in = rx ? dma ? bus_ram(D32(0x20), D32(0x58), rx) : fifo : NULL;
	if (rx)
		memcpy(in, chip + (tx ? sent[0] : 0), rx);
	D32(8) = 0;
	R16(BANK(0xc)) |= 1;
}

static u16 readw(const void *p)
{
	long off = (const u8 *)p - i2c_mem;
	u16 v;

	if (off < 0 || off >= (long)sizeof(i2c_mem)) {	/* the driver polls one DMA register with readw */
		off = (const u8 *)p - dma_mem;
		D32(0xc) &= ~1;
		say("rd %lx", off);
		return D32(off);
	}
	v = off == BANK(0) ? fifo[fifo_out++] : R16(off);
	say("r %lx %x", off, v);
	return v;
}

static void writew(u16 v, void *p)
{
	long off = (u8 *)p - i2c_mem;

	say("w %lx %x", off, v);
	if (off == 0xc || off == 0x10c) {
		R16(off) &= ~v;
		return;
	}
	if (off == BANK(0)) {
		fifo[fifo_in++ % 64] = v;
		return;
	}
	if (off == BANK(0x38))
		fifo_in = fifo_out = 0;
	if (channels && off < 0x100) {		/* as on the phone: only the address sticks */
		if (off == 4)
			R16(off) = v;
		else if (off == 0x24)
			R16(0x124) &= ~v;
		return;
	}
	R16(off) = v;
	if (off == BANK(8))
		irq_check();
	if (off == BANK(0x24) && v & 1)
		transact();
}

static u32 readl(const void *p)
{
	long off = (const u8 *)p - dma_mem;

	say("rd %lx", off);
	return D32(off);
}

static void writel(u32 v, void *p)
{
	long off = (u8 *)p - dma_mem;

	say("wd %lx %x", off, v);
	D32(off) = v;
	if (off == 0xc && v)
		D32(8) = 0;
}

#define udelay(n) say("delay %d", n)
#define readw_poll_timeout(addr, val, cond, sleep, timeout) \
	({ (val) = readw(addr); (cond) ? 0 : -ETIMEDOUT; })

/* ---- kernel ---- */
static struct clk clk_main = { 124800000 }, clk_dma;
static bool denniz = true;

static void init_completion(struct completion *c) { c->done = false; }
static void reinit_completion(struct completion *c) { c->done = false; pending = c; }
static void complete(struct completion *c) { c->done = true; }
static unsigned long wait_for_completion_timeout(struct completion *c, unsigned long t)
{
	bool early = c->done;

	irq_check();
	if (early)
		say("EARLY");
	return c->done ? t : 0;
}

static void *devm_kzalloc(struct device *d, size_t n, int f) { (void)d; (void)f; return calloc(1, n); }
static __attribute__((unused)) void *dmam_alloc_coherent(struct device *d, size_t n, dma_addr_t *bus, int f)
{
	void *p = ram + ram_used;

	(void)d; (void)f;
	*bus = RAM_BUS + ram_used;
	ram_used += n;
	return p;
}
static u8 *i2c_get_dma_safe_msg_buf(struct i2c_msg *m, unsigned int n) { (void)n; return m->buf; }
static void i2c_put_dma_safe_msg_buf(u8 *b, struct i2c_msg *m, bool x) { (void)b; (void)m; (void)x; }
enum { DMA_TO_DEVICE, DMA_FROM_DEVICE };
static struct { u8 *cpu; size_t at; } maps[4];
static int mapped;
static dma_addr_t dma_map_single(struct device *d, void *p, size_t n, int dir)
{
	size_t at = 0x8000 + 0x1000 * mapped;

	(void)d;
	if (dir == DMA_TO_DEVICE)
		memcpy(ram + at, p, n);
	maps[mapped].cpu = p;
	maps[mapped++].at = at;
	return RAM_BUS + at;
}
static void dma_unmap_single(struct device *d, dma_addr_t a, size_t n, int dir)
{
	(void)d;
	for (int i = 0; i < mapped; i++)
		if (RAM_BUS + maps[i].at == a && dir == DMA_FROM_DEVICE)
			memcpy(maps[i].cpu, ram + maps[i].at, n);
	if (a == RAM_BUS + 0x8000 && mapped == 1)
		mapped = 0;
	else if (dir == DMA_FROM_DEVICE)
		mapped = 0;
}
static int dma_mapping_error(struct device *d, dma_addr_t a) { (void)d; (void)a; return 0; }
static int dma_set_mask(struct device *d, uint64_t m) { (void)d; (void)m; return 0; }

static struct resource *platform_get_resource(struct platform_device *p, int t, int n) { (void)t; (void)n; return &p->res; }
static __attribute__((unused)) size_t resource_size(struct resource *r) { return r->end - r->start + 1; }
static void *devm_platform_get_and_ioremap_resource(struct platform_device *p, int n, struct resource **r)
{
	if (r)
		*r = platform_get_resource(p, 0, n);
	return n ? dma_mem : i2c_mem;
}
static int platform_get_irq(struct platform_device *p, int n) { (void)p; (void)n; return 1; }
static int devm_request_irq(struct device *d, int irq, irqreturn_t (*h)(int, void *), int f, const char *n, void *data)
{
	(void)d; (void)irq; (void)f; (void)n;
	irq_handler = h;
	irq_data = data;
	irq_ready = true;
	irq_check();
	return 0;
}
static const char *dev_name(struct device *d) { (void)d; return "i2c"; }
static void platform_set_drvdata(struct platform_device *p, void *d) { p->data = p->dev.data = d; }
static void *platform_get_drvdata(struct platform_device *p) { return p->data; }
static void *dev_get_drvdata(struct device *d) { return d->data; }

static bool of_property_read_bool(struct device_node *n, const char *name)
{
	return !strcmp(name, "mediatek,fifo_only") && n->fifo_only;
}
static int of_property_read_u32(struct device_node *n, const char *name, u32 *v)
{
	if (!strcmp(name, "clock-frequency"))
		*v = 400000;
	else if (!strcmp(name, "clock-div"))
		*v = n->div;
	else if (!strcmp(name, "ch_offset_default") && n->bank)
		*v = 0x100;
	else
		return -EINVAL;
	return 0;
}
static __attribute__((unused)) bool of_machine_is_compatible(const char *s) { return denniz && !strcmp(s, "oneplus,denniz"); }
static void i2c_parse_fw_timings(struct device *d, struct i2c_timings *t, bool x) { (void)d; (void)x; t->scl_int_delay_ns = 0; }

static struct clk *devm_clk_get(struct device *d, const char *id) { (void)d; return strcmp(id, "main") ? &clk_dma : &clk_main; }
static struct clk *devm_clk_get_optional(struct device *d, const char *id) { (void)d; (void)id; return NULL; }
static unsigned long clk_get_rate(struct clk *c) { return c->rate; }
static int clk_bulk_enable(int n, struct clk_bulk_data *c) { (void)n; (void)c; say("clk on"); return 0; }
static int clk_bulk_prepare_enable(int n, struct clk_bulk_data *c) { return clk_bulk_enable(n, c); }
static void clk_bulk_disable(int n, struct clk_bulk_data *c) { (void)n; (void)c; say("clk off"); }
static void clk_bulk_unprepare(int n, struct clk_bulk_data *c) { (void)n; (void)c; }
static struct regulator *devm_regulator_get_optional(struct device *d, const char *n) { (void)d; (void)n; return ERR_PTR(-ENODEV); }
static int regulator_enable(struct regulator *r) { (void)r; return 0; }
static int regulator_disable(struct regulator *r) { (void)r; return 0; }

static struct i2c_adapter *adapter;
static void *i2c_get_adapdata(struct i2c_adapter *a) { return a->data; }
static void i2c_set_adapdata(struct i2c_adapter *a, void *d) { a->data = d; }
static int i2c_add_adapter(struct i2c_adapter *a) { adapter = a; return 0; }
static void i2c_del_adapter(struct i2c_adapter *a) { (void)a; }
static void i2c_mark_adapter_suspended(struct i2c_adapter *a) { (void)a; }
static void i2c_mark_adapter_resumed(struct i2c_adapter *a) { (void)a; }
static bool i2c_check_quirks(struct i2c_adapter *a, u32 q) { return a->quirks && (a->quirks->flags & q) == q; }
static u8 i2c_8bit_addr_from_msg(const struct i2c_msg *m) { return m->addr << 1 | (m->flags & I2C_M_RD); }
#define of_device_get_match_data(dev) (&mt8192_compat)
#define module_platform_driver(d) static struct platform_driver *driver = &d
