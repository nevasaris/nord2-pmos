/* Runs i2c-mt65xx.c (driver.inc, base or patched) on sim.h. Arguments: controller, scenario. */
#include "sim.h"
#include "driver.inc"

static u8 wbuf[8192], rbuf[8192];

static int xfer(struct i2c_msg *m, int n)
{
	int ret;

	say("== %d message(s), %d byte(s)", n, m[0].len);
	mapped = 0;
	ret = adapter->algo->xfer(adapter, m, n);
	say("ret %d", ret);
	return ret;
}

static int rdreg(u8 addr, u8 reg, int len)
{
	struct i2c_msg m[2] = { { addr, 0, 1, wbuf }, { addr, I2C_M_RD, len, rbuf } };
	int ret;

	wbuf[0] = reg;
	memset(rbuf, 0xee, sizeof(rbuf));
	ret = xfer(m, 2);
	if (ret == 2)
		say("data %02x %02x %s", rbuf[0], rbuf[1], memcmp(rbuf, chip + reg, len) ? "WRONG" : "good");
	return ret;
}

static int wr(u8 addr, u8 reg, int len)
{
	struct i2c_msg m = { addr, 0, len, wbuf };

	for (int i = 1; i < len; i++)
		wbuf[i] = i * 7 + len;
	wbuf[0] = reg;
	if (xfer(&m, 1) == 1)
		say("chip %s", memcmp(chip + reg, wbuf + 1, len - 1) ? "WRONG" : "good");
	return 0;
}

int main(int argc, char **argv)
{
	static struct device_node node = { .div = 1 };
	static struct platform_device pdev = { .dev = { .of_node = &node }, .res = { 0x11015000, 0x11015fff } };
	const char *what = argc > 2 ? argv[2] : "all";
	struct i2c_msg one = { 0x34, I2C_M_RD, 2, rbuf }, two[2] = { { 0x34, 0, 2, wbuf }, { 0x34, 0, 2, wbuf } };
	int ret;

	if (!strncmp(argv[1], "i2c8", 4)) {
		pdev.res = (struct resource) { 0x11d04000, 0x11d04fff };
		node.bank = channels = true;
		/* phone, 19d */
		R16(0x10c) = 1; R16(0x108) = 0x1f8; R16(0x104) = 0x6a; R16(0x124) = 2; R16(0x140) = 3;
		R16(0x110) = 0x28; R16(0x120) = 0x405; R16(0x12c) = 0x23; R16(0x128) = 0x1801; R16(0x134) = 3; R16(0x48) = 0x404;
	}
	if (!strcmp(argv[1], "i2c8-other-board"))
		denniz = channels = false;
	if (!strcmp(argv[1], "i2c4")) {		/* another multi-channel node of this board */
		pdev.res = (struct resource) { 0x11d02000, 0x11d02fff };
		node.bank = true;
	}
	if (!strcmp(argv[1], "i2c11")) {	/* charger */
		pdev.res = (struct resource) { 0x1101a000, 0x1101afff };
		node.fifo_only = true;
	}
	if (!strcmp(what, "clock"))
		clk_main.rate = 26000000;
	chip_addr = 0x34;
	for (unsigned int i = 0; i < sizeof(chip); i++)
		chip[i] = i * 13 + (i >> 8);
	chip[3] = 0x0c;
	chip[4] = 0x74;

	say("== probe");
	ret = driver->probe(&pdev);
	say("ret %d", ret);
	if (ret)
		return 0;
	if (!strcmp(what, "id") || !strcmp(what, "all"))
		rdreg(0x34, 3, 2);
	if (!strcmp(what, "all")) {
		wr(0x34, 0x10, 3);
		wr(0x34, 0x20, 8);
		if (!node.fifo_only) {
			wr(0x34, 0x20, 9);
			rdreg(0x34, 0x20, 200);
			wr(0x34, 0x00, 4096);
			rdreg(0x34, 0x00, 4095);
		}
		rdreg(0x34, 3, 2);
		xfer(&one, 1);
		if (!node.fifo_only && !channels)
			xfer(two, 2);
		rdreg(0x37, 3, 2);	/* nobody there */
		rdreg(0x34, 3, 2);
		say("== resume");
		driver->driver.pm->suspend_noirq(&pdev.dev);
		driver->driver.pm->resume_noirq(&pdev.dev);
	}
	if (!strcmp(what, "all") || !strcmp(what, "silent")) {
		line = SILENT;
		rdreg(0x34, 3, 2);
		line = FINE;
		rdreg(0x34, 3, 2);
	}
	if (!strcmp(what, "stuck")) {
		line = STUCK;
		rdreg(0x34, 3, 2);
		line = FINE;
		rdreg(0x34, 3, 2);
	}
	if (!strcmp(what, "arbiter")) {
		line = ARBITER;
		rdreg(0x34, 3, 2);
	}
	if (!strcmp(what, "flood")) {
		line = SILENT;
		for (int i = 0; i < 10; i++)
			rdreg(0x34, 3, 2);
	}
	say("== functions %x quirks %x", adapter->algo->functionality(adapter), adapter->quirks->flags);
	driver->remove(&pdev);
	return 0;
}
