# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-09

- **Issue #106** (closed): Post-layout STA: SPEF parasitics not applied despite 342/342 net-name annotation (follow-up to #92)
- **Issue #129** (closed): Auditor Capability Request: pinned klt digital validation environment
- **PR #141**: docs(layout): re-measure resized differential_receiver (DRC clean, LVS mismatch)
- **Issue #103** (closed): Re-run differential_receiver layout/DRC/LVS after MP_B1/MN_B1 resize (PR #102)
- **PR #139**: fix(signoff): key DRC/LVS citations to the digital partition (#95)
- **PR #137**: fix: require full 45-corner evidence before fixed-trim PASS
- **PR #134**: fix(rtl): synchronous UTMI Reset on the TX path, with TX reset-and-recovery regression
- **Issue #95** (closed): signoff: bare evidence keys 3 and 4 grade the analog partition met with no analog layout
- **Issue #136** (closed): Require complete PVT evidence before fixed-trim analysis can report PASS
- **Issue #130** (closed): Verify UTMI Reset aborts transmission through stuffing and EOP states
- **PR #128**: verification: structural RX synchronization experiment (#123)
- **Issue #123** (closed): Characterize RX boundary synchronization with paired-input skew and reset injection
- **PR #125**: Add --tool-light mode to setup-env.sh (#117)
- **Issue #117** (closed): Audit setup: add a tool-light mode to the existing environment bootstrap

### 2026-10-08

- **PR #122**: Add top-level RX stuffing-error propagation and recovery tests (#118)
- **PR #121**: Reconcile status docs with superseding verification evidence
- **PR #116**: Define and lint the digital-analog pin contract (DR-0004)
- **PR #111**: Attempt SDF-annotated gate-level regression for T1 item 7.digital (blocked; negative result recorded) (#93)
- **PR #110**: Characterize RX bit sampling vs host/device clock offset (#108)
- **PR #104**: T1 item 5 (digital): cite multi-corner klt sta envelope (#92)
- **Issue #118** (closed): Verify top-level RX stuffing-error propagation and packet recovery
- **Issue #120** (closed): Reconcile current PHY status documents with superseding verification evidence
- **Issue #109** (closed): Define and lint the digital-to-analog pin contract (PU_EN/TermSelect, TRIM, driver enable, unused RXD)
- **Issue #108** (closed): Verify RX bit sampling against spec §7 ±0.25% clock tolerance (no test covers host/device rate offset)
- **Issue #92** (closed): T1 item 5 (digital): mint one multi-corner klt sta envelope on the routed layout and cite it
- **PR #102**: Analog: differential_receiver resolves 200 mV over 0.8-2.5 V common mode (spec §4)
- **Issue #97** (closed): Analog: re-size differential_receiver to meet spec §4 sensitivity across full common-mode range

