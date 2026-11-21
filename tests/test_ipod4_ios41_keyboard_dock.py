#!/usr/bin/env python3
"""Regression checks for the iPod4,1 iOS 4.1 DRA v6 bootargs experiment.

This executes only the extracted argument-selection block with mocked functions:
it never connects to a device, patches firmware, or performs a restore.
"""
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "restore.sh").read_text()
start = source.index("\nipsw_prepare_ios4multipart() {")
end = source.index("\ndownload_with_pzb() {", start)
multipart = source[start:end]
begin = multipart.index('    local bootargs="$device_bootargs_default"')
finish = multipart.index('    if [[ $device_type == "iPad1,1"', begin)
selection = multipart[begin:finish]

assert "ipod4_keyboarddock_clean=0" in selection, "experiment missing"
assert "cp iBoot $all_flash2/iBoot2.img3" in multipart, "iBoot2 path changed"
assert "keyboarddock_rebuild_iboot3" not in multipart, "iPad-specific helper leaked"

defaults = {
    "device_type": "iPod4,1",
    "device_target_vers": "4.1",
    "device_target_build": "8B117",
    "device_target_drav6": "1",
    "device_target_powder": "1",
    "device_base_vers": "6.1.6",
    "device_base_build": "10B500",
    "ipsw_verbose": "0",
    "device_bootargs": "",
    "MOCK_INVALID_IBOOT": "0",
}
default_args = "pio-error=0 debug=0x2014e serial=3"
cases = [
    ("eligible clean", {}, "pio-error=0", 0),
    ("verbose preserved", {"ipsw_verbose": "1"}, "pio-error=0 -v", 0),
    ("custom args preserved", {"device_bootargs": "keep=1"},
     default_args + " keep=1", 0),
    ("other device", {"device_type": "iPad1,1"}, default_args, 0),
    ("other iOS", {"device_target_vers": "4.2.1"}, default_args, 0),
    ("other build", {"device_target_build": "8B118"}, default_args, 0),
    ("not DRA v6", {"device_target_drav6": "0"}, default_args, 0),
    ("not powdersn0w path", {"device_target_powder": "0"}, default_args, 0),
    ("other base version", {"device_base_vers": "5.1.1"}, default_args, 0),
    ("other base build", {"device_base_build": "9B206"}, default_args, 0),
    ("reject invalid patched iBoot", {"MOCK_INVALID_IBOOT": "1"}, None, 91),
]

for name, overrides, expected, expected_rc in cases:
    variables = defaults | overrides
    assignments = "\n".join(f"{k}={shlex.quote(v)}" for k, v in variables.items())
    script = f"""#!/usr/bin/env bash
set -e
{assignments}
device_bootargs_default={shlex.quote(default_args)}
log() {{ :; }}
error() {{ printf 'Error: %s\\n' "$*" >&2; exit 91; }}
patch_iboot() {{
    if [[ $MOCK_INVALID_IBOOT == 1 ]]; then
        printf 'invalid-bootargs\\0' > iBoot.pwned
    else
        printf 'pio-error=0\\0' > iBoot.pwned
    fi
}}
test_block() {{
    local -a ExtraArr=()
{selection}
    printf 'RESULT=%s\\n' "$bootargs"
}}
test_block
"""
    with tempfile.TemporaryDirectory() as workdir:
        result = subprocess.run(["bash", "-c", script], cwd=workdir,
                                text=True, capture_output=True, check=False)
    assert result.returncode == expected_rc, (
        f"{name}: exit {result.returncode}, expected {expected_rc}: "
        f"{result.stderr}"
    )
    if expected is not None:
        assert f"RESULT={expected}\n" in result.stdout, (
            f"{name}: unexpected result: {result.stdout!r}"
        )
    print(f"PASS: {name}")

print(f"PASS: {len(cases)} focused tests (no device required)")
