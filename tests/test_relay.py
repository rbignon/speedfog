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
        ("RelayTravelLockFlag", constants.RELAY_TRAVEL_LOCK_FLAG),
        ("RelayRoundtableWarpFlag", constants.RELAY_ROUNDTABLE_WARP_FLAG),
        ("RelayWarpFlagBase", constants.RELAY_WARP_FLAG_BASE),
        ("RelayWarpFlagCount", constants.RELAY_WARP_FLAG_COUNT),
        ("RelayLootFlagBase", constants.RELAY_LOOT_FLAG_BASE),
        ("RelayLootFlagCount", constants.RELAY_LOOT_FLAG_COUNT),
        ("RelayTokenFlagBase", constants.RELAY_TOKEN_FLAG_BASE),
        ("RelayTokenBits", constants.RELAY_TOKEN_BITS),
        ("RelayMusicFlagBase", constants.RELAY_MUSIC_FLAG_BASE),
        ("RelayMusicFlagCount", constants.RELAY_MUSIC_FLAG_COUNT),
        ("RelayMusicHeatFlag1", constants.RELAY_MUSIC_HEAT_FLAG_1),
        ("RelayMusicHeatFlag2", constants.RELAY_MUSIC_HEAT_FLAG_2),
        ("RelayMusicPageFlag", constants.RELAY_MUSIC_PAGE_FLAG),
        ("ZoneFlagBase", constants.EVENT_FLAG_BASE),
    ],
)
def test_relay_constants_match_speedfog_ids(constant: str, value: int) -> None:
    source = SPEEDFOG_IDS.read_text(encoding="utf-8")
    match = re.search(rf"public const int {constant} = (\d+);", source)
    assert match, f"{constant} not found in SpeedFogIds.cs"
    assert int(match.group(1)) == value, constant
