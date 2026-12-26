"""Read the common supply grid before either fleet generator writes its inputs."""
import math
import subprocess
from pathlib import Path


def read_supply_grid():
    script = r"""
export LC_ALL=C
set -f
source ../supply_stage2.sh
s2_check_enumeration
for voltage in $S2_VCTRL_LIST; do
    if ! s2_finite "$voltage"; then
        printf "S2_VCTRL_LIST: invalid voltage '%s'\n" "$voltage" >&2
        exit 1
    fi
done
# Separate the lists from the point rows even when a declaration spans multiple lines.
printf '%s\0' "$S2_RAILS" "$S2_VCTRL_LIST"
s2_enumerate
"""
    result = subprocess.run(
        ["bash", "-ec", script],
        cwd=Path(__file__).resolve().parent,
        stdout=subprocess.PIPE,
        text=True,
    )
    if result.returncode:
        raise SystemExit(result.returncode)
    rail_text, vctrl_text, point_text = result.stdout.split("\0")
    rails = rail_text.split()
    points = [line.split() for line in point_text.splitlines() if line.strip()]
    assert len(points) == 18 and len(rails) == 2, (len(points), rails)

    vctrl = [float(v) for v in vctrl_text.split()]
    if len(vctrl) != 10 or not all(math.isfinite(v) for v in vctrl) or len(set(vctrl)) != 10:
        raise SystemExit("S2_VCTRL_LIST must contain exactly 10 distinct finite voltages")
    return rails, vctrl, points
