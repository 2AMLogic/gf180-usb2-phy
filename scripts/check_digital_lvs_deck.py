#!/usr/bin/env python3
"""Check each live digital LVS record against the deck shipped by its klt release."""

import json
import subprocess
import sys
from pathlib import Path

from klt_resolve import normalize_version
from klt_run import resolve_gated_klt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "verification"))
from check_records import RECORDS_ROOT, _extract_meta_block, _tracked_record_files


def main() -> int:
    records_dir = RECORDS_ROOT / "digital-lvs" / "records"
    records = {
        path.stem: _extract_meta_block(path.read_text(encoding="utf-8"), path)
        for path in _tracked_record_files()
        if path.parent == records_dir
    }
    superseded = {record["supersedes"] for record in records.values()}
    live = sorted(records.keys() - superseded)
    if not live:
        sys.exit("No live digital-lvs record to check")

    klt = resolve_gated_klt()
    for record_id in live:
        provenance = records[record_id]["provenance"]
        version = normalize_version(provenance["klt_version"])
        response = subprocess.check_output(
            klt + ["deck", "resolve", "--deck", "gf180mcu", "--version", version,
                   "--format", "json"]
        )
        deck = json.loads(response)
        expected = {"name": deck["deck"], "content_hash": deck["content_hash"]}
        recorded = provenance["deck"]
        if not isinstance(recorded, dict) or any(
            recorded.get(field) != value for field, value in expected.items()
        ):
            sys.exit(f"digital-lvs/{record_id}: klt {version} identifies {expected}, "
                     f"record cites {recorded}")
        print(f"OK: digital-lvs/{record_id} uses {deck['deck']} {deck['content_hash']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
