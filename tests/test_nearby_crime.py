from datetime import date

import pytest

from riskengine.nearby_crime import crime_signals


def test_kingston_uses_reported_offences_and_matching_population():
    counts, rate = crime_signals("  Kingston ", date(2026, 11, 22))
    assert counts["as_of"] == rate["as_of"] == "2025-06-30"
    assert counts["source_url"].endswith("/2egm-dieb")
    assert "6 dwelling burglaries" in counts["detail"]
    assert "compared with 12" in counts["detail"]
    assert "20 and 29" in counts["detail"]
    assert "0.8 dwelling burglaries and 2.7 motor vehicle thefts per 1,000 residents" in rate["detail"]
    assert "7,465 and 7,472" in rate["detail"]
    assert rate["source_url"].endswith("/regional-population/2024-25")


def test_only_witnessed_workbook_is_available_even_after_catalogue_modification():
    for timestamp in ("2025-07-08T10:26:30+10:00", "2026-03-31T11:30:00+11:00",
                      "2026-11-21T05:29:53.526037Z"):
        unavailable, = crime_signals("Kingston", timestamp)
        assert unavailable["status"] == "unavailable" and unavailable["as_of"] is None
    for timestamp in ("2026-11-21T05:29:53.526038Z", "2030-01-01"):
        counts, rate = crime_signals("Kingston", timestamp)
        assert counts["status"] == rate["status"] == "historical_only"
        assert counts["current_conditions"] == rate["current_conditions"] == "unknown"
        assert counts["published_at"] is None
        assert counts["as_of"] == rate["as_of"] == "2025-06-30"
        assert rate["population_published_at"] == "2026-03-31T00:30:00Z"


def test_population_release_is_checked_separately(monkeypatch):
    from riskengine import nearby_crime
    read = nearby_crime._read
    def later_population(path):
        data = read(path)
        if path.name == "nearby_crime_population.json":
            data["release_at"] = "2027-01-01T00:00:00Z"
        return data
    monkeypatch.setattr(nearby_crime, "_read", later_population)
    counts, rate = crime_signals("Kingston", "2026-11-22")
    assert counts["status"] == "historical_only" and rate["status"] == "unavailable"
    assert "7,465" not in rate["detail"]
    assert crime_signals("Kingston", "2027-01-01")[1]["status"] == "historical_only"


@pytest.mark.parametrize("suburb", ["Canberra", "Queanbeyan", "Kingston Beach", "", "Total"])
def test_unmatched_place_does_not_inherit_regional_totals(suburb):
    signal, = crime_signals(suburb, "2026-11-22")
    assert signal["status"] == "unavailable"
    assert signal["as_of"] is None


def test_other_suburbs_and_missing_or_zero_denominator():
    assert crime_signals("Braddon", "2026-11-22")[1]["status"] == "historical_only"
    counts, rate = crime_signals("O\u2019Connor", "2026-11-22")
    assert counts["status"] == "historical_only"
    assert rate["status"] == "unavailable"
    assert "matching suburb boundaries" in rate["detail"]
    counts, rate = crime_signals("Russell", "2026-11-22")
    assert counts["status"] == "historical_only"
    assert rate["status"] == "unavailable"
    assert "estimated resident population was zero" in rate["detail"]


def test_ambiguous_timestamp_is_rejected():
    with pytest.raises(ValueError, match="timezone"):
        crime_signals("Kingston", "2026-11-21T01:00:00")


def test_known_at_metadata_matches_witnessed_workbook():
    import json
    from riskengine.paths import project_root
    root = project_root()
    extract = json.loads((root / "config/nearby_crime.json").read_text())
    receipt = json.loads((root / extract["verification_receipt"]).read_text())
    assert receipt["status"] == "SUCCESS" and not receipt["source_publication_date_established"]
    assert receipt["retrieved_at"] == extract["first_verified_at"] and extract["published_at"] is None
    assert any(a["kind"] == "published_file" and a["sha256"] == extract["asset_sha256"]
               for a in receipt["asset_evidence"])
