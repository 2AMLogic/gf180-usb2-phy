"""Write simulation evidence through the fleet artifact store (issue #237).

Evidence bytes (JSON twins, netlist snapshots, per-corner logs, campaign
artifacts) no longer land in git. They go to the artifact store through
``klt artifact put`` (klayout-tools, ``docs/cli/artifact.md``), and git keeps:

* a manifest, ``manifests/artifacts/<bench>-<run-id>.manifest.json``, one
  entry per stored file (``sha256``, ``size``, ``kind=evidence``,
  ``producer``, ``uri`` plus the logical ``name`` the file would have had
  under ``sim/``). The ``uri`` is the logical ``artifact:<key>`` that only
  the broker resolves (operator ruling H1), so a manifest
  names no storage location;
* the run's Markdown summary under ``sim/<bench>/``.

Evidence bytes are private and manifests are public (operator decision 1.1,
2026-10-22): a manifest is safe in this public repo, and only callers the
broker admits can resolve its ``uri``s.

**Fail closed.** Every failure here raises :class:`StoreError`: no broker
configured, no ``klt`` with the ``artifact`` verb, a ``klt`` older than
klayout-tools ``7e3561f`` (caught by :func:`manifest_problems` after ``artifact
put``, not before it), a broker that cannot be reached or refuses, a put that fails part-way, a
manifest that does not match the bytes it claims. Nothing is then installed
under ``manifests/`` or ``sim/``; the staged bytes stay in the git-ignored
scratch tree so the run is not lost, and the caller reports the failure.
There is no fallback that commits the bytes instead.

This module owns the stored-evidence manifest schema (:func:`manifest_problems`):
``put_files`` applies it to what ``klt artifact put`` wrote, and
``scripts/check_artifact_manifests.py`` imports the same functions for its
offline check of committed manifests, so the writer refuses exactly what
that check refuses.

Configuration comes from the environment only (``KLT_ARTIFACT_BROKER``,
optionally ``KLT_ARTIFACT_REPO``), read by ``klt`` itself. There is no bucket
setting: the broker resolves the key. This module never puts the broker URL
in argv, a record or a message, and holds no credential: the broker
identifies callers by network identity.

Stdlib only.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ENV_BROKER = "KLT_ARTIFACT_BROKER"
ENV_REPO = "KLT_ARTIFACT_REPO"
MANIFEST_DIR = Path("manifests") / "artifacts"
#: klayout-tools merge commit (PR #4070) from which ``klt artifact`` writes
#: logical ``artifact:<key>`` uris and has no bucket setting. The writer needs
#: a ``klt`` at or after it. An older one is not probed for up front: it writes
#: a manifest :func:`manifest_problems` refuses after ``artifact put``, the
#: same check ``scripts/check_artifact_manifests.py`` runs in lint.
KLT_ARTIFACT_MIN_COMMIT = "7e3561f932145870b6fad917b487b468be12f3c3"
PROBE_TIMEOUT_S = 30
PUT_TIMEOUT_S = 900

_RID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_REMOTE_RE = re.compile(r"[:/]([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$")
_EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()

# --------------------------------------------------------------------------
# Stored-evidence manifest schema: the one authority, shared by the writer
# (put_files) and the offline CI check (scripts/check_artifact_manifests.py)
# --------------------------------------------------------------------------

SCHEMA_VERSION = 1
KIND = "evidence"
REQUIRED = ("sha256", "size", "kind", "producer", "uri")
OPTIONAL = ("name", "media_type")
PRODUCER_FIELDS = ("tool", "version", "loom.repo", "commit")

#: The evidence roots a manifest entry's logical ``name`` may sit under. Both
#: trees keep their bytes in the fleet artifact store and only a manifest in
#: git: ``sim/`` since DR-0008, ``verification/records/`` as the follow-up that
#: decision names (issue #366). A name under any other root is refused -- the
#: roots are a closed list, not a prefix free-for-all.
EVIDENCE_ROOTS = ("sim/", "verification/records/")

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
#: The manifest ``uri`` is a logical name only the broker resolves,
#: ``artifact:<key>`` (operator ruling H1; klayout-tools
#: ``7e3561f``). It names no storage location; any other scheme is refused.
URI_RE = re.compile(r"^artifact:([^/\s]\S*)$")


class StoreError(RuntimeError):
    """Evidence could not be stored; nothing was committed (fail closed)."""


def manifest_path(repo_root: Path, bench: str, rid: str) -> Path:
    for part in (bench, rid):
        if not _RID_RE.match(part):
            raise ValueError(f"invalid bench or run id {part!r}")
    return repo_root / MANIFEST_DIR / f"{bench}-{rid}.manifest.json"


def sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


# --------------------------------------------------------------------------
# Manifest schema (mirrors klayout_tools.artifact_store.entry_problems, plus
# this repo's own rules: evidence kind only, a canonical name under an
# evidence root, unique names, and a uri key that names the producer's repo)
# --------------------------------------------------------------------------


def uri_key(uri: str) -> str | None:
    """The broker key of an ``artifact:<key>`` uri, else ``None``."""
    m = URI_RE.match(uri) if isinstance(uri, str) else None
    return m.group(1) if m else None


def repo_from_key(key: str) -> str | None:
    """``owner/name`` from an ``evidence/<owner>__<name>/...`` key."""
    parts = key.split("/")
    if len(parts) < 3 or parts[0] != "evidence" or parts[1].count("__") != 1:
        return None
    return parts[1].replace("__", "/")


def canonical_name(name) -> bool:
    """True for a canonical relative path under one of :data:`EVIDENCE_ROOTS`."""
    return (isinstance(name, str) and name.startswith(EVIDENCE_ROOTS)
            and "\\" not in name and "\0" not in name
            and posixpath.normpath(name) == name
            and not {"", ".", ".."} & set(name.split("/")))


def entry_problems(entry) -> list[str]:
    if not isinstance(entry, dict):
        return ["entry is not an object"]
    problems = []
    missing = [f for f in REQUIRED if f not in entry]
    extra = sorted(set(entry) - set(REQUIRED) - set(OPTIONAL))
    if missing:
        problems.append(f"missing {', '.join(missing)}")
    if extra:
        problems.append(f"unknown field(s) {', '.join(extra)}")
    sha = entry.get("sha256")
    if not isinstance(sha, str) or not SHA256_RE.match(sha):
        problems.append("sha256 must be 64 lowercase hex digits")
    size = entry.get("size")
    if not isinstance(size, int) or isinstance(size, bool) or size < 1:
        problems.append("size must be a positive integer")
    if entry.get("kind") != KIND:
        problems.append(f"kind must be {KIND!r}")
    producer = entry.get("producer")
    if not isinstance(producer, dict) or set(producer) != set(PRODUCER_FIELDS):
        problems.append(f"producer must carry exactly {', '.join(PRODUCER_FIELDS)}")
    else:
        for f in ("tool", "version", "loom.repo"):
            if not isinstance(producer.get(f), str) or not producer[f]:
                problems.append(f"producer.{f} must be a non-empty string")
        if producer.get("commit") is not None and not isinstance(producer["commit"], str):
            problems.append("producer.commit must be a string or null")
    key = uri_key(entry.get("uri"))
    if key is None:
        problems.append("uri must be artifact:<key> (no other scheme)")
    else:
        if key.rsplit("/", 1)[-1] != sha:
            problems.append("uri key does not end in the entry's sha256")
        key_repo = repo_from_key(key)
        if key_repo is None:
            problems.append("uri key is not evidence/<owner>__<name>/...")
        elif isinstance(producer, dict) and producer.get("loom.repo") not in (None, key_repo):
            problems.append("uri key names a different repo than producer.loom.repo")
    if "name" not in entry:
        problems.append("name is required here (the logical path the bytes "
                        "would have had in the tree)")
    elif not canonical_name(entry["name"]):
        problems.append("name must be a canonical relative path under one of "
                        + ", ".join(EVIDENCE_ROOTS))
    if "media_type" in entry and not isinstance(entry["media_type"], str):
        problems.append("media_type must be a string")
    return problems


def manifest_problems(manifest) -> list[str]:
    if not isinstance(manifest, dict) or set(manifest) != {"schema_version", "entries"} \
            or manifest.get("schema_version") != SCHEMA_VERSION \
            or not isinstance(manifest.get("entries"), list):
        return [f"not {{schema_version: {SCHEMA_VERSION}, entries: [...]}}"]
    if not manifest["entries"]:
        return ["has no entries"]
    problems = []
    seen = set()
    for i, entry in enumerate(manifest["entries"]):
        for p in entry_problems(entry):
            problems.append(f"entry {i}: {p}")
        name = entry.get("name") if isinstance(entry, dict) else None
        if isinstance(name, str):
            if name in seen:
                problems.append(f"entry {i}: duplicate name {name!r}")
            seen.add(name)
    return problems


# --------------------------------------------------------------------------
# Preflight: refuse to start an evidence-writing run that could not be stored
# --------------------------------------------------------------------------


def _repo_name(repo_root: Path, env, run) -> str:
    repo = env.get(ENV_REPO)
    if not repo:
        try:
            p = run(["git", "-C", str(repo_root), "remote", "get-url", "origin"],
                    capture_output=True, text=True, timeout=30, check=False)
            remote = p.stdout.strip() if p.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            remote = ""
        m = _REMOTE_RE.search(remote)
        if m is None:
            raise StoreError(f"cannot tell which repo to store under: set ${ENV_REPO}")
        repo = f"{m.group(1)}/{m.group(2)}"
    return repo


def probe_broker(base: str, repo: str, timeout: float = PROBE_TIMEOUT_S) -> None:
    """One ``stat`` of the empty digest: proves the broker is reachable and
    admits this caller for ``repo`` before any simulation time is spent. A
    ``200`` (present or not) or ``404`` passes; anything else raises."""
    parts = urlsplit(base)
    if parts.scheme not in ("http", "https") or not parts.hostname \
            or parts.username is not None or parts.password is not None \
            or parts.query or parts.fragment:
        raise StoreError(f"${ENV_BROKER} is not a plain http(s) base URL")
    cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = cls(parts.netloc, timeout=timeout)
    body = {"kind": "evidence", "repo": repo, "sha256": _EMPTY_SHA256}
    try:
        conn.request("POST", parts.path.rstrip("/") + "/v1/stat",
                     body=json.dumps(body).encode(),
                     headers={"Content-Type": "application/json",
                              "Accept": "application/json"})
        resp = conn.getresponse()
        status, raw = resp.status, resp.read(64 << 10)
    except (OSError, http.client.HTTPException) as exc:
        raise StoreError(f"artifact broker unreachable ({type(exc).__name__})") from None
    finally:
        conn.close()
    if status in (200, 404):
        return
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {}
    err = payload.get("error") if isinstance(payload, dict) else None
    raise StoreError(f"artifact broker refused this caller (HTTP {status}"
                     f"{': ' + err if isinstance(err, str) else ''})")


def preflight(repo_root: Path, *, klt: str = "klt", env=None,
              which=shutil.which, run=subprocess.run, probe=probe_broker) -> None:
    """Raise :class:`StoreError` unless an evidence run could be stored."""
    env = os.environ if env is None else env
    base = env.get(ENV_BROKER)
    if not base:
        raise StoreError(f"no artifact broker configured (${ENV_BROKER} is unset)")
    exe = which(klt)
    if exe is None:
        raise StoreError(f"`{klt}` is not on PATH")
    try:
        p = run([exe, "artifact", "put", "--help"], capture_output=True, text=True,
                timeout=60, check=False)
        ok = p.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if not ok:
        raise StoreError(f"`{klt}` has no `artifact put` verb; install klayout-tools "
                         f"at or after {KLT_ARTIFACT_MIN_COMMIT[:12]}")
    probe(base, _repo_name(repo_root, env, run))


def refuse_tracked_stage(stage_dir: Path, repo_root: Path, *, run=subprocess.run) -> None:
    """Raise :class:`StoreError` if ``stage_dir`` sits inside the repo's
    tracked tree, i.e. is neither outside the checkout nor git-ignored (or
    already holds tracked files). Staged evidence bytes must never be one
    ``git add`` away from a commit."""
    try:
        rel = stage_dir.resolve().relative_to(repo_root.resolve())
    except ValueError:
        return  # outside the checkout
    try:
        tracked = run(["git", "-C", str(repo_root), "ls-files", "--", str(rel)],
                      capture_output=True, text=True, timeout=30, check=False)
        ignored = run(["git", "-C", str(repo_root), "check-ignore", "-q", "--", str(rel)],
                      capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise StoreError("cannot tell whether the staging directory is git-ignored") from None
    if tracked.returncode != 0 or tracked.stdout.strip() or ignored.returncode != 0:
        raise StoreError(f"staging directory {rel.as_posix()} is inside the tracked tree "
                         "(not git-ignored); stage under sim/.work/ or outside the checkout")


# --------------------------------------------------------------------------
# Put
# --------------------------------------------------------------------------


def _klt_error(stderr: str) -> str:
    """``code: message`` from klt's JSON error envelope (never a URL: klt
    keeps presigned URLs out of every message), else the last stderr line."""
    try:
        err = json.loads(stderr)["error"]
        return f"{err.get('code', 'error')}: {err.get('message', '')}".strip()
    except (ValueError, KeyError, TypeError):
        lines = [ln for ln in stderr.strip().splitlines() if ln.strip()]
        return lines[-1][:300] if lines else "no diagnostic"


def put_files(files: list[tuple[Path, str]], repo_root: Path, *,
              klt: str = "klt", run=subprocess.run) -> tuple[dict, list[str]]:
    """Store every ``(path, name)`` and return ``(manifest, empty_names)``.

    One ``klt artifact put --name NAME`` per file, merged into a manifest in a
    private temporary directory (never in the repo). Zero-byte files cannot be
    stored (the store's minimum object is one byte); their names are returned
    so the summary can list them -- their content is fully known. After the
    puts, the manifest is checked against the schema (:func:`manifest_problems`,
    the same rules the CI lint applies to committed manifests) and every entry
    is cross-checked against a local re-hash of its file. Any failure raises
    :class:`StoreError`; the manifest is then discarded.
    """
    names = [n for _, n in files]
    if len(set(names)) != len(names):
        raise StoreError("two staged files map to the same evidence name")
    expected: dict[str, tuple[str, int]] = {}
    empty: list[str] = []
    with tempfile.TemporaryDirectory(prefix="evidence-manifest-") as tmp:
        tmp_manifest = os.path.join(tmp, "manifest.json")
        for path, name in files:
            sha, size = sha256_file(path)
            if size == 0:
                empty.append(name)
                continue
            expected[name] = (sha, size)
            cmd = [klt, "artifact", "put", str(path), "--name", name,
                   "--manifest", tmp_manifest, "--format", "json"]
            try:
                p = run(cmd, cwd=str(repo_root), capture_output=True, text=True,
                        timeout=PUT_TIMEOUT_S, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise StoreError(f"klt artifact put {name}: {type(exc).__name__}") from None
            if p.returncode != 0:
                raise StoreError(f"klt artifact put {name} failed "
                                 f"(exit {p.returncode}): {_klt_error(p.stderr)}")
        if not expected:
            raise StoreError("nothing to store: every staged file is empty")
        try:
            with open(tmp_manifest, encoding="utf-8") as fh:
                manifest = json.load(fh)
        except (OSError, ValueError) as exc:
            raise StoreError(f"klt wrote no readable manifest: {exc}") from None
    problems = manifest_problems(manifest)
    if problems:
        raise StoreError(f"klt wrote an invalid manifest: {problems[0]}")
    by_name = {e["name"]: e for e in manifest["entries"]}
    if set(by_name) != set(expected):
        raise StoreError("klt manifest entries do not match the staged files")
    for name, (sha, size) in expected.items():
        if (by_name[name]["sha256"], by_name[name]["size"]) != (sha, size):
            raise StoreError(f"klt manifest entry for {name} does not match the file's "
                             "local sha256/size")
    manifest["entries"] = sorted(manifest["entries"], key=lambda e: e["name"])
    return manifest, sorted(empty)


def install_manifest(manifest: dict, path: Path) -> None:
    """Create ``path`` exclusively: an existing manifest is never replaced."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2)
            fh.write("\n")
    except FileExistsError as exc:
        raise StoreError(f"{path.name} already exists; refusing to overwrite") from exc


def stage_files(stage_dir: Path, name_prefix: str, *, exclude=()) -> list[tuple[Path, str]]:
    """Every regular file under ``stage_dir`` as ``(path, name_prefix/rel)``,
    sorted; symlinks are refused (their bytes are not what is stored)."""
    out = []
    excluded = {Path(p).resolve() for p in exclude}
    for path in sorted(stage_dir.rglob("*")):
        if path.is_symlink():
            raise StoreError(f"staged evidence contains a symlink: {path.name}")
        if not path.is_file() or path.resolve() in excluded:
            continue
        rel = path.relative_to(stage_dir).as_posix()
        out.append((path, f"{name_prefix}/{rel}"))
    return out


def summary_section(manifest_rel: str, manifest: dict, empty: list[str], *,
                    provenance: str = "The bytes of this run are in the fleet "
                                      "artifact store, not in git (issue #237)") -> str:
    """Markdown appended to a run's committed summary: where its bytes are.

    ``provenance`` cites the issue/decision governing the stored tree; the
    default is the ``sim/`` corner-campaign wording. Callers storing another
    tree must pass their own citation — records are append-only, so a wrong
    one cannot be corrected after the fact.
    """
    total = sum(e["size"] for e in manifest["entries"])
    lines = [
        "",
        "## Stored evidence",
        "",
        f"{provenance}. Manifest: `{manifest_rel}` "
        f"({len(manifest['entries'])} objects, {total} B). Paths above are the "
        "manifest `name`s. Fetch one, hash-verified, with:",
        "",
        "```",
        f"klt artifact get {manifest_rel}#<name> -o <out>",
        f"klt artifact verify {manifest_rel}",
        "```",
        "",
        "| name | size (B) | sha256 |",
        "|---|---:|---|",
    ]
    for e in manifest["entries"]:
        lines.append(f"| `{e['name']}` | {e['size']} | `{e['sha256']}` |")
    for name in empty:
        lines.append(f"| `{name}` | 0 | `{_EMPTY_SHA256}` (empty, not stored) |")
    return "\n".join(lines) + "\n"


def store_files(files: list[tuple[Path, str]], *, repo_root: Path, bench: str,
                rid: str, summary_text: str, summary_path: Path,
                put=None) -> Path:
    """Store ``files``; commit only their manifest and the run's summary.

    Order matters for fail-closed: (1) refuse if the manifest or summary
    already exists; (2) put every file; (3) install the manifest exclusively;
    (4) write the summary exclusively, with a "Stored evidence" section that
    lists every object. A failure in (1)-(2) leaves nothing in the repo.
    Returns the manifest path.
    """
    mpath = manifest_path(repo_root, bench, rid)
    for p in (mpath, summary_path):
        if os.path.lexists(p):
            raise StoreError(f"{p.relative_to(repo_root)} already exists; refusing "
                             "to overwrite evidence")
    if not files:
        raise StoreError("nothing staged to store")
    manifest, empty = (put or put_files)(files, repo_root)
    mrel = mpath.relative_to(repo_root).as_posix()
    install_manifest(manifest, mpath)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(summary_path, "x", encoding="utf-8") as fh:
            fh.write(summary_text.rstrip("\n") + "\n" + summary_section(mrel, manifest, empty))
    except FileExistsError as exc:
        raise StoreError(f"{summary_path.name} appeared concurrently") from exc
    return mpath
