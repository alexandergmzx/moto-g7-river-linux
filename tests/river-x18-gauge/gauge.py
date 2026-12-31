# SPDX-License-Identifier: MIT
"""The whole gauge driver, compiled for the PC against a register file and a settable clock.

Everything in qcom_qg.c between its first register define and its power management table is
compiled as it is, probe included. The kernel's OCV lookup and River's OCV tables are cut out
of the kernel tree. A small command language on stdin plays the hardware; class Gauge writes it.
"""
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests/river-gauge"))
import test_anchor_floor as anchor      # noqa: E402
import test_follow as follow            # noqa: E402

KERNEL = REPO / "build/riverX18/linux"
OLD = KERNEL / anchor.DRIVER
NEW = REPO / "build/riverX18-gauge/driver/qcom_qg.c"

MOCKS = r"""
#include <stddef.h>
#undef abs
/* The kernel's divisor is 32 bits wide */
#undef div_s64
static inline s64 div_s64(s64 a, s64 b) { assert(b == (int32_t)b); return a / b; }
#define abs(x) ((x) < 0 ? -(x) : (x))
#define ENODATA 61
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define __maybe_unused __attribute__((unused))
#define dev_warn(dev, ...) ((void)(dev), fprintf(stderr, __VA_ARGS__))
#define dev_err_probe(dev, err, ...) ((void)(dev), fprintf(stderr, __VA_ARGS__), (int)(err))
#define IS_ERR(p) ((unsigned long)(p) >= (unsigned long)-4095)
#define PTR_ERR(p) ((long)(p))
#define ERR_PTR(e) ((void *)(long)(e))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define IRQF_ONESHOT 0
#define mutex_init(m) ((void)(m))
#define power_supply_put(p) ((void)(p))
#define device_trylock(d) ((void)(d), 1)
#define device_unlock(d) ((void)(d))
struct platform_device { struct device dev; };
typedef irqreturn_t (*irq_handler_t)(int, void *);
struct file_operations { int unused; };
static const struct file_operations qg_follow_fops;
struct power_supply_config { void *drv_data; void *fwnode; };

/* Managed resources, given back in reverse like the driver core does */
static struct { void (*fn)(void *); void *arg; } devres[32];
static int n_devres;
static int devm_add_action_or_reset(struct device *dev, void (*fn)(void *), void *arg)
{
    (void)dev;
    devres[n_devres].fn = fn;
    devres[n_devres++].arg = arg;
    return 0;
}
static void *devm_kzalloc(struct device *dev, size_t n, int gfp) { (void)dev; (void)gfp; return calloc(1, n); }
static struct regmap map;
static struct regmap *dev_get_regmap(struct device *dev, const char *name) { (void)dev; (void)name; return &map; }
static int device_property_read_u32(struct device *dev, const char *name, unsigned int *v)
{ (void)dev; (void)name; *v = 0; return 0; }
static struct iio_channel therm;
static struct iio_channel *devm_iio_channel_get(struct device *dev, const char *name) { (void)dev; (void)name; return &therm; }
static struct nvmem_device nvmem;
static struct nvmem_device *devm_nvmem_device_get(struct device *dev, const char *name) { (void)dev; (void)name; return &nvmem; }
#define LEARNED 3047
static int nvmem_device_read(struct nvmem_device *nv, unsigned int off, size_t n, void *buf)
{
    u16 v = off == 0x46 ? 1 : LEARNED;
    (void)nv;
    memcpy(buf, &v, n);
    return n;
}
static int temp_mdegc = 25000, temp_err;
static int iio_read_channel_processed(struct iio_channel *chan, int *val)
{
    (void)chan;
    if (temp_err)
        return temp_err;
    *val = temp_mdegc;
    return 0;
}

/* The supply: registered until its devm entry runs; then the info goes with its device */
static struct power_supply the_psy;
static void *the_drvdata;
static bool registered, info_freed;
static int notified;
static const struct power_supply_desc *the_desc;
#define power_supply_get_drvdata(psy) ((void)(psy), the_drvdata)
#define dev_fwnode(dev) ((void)(dev), NULL)
#define power_supply_am_i_supplied(psy) ((void)(psy), 0)
#define power_supply_get_by_name(name) ((struct power_supply *)NULL)
static int power_supply_get_property(struct power_supply *psy, enum power_supply_property psp,
                                     union power_supply_propval *val)
{ (void)psy; (void)psp; (void)val; return -ENODEV; }
static void info_free(void) { info_freed = true; memset(&battery, 0x5a, sizeof(battery)); }
static void psy_unregister(void *arg) { (void)arg; registered = false; if (!info_freed) info_free(); }
static struct power_supply *devm_power_supply_register(struct device *dev, const struct power_supply_desc *desc,
                                                       struct power_supply_config *cfg)
{
    the_desc = desc;
    the_drvdata = cfg->drv_data;
    registered = true;
    devm_add_action_or_reset(dev, psy_unregister, NULL);
    return &the_psy;
}
static int power_supply_get_battery_info(struct power_supply *psy, struct power_supply_battery_info **info)
{ (void)psy; *info = &battery; return 0; }
static __maybe_unused void power_supply_put_battery_info(struct power_supply *psy, struct power_supply_battery_info *info)
{ (void)psy; assert(info == &battery); info_free(); }

static struct dentry *debugfs_create_dir(const char *n, void *p) { (void)n; (void)p; return NULL; }
#define debugfs_create_file(...) ((void)qg_follow_fops)
#define debugfs_remove_recursive(d) ((void)(d))
static int devm_delayed_work_autocancel(struct device *dev, struct delayed_work *w, void (*fn)(struct work_struct *))
{ (void)dev; (void)w; (void)fn; return 0; }
static int platform_get_irq_byname_optional(struct platform_device *p, const char *n) { (void)p; (void)n; return 1; }
static int devm_request_threaded_irq(struct device *dev, int irq, void *h, irq_handler_t t, int fl, const char *n, void *d)
{ (void)dev; (void)irq; (void)h; (void)t; (void)fl; (void)n; (void)d; return 0; }
static void *the_qg;
#define platform_set_drvdata(p, d) ((void)(p), the_qg = (d))
#define dev_get_drvdata(dev) ((void)(dev), the_qg)
#define to_delayed_work(work) (work)
#define container_of(ptr, type, member) ((void)(ptr), (type *)the_qg)
"""

