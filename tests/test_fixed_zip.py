"""Two zips of the same bytes are the same bytes, whenever each is written (D191).

The wave-12 verifier's non-blocking finding 1: the double of the hosted API in
tests/test_final_head_evidence.py stated the digest of an artifact in one call and
returned the artifact in another, each a `ZipFile.writestr` under a member name, which
stamps the member with the wall clock at a two-second grain. The finding was a
diagnosis by reading. Here the clock is a variable of the test:

- the old helper, kept in this file as `_stamped_by_the_clock`, is shown to differ
  across a tick and to be the cause of the refusal the red run reported, with the
  clock held still as the control;
- `fixed_zip.fixed_zip` is shown not to read the clock, the time zone,
  SOURCE_DATE_EPOCH or the order of its members, over seeded random members and
  instants on both sides of every boundary a DOS stamp has;
- the property is run against helpers that are wrong in one way each, and finds each;
- no tracked Python file outside the two named here writes a zip.

Nothing under results/ci/ is changed: the rule that refuses an artifact whose bytes are
not the digest the API gives is the one the double now satisfies at any instant.
"""
from __future__ import annotations

import ast
import calendar
import hashlib
import io
import os
import random
import struct
import subprocess
import time
import zipfile
from pathlib import Path

import pytest
import test_final_head_evidence as evidence
from fixed_zip import MODE, STAMP, UNIX, fixed_zip

ROOT = Path(__file__).resolve().parents[1]
SEED = 190
CASES = 300
WRITERS = {"tests/fixed_zip.py", "tests/test_fixed_zip.py"}   # the helper, and the mutants below


def _utc(*ymdhms: int) -> float:
    return float(calendar.timegm((*ymdhms, 0, 0, 0)))


# an even second, so that +1 stays inside one DOS stamp and +2 leaves it
T0 = _utc(2026, 12, 3, 12, 0, 0)
BOUNDARIES = [
    _utc(2026, 12, 3, 12, 0, 1), _utc(2026, 12, 3, 12, 0, 2),      # the two-second grain
    _utc(2026, 12, 3, 12, 0, 59), _utc(2026, 12, 3, 12, 1, 0),     # minute
    _utc(2026, 12, 3, 12, 59, 59), _utc(2026, 12, 3, 13, 0, 0),    # hour
    _utc(2026, 12, 3, 23, 59, 59), _utc(2026, 12, 4, 0, 0, 0),     # day
    _utc(2026, 12, 31, 23, 59, 59), _utc(2027, 1, 1, 0, 0, 0),     # year
    _utc(2028, 2, 29, 12, 0, 0),                                   # leap day
    _utc(2026, 3, 29, 0, 59, 59), _utc(2026, 3, 29, 1, 0, 0),      # a daylight-saving change (Europe)
    _utc(1980, 1, 1, 0, 0, 0), _utc(1979, 12, 31, 23, 59, 59),     # the first DOS date, and before it
    _utc(1970, 1, 1, 0, 0, 0),
    _utc(2107, 12, 31, 23, 59, 58), _utc(2108, 1, 1, 0, 0, 0),     # the last DOS date, and after it
]
ZONES = ["UTC", "America/Sao_Paulo", "Europe/Berlin", "Asia/Kolkata", "Pacific/Kiritimati"]


class Clock:
    """`time.time` for the length of a test: `now`, moved by `step` after every reading."""

    def __init__(self, now: float = T0, step: float = 0.0):
        self.now, self.step, self.readings = now, step, 0

    def __call__(self) -> float:
        t = self.now
        self.now += self.step
        self.readings += 1
        return t


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(time, "time", c)
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    return c


@pytest.fixture
def zone():
    """Sets TZ for the process and puts it back, with `tzset` both ways."""
    before = os.environ.get("TZ")

    def use(name: str | None):
        if name is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = name
        time.tzset()

    yield use
    use(before)


# ------------------------------------------------------------ helpers that are wrong


