#!/usr/bin/env python3
"""Decode Boot B only (/sys/kernel/lvts_boot_b/data). Read after done.

AP1 junk = original fuse echo OR programmed EDATA echo. RDATA 0x4000 is
counted separately, not paired atomically. AP1 uses the vendor filter:
'usable' does not exclude plausible mixtures. Check the distributions.
"""
from parse_boot_a import main

if __name__ == '__main__':
    raise SystemExit(main(boot_b=True, description=__doc__))