MAIN = r"""
static void put16(unsigned int reg, u16 v) { regs[reg] = v & 0xff; regs[reg + 1] = v >> 8; }
static void put24(unsigned int reg, u32 v) { regs[reg] = v; regs[reg + 1] = v >> 8; regs[reg + 2] = v >> 16; }
static struct platform_device pdev;
static int prop(enum power_supply_property p, int *ret)
{
    union power_supply_propval v = { .intval = -99999 };
    *ret = the_desc->get_property(&the_psy, p, &v);
    return v.intval;
}
static void line(void)
{
    static const struct { const char *name; enum power_supply_property p; } P[] = {
        { "cap", POWER_SUPPLY_PROP_CAPACITY }, { "charge", POWER_SUPPLY_PROP_CHARGE_NOW },
        { "full", POWER_SUPPLY_PROP_CHARGE_FULL }, { "counter", POWER_SUPPLY_PROP_CHARGE_COUNTER },
        { "vnow", POWER_SUPPLY_PROP_VOLTAGE_NOW }, { "inow", POWER_SUPPLY_PROP_CURRENT_NOW },
        { "vavg", POWER_SUPPLY_PROP_VOLTAGE_AVG }, { "iavg", POWER_SUPPLY_PROP_CURRENT_AVG },
        { "temp", POWER_SUPPLY_PROP_TEMP }, { "vocv", POWER_SUPPLY_PROP_VOLTAGE_OCV },
        { "design", POWER_SUPPLY_PROP_CHARGE_FULL_DESIGN }, { "status", POWER_SUPPLY_PROP_STATUS },
        { "health", POWER_SUPPLY_PROP_HEALTH } };
    int ret;
    printf("== ms %lld notified %d", now_ms, notified);
    for (unsigned int i = 0; i < ARRAY_SIZE(P); i++) {
        int v = prop(P[i].p, &ret);
        printf(" %s %d", P[i].name, ret ? ret : v);
    }
    printf("\n");
}

int main(void)
{
    char cmd[16];
    long long a, b, c;
    struct seq_file seq;

    while (scanf("%15s %lld %lld %lld", cmd, &a, &b, &c) == 4) {
        if (!strcmp(cmd, "time")) {
            now_ms += a;
        } else if (!strcmp(cmd, "param")) {     /* index, value */
            if (a == 0) follow_current = b;
#ifdef HAVE_VOLT
            if (a == 1) follow_volt = b;
            if (a == 2) follow_full_mah = b;
            if (a == 3) follow_r_mohm = b;
            if (a == 4) follow_down_s = b;
            if (a == 5) follow_up_s = b;
#endif
        } else if (!strcmp(cmd, "probe")) {     /* power-on OCV, pending good OCV */
            now_ms = 20000;
            regs[0x04] = 0x0d; regs[0x08] = 1;
            regs[0x51] = (7 << 3) | 7; regs[0x52] = 30;
            put16(0x70, a);
            put16(0xc0, 20000);
            if (b) { regs[0x09] |= 2; put16(0x74, b); }
            assert(qcom_qg_probe(&pdev) == 0);
            seq.private = the_qg;
        } else if (!strcmp(cmd, "acc")) {       /* the partial slot: samples, raw I, raw V */
            regs[0x0a] = 0; regs[0x8e] = a;
            put24(0x8b, a * b); put24(0x88, a * c);
            put16(0xc0, c); put16(0xc6, b);
        } else if (!strcmp(cmd, "slots")) {     /* completed slots since the release */
            regs[0x0a] = a == 8 ? 0 : a;
            for (int i = 0; i < 8; i++) {
                put16(0xa0 + 2 * i, i < a ? b : 0x8000);
                put16(0x90 + 2 * i, i < a ? c : 0x8000);
            }
        } else if (!strcmp(cmd, "poll")) {
            qg_follow_work(&((struct qcom_qg *)the_qg)->follow_work.work);
        } else if (!strcmp(cmd, "fifo")) {
            qg_fifo_done_irq(0, the_qg);
        } else if (!strcmp(cmd, "latch")) {     /* a good OCV; b: with its interrupt */
            regs[0x09] |= 2; put16(0x74, a);
            if (b) qg_good_ocv_irq(0, the_qg);
        } else if (!strcmp(cmd, "suspend")) {
            qcom_qg_suspend(&pdev.dev);
        } else if (!strcmp(cmd, "resume")) {
            qcom_qg_resume(&pdev.dev);
        } else if (!strcmp(cmd, "fail")) {
            reg_err = a ? -EIO : 0;
        } else if (!strcmp(cmd, "temp")) {
            temp_mdegc = a; temp_err = b ? -EIO : 0;
        } else if (!strcmp(cmd, "read")) {
            line();
            if (a) qg_follow_show(&seq, NULL);
        } else if (!strcmp(cmd, "remove")) {
            /* Somebody reads between any two steps, as long as the supply is there */
            while (n_devres) {
                n_devres--;
                devres[n_devres].fn(devres[n_devres].arg);
                if (registered) {
                    int ret;
                    if (info_freed) { printf("FREED\n"); return 0; }
                    prop(POWER_SUPPLY_PROP_HEALTH, &ret);
                }
            }
            printf("REMOVED freed %d\n", info_freed);
        } else {
            fprintf(stderr, "unknown command %s\n", cmd);
            return 2;
        }
    }
    return feof(stdin) ? 0 : 3;
}
"""


