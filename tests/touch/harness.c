/*
 * Runs the interrupt handlers of the real edt-ft5x06.c on a simulated register map and input device.
 * driver.inc is cut out of the driver by tests/test_ft3518.py; PATCHED tells which version it is.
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
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define BIT(n) (1UL << (n))
#define S_IRUSR 0400
#define module_param(name, type, mode)
#define MODULE_PARM_DESC(name, text)
#define READ_ONCE(x) (x)
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define swap(a, b) do { __typeof__(a) t_ = (a); (a) = (b); (b) = t_; } while (0)
#define MT_TOOL_FINGER 0

struct device { int unused; };
struct i2c_client { struct device dev; };
struct regmap { int unused; };
struct regulator;
struct gpio_desc;
struct mutex { int unused; };
struct touchscreen_properties { unsigned int max_x, max_y; bool invert_x, invert_y, swap_x_y; };
struct input_dev { int slot, id[16], x[16], y[16]; };

static bool denniz;		/* this phone, or another board with the same chip */
static __attribute__((unused)) bool of_machine_is_compatible(const char *name)
{
	return denniz && !strcmp(name, "oneplus,denniz");
}

static u16 get_unaligned_be16(const void *p) { const u8 *b = p; return b[0] << 8 | b[1]; }

/* ---- the chip ---- */
static u8 reg[256];
static int doubled;		/* bulk reads return this many first registers twice, as in the phone's capture */
static int doubled_from = 2;	/* only bulk reads of at least this many bytes */
static int fail_at = -1;	/* this read of the frame fails */
static int reads, read_reg[64], read_len[64];

static int regmap_bulk_read(struct regmap *map, unsigned int r, void *out, size_t n)
{
	u8 *b = out;
	size_t i = 0, k = 0;

	(void)map;
	if (reads < 64) {
		read_reg[reads] = r;
		read_len[reads] = n;
	}
	if (reads++ == fail_at)
		return -EIO;
	if (doubled && n >= (size_t)doubled_from) {
		b[i++] = 0;
		for (; k < (size_t)doubled && i < n; k++) {
			b[i++] = reg[(r + k) & 0xff];
			if (i < n)
				b[i++] = reg[(r + k) & 0xff];
		}
	}
	while (i < n)
		b[i++] = reg[(r + k++) & 0xff];
	return 0;
}

static __attribute__((unused)) int regmap_read(struct regmap *map, unsigned int r, unsigned int *v)
{
	u8 b;
	int error = regmap_bulk_read(map, r, &b, 1);

	*v = b;
	return error;
}

/* ---- the input device ---- */
static char trace[1 << 16];
static size_t used;
static int next_id = 1, warnings, logged;

static void say(const char *format, ...)
{
	va_list args;

	va_start(args, format);
	if (used < sizeof(trace) - 100)
		used += vsnprintf(trace + used, sizeof(trace) - used, format, args);
	va_end(args);
}

static void input_mt_slot(struct input_dev *d, int slot) { d->slot = slot; }
static bool input_mt_report_slot_state(struct input_dev *d, int tool, bool active)
{
	(void)tool;
	if (!active) {
		if (d->id[d->slot])
			say("%d:up ", d->slot);
		d->id[d->slot] = 0;
		return false;
	}
	if (!d->id[d->slot]) {
		d->id[d->slot] = next_id++;
		say("%d:down ", d->slot);
	}
	return true;
}
static void touchscreen_report_pos(struct input_dev *d, const struct touchscreen_properties *p,
				   unsigned int x, unsigned int y, bool multitouch)
{
	(void)p;
	(void)multitouch;
	d->x[d->slot] = x;
	d->y[d->slot] = y;
	say("%d:%u,%u ", d->slot, x, y);
}
static void input_mt_report_pointer_emulation(struct input_dev *d, bool use) { (void)d; (void)use; }
static void input_sync(struct input_dev *d) { (void)d; say("| "); }

