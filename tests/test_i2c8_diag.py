"""R16-DIAG2: run the i2c8 diagnostic code against fake registers and check exactly what it touches."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parent.parent
PACKAGE = REPO / "device/testing/linux-oneplus-denniz"
PATCH = PACKAGE / "denniz-i2c8-diag.patch"

HARNESS = r"""
#include <stdbool.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
typedef unsigned short u16; typedef unsigned int u32;
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define dev_info(dev, ...) printf("LOG " __VA_ARGS__)
enum { I2C_MASTER_WR = 1, I2C_MASTER_RD, I2C_MASTER_WRRD };
enum { I2C_MT65XX_CLK_MAIN, I2C_MT65XX_CLK_DMA };
enum { OFFSET_INT_FLAG = 0, OFFSET_INT_EN = 4, OFFSET_EN = 8, OFFSET_RST = 0xc, OFFSET_CON = 0x18,
       OFFSET_TX_LEN = 0x24, OFFSET_RX_LEN = 0x28 };
/* v2 offsets, as in mt_i2c_regs_v2 and the vendor V2_ table */
enum I2C_REGS_OFFSET { OFFSET_SLAVE_ADDR, OFFSET_INTR_MASK, OFFSET_INTR_STAT, OFFSET_CONTROL, OFFSET_TRANSFER_LEN,
	OFFSET_TRANSAC_LEN, OFFSET_TIMING, OFFSET_START, OFFSET_EXT_CONF, OFFSET_LTIMING, OFFSET_HS, OFFSET_IO_CONFIG,
	OFFSET_TRANSFER_LEN_AUX, OFFSET_CLOCK_DIV, OFFSET_DEBUGSTAT, OFFSET_FIFO_STAT };
static const u16 v2[] = { 4, 8, 0xc, 0x10, 0x14, 0x18, 0x20, 0x24, 0x28, 0x2c, 0x30, 0x34, 0x44, 0x48, 0xe4, 0xf4 };
struct i2c_msg { u16 addr, flags, len; unsigned char *buf; };
struct comp { const u16 *regs; };
@TYPES@
struct mtk_i2c { void *dev; char *base, *pdmabase; int op; unsigned int clk_src_div, speed_hz;
	struct { int timeout; } adap; struct { void *clk; } clocks[2];
	struct { u16 htiming, ltiming, ext, hs, inter_clk_div; } ac_timing;
	const struct comp *dev_comp; struct denniz_diag diag; };