def _stamped_by_the_clock(members: dict) -> bytes:
    """The helper as it was before D191: `writestr` under a name."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def _with_stamp(stamp, sort=True, attr=MODE << 16):
    def make(members: dict) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            for name in (sorted(members) if sort else members):
                info = zipfile.ZipInfo(name, date_time=stamp() if callable(stamp) else stamp)
                info.create_system, info.external_attr = UNIX, attr
                z.writestr(info, members[name])
        return buf.getvalue()
    return make


def _clamped(t: float) -> float:
    return min(max(t, _utc(1980, 1, 2, 0, 0, 0)), _utc(2107, 12, 30, 0, 0, 0))


MUTANTS = {
    "the clock, as before D191": _stamped_by_the_clock,
    "local time, in a ZipInfo": _with_stamp(lambda: time.localtime(_clamped(time.time()))[:6]),
    "UTC, in a ZipInfo": _with_stamp(lambda: time.gmtime(_clamped(time.time()))[:6]),
    "the day only": _with_stamp(lambda: (*time.gmtime(_clamped(time.time()))[:3], 0, 0, 0)),
    "the year only": _with_stamp(lambda: (time.gmtime(_clamped(time.time()))[0], 1, 1, 0, 0, 0)),
    "the caller's order": _with_stamp(STAMP, sort=False),
}
READS_THE_CLOCK = [m for m in MUTANTS if m != "the caller's order"]


def _moves_with_the_clock(make, clock: Clock, members: dict) -> list[float]:
    """The instants of BOUNDARIES at which `make(members)` is not what it is at T0, or
    could not be written at all."""
    clock.now, clock.step = T0, 0.0
    at_t0 = make(members)
    moved = []
    for t in BOUNDARIES:
        clock.now = t
        try:
            same = make(members) == at_t0
        except (ValueError, struct.error):          # a date the DOS field cannot state
            same = False
        if not same:
            moved.append(t)
    return moved


def _members(rng: random.Random) -> dict[str, bytes]:
    names = {"/".join("".join(rng.choice("abcxyz_.-09é") for _ in range(rng.randint(1, 9)))
                      for _ in range(rng.randint(1, 3)))
             for _ in range(rng.randint(1, 5))}
    return {n: rng.randbytes(rng.choice([0, 1, 7, 64, 513, 2048])) for n in names}


RECEIPT = {"results/ci/validation_receipt.json": b'{"commit": "0"}\n', "junit.xml": b"<testsuites/>"}


# ------------------------------------------------------------ the cause, reproduced


def test_the_old_helper_differs_across_a_tick_of_two_seconds_and_fixed_zip_does_not(clock):
    def at(make, t):
        clock.now = t
        return make(RECEIPT)

    old = _stamped_by_the_clock
    assert at(old, T0) == at(old, T0 + 1)            # inside one DOS stamp
    assert at(old, T0) != at(old, T0 + 2)            # across the tick: the flake
    assert at(old, T0 + 1) != at(old, T0 + 2)        # one second apart is enough at the edge
    with pytest.raises((ValueError, struct.error)):  # and before 1980 it cannot write at all
        at(old, _utc(1979, 12, 31, 23, 59, 59))
    assert len({at(fixed_zip, t) for t in [T0, T0 + 1, T0 + 2, *BOUNDARIES]}) == 1


def test_the_dry_run_was_refused_by_the_clock_and_by_nothing_else(clock, monkeypatch, tmp_path):
    """The failure of the wave-12 closing run, with the clock as the only thing varied:
    the digest the double answers and the bytes it hands out are two zips, and the rule
    of results/ci/final_head_evidence.py refuses bytes that are not the digest."""
    def dry(step: float):
        clock.now, clock.step = T0, step
        return evidence._dry(evidence.Hosted(), tmp_path / "empty")

    def old(data: bytes) -> bytes:
        return _stamped_by_the_clock({"results/ci/validation_receipt.json": data,
                                      "junit.xml": "<testsuites/>"})

    monkeypatch.setattr(evidence, "_zip", old)
    rc, lines = dry(0.0)                             # control: the old helper, clock held still
    assert rc == evidence.fh.OK, lines
    rc, lines = dry(2.0)                             # the old helper, a tick between two readings
    assert rc == evidence.fh.REFUSED, lines
    assert lines[:-1] and all("are not the digest the API gives" in x for x in lines[:-1]), lines
    assert "nothing was written" in lines[-1] and not (tmp_path / "empty").exists()
    monkeypatch.undo()                               # the helper of the test file as committed
    monkeypatch.setattr(time, "time", clock)
    assert evidence._zip(b"x") == fixed_zip({"results/ci/validation_receipt.json": b"x",
                                             "junit.xml": "<testsuites/>"})
    for step in (0.0, 1.0, 2.0, 3600.0, 86400.0 * 400):
        before = clock.readings
        rc, lines = dry(step)
        assert rc == evidence.fh.OK, (step, lines)
        assert clock.readings == before              # no zip of the double read the clock


def test_the_rule_about_the_digest_still_refuses_other_bytes(clock, tmp_path):
    """Not weakened: a download that is not the digest is refused at any instant."""
    for step in (0.0, 2.0):
        clock.now, clock.step = T0, step
        h = evidence.Hosted()
        h.break_digest = True
        rc, lines = evidence._dry(h, tmp_path / "empty")
        assert rc == evidence.fh.REFUSED and any("are not the digest" in x for x in lines), lines
    h = evidence.Hosted()
    served = h.download
    h.download = lambda i: served(i)[:-1] + b"\x01"  # one byte of the artifact moved
    rc, lines = evidence._dry(h, tmp_path / "empty")
    assert rc == evidence.fh.REFUSED and any("are not the digest" in x for x in lines), lines


# ------------------------------------------------------------ the property, fuzzed


def test_equal_members_give_equal_bytes_at_any_two_instants(clock, zone, monkeypatch):
    rng = random.Random(SEED)
    instants = [T0, *BOUNDARIES]
    differing = 0
    for case in range(CASES):
        members = _members(rng)
        shuffled = list(members.items())
        rng.shuffle(shuffled)
        blobs = []
        for order in (members, dict(shuffled)):
            base = rng.choice(instants) + rng.choice([0, 0, rng.uniform(-3, 3), rng.uniform(0, 4e9)])
            clock.now, clock.step = base, rng.choice([0.0, 1.0, 2.0, 86400.0])
            zone(rng.choice([None, *ZONES]))
            if rng.random() < 0.5:
                monkeypatch.setenv("SOURCE_DATE_EPOCH", str(rng.randint(0, 2**32)))
            else:
                monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
            blobs.append(fixed_zip(order))
        assert blobs[0] == blobs[1], (case, sorted(members))
        with zipfile.ZipFile(io.BytesIO(blobs[0])) as z:
            assert z.testzip() is None
            assert z.namelist() == sorted(members)
            assert {n: z.read(n) for n in z.namelist()} == members
            for info in z.infolist():
                assert info.date_time == STAMP and info.compress_type == zipfile.ZIP_STORED
                assert info.create_system == UNIX and info.external_attr == MODE << 16
        # and it is still a function of the members: one byte moved is another archive
        name = rng.choice(sorted(members))
        moved = {**members, name: members[name] + b"\x00"}
        differing += fixed_zip(moved) != blobs[0]
    assert differing == CASES
    assert clock.readings == 0                       # the clock was never read


def test_the_stamp_in_the_bytes_is_the_fixed_one():
    """Read from the archive, not from zipfile's object: the DOS time and date of the
    local header and of the central directory."""
    blob = fixed_zip({"a": b"x"})
    dos_time = STAMP[3] << 11 | STAMP[4] << 5 | STAMP[5] // 2
    dos_date = (STAMP[0] - 1980) << 9 | STAMP[1] << 5 | STAMP[2]
    assert blob[:4] == b"PK\x03\x04" and struct.unpack("<HH", blob[10:14]) == (dos_time, dos_date)
    central = blob.index(b"PK\x01\x02")
    assert struct.unpack("<HH", blob[central + 12:central + 16]) == (dos_time, dos_date)
    assert blob[central + 5] == UNIX
    assert fixed_zip({"a": "x"}) == blob             # text is its UTF-8 bytes


def test_a_text_member_and_a_bytes_member_of_the_same_content_are_one_archive():
    assert fixed_zip({"é": "é\n"}) == fixed_zip({"é": "é\n".encode()})


# ------------------------------------------------------------ the property finds a wrong helper


@pytest.mark.parametrize("mutant", READS_THE_CLOCK)
def test_a_helper_that_reads_the_clock_is_found(clock, mutant):
    moved = _moves_with_the_clock(MUTANTS[mutant], clock, RECEIPT)
    assert moved, mutant
    assert clock.readings > 0


def test_fixed_zip_is_not_found(clock):
    assert _moves_with_the_clock(fixed_zip, clock, RECEIPT) == []
    assert clock.readings == 0


def test_a_helper_that_keeps_the_callers_order_is_found(clock):
    make = MUTANTS["the caller's order"]
    a = {"junit.xml": b"1", "a/receipt.json": b"2"}
    b = dict(reversed(a.items()))
    assert a == b and make(a) != make(b)
    assert fixed_zip(a) == fixed_zip(b)
    assert _moves_with_the_clock(make, clock, a) == []   # wrong in that one way only


def test_a_helper_that_reads_the_permission_bits_of_the_platform_is_found():
    assert _with_stamp(STAMP, attr=0o600 << 16)(RECEIPT) != fixed_zip(RECEIPT)
    assert _with_stamp(STAMP)(RECEIPT) == fixed_zip(RECEIPT)   # the same helper, nothing changed


# ------------------------------------------------------------ nothing else writes a zip


def zip_writes(source: str) -> list[tuple[int, str]]:
    """(line, what) for every call that writes a zip member or opens a zip for writing."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
        if name == "writestr":
            found.append((node.lineno, "writestr"))
        elif name in ("ZipFile", "PyZipFile"):
            mode = node.args[1] if len(node.args) > 1 else next(
                (k.value for k in node.keywords if k.arg == "mode"), None)
            if mode is not None and not (isinstance(mode, ast.Constant) and mode.value == "r"):
                found.append((node.lineno, f"{name} opened for writing"))
        elif name == "make_archive":
            found.append((node.lineno, "shutil.make_archive"))
    return sorted(found)


