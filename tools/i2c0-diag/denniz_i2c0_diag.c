// SPDX-License-Identifier: GPL-2.0-only
/*
 * Is the touch bus of the OnePlus Nord 2 five times too fast? (docs/TOUCHSCREEN.md section 10)
 *
 * The board tree says clock-div = <5>. The OnePlus driver writes that divider into CLOCK_DIV; i2c-mt65xx takes
 * it for a fixed one and writes 0. This module times the transfers on i2c0 and, with div=5, writes the OnePlus
 * low field, 0x0004: Denniz read back that value when probed with 0x0404. Transfer times must confirm the
 * effect. It starts no transfer itself, touches no other register, bus, pin or supply, and refuses
 * unless the controller is set up exactly as expected. Unloading or a restart undoes it.
 */
#include <linux/clk.h>
#include <linux/i2c.h>
#include <linux/io.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>

#define BUS_NODE	"/i2c0@11015000"
#define CLOCK_DIV	0x48
#define DIV_DENNIZ	0x0004	/* 5 - 1; the upper byte did not stick on Denniz */
#define RECORDS		64

#define HTIMING		0x20
#define LTIMING		0x2c

/* CLOCK_DIV must be first. The others are only logged. */
static const struct { u16 reg; const char *name; } setup[] = {
	{ CLOCK_DIV, "CLOCK_DIV" }, { HTIMING, "HTIMING" }, { LTIMING, "LTIMING" }, { 0x28, "EXT_CONF" },
	{ 0x3c, "SDA_TIMING" }, { 0x30, "HS" },
};

static unsigned int div;
module_param(div, uint, 0444);
MODULE_PARM_DESC(div, "0: only look and time (default), 5: also divide the bus clock as OnePlus does");

static struct i2c_adapter *adapter;
static const struct i2c_algorithm *original;
static struct i2c_algorithm timed;
static struct clk *clock;
static void __iomem *base;

static struct { u8 reg; u16 wr, rd, div; int us, result; } record[RECORDS];
static unsigned int records;

/* The adapter's lock is held. */
static int timed_xfer(struct i2c_adapter *a, struct i2c_msg *msgs, int num)
{
	unsigned int n = records;
	ktime_t start;
	int result, us;

	result = clk_enable(clock);
	if (result)
		return result;
	/* i2c-mt65xx sets it back to 0 after a failed transfer. */
	if (div && readw(base + CLOCK_DIV) != DIV_DENNIZ)
		writew(DIV_DENNIZ, base + CLOCK_DIV);

	start = ktime_get();
	result = original->xfer(a, msgs, num);
	us = ktime_us_delta(ktime_get(), start);

	/* No printing here: it would give the chip extra time. */
	if (n < RECORDS) {
		bool read_last = msgs[num - 1].flags & I2C_M_RD;

		record[n].reg = msgs[0].flags & I2C_M_RD || !msgs[0].len ? 0 : msgs[0].buf[0];
		record[n].wr = msgs[0].flags & I2C_M_RD ? 0 : msgs[0].len;
		record[n].rd = read_last ? msgs[num - 1].len : 0;
		record[n].div = readw(base + CLOCK_DIV);
		record[n].us = us;
		record[n].result = result;
		records = n + 1;
	}
	clk_disable(clock);
	return result;
}

static int records_get(char *buf, const struct kernel_param *p)
{
	unsigned int i;
	int n = 0;

	i2c_lock_bus(adapter, I2C_LOCK_ROOT_ADAPTER);
	for (i = 0; i < records; i++)
		n += scnprintf(buf + n, PAGE_SIZE - n, "%02x w%u r%u %dus div %04x = %d\n", record[i].reg, record[i].wr,
			       record[i].rd, record[i].us, record[i].div, record[i].result);
	i2c_unlock_bus(adapter, I2C_LOCK_ROOT_ADAPTER);
	return n;
}
static const struct kernel_param_ops records_ops = { .get = records_get };
module_param_cb(records, &records_ops, NULL, 0400);
MODULE_PARM_DESC(records, "first 64 transfers: register, bytes written and read, duration, CLOCK_DIV, result");

/* The touch driver must not be using the bus yet: it has to start at the new speed. */
static bool touch_in_use(struct device_node *bus)
{
	struct device_node *child = of_get_child_by_name(bus, "touchscreen");
	struct i2c_client *client = child ? of_find_i2c_device_by_node(child) : NULL;
	bool used = !client || client->dev.driver;

	if (client)
		put_device(&client->dev);
	of_node_put(child);
	return used;
}