static char i2c_mem[0x1000], dma_mem[0x180];
static u16 readw(char *p) { printf("I2C %lx\n", (long)(p - i2c_mem)); return 0xffff; }
static u32 readl(char *p) { printf("DMA %lx\n", (long)(p - dma_mem)); return 0xffffffff; }
static u16 mtk_i2c_readw(struct mtk_i2c *i, enum I2C_REGS_OFFSET r) { return readw(i->base + i->dev_comp->regs[r]); }
static bool __clk_is_enabled(void *c) { return true; }
enum { IRQCHIP_STATE_PENDING, IRQCHIP_STATE_MASKED };
static int irq_get_irqchip_state(int irq, int which, bool *state) { printf("GIC %d %d\n", irq, which); *state = which; return 0; }
static unsigned long clk_get_rate(void *c) { return 124800000; }
static int scnprintf(char *b, size_t n, const char *f, ...)
{ va_list a; va_start(a, f); int r = vsnprintf(b, n, f, a); va_end(a); return r < (int)n ? r : (int)n - 1; }
@CODE@
static void irq(struct mtk_i2c *i2c, u16 intr_stat)
{
@ISR@
}
int main(void)
{
	static const struct comp c = { v2 };
	unsigned char reg = 3, other = 4, data[4];
	struct mtk_i2c i = { .base = i2c_mem, .pdmabase = dma_mem, .op = I2C_MASTER_WRRD, .dev_comp = &c, .adap = { 500 } };
	struct i2c_msg m[2] = { { 0x34, 0, 1, &reg }, { 0x34, 1, 2, data } };

	printf("other controller %d\n", denniz_diag_match(&i, m));
	i.diag.left = DENNIZ_DIAG_REPORTS; i.diag.irq = 77;
	m[0].addr = 0x50; printf("other address %d\n", denniz_diag_match(&i, m));
	m[0].addr = 0x37; printf("left amp %d\n", denniz_diag_match(&i, m));
	m[0].addr = 0x34; printf("right amp %d\n", denniz_diag_match(&i, m));
	m[0].buf = &other; printf("other register %d\n", denniz_diag_match(&i, m)); m[0].buf = &reg;
	m[1].len = 4; printf("other length %d\n", denniz_diag_match(&i, m)); m[1].len = 2;
	i.op = I2C_MASTER_WR; printf("plain write %d\n", denniz_diag_match(&i, m)); i.op = I2C_MASTER_WRRD;

	printf("== completed\n");
	irq(&i, 0x55);
	denniz_diag_arm(&i); irq(&i, 2); irq(&i, 1); denniz_diag_sample(&i, 499); irq(&i, 0x55);
	denniz_diag_report(&i, 0x34, -6);
	printf("== timeout\n");
	denniz_diag_arm(&i); denniz_diag_sample(&i, 0);
	printf("== printed\n");
	denniz_diag_report(&i, 0x34, -110);
	printf("== failed before wait\n");
	denniz_diag_arm(&i); denniz_diag_report(&i, 0x34, -12); printf("armed %d\n", i.diag.armed);
	printf("== budget\n");
	denniz_diag_arm(&i); denniz_diag_sample(&i, 1); denniz_diag_report(&i, 0x34, 2);
	printf("after budget %d\n", denniz_diag_match(&i, m));
	return 0;
}
"""


def added() -> str:
    return "".join(line[1:] for line in PATCH.read_text().splitlines(True)
                   if line.startswith("+") and not line.startswith("+++"))


def cut(text: str, start: str, end: str) -> str:
    first = text.index(start)
    return text[first:text.index(end, first) + len(end)]


class DiagPatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("cc") or shutil.which("gcc")
        if not compiler:
            raise unittest.SkipTest("no host C compiler")
        code = added()
        source = HARNESS.replace("@TYPES@", cut(code, "/* DIAGNOSTIC BUILD ONLY", "dma_rx_len, dma_debug;\n};\n"))
        source = source.replace("@CODE@", cut(code, "/* The existing TFA9874", "d->dma_rx_len, d->dma_debug);\n}\n"))
        source = source.replace("@ISR@", cut(code, "\tif (READ_ONCE(i2c->diag.armed)) {", "\n\t}\n"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "diag.c").write_text(source)
            subprocess.run([compiler, "-Wall", "-Werror", "-fsanitize=address,undefined", "-o", path / "diag", path / "diag.c"],
                           check=True)
            output = subprocess.run([path / "diag"], check=True, capture_output=True, text=True).stdout
        parts = re.split(r"^== (.*)\n", output, flags=re.M)
        cls.match = parts[0]
        cls.part = dict(zip(parts[1::2], parts[2::2]))

    def test_only_the_amp_id_read_matches(self):
        self.assertEqual(re.findall(r" (\d)$", self.match, re.M), ["0", "0", "1", "1", "0", "0", "0"])

    def test_timeout_reads_exactly_the_approved_registers(self):
        both = [0x24, 0xc, 0x8, 0xf4, 0xe4, 0x4, 0x10, 0x14, 0x44, 0x18, 0x20, 0x2c, 0x28, 0x30, 0x34]
        want = [f"I2C {offset + bank:x}" for offset in both for bank in (0, 0x100)] + ["I2C 48", "I2C 40", "I2C 140", "GIC 77 0", "GIC 77 1"]
        want += [f"DMA {offset:x}" for offset in (0, 4, 8, 0xc, 0x24, 0x28, 0x50, 0x18)]
        self.assertCountEqual(self.part["timeout"].splitlines(), want)
        # FIFO data and ERROR in each bank, and the DMA buffer address registers
        for never in ("I2C 0", "I2C 100", "I2C 84", "I2C 184", "DMA 1c", "DMA 20", "DMA 54", "DMA 58"):
            self.assertNotIn(never, self.part["timeout"].splitlines())

    def test_reports_never_read_registers_and_are_bounded(self):
        self.assertNotRegex(self.part["printed"], r"(?m)^(I2C|DMA|GIC) ")
        self.assertEqual(self.part["printed"].count("LOG "), 4)
        self.assertIn("DEBUGSTAT=ffff/ffff", self.part["printed"])
        self.assertIn("IO_CONFIG=ffff/ffff\n", self.part["printed"])  # the line buffer is not cut off
        self.assertIn("gic pending=0 masked=1 err=0 ", self.part["printed"])
        self.assertIn("after budget 0", self.part["budget"])

    def test_completed_transfer_reports_interrupts_without_register_reads(self):
        self.assertNotRegex(self.part["completed"], r"(?m)^(I2C|DMA|GIC) ")
        self.assertEqual(self.part["completed"].count("LOG "), 1)
        self.assertIn("ret=-6 irqs=2 irq_or=0003 irq_last=0001 ", self.part["completed"])

    def test_failure_before_the_wait_disarms(self):
        self.assertIn("armed 0", self.part["failed before wait"])

    def test_patch_adds_no_register_write_and_changes_one_line(self):
        text = PATCH.read_text()
        self.assertNotRegex(added(), r"\b(writew|writel|mtk_i2c_writew|regmap_|udelay|msleep|i2c_transfer)\b")
        self.assertNotIn("DATA_PORT)", added())
        self.assertEqual(re.findall(r"^\+\+\+ b/(\S+)", text, re.M), ["drivers/i2c/busses/i2c-mt65xx.c"])
        self.assertEqual(re.findall(r"^-(?!--)(.*)$", text, re.M),
                         ["\ti2c->base = devm_platform_get_and_ioremap_resource(pdev, 0, NULL);"])

    def test_recipe_is_labelled_and_applies_the_patch_last(self):
        recipe = (PACKAGE / "APKBUILD").read_text()
        self.assertIn(f"{hashlib.sha512(PATCH.read_bytes()).hexdigest()}  {PATCH.name}\n", recipe)
        self.assertRegex(recipe, r"denniz-audio-speaker\.patch\n\tdenniz-i2c8-diag\.patch\n\tdenniz_fastboot")
        self.assertIn('pkgdesc="DIAGNOSTIC R16-DIAG2', recipe)


if __name__ == "__main__":
    unittest.main()
