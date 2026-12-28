/* SPDX-License-Identifier: GPL-2.0-only */
/* What lvts_boot_a.h needs on top of sim.h */
#ifndef SIM_BOOT_A_H
#define SIM_BOOT_A_H

typedef u16 __le16; typedef u32 __le32; typedef u64 __le64;
#define cpu_to_le16(x) ((u16)(x))
#define cpu_to_le32(x) ((u32)(x))
#define cpu_to_le64(x) ((u64)(x))
#define le32_to_cpu(x) (x)
#define le64_to_cpu(x) (x)
#define U16_MAX 0xffff
#define S32_MIN INT_MIN
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define NSEC_PER_SEC 1000000000L
#define NSEC_PER_MSEC 1000000L
#define ktime_get_ns() (sim_us * 1000)
#define smp_mb() do { } while (0)
#define pr_info sim_printk
#define pr_err sim_printk

/* sleeping while not preemptible aborts, as with a spinlock */
#define preempt_disable() (sim_spinlocks++)
#define preempt_enable() (sim_spinlocks--)

extern bool sim_no_memory;
#define vzalloc(n) (sim_no_memory ? NULL : calloc(1, n))
#define vfree free
extern int sim_module_refs;
#define THIS_MODULE 0
#define __module_get(m) (sim_module_refs++)

#define DECLARE_DELAYED_WORK(n, f) struct delayed_work n = { .work = { f } }

struct file { int unused; };
struct kobj_attribute { struct attribute attr; ssize_t (*show)(struct kobject *, struct kobj_attribute *, char *); };
struct bin_attribute {
	struct attribute attr;
	size_t size;
	ssize_t (*read)(struct file *, struct kobject *, const struct bin_attribute *, char *, loff_t, size_t);
};
#define __ATTR_RO(n) { { #n, 0444 }, n##_show }
#define __BIN_ATTR_RO(n, s) { { #n, 0444 }, s, n##_read }
#define kernel_kobj ((struct kobject *)NULL)
#define kobject_create_and_add(n, p) ((struct kobject *)calloc(1, sizeof(struct kobject)))
#define kobject_put free
#define sysfs_create_file(k, a) 0
#define sysfs_create_bin_file(k, a) 0
#define sysfs_emit(buf, ...) sprintf(buf, __VA_ARGS__)
static inline ssize_t memory_read_from_buffer(void *to, size_t count, loff_t *pos, const void *from, size_t size)
{
	if (*pos >= (loff_t)size)
		return 0;
	if (count > size - *pos)
		count = size - *pos;
	memcpy(to, (const char *)from + *pos, count);
	return count;
}

/* notifier_block, sim_pm, PM_* and notifier_from_errno are defined in sim.h */
#endif