def test_the_scan_sees_each_way_of_writing_a_zip():
    assert zip_writes("z.writestr('a', b'')") == [(1, "writestr")]
    assert zip_writes("import zipfile\nzipfile.ZipFile(b, 'w')") == [(2, "ZipFile opened for writing")]
    assert zip_writes("ZipFile(b, mode='a')") == [(1, "ZipFile opened for writing")]
    assert zip_writes("ZipFile(b, mode=m)") == [(1, "ZipFile opened for writing")]
    assert zip_writes("shutil.make_archive('x', 'zip')") == [(1, "shutil.make_archive")]
    assert zip_writes("zipfile.ZipFile(io.BytesIO(blob))") == []
    assert zip_writes("zipfile.ZipFile(p, 'r')\n# z.writestr('a', b'')") == []
    assert zip_writes(Path(__file__).read_text()) != []          # the mutants of this file
    assert [w for _, w in zip_writes((ROOT / "tests/fixed_zip.py").read_text())] == [
        "ZipFile opened for writing", "writestr"]


def test_no_tracked_python_file_writes_a_zip_but_the_helper():
    """A new double that stamps its members with the clock fails here, by file and line,
    and not at random in a closing run."""
    tracked = subprocess.run(["git", "ls-files", "-z", "--", "*.py"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split("\0")
    tracked = [p for p in tracked if p]
    assert WRITERS <= set(tracked)
    assert {"tests/test_final_head_evidence.py", "results/ci/final_head_evidence.py"} <= set(tracked)
    writes = {}
    for rel in tracked:
        f = ROOT / rel
        if rel in WRITERS or not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        if "writestr" in text or "ZipFile" in text or "make_archive" in text:
            found = zip_writes(text)
            if found:
                writes[rel] = found
    assert writes == {}, writes


def test_the_three_doubles_of_a_hosted_artifact_use_the_helper():
    for rel in ("tests/test_final_head_evidence.py", "tests/test_final_head_tests.py",
                "tests/test_ci_validate.py"):
        text = (ROOT / rel).read_text()
        assert "fixed_zip(" in text and zip_writes(text) == [], rel


def test_the_bytes_of_a_known_archive():
    """Pinned as a hash of what `fixed_zip` wrote when D191 was entered, so that a change
    of the helper or of what the interpreter writes for a stored member is seen."""
    blob = fixed_zip({"results/ci/validation_receipt.json": b"{}\n", "junit.xml": "<testsuites/>"})
    assert hashlib.sha256(blob).hexdigest() == KNOWN


KNOWN = "616e4d18052e49bb8e5ea8b282177f522749395d4b0e7b6a8885765f35004ac1"
