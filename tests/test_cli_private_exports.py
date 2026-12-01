import os
from pathlib import Path

import pytest

from riskengine.cli import main, write_private_text


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_demo_exports_are_private_on_create_and_replace(tmp_path):
    workspace = tmp_path / "workspace"
    arguments = ["--data-dir", str(workspace), "demo"]
    assert main(arguments) == 0
    exports = [workspace / "demo-report.html", workspace / "demo-assessment.json"]
    for export in exports:
        assert export.stat().st_mode & 0o777 == 0o600
        export.chmod(0o644)
    assert main(arguments) == 0
    for export in exports:
        assert export.stat().st_mode & 0o777 == 0o600
        assert export.stat().st_size > 0


def test_failed_replace_preserves_prior_export_and_cleans_temporary(tmp_path, monkeypatch):
    destination = tmp_path / "assessment.json"
    destination.write_text("original", encoding="utf-8")

    def fail_replace(source, target):
        assert Path(source).read_text(encoding="utf-8") == "replacement"
        raise OSError("simulated failed replacement")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated failed replacement"):
        write_private_text(destination, "replacement")
    assert destination.read_text(encoding="utf-8") == "original"
    assert list(tmp_path.iterdir()) == [destination]


@pytest.mark.parametrize(
    "gap,reserve,confirmed,expected_gap,expected_confirmation",
    [
        (None, "unknown", False, "Not assessed", "Unconfirmed"),
        ("25000.00", "unknown", False, "A$25,000.00", "Unconfirmed"),
        ("0.00", "held", True, "A$0.00", "Confirmed"),
    ],
)
def test_offer_export_preserves_funding_evidence(gap, reserve, confirmed, expected_gap, expected_confirmation):
    from riskengine.reporting import _preoffer

    row = {"label": "Entered offer", "settlement_funding_gap": gap, "reserve_status": reserve,
           "funding_confirmed": confirmed}
    report = _preoffer({"preoffer_brief": {"costs": {"offer_comparison": [row]}}})
    columns = report.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert columns.split("<td>")[4].startswith(expected_gap + "</td>")
    assert f"<td>{reserve.capitalize()}</td><td>{expected_confirmation}</td>" in columns
