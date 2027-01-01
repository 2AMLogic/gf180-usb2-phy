"""Testbench manifests.

Testbenches follow the directory convention ratified in ``sim/README.md``:
each experiment gets ``sim/<experiment-slug>/`` and its testbench lives in
that experiment's ``testbench/`` subdirectory:

    sim/<experiment-slug>/testbench/tb.json            the manifest (this module)
    sim/<experiment-slug>/testbench/<something>.spice  a *netlist fragment*

The fragment must NOT contain ``.include`` of models, ``.lib``, ``.temp``,
``.control`` or ``.end``: the harness owns all of those so that one netlist
can be swept across the whole PVT grid without editing. The harness hands
the fragment these parameters:

    vdd_val   the supply for this PVT point (nominal, +tol or -tol)
    vdd_nom   the nominal supply, for ratio-style measurements
    temp_c    the temperature for this PVT point (also set via .temp)

plus anything in the manifest's ``params`` map.

A manifest may also name a **device under test**::

    sim/<experiment-slug>/testbench/tb.json   {"dut": "design/netlist/differential_driver.spice"}

The DUT is a second fragment holding nothing but ``.subckt`` definitions;
the harness ``.include``s it ahead of the testbench so several testbenches
share one netlist, and so the *same* testbench can be re-run against a
different netlist (a frozen copy, or a post-layout extracted netlist) with
``--dut <path>`` and no edit to the testbench at all. Which netlist a record
was taken against is carried in its **Netlist provenance** field.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .corners import (
    DEFAULT_CORNER_SET,
    DEFAULT_NOMINAL_SUPPLY_V,
    DEFAULT_SUPPLY_TOLERANCE,
    DEFAULT_TEMPERATURES_C,
)
from .pdk import repo_relative

MANIFEST_NAME = "tb.json"

#: Name of the per-experiment subdirectory that holds the testbench, per
#: the directory convention in ``sim/README.md``.
TESTBENCH_DIRNAME = "testbench"

FORBIDDEN_DIRECTIVES = (".control", ".endc", ".end", ".lib", ".temp", ".include")

#: Control-block statements a manifest's ``derive`` list may never contain.
#: ``derive`` exists so a testbench can run ngspice ``meas`` (and the helper
#: ``let``s a ``meas`` threshold needs) *before* the measurement vectors are
#: evaluated -- an edge-timing quantity like a 10-90 % rise time cannot be
#: written as a single scalar ``let`` expression. It is not an escape hatch
#: for owning the deck: anything that ends the control block, leaves the
#: simulator, or writes to the filesystem is refused so a testbench cannot
#: quietly stop being a reproducible corner sweep.
FORBIDDEN_DERIVE_COMMANDS = (
    "quit",
    "exit",
    "shell",
    "source",
    "write",
    "wrdata",
    "edit",
    "save",
    "load",
    "rusage",
    "system",
)

#: A DUT fragment is allowed to pull in sub-netlists of its own (an extracted
#: netlist routinely does), but it must not own the deck: a stray ``.end``
#: would truncate every generated deck at the DUT, and ``.lib`` / ``.temp``
#: would pin the corner the harness is sweeping.
FORBIDDEN_DUT_DIRECTIVES = (".control", ".endc", ".end", ".lib", ".temp")

#: Repository root -- ``sim/harness/testbench.py`` -> ``<repo>``. DUT paths in
#: a manifest are written repo-relative so they read the same from anywhere.
REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Testbench:
    directory: Path
    name: str
    netlist: Path
    dut: Path | None = None
    description: str = ""
    claim: str = ""
    subset_reason: str = ""
    nominal_supply_v: float = DEFAULT_NOMINAL_SUPPLY_V
    supply_tolerance: float = DEFAULT_SUPPLY_TOLERANCE
    temperatures_c: tuple[float, ...] = DEFAULT_TEMPERATURES_C
    corners: tuple[str, ...] = (DEFAULT_CORNER_SET,)
    analyses: tuple[str, ...] = ("op",)
    derive: tuple[str, ...] = ()
    measure: dict[str, str] = field(default_factory=dict)
    params: dict[str, str | float] = field(default_factory=dict)
    checks: dict[str, dict] = field(default_factory=dict)
    options: tuple[str, ...] = ()
    measure_cards: tuple[str, ...] = ()
    #: The parsed ``tb.json`` and the digest of the bytes it was parsed from.
    #: :func:`load` reads the file once and fills both, so the keys this class
    #: does not model (``klt_measure``, ``klt_supply_source``) and the digest a
    #: record reports describe the same bytes as the validated fields above.
    #: Callers take them from here instead of reopening the file.
    manifest: dict = field(default_factory=dict)
    manifest_sha256: str = ""

    @property
    def experiment(self) -> str:
        """The ``<experiment-slug>`` this testbench belongs to.

        ``sim/<experiment-slug>/testbench/tb.json`` -> ``<experiment-slug>``.
        """
        return self.directory.parent.name

    @property
    def experiment_dir(self) -> Path:
        """``sim/<experiment-slug>/`` -- where records/corners/snapshots live."""
        return self.directory.parent

    @property
    def netlist_sha256(self) -> str:
        return hashlib.sha256(self.netlist.read_bytes()).hexdigest()

    @property
    def dut_sha256(self) -> str:
        return "" if self.dut is None else hashlib.sha256(self.dut.read_bytes()).hexdigest()

    @property
    def dut_path(self) -> str:
        """The DUT netlist as a repo-relative path (absolute if outside the repo)."""
        if self.dut is None:
            return ""
        return repo_relative(self.dut)

    @property
    def dut_provenance_class(self) -> str:
        """``schematic`` / ``extracted`` / ``frozen`` -- read off the DUT path.

        ``sim/README.md`` requires every record to say whether it was taken
        against the schematic netlist or a post-layout extracted one. The
        classification follows the directory the DUT lives in so that a
        post-layout re-run (#17) reports itself correctly with no flag to
        forget: anything under ``layout/`` is extracted.
        """
        if self.dut is None:
            return "schematic"
        path = self.dut_path
        if path.startswith("layout/"):
            return "extracted"
        if "/frozen/" in path:
            return "frozen schematic"
        return "schematic"

    def provenance(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "claim": self.claim,
            "experiment": self.experiment,
            "directory": self.directory.name,
            "netlist": self.netlist.name,
            "netlist_sha256": self.netlist_sha256,
            "manifest_sha256": self.manifest_sha256,
            "dut": self.dut_path,
            "dut_sha256": self.dut_sha256,
            "dut_provenance_class": self.dut_provenance_class,
            "nominal_supply_v": self.nominal_supply_v,
            "supply_tolerance": self.supply_tolerance,
        }


def _require(manifest: dict, key: str, path: Path):
    if key not in manifest:
        raise ValueError(f"{path}: missing required key {key!r}")
    return manifest[key]


def resolve_dut(value: str | Path, manifest_dir: Path) -> Path:
    """Locate a DUT netlist named by a manifest or by ``--dut``.

    Repo-relative first (how manifests are written, so they read the same
    from any working directory), then relative to the manifest, then as
    given -- which covers an absolute path to a netlist outside the repo.
    """
    candidate = Path(value)
    tried: list[Path] = []
    for option in (REPO_ROOT / candidate, manifest_dir / candidate, candidate):
        if option.is_file():
            return option.resolve()
        tried.append(option)
    raise FileNotFoundError(
        f"DUT netlist {str(value)!r} does not exist; tried: "
        + ", ".join(str(t) for t in tried)
    )


def _deck_measurements(manifest: dict, analyses: tuple[str, ...], path: Path):
    """Return scalar outputs and any native cards needed to produce them."""
    if "measure" in manifest or "klt_measure" not in manifest:
        return dict(_require(manifest, "measure", path)), ()

    # A PARAM card uses full-precision results from preceding cards. Routing
    # a crossover through a control-block meas vector would round its time.
    if len(analyses) != 1 or not analyses[0].split() or manifest.get("derive"):
        raise ValueError(f"{path}: shared measurement cards require one analysis and no derive")
    entries = manifest["klt_measure"]
    if not isinstance(entries, dict):
        raise ValueError(f"{path}: klt_measure must map names to measurement cards")
    kind = analyses[0].split()[0].lower()
    outputs = {}
    cards = []
    for name, entry in entries.items():
        card = entry.get("spice") if isinstance(entry, dict) else None
        if not isinstance(card, str) or len(card.splitlines()) != 1:
            raise ValueError(f"{path}: expected one .meas card for {name}")
        fields = card.split(maxsplit=3)
        if (len(fields) != 4 or fields[0].lower() not in (".meas", ".measure")
                or fields[1].lower() != kind or fields[2] != name):
            raise ValueError(f"{path}: wrong measurement or analysis in {card!r}")
        cards.append(card)
        scale = float(entry.get("scale", 1.0))
        outputs[name] = name if scale == 1.0 else f"{name}*{scale!r}"
    names = {name.lower() for name in outputs}
    if any(f"m_{name}" in names for name in names):
        raise ValueError(f"{path}: a card name collides with an m_ output")
    return outputs, tuple(cards)


def load(directory: str | Path, dut: str | Path | None = None) -> Testbench:
    """Load a testbench manifest into a :class:`Testbench`.

    Accepts the experiment directory (``sim/<slug>/``), its ``testbench/``
    subdirectory, or the ``tb.json`` path itself. ``dut`` overrides the
    manifest's own ``dut`` key -- the swap point that lets one testbench run
    unedited against a frozen or post-layout extracted netlist.

    The manifest is read once. The returned bench keeps the parsed data
    (``manifest``) and the digest of those bytes (``manifest_sha256``), so a
    later edit to the file reaches a fresh ``load`` and nothing already loaded.
    """
    directory = Path(directory).resolve()
    if directory.is_file() and directory.name == MANIFEST_NAME:
        directory = directory.parent
    if (directory / TESTBENCH_DIRNAME / MANIFEST_NAME).is_file():
        directory = directory / TESTBENCH_DIRNAME
    manifest_path = directory / MANIFEST_NAME
    if not manifest_path.is_file():
        raise FileNotFoundError(f"no {MANIFEST_NAME} in {directory}")

    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)

    netlist = directory / _require(manifest, "netlist", manifest_path)
    if not netlist.is_file():
        raise FileNotFoundError(f"{manifest_path}: netlist {netlist} does not exist")

    analyses = tuple(manifest.get("analyses", ("op",)))
    measure, cards = _deck_measurements(manifest, analyses, manifest_path)
    if not measure:
        raise ValueError(f"{manifest_path}: 'measure' must define at least one measurement")
    for key in measure:
        if not key.replace("_", "").isalnum():
            raise ValueError(
                f"{manifest_path}: measurement name {key!r} must be alphanumeric/underscore "
                "(it becomes an ngspice vector name)"
            )

    dut_value = dut if dut is not None else manifest.get("dut")
    dut_path = resolve_dut(dut_value, directory) if dut_value else None

    tb = Testbench(
        directory=directory,
        name=manifest.get("name", directory.parent.name),
        netlist=netlist,
        dut=dut_path,
        description=manifest.get("description", ""),
        claim=manifest.get("claim", ""),
        # A manifest may pre-declare why its grid is a deliberate subset of
        # the mandated PVT matrix (e.g. an axis the testbench sweeps
        # internally). --subset-reason still overrides, and either way the
        # text is copied verbatim into the record: sim/README.md wants the
        # justification *on the record*, not merely in a shell history.
        subset_reason=manifest.get("subset_reason", ""),
        nominal_supply_v=float(manifest.get("nominal_supply_v", DEFAULT_NOMINAL_SUPPLY_V)),
        supply_tolerance=float(manifest.get("supply_tolerance", DEFAULT_SUPPLY_TOLERANCE)),
        temperatures_c=tuple(
            float(t) for t in manifest.get("temperatures_c", DEFAULT_TEMPERATURES_C)
        ),
        corners=tuple(manifest.get("corners", (DEFAULT_CORNER_SET,))),
        analyses=analyses,
        derive=tuple(str(s) for s in manifest.get("derive", ())),
        measure=measure,
        measure_cards=cards,
        params={k: v for k, v in manifest.get("params", {}).items()},
        checks=dict(manifest.get("checks", {})),
        options=tuple(manifest.get("options", ())),
        manifest=manifest,
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
    )
    validate_netlist(tb)
    validate_dut(tb)
    validate_derive(tb, manifest_path)
    return tb


def validate_derive(tb: Testbench, manifest_path: Path) -> None:
    """Keep ``derive`` to in-control-block measurement statements.

    A ``derive`` entry is spliced verbatim into the generated ``.control``
    block, so a stray ``.endc`` / ``quit`` / ``write`` would either truncate
    the deck or leave a side effect outside the evidence tree. Reject those
    up front instead of debugging a deck that silently measured nothing.
    """
    problems: list[str] = []
    for statement in tb.derive:
        text = statement.strip()
        if not text:
            problems.append("  (empty statement)")
            continue
        if text.startswith("."):
            problems.append(f"  {statement}  (dot-directives belong in the netlist)")
            continue
        if text.split()[0].lower() in FORBIDDEN_DERIVE_COMMANDS:
            problems.append(f"  {statement}  ({text.split()[0]!r} is not allowed)")
    if problems:
        raise ValueError(
            f"{manifest_path}: 'derive' holds ngspice control-block statements "
            "(typically 'meas' / helper 'let') evaluated after the analyses and "
            "before the measurement vectors; these are not allowed:\n"
            + "\n".join(problems)
        )


def _offending_directives(path: Path, forbidden: tuple[str, ...]) -> list[str]:
    problems: list[str] = []
    for lineno, raw in enumerate(path.read_text().splitlines(), start=1):
        line = raw.strip().lower()
        if not line.startswith("."):
            continue
        if line.split()[0] in forbidden:
            problems.append(f"  line {lineno}: {raw.strip()}")
    return problems


def validate_dut(tb: Testbench) -> None:
    """Reject a DUT netlist that would take the deck over.

    An xschem export ends in ``.end``; ``.include``-ing that verbatim would
    truncate every generated deck right after the DUT, and the missing
    measurements would look like a convergence failure rather than the
    packaging mistake it is. ``.include`` *is* allowed here -- an extracted
    netlist legitimately pulls in sub-netlists.
    """
    if tb.dut is None:
        return
    problems = _offending_directives(tb.dut, FORBIDDEN_DUT_DIRECTIVES)
    if problems:
        raise ValueError(
            f"{tb.dut}: a DUT netlist must hold subcircuit definitions only, no "
            f"{', '.join(FORBIDDEN_DUT_DIRECTIVES)} -- the harness supplies the "
            "models, corner libs, temperature and control block:\n" + "\n".join(problems)
        )


def validate_netlist(tb: Testbench) -> None:
    """Reject fragments that try to own what the harness owns.

    Catching this here is much friendlier than debugging a duplicated
    ``.end`` or a hardcoded ``.temp 27`` that silently pins every corner to
    room temperature.
    """
    problems = _offending_directives(tb.netlist, FORBIDDEN_DIRECTIVES)
    if problems:
        raise ValueError(
            f"{tb.netlist}: netlist fragments must not contain "
            f"{', '.join(FORBIDDEN_DIRECTIVES)} -- the harness supplies the models, "
            "corner libs, temperature and control block:\n" + "\n".join(problems)
        )


def discover(root: str | Path) -> list[Path]:
    """Every experiment directory under ``root`` that owns a testbench.

    Looks for ``<root>/<experiment-slug>/testbench/tb.json`` and returns the
    ``<experiment-slug>`` directories, sorted.
    """
    root = Path(root)
    return sorted(
        p.parent.parent for p in root.glob(f"*/{TESTBENCH_DIRNAME}/{MANIFEST_NAME}")
    )
