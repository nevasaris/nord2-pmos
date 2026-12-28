## When to test in QEMU

- Root filesystem, services, package contents or the upgrade path changed: do one quick QEMU boot before the phone. For upgrade changes, also run the upgrade in QEMU.
- boot.img, initramfs, boot command line or phone kernel changed: run `make verify`. QEMU does not use these files; only a phone boot proves them.
- Driver-only change: skip QEMU; build, then test on the phone.
- QEMU cannot prove touch, Mali GPU, heat, charging or Wi-Fi.
- This does not authorize touching, flashing or rebooting the phone. That still needs the owner's approval.