#define dev_err_ratelimited(dev, ...) ((void)(dev), warnings++)
#define dev_warn_ratelimited(dev, ...) ((void)(dev), warnings++)
#define dev_info(dev, ...) ((void)(dev), logged++)

#include "driver.inc"

static struct i2c_client client;
static struct regmap map;
static struct input_dev input;
static struct edt_ft5x06_ts_data ts;

static void start(enum edt_ver version, int contacts, unsigned int height)
{
	memset(&input, 0, sizeof(input));
	memset(&ts, 0, sizeof(ts));
	ts.client = &client;
	ts.regmap = &map;
	ts.input = &input;
	ts.version = version;
	ts.max_support_points = contacts;
	ts.prop.max_x = 1079;
	ts.prop.max_y = 2399;
	edt_ft5x06_ts_set_tdata_parameters(&ts);
#ifdef PATCHED
	ts.usable_height = height;
	ts.read_chunk = edt_ft3518_board_chunk();
#else
	(void)height;
#endif
	used = 0;
	trace[0] = 0;
	next_id = 1;
	warnings = logged = reads = doubled = 0;
	doubled_from = 2;
	fail_at = -1;
	memset(reg, 0, sizeof(reg));
	memset(reg + 1, 0xff, 0x3e);
}

/* Every other chip: random frames through the generic handler. Both driver versions must print the same. */
static void others(void)
{
	static const struct { enum edt_ver version; int contacts; } chips[] = {
		{ EDT_M06, 5 }, { EDT_M09, 5 }, { EDT_M12, 5 }, { EV_FT, 10 }, { GENERIC_FT, 2 }, { GENERIC_FT, 10 } };

	srand(1);
	for (unsigned int c = 0; c < sizeof(chips) / sizeof(chips[0]); c++) {
		start(chips[c].version, chips[c].contacts, 0);
		for (int i = 0; i < 400; i++) {
			for (int r = 0; r < 256; r++)
				reg[r] = rand() % 4 ? rand() : 0xff;
			reads = 0;
			edt_ft5x06_ts_isr(0, &ts);
			say("<%02x+%d> ", read_reg[0], read_len[0]);
			if (used > sizeof(trace) / 2) {
				puts(trace);
				used = 0;
			}
		}
		puts(trace);
	}
}

#ifdef PATCHED
static int failures;

static void frame(void)
{
	used = 0;
	trace[0] = 0;
	reads = 0;
	edt_ft3518_isr(0, &ts);
}

static void expect(const char *what, const char *want)
{
	while (used && trace[used - 1] == ' ')
		trace[--used] = 0;
	if (strcmp(trace, want)) {
		printf("FAIL %s: got \"%s\", want \"%s\"\n", what, trace, want);
		failures++;
	}
}

static void check(const char *what, bool good)
{
	if (!good) {
		printf("FAIL %s\n", what);
		failures++;
	}
}

static void none(void) { memset(reg + 1, 0xff, 0x3e); reg[1] = 0; reg[2] = 0; }

/* event: 0 down, 1 up, 2 contact. The quarter pixels and the area are filled in, as the chip does. */
static void record(int n, int event, int id, int x, int y)
{
	u8 *r = &reg[3 + 6 * n];

	r[0] = event << 6 | x >> 8;
	r[1] = x;
	r[2] = id << 4 | y >> 8;
	r[3] = y;
	r[4] = 0xb5;
	r[5] = 0x05;
}

static void one(int count, int event, int x, int y)
{
	none();
	reg[2] = count;
	record(0, event, 0, x, y);
}

