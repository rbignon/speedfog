import re
from pathlib import Path

import pytest

from speedfog import constants

SPEEDFOG_IDS = (
    Path(__file__).parent.parent / "writer" / "FogModWrapper.Core" / "SpeedFogIds.cs"
)


@pytest.mark.parametrize(
    ("constant", "value"),
    [
        ("RelayLockFlag", constants.RELAY_LOCK_FLAG),
        ("RelayChapelWarpFlag", constants.RELAY_CHAPEL_WARP_FLAG),
        ("RelayWarpFlagBase", constants.RELAY_WARP_FLAG_BASE),
        ("RelayWarpFlagCount", constants.RELAY_WARP_FLAG_COUNT),
        ("ZoneFlagBase", constants.EVENT_FLAG_BASE),
    ],
)
def test_relay_constants_match_speedfog_ids(constant: str, value: int) -> None:
    source = SPEEDFOG_IDS.read_text(encoding="utf-8")
    match = re.search(rf"public const int {constant} = (\d+);", source)
    assert match, f"{constant} not found in SpeedFogIds.cs"
    assert int(match.group(1)) == value, constant
