#!/usr/bin/env bash
#
# Harness acceptance test.
#
#   KLT_SIM_BACKEND=batch sim/selftest.sh           unit tests + full smoke grid
#   KLT_SIM_BACKEND=batch sim/selftest.sh --record  also write an evidence record
#   KLT_SIM_BACKEND=local sim/selftest.sh --quick   one tt/27C/nominal point
#   Add --require-pdk to fail if simulation prerequisites are missing.
#   The full grid requires KLT_SIM_BACKEND=batch or remote.
#
# Exit codes: 0 pass (or skipped sim stage), 1 something failed.
#
# Ported from the sibling gf180-bandgap repository's sim/selftest.sh (same
# PDK) per CLAUDE.md's "Harness bootstrap" instruction, adapted to run this
# repo's smoke-inverter cell instead of gf180-bandgap's smoke-bias.

set -uo pipefail

SIM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

RECORD=0
QUICK=0
REQUIRE_PDK=0
for arg in "$@"; do
  case "${arg}" in
    --record) RECORD=1 ;;
    --quick) QUICK=1 ;;
    --require-pdk) REQUIRE_PDK=1 ;;
    -h|--help) sed -n '2,11p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown option: ${arg}" >&2; exit 1 ;;
  esac
done

echo "== 1/3 harness unit tests (no PDK required) =="
if ! python3 -m unittest discover -s "${SIM_DIR}/tests" -t "${SIM_DIR}/tests"; then
  echo "FAIL: harness unit tests"
  exit 1
fi

echo
echo "== 2/3 environment =="
missing=()
if ! python3 "${SIM_DIR}/run_corners.py" --print-env >/dev/null; then
  missing+=("gf180mcu PDK")
fi
is_executable() {
  local path
  path=$(type -P -- "$1") && [[ -f "$path" && -x "$path" ]]
}
if ! is_executable klt; then
  missing+=("klt on PATH")
fi

# klt resolves ngspice on the submitting host for every backend.
ngspice=${KLT_NGSPICE_BINARY:-ngspice}
if [[ "${ngspice}" == */* ]]; then
  # Anchor path overrides here because klt receives a generated request
  # in a scratch directory.
  ngspice=$(python3 -c '
import os
import sys
from pathlib import Path

print(Path(os.path.expanduser(os.path.expandvars(sys.argv[1]))).absolute())
' "${ngspice}")
  export KLT_NGSPICE_BINARY="${ngspice}"
fi
if ! is_executable "${ngspice}"; then
  missing+=("ngspice (check PATH or KLT_NGSPICE_BINARY)")
fi

if [[ -n "${missing[*]-}" ]]; then
  if [ "${REQUIRE_PDK}" -eq 1 ]; then
    echo "FAIL: missing simulation prerequisites"
    printf '  %s\n' "${missing[@]}"
    exit 1
  fi
  echo "SKIP: simulation prerequisites missing"
  printf '  %s\n' "${missing[@]}"
  exit 0
fi

echo
echo "== 3/3 end-to-end PVT smoke run =="
args=(smoke-inverter --backend klt)
[ "${QUICK}" -eq 1 ] && args+=(--corners tt --temps 27 --supply-tol 0)
[ "${RECORD}" -eq 1 ] || args+=(--no-write)
# --quick is deliberately a PVT subset; sim/README.md demands a written reason
# before a subset run may be recorded as evidence.
if [ "${QUICK}" -eq 1 ] && [ "${RECORD}" -eq 1 ]; then
  args+=(--subset-reason "sim/selftest.sh --quick: single-point harness smoke test, not a spec claim")
fi

if ! python3 "${SIM_DIR}/run_corners.py" "${args[@]}"; then
  echo "FAIL: PVT smoke run"
  exit 1
fi

echo
echo "PASS: harness is functional end to end."