static void touches(void)
{
	start(GENERIC_FT, 10, 1680);

	one(1, 0, 540, 840); frame(); expect("press", "0:down 0:540,840 |");
	check("one record: 15 bytes from 0x01, then 0x3e",
	      denniz ? reads == 16 && read_reg[14] == 0x0f && read_reg[15] == 0x3e : reads == 2 && read_reg[0] == 0x01 && read_len[0] == 15 && read_reg[1] == 0x3e && read_len[1] == 1);
	one(1, 2, 541, 845); frame(); expect("move", "0:541,845 |");
	one(1, 2, 600, 900); frame(); expect("move again", "0:600,900 |");
	one(0, 1, 600, 900); frame(); expect("release", "0:up |");
	frame(); expect("the old packet once more, as the phone sends it before the next tap", "|");
	one(1, 0, 10, 20); frame(); expect("next press", "0:down 0:10,20 |");
	one(0, 1, 10, 20); frame(); expect("next release", "0:up |");
	check("no warnings", !warnings);

	/* Two records fit the first read; a third needs the second read. */
	none(); reg[2] = 2; record(0, 0, 0, 100, 200); record(1, 0, 1, 300, 400);
	frame(); expect("two contacts", "0:down 0:100,200 1:down 1:300,400 |");
	check("two records need no long read", denniz ? reads == 16 : reads == 2 && read_len[1] == 1);
	none(); reg[2] = 3; record(0, 2, 1, 301, 401); record(1, 2, 0, 101, 201); record(2, 0, 4, 500, 600);
	frame(); expect("three contacts in any order", "0:101,201 1:301,401 4:down 4:500,600 |");
	check("three records: 47 more bytes from 0x10",
	      denniz ? reads == 62 && read_reg[61] == 0x3e : reads == 2 && read_reg[1] == 0x10 && read_len[1] == 47);
	none(); reg[2] = 2; record(0, 1, 1, 301, 401); record(1, 2, 0, 102, 202); record(2, 2, 4, 501, 601);
	frame(); expect("one lifts, two stay", "0:102,202 1:up 4:501,601 |");
	none(); reg[2] = 1; record(0, 2, 4, 502, 602);
	frame(); expect("a contact that is no longer listed has ended", "0:up 4:502,602 |");
	none(); reg[2] = 10;
	for (int i = 0; i < 10; i++)
		record(i, 2, i, 100 + i, 200 + i);
	frame();
	for (int i = 0; i < 10; i++)
		check("ten contacts", input.id[i] && input.x[i] == 100 + i && input.y[i] == 200 + i);
	reg[1] = reg[2] = reg[3] = 0xff;
	frame(); expect("firmware restart", "0:up 1:up 2:up 3:up 4:up 5:up 6:up 7:up 8:up 9:up |");
}

static void positions(void)
{
	static const int at[][2] = { {0, 0}, {1079, 0}, {0, 1679}, {1079, 1679}, {540, 1200} };
	char want[64];

	/* Whole display pixels, 1:1, corner to corner. */
	for (unsigned int i = 0; i < sizeof(at) / sizeof(at[0]); i++) {
		start(GENERIC_FT, 10, 1680);
		one(1, 0, at[i][0], at[i][1]); frame();
		snprintf(want, sizeof(want), "0:down 0:%d,%d |", at[i][0], at[i][1]);
		expect("position", want);
	}
	start(GENERIC_FT, 10, 0);
	one(1, 0, 1079, 2399); frame(); expect("whole panel without a limit", "0:down 0:1079,2399 |");

	/* The damaged lower 30 %. */
	start(GENERIC_FT, 10, 1680);
	one(1, 0, 500, 1680); frame(); expect("landing in the lower part", "|");
	one(1, 2, 500, 1000); frame(); expect("moving up from there", "|");
	one(0, 1, 500, 1000); frame(); expect("lifting", "|");
	one(1, 0, 500, 1000); frame(); expect("landing in the upper part", "0:down 0:500,1000 |");
	one(1, 2, 500, 1700); frame(); expect("sliding into the lower part", "0:up |");
	one(1, 2, 500, 1000); frame(); expect("and back without lifting", "|");
	none(); reg[2] = 2; record(0, 2, 0, 500, 2300); record(1, 0, 1, 20, 30);
	frame(); expect("another finger still works", "1:down 1:20,30 |");
	check("the lower part is no error", !warnings);
}

