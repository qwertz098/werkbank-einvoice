"""Check the licences of the installed packages: only MIT, Apache-2.0, BSD, ISC or Zlib (owner rule).

    python tools/check_licences.py          # the runtime dependencies of werkbank-einvoice (lxml, pypdf, ...)
    python tools/check_licences.py --all    # every package in the environment (also pytest, ruff, mypy)

Reads License-Expression, License and the licence classifiers of each package's metadata; exits 1 on anything else.
"""
import re
import sys
from importlib.metadata import PackageNotFoundError, distribution, distributions

from packaging.requirements import Requirement

ALLOWED = re.compile(r"^(MIT|MIT-0|Apache-2\.0|Apache Software License|Apache License,? Version 2\.0|BSD|BSD-2-Clause|BSD-3-Clause|BSD License|ISC|ISC License.*|Zlib|zlib/libpng)$", re.I)
SELF = "werkbank-einvoice"


def licences(name: str) -> list[str]:
    meta = distribution(name).metadata
    found = []
    if meta.get("License-Expression"):
        found += [p.strip("() ") for p in re.split(r"\s+(?:OR|AND)\s+", meta["License-Expression"])]
    elif meta.get("License") and len(meta["License"]) < 80:
        found.append(meta["License"].strip())
    found += [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::") and "OSI Approved" in c and c.count("::") > 1]
    return found


def runtime(name: str, seen: set[str]) -> set[str]:
    for spec in distribution(name).requires or []:
        req = Requirement(spec)
        if req.marker and not req.marker.evaluate({"extra": ""}):
            continue
        key = req.name.lower()
        if key not in seen:
            seen.add(key)
            try:
                runtime(key, seen)
            except PackageNotFoundError:
                print(f"{key}: not installed")
    return seen


def main() -> int:
    names = sorted({d.metadata["Name"].lower() for d in distributions()} - {SELF}) if "--all" in sys.argv else sorted(runtime(SELF, set()))
    bad = 0
    for name in names:
        found = licences(name)
        ok = bool(found) and any(ALLOWED.match(f) for f in found)
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {name}: {', '.join(found) or 'no licence in metadata'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
