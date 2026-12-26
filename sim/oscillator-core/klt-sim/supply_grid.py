"""Read the common supply grid before either fleet generator writes its inputs."""
import math
import subprocess
from pathlib import Path


def read_supply_grid():
    # Separate the lists from the point rows even when a declaration spans multiple lines.
    script = r"""
source ../supply_stage2.sh
s2_check_enumeration
printf '%s\0' "$S2_RAILS" "$S2_VCTRL_LIST"
s2_enumerate
"""
    output = subprocess.check_output(
        ["bash", "-ec", script], cwd=Path(__file__).resolve().parent, text=True
    )
    rail_text, vctrl_text, point_text = output.split("\0")
    rails = rail_text.split()
    points = [line.split() for line in point_text.splitlines() if line.strip()]
    assert len(points) == 18 and len(rails) == 2, (len(points), rails)

    try:
        vctrl = [float(v) for v in vctrl_text.split()]
    except ValueError as exc:
        raise SystemExit(f"S2_VCTRL_LIST: {exc}") from exc
    if len(vctrl) != 10 or not all(math.isfinite(v) for v in vctrl) or len(set(vctrl)) != 10:
        raise SystemExit("S2_VCTRL_LIST must contain exactly 10 distinct finite voltages")
    return rails, vctrl, points