static void rejected(const char *what)
{
	int before = warnings;

	frame();
	expect(what, "");
	check("warned", warnings == before + 1);
	check(what, input.id[0] && input.x[0] == 540 && input.y[0] == 840);
}

static void malformed(void)
{
	start(GENERIC_FT, 10, 1680);
	one(1, 0, 540, 840); frame();	/* a finger rests; no bad packet may move or end it */

	one(11, 2, 1, 1); rejected("more than ten contacts");
	one(1, 2, 1080, 1); rejected("x beyond the panel");
	one(1, 2, 3999, 1); rejected("x from the capture");
	one(1, 2, 2048 + 500, 1); rejected("x beyond 2047");
	one(1, 2, 1, 2400); rejected("y beyond the panel");
	one(0, 2, 1, 1); rejected("a contact, but count 0");
	one(1, 3, 1, 1); rejected("reserved event");
	none(); reg[2] = 2; record(0, 2, 0, 1, 1); record(1, 2, 0, 2, 2); rejected("same ID twice");
	none(); reg[2] = 2; record(0, 2, 0, 1, 1); record(1, 1, 0, 2, 2); rejected("pressed and released at once");
	none(); reg[2] = 1; record(0, 2, 12, 1, 1); rejected("ID 12");
	none(); reg[2] = 3; record(0, 2, 0, 1, 1); record(1, 2, 1, 2, 2); record(2, 2, 2, 2000, 1);
	rejected("bad third record");

	none(); frame(); expect("no record at all", "");
	reg[1] = 0xff; reg[2] = 0; reg[3] = 0xff; frame(); expect("wake-up packet", "");
	one(1, 2, 1, 1); fail_at = 0; frame(); expect("first read fails", "");
	fail_at = 1; frame(); expect("second read fails", "");
	fail_at = denniz ? 15 : 1; frame(); expect("last read fails", "");
	fail_at = -1;

	/* Nothing after the first unused record counts. */
	none(); reg[2] = 1; record(0, 2, 0, 541, 841); record(2, 0, 3, 7, 7);
	frame(); expect("leftovers after the end", "0:541,841 |");
	one(0, 1, 541, 841); frame(); expect("still ends properly", "0:up |");
}

/*
 * The phone's fault: the first eight registers of a long read arrive twice. This model explains every
 * complete frame of the capture. The fifth byte is not visible there; 0xc5 is one value that fits.
 */
static void capture(void)
{
	int bad = 0;

	start(GENERIC_FT, 10, 1680);
	doubled = 8;
	one(1, 2, 0x255, 0x348); reg[7] = 0xc5; reads = 0;
	edt_ft5x06_ts_isr(0, &ts); expect("generic reader, as captured: down and up in one frame", "0:down 0:0,257 0:up |");
	start(GENERIC_FT, 10, 1680);
	doubled = 8;
	one(1, 2, 0x2a2, 0x548); reg[7] = 0xc5; reads = 0;
	edt_ft5x06_ts_isr(0, &ts); expect("generic reader, as captured: two positions", "0:down 0:0,257 0:674,1285 |");
	start(GENERIC_FT, 10, 1680);
	doubled = 8;
	one(0, 1, 0x29f, 0x548); reg[7] = 0xc5; reads = 0;
	edt_ft5x06_ts_isr(0, &ts); expect("generic reader, as captured: x 3999", "0:down 0:0,0 0:3999,1285 |");

	/* If the stock reads suffer from it as well, no position and state may turn into a touch. */
	for (int state = 0; state < 32; state++)
		for (int event = 0; event < 3; event++)
			for (int x = 0; x < 1080; x += 7)
				for (int y = 0; y < 2400; y += 13) {
					start(GENERIC_FT, 10, 1680);
					doubled = 8;
					one(event != 1, event, x, y);
					reg[1] = state;
					frame();
					bad += strstr(trace, "down") != NULL;
				}
	if (bad)
		printf("FAIL %d doubled packets became touches\n", bad);
	failures += bad != 0;

	/* Short reads get around it if only long ones are affected. */
	start(GENERIC_FT, 10, 1680);
	doubled = 8;
	doubled_from = 9;
	ft3518_chunk = 8;
	one(1, 0, 540, 840); frame(); expect("chunks of 8", "0:down 0:540,840 |");
	check("8 + 7 bytes", reads == 3 && read_reg[0] == 1 && read_len[0] == 8 && read_reg[1] == 9 && read_len[1] == 7);
	ft3518_chunk = 0;
}

