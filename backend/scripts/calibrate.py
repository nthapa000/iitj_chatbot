"""How well the judge agrees with your labels: `python scripts/calibrate.py <claims.jsonl>`.

An answer run writes `claims.jsonl`. Set `human` to true or false on 50 claims, after reading the
passages, then run this on the file.
"""

import sys
from pathlib import Path

from evals.calibration import MIN_LABELLED, agreement, labelled_pairs


def main(path: str) -> int:
    pairs = labelled_pairs(Path(path).read_text(encoding="utf-8").splitlines())
    if not pairs:
        sys.exit("no claim has a human label yet")
    found = agreement(pairs)
    print(f"labelled: {found.labelled}, agreement: {found.agreed:.0%}, kappa: {found.kappa:.2f}")
    print("the judge may be used" if found.passes else "the judge may not be used yet")
    if found.labelled < MIN_LABELLED:
        print(f"label at least {MIN_LABELLED} claims first")
    return 0 if found.passes else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
