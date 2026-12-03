"""A zip whose bytes are a function of its members and of nothing else (D191).

`zipfile.ZipFile.writestr` given a member *name* stamps the member with the wall clock,
in local time and at the two-second grain of the DOS field. Two archives of the same
bytes written on either side of a tick therefore differ, and so does their SHA-256. A
test double that states the digest of an artifact in one call and hands out the artifact
in another was red whenever a tick fell between the two (tests/test_final_head_evidence.py,
the wave-12 verifier's non-blocking finding 1).

Here every member gets the same stamp, the same permission bits, the same creator and no
compression, and members are written in name order. The clock, the time zone, the
platform, SOURCE_DATE_EPOCH and the order the caller names the members in are not read.
tests/test_fixed_zip.py holds that, and holds that no test and no script writes a zip
any other way.
"""
from __future__ import annotations

import io
import zipfile

STAMP = (1980, 1, 1, 0, 0, 0)        # the first instant a DOS date can state
MODE = 0o100644                      # a regular file, rw-r--r--
UNIX = 3                             # `create_system`: not read from sys.platform


def fixed_zip(members: dict[str, bytes | str]) -> bytes:
    """The archive of `members` (name -> content); equal members give equal bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(members):
            data = members[name]
            info = zipfile.ZipInfo(name, date_time=STAMP)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = UNIX
            info.external_attr = MODE << 16
            z.writestr(info, data.encode() if isinstance(data, str) else data)
    return buf.getvalue()