/* This phone reads single registers without being told; no other board does. */
static void board(void)
{
	bool single = true;

	denniz = true;
	start(GENERIC_FT, 10, 1680);
	doubled = 8;
	one(1, 0, 602, 1140); frame(); expect("this phone, bursts doubled", "0:down 0:602,1140 |");
	for (int i = 0; i < reads && i < 64; i++)
		single &= read_len[i] == 1;
	check("only single registers", single && reads == 16);
	ft3518_chunk = 63;
	frame(); expect("bursts can still be forced", ""); check("one burst", read_len[0] == 15);
	ft3518_chunk = 0;
	denniz = false;
	start(GENERIC_FT, 10, 1680);
	one(1, 0, 602, 1140); frame(); check("other boards read as the stock driver", reads == 2 && read_len[0] == 15);
}

/* stdin: "first-register bytes..." per line. Prints what the parser makes of each packet. */
static void packets(void)
{
	char line[1024];

	while (fgets(line, sizeof(line), stdin)) {
		struct edt_ft3518_contact c[FT3518_CONTACTS];
		u8 buf[FT3518_PACKET_LEN + 1];
		char *at = line;
		int skip = !strtol(at, &at, 16), result;

		memset(buf, 0xff, sizeof(buf));
		for (int i = 0; i < 20; i++)
			buf[i] = strtol(at, &at, 16);
		result = edt_ft3518_parse(buf + skip, 1079, 2399, c);
		if (result == 1)
			printf("%d %d %d,%d\n", result, c[0].type, c[0].x, c[0].y);
		else
			printf("%d\n", result);
	}
}

static void diagnostics(void)
{
	start(GENERIC_FT, 10, 1680);
	one(1, 0, 540, 840); frame(); check("silent by default", !logged && reads == 2);
	ft3518_trace = 1;
	one(1, 2, 541, 841); frame(); expect("tracing changes no event", "0:541,841 |");
	check("one packet traced in five lines", logged == 5 && !ft3518_trace);
	for (int i = 0; i < reads && i < 64; i++)
		check("only packet registers", read_reg[i] + read_len[i] <= 0x3f);
	reads = 0; logged = 0; frame(); check("then silent again", !logged && reads == 2);
}
#endif

int main(int argc, char **argv)
{
	if (argc > 1 && !strcmp(argv[1], "others")) {
		others();
		return 0;
	}
#ifdef PATCHED
	if (argc > 1) {
		packets();
		return 0;
	}
	for (int i = 0; i < 2; i++) {
		denniz = i;
		touches();
		positions();
		malformed();
	}
	denniz = false;
	capture();
	board();
	diagnostics();
	check("only the FT3518 uses the new reader", edt_ft3518_data.ft3518 && !edt_ft5x06_data.ft3518 &&
	      !edt_ft5452_data.ft3518 && !edt_ft5506_data.ft3518 && !edt_ft6236_data.ft3518 &&
	      !edt_ft8201_data.ft3518 && !edt_ft8716_data.ft3518 && !edt_ft8719_data.ft3518);
	if (failures)
		return 1;
	puts("all good");
#endif
	return 0;
}
