"""OP.GG schema 漂移检测测试。"""

from __future__ import annotations

import asyncio

import pytest

from src.data.repository import AugmentStatsRepository
from src.opgg.client import OpggError
from src.opgg.parser import (
    REQUIRED_AUGMENT_FIELDS,
    SchemaMismatchError,
    parse_augment_stats,
    parse_augments,
    parse_champion_tiers,
)
from src.opgg.provider import OpggProvider


def _row(**overrides) -> dict:
    row = {"id": 1077, "tier": 0, "performance": 97.24, "popular": 6.82}
    row.update(overrides)
    return row


def test_valid_payload_parses() -> None:
    stats = parse_augment_stats({"data": [_row()]}, patch="16.18")
    assert len(stats) == 1
    assert stats[0].performance == 97.24
    assert stats[0].popular == 6.82
    assert stats[0].opgg_augment_tier == 0
    assert stats[0].scope.label() == "OP.GG Aggregate"


def test_empty_data_raises_instead_of_silent_empty_list() -> None:
    with pytest.raises(SchemaMismatchError):
        parse_augments({"data": []})


def test_missing_data_key_raises() -> None:
    with pytest.raises(SchemaMismatchError):
        parse_augments({"payload": []})


def test_data_not_a_list_raises() -> None:
    with pytest.raises(SchemaMismatchError):
        parse_augments({"data": {"id": 1}})


@pytest.mark.parametrize("field", REQUIRED_AUGMENT_FIELDS)
def test_missing_required_field_raises(field: str) -> None:
    row = _row()
    row.pop(field)
    with pytest.raises(SchemaMismatchError):
        parse_augments({"data": [row]})


def test_missing_popular_is_not_treated_as_zero() -> None:
    """字段缺失必须报错，绝不能默认成 popular = 0。"""
    row = _row()
    row.pop("popular")
    with pytest.raises(SchemaMismatchError) as excinfo:
        parse_augments({"data": [row]})
    assert "popular" in str(excinfo.value)


def test_null_performance_is_rejected() -> None:
    with pytest.raises(SchemaMismatchError):
        parse_augments({"data": [_row(performance=None)]})


def test_zero_popular_is_valid_data() -> None:
    """popular = 0 是合法数值（占比极低），不是缺失。"""
    stats = parse_augment_stats({"data": [_row(popular=0)]})
    assert stats[0].popular == 0.0
    assert stats[0].popular is not None


def test_tier_may_be_null() -> None:
    stats = parse_augment_stats({"data": [_row(tier=None)]})
    assert stats[0].opgg_augment_tier is None


def test_invalid_json_raises_schema_error() -> None:
    with pytest.raises(SchemaMismatchError):
        parse_augments("{not json")


def test_parse_champion_tier_list_uses_real_tier_field() -> None:
    rows = parse_champion_tiers({
        "data": [
            {"id": 157, "average_stats": {
                "tier": 3, "rank": 80, "win_rate": 0.49,
                "pick_rate": 0.08, "play": 100}},
            {"id": 1, "average_stats": {
                "tier": 1, "rank": 2, "win_rate": 0.55,
                "pick_rate": 0.12, "play": 300}},
        ],
        "meta": {"version": "16.24"},
    }, region="kr", tier_scope="ibsg", patch="16.24")
    assert rows[157].tier == 3
    assert rows[157].label == "T3"
    assert rows[157].rank == 80


def test_provider_loads_all_champion_tiers_once() -> None:
    class _TierClient:
        calls = 0

        async def get_champion_tier_list(self, region="kr", tier="ibsg"):
            type(self).calls += 1
            return {
                "data": [{"id": 131, "average_stats": {
                    "tier": 2, "rank": 25, "win_rate": 0.51,
                    "pick_rate": 0.07, "play": 200}}],
                "meta": {"version": "16.24"},
            }

    provider = OpggProvider(client=_TierClient())
    first = asyncio.run(provider.ensure_champion_tier_index())
    second = asyncio.run(provider.ensure_champion_tier_index())
    assert first[131].tier == 2
    assert second[131].tier == 2
    assert _TierClient.calls == 1


def test_provider_survives_schema_drift(temp_database) -> None:
    """schema 漂移时 provider 只记日志、不抛出，并降级为 MISSING。"""

    class _DriftedClient:
        async def get_champion_augments(self, champion_id):
            return {"data": []}

        async def get_champion_stats(self, champion_id, region="kr", tier="ibsg"):
            raise OpggError("no hero stats")

    provider = OpggProvider(client=_DriftedClient(),
                            stats_repository=AugmentStatsRepository(temp_database))
    result = asyncio.run(provider.preload_champion(131))
    assert result.augment_count == 0
    assert provider.last_error
