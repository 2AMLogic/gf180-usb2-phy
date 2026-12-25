"""analog_lvs.py, unmodified, gating on klt 0.10.10 instead of the repo pin."""
import sys
sys.path.insert(0, sys.argv.pop(1))
import analog_lvs
analog_lvs.pinned_klt_version = lambda: "0.10.10"
raise SystemExit(analog_lvs.main())