def sub(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def program(source):
    core, fixp, dts = ((KERNEL / p).read_text() for p in (anchor.CORE, anchor.FIXP, anchor.DTS))
    body = source[source.index("/* Peripheral type register */"):
                  source.index("static DEFINE_SIMPLE_DEV_PM_OPS(")]
    body = re.sub(r"^DEFINE_SHOW_ATTRIBUTE.*$", "", body, flags=re.M)
    info = anchor.INFO.replace("    int charge_full_design_uah;", "    int charge_full_design_uah, voltage_min_design_uv, "
                               "voltage_max_design_uv;\n    int temp_alert_min, temp_alert_max, temp_min, temp_max;")
    mocks = sub(follow.MOCKS, anchor.OLD_INFO, info)
    mocks = sub(mocks, "struct power_supply { int unused; };", "struct power_supply { struct device dev; bool removing; };")
    mocks = sub(mocks, "struct device { int unused; };", "struct device { struct device *parent; };")
    mocks = sub(mocks, "{ (void)psy; }", "{ (void)psy; extern int notify(void); notify(); }")
    mocks = sub(mocks, "    assert(reg == 0x41 && mask == 1);   /* only the master hold */\n",
                "    if (reg_err) return reg_err;\n    assert((reg == 0x41 || reg == 0x42) && mask == 1);\n")
    mocks = sub(mocks, "if ((regs[reg] & 1) &&", "if (reg == 0x41 && (regs[reg] & 1) &&")
    mocks = sub(mocks, "static u8 regs[0x100];", "static u8 regs[0x100];\nstatic int reg_err;")
    mocks = sub(mocks, "    *val = regs[reg];", "    if (reg_err) return reg_err;\n    *val = regs[reg];")
    mocks = sub(mocks, "    memcpy(val, regs + reg, len);", "    if (reg_err) return reg_err;\n    memcpy(val, regs + reg, len);")
    names = sorted(set(re.findall(r"\bPOWER_SUPPLY_PROP_\w+", body)))
    others = sorted(set(re.findall(r"\bPOWER_SUPPLY_\w+", body)) - set(names) - {"POWER_SUPPLY_OCV_TEMP_MAX"})
    types = ("enum power_supply_property { " + ", ".join(names) + " };\nenum { " + ", ".join(others) + " };\n"
             "union power_supply_propval { int intval; };\n"
             "struct power_supply_desc { const char *name; int type; const enum power_supply_property *properties;\n"
             "    size_t num_properties; int (*get_property)(struct power_supply *, enum power_supply_property,\n"
             "    union power_supply_propval *); };\n")
    lookups = [follow.function(fixp, "fixp_linear_interpolate")] + [anchor.core_function(core, n) for n in (
        "power_supply_ocv2cap_simple", "power_supply_find_ocv2cap_table", "power_supply_batinfo_ocv2cap")]
    battery = anchor.battery(dts).replace(
        "battery = {\n", "battery = {\n    .charge_full_design_uah = 3000000, .voltage_min_design_uv = 3400000,\n"
        "    .voltage_max_design_uv = 4400000, .temp_alert_min = INT_MIN, .temp_alert_max = INT_MAX,\n"
        "    .temp_min = INT_MIN, .temp_max = INT_MAX,\n", 1)
    volt = "#define HAVE_VOLT 1\n" if "follow_volt" in source else ""
    return "\n".join([volt + mocks, types, *lookups, battery, MOCKS, "int notify(void); int notify(void) { return ++notified; }",
                      body, MAIN])


def build(source_path, out, change=None):
    """Compile; change: (old, new) text replacements, for the tests that take a protection out."""
    source = Path(source_path).read_text()
    for old, new in change or ():
        source = sub(source, old, new)
    Path(f"{out}.c").write_text(program(source))
    subprocess.run(["cc", "-g", "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function", "-Wno-sign-compare",
                    "-Wno-unused-variable", "-Wno-unused-but-set-variable", "-Werror", "-std=gnu11",
                    "-fsanitize=undefined,address", "-fno-sanitize-recover=all", f"{out}.c", "-o", out], check=True)
    return Path(out)


def raw_v(uv):
    return round(uv * 1000 / 194637)


def raw_i(ua):      # the chip counts discharge as positive
    return round(-ua * 1000 / 152588)


class Gauge:
    """Collects commands; run() gives one dict per read()."""
    def __init__(self, pon_uv=3900000, good_uv=0, temp=25.0, volt=1, current=1, full=2500, r=350, down=600, up=3600):
        self.cmds = []
        for n, v in enumerate((current, volt, full, r, down, up)):
            self.add("param", n, v)
        self.add("temp", round(temp * 1000))
        self.add("probe", raw_v(pon_uv), raw_v(good_uv) if good_uv else 0)

    def add(self, name, a=0, b=0, c=0):
        self.cmds.append(f"{name} {int(a)} {int(b)} {int(c)}")
        return self

    def window(self, uv, ua, seconds=30, how="poll"):
        """Seconds awake at this load, then one poll."""
        self.add("time", round(seconds * 1000))
        self.add("slots", 0)
        self.add("acc", max(1, min(255, round(seconds / 0.3))), raw_i(ua), raw_v(uv))
        return self.add(how)

    def load(self, uv, ua, minutes):
        for _ in range(round(minutes * 2)):
            self.window(uv, ua).read()
        return self

    def sleep(self, uv, ua, seconds, samples=True):
        self.window(uv, ua, 2, "suspend")
        self.add("time", seconds * 1000)
        self.add("slots", 8 if samples and seconds >= 700 else 0, raw_i(ua), raw_v(uv))
        self.add("acc", 5 if samples else 0, raw_i(ua), raw_v(uv))
        return self.add("resume")

    def read(self, debug=1):
        return self.add("read", debug)

    def output(self, binary):
        run = subprocess.run([binary], input="\n".join(self.cmds) + "\n", capture_output=True, text=True)
        if run.returncode:
            raise AssertionError(f"harness exit {run.returncode}: {run.stderr[-1500:]}")
        self.stderr = run.stderr
        return run.stdout

    def run(self, binary):
        reads = []
        for line in self.output(binary).splitlines():
            words = line.split()
            if words[0] == "==":
                reads.append({k: int(v) for k, v in zip(words[1::2], words[2::2])})
            elif len(words) == 2 and reads:
                reads[-1][words[0]] = int(words[1])
        return reads


class Table:
    """River's OCV tables, linear between the two nearest temperatures."""
    def __init__(self):
        dts = (KERNEL / anchor.DTS).read_text()
        temps = [int(t.strip("()")) for t in re.search(r"ocv-capacity-celsius = <([^>]*)>;", dts)[1].split()]
        bodies = re.findall(r"ocv-capacity-table-\d+ = (.*?);", dts, re.S)
        self.maps = {t: sorted((int(v), int(c)) for v, c in re.findall(r"<(\d+) (\d+)>", b)) for t, b in zip(temps, bodies)}

    @staticmethod
    def line(rows, x):
        if x <= rows[0][0]:
            return rows[0][1]
        for (x0, y0), (x1, y1) in zip(rows, rows[1:]):
            if x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return rows[-1][1]

    def between(self, x, celsius, turned):
        temps = sorted(self.maps)
        hi = next((t for t in temps[1:] if celsius <= t), temps[-1])
        lo = temps[temps.index(hi) - 1]
        w = min(max((celsius - lo) / (hi - lo), 0), 1)
        a, b = (self.line([(c, v) for v, c in self.maps[t]] if turned else self.maps[t], x) for t in (lo, hi))
        return a + (b - a) * w

    def percent(self, uv, celsius=25.0):
        return self.between(uv, celsius, False)

    def volts(self, pct, celsius=25.0):
        return self.between(pct, celsius, True)


if not (KERNEL / anchor.DTS).is_file():
    sys.exit(print("skipped: the kernel tree is not part of the repository"))
TABLE = Table()
