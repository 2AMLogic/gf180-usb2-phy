# PDK inputs of record 20261229-134323-735cb87

Added 2026-12-29 (PR #608 review). This note clarifies the record
`sim/driver-jitter/records/20261229-134323-735cb87.md`, which is left as
written. It changes no measurement, limit or verdict.

The record's `PDK:` line names only open_pdks `c6d73a35`, the submitting
harness's PDK. The job took its PDK files from two revisions:

| Input | Came from | open_pdks revision | sha256 |
|---|---|---|---|
| `design.ngspice` | submitting harness, copied into the job | `c6d73a35f524070e85faff4a6a9eef49553ebc2b` | `091cb530bf85160a1f07878fb81f789ca367d018991c8ab41a584cd1a85c6692` |
| `sm141064.ngspice` (model library) | batch worker, `/opt/pdk` (`models_staged: false`) | `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` | `f6f4a96e18fc5ad11270ad3451aaecc7ac37fc81eb61e15b0d7d94c7bc594a24` |

Following the `PDK:` line alone selects `c6d73a35`'s `sm141064.ngspice`
(`6edba54d23b38a2c60f8ffdbaa3eb75a7568c615e4820808969bd1121b77b1aa`), which
is not the file this run used. To replay, take each file from the revision in
the table.

## Sources

- `klt-sim-report.json` in this directory records the worker's stamp
  (`environment.remote.worker_environment.pdk`), the model-library digest
  (`environment.remote.runner_models_lib_sha256`) and the `091cb530…` entry in
  the netlist closure.
- `sim/harness/klt_backend.py` (`build_request`) copies the harness PDK's
  `design.ngspice` into the job.
- The envelope does not name the closure entries. `091cb530…` was identified
  by hashing `gf180mcuD/libs.tech/ngspice/design.ngspice` from a fresh
  `volare fetch` of `c6d73a35` (the same fetch gives the `6edba54d…` library
  digest). `f6eeac7d`'s copy of `design.ngspice` hashes to
  `7e222f050318388f37543a64fbd0be55cc15e4b93f57501a09f7c159c4c9e561`.