/* Bus speed from the timing registers: high and low part, each samples * steps of the divided clock. */
static unsigned int bus_hz(unsigned long source, unsigned int divider)
{
	u16 high = readw(base + HTIMING), low = readw(base + LTIMING);

	return source / divider / (((high >> 8 & 7) + 1) * ((high & 0x3f) + 1) +
				   ((low >> 6 & 7) + 1) * ((low & 0x3f) + 1));
}

static int __init diag_init(void)
{
	struct device_node *bus;
	unsigned long rate;
	unsigned int meant;
	bool expected;
	u32 dt_div = 0;
	int i, error;

	if ((div && div != 5) || !of_machine_is_compatible("oneplus,denniz"))
		return -EINVAL;
	bus = of_find_node_by_path(BUS_NODE);
	if (!bus)
		return -ENOENT;

	error = -EBUSY;
	if (touch_in_use(bus)) {
		pr_err("denniz_i2c0_diag: touch driver is active or its device is missing\n");
		goto put_node;
	}
	error = -ENOENT;
	adapter = of_get_i2c_adapter_by_node(bus);
	if (!adapter)
		goto put_node;
	clock = of_clk_get(bus, 0);
	if (IS_ERR(clock)) {
		error = PTR_ERR(clock);
		goto put_adapter;
	}
	base = of_iomap(bus, 0);
	if (!base) {
		error = -ENOMEM;
		goto put_clock;
	}
	error = clk_prepare(clock);
	if (error)
		goto unmap;

	i2c_lock_bus(adapter, I2C_LOCK_ROOT_ADAPTER);
	error = clk_enable(clock);
	if (error)
		goto unlock;
	rate = clk_get_rate(clock);
	of_property_read_u32(bus, "clock-div", &dt_div);
	pr_info("denniz_i2c0_diag: source clock %lu Hz, clock-div %u in the device tree\n", rate, dt_div);
	for (i = 0; i < ARRAY_SIZE(setup); i++)
		pr_info("denniz_i2c0_diag: %s %04x\n", setup[i].name, readw(base + setup[i].reg));
	meant = bus_hz(rate, 5);
	pr_info("denniz_i2c0_diag: bus speed %u Hz if divided by 5, %u Hz if not\n", meant, bus_hz(rate, 1));
	expected = dt_div == 5 && !readw(base + CLOCK_DIV) && meant >= 300000 && meant <= 410000;
	if (!expected) {
		pr_err("denniz_i2c0_diag: not the expected setup, nothing changed\n");
		error = -ENODEV;
	} else {
		if (div)
			writew(DIV_DENNIZ, base + CLOCK_DIV);
		pr_info("denniz_i2c0_diag: CLOCK_DIV is now %04x\n", readw(base + CLOCK_DIV));
		if (div && readw(base + CLOCK_DIV) != DIV_DENNIZ) {
			pr_err("denniz_i2c0_diag: CLOCK_DIV does not keep the value\n");
			writew(0, base + CLOCK_DIV);
			error = -EIO;
		} else {
			original = adapter->algo;
			timed = *original;
			timed.xfer = timed_xfer;
			adapter->algo = &timed;
		}
	}
	clk_disable(clock);
unlock:
	i2c_unlock_bus(adapter, I2C_LOCK_ROOT_ADAPTER);
	if (!error) {
		of_node_put(bus);
		return 0;
	}
	clk_unprepare(clock);
unmap:
	iounmap(base);
put_clock:
	clk_put(clock);
put_adapter:
	i2c_put_adapter(adapter);
put_node:
	of_node_put(bus);
	return error;
}

static void __exit diag_exit(void)
{
	i2c_lock_bus(adapter, I2C_LOCK_ROOT_ADAPTER);
	adapter->algo = original;
	if (div && !clk_enable(clock)) {
		writew(0, base + CLOCK_DIV);
		clk_disable(clock);
	}
	i2c_unlock_bus(adapter, I2C_LOCK_ROOT_ADAPTER);
	clk_unprepare(clock);
	iounmap(base);
	clk_put(clock);
	i2c_put_adapter(adapter);
}

module_init(diag_init);
module_exit(diag_exit);
MODULE_DESCRIPTION("Touch bus speed check for the OnePlus Nord 2");
MODULE_LICENSE("GPL");
