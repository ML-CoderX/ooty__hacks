import pytest

from training.evaluation.uncertainty import UnitOutcome, bootstrap_units


def test_bootstrap_uses_units_and_preserves_paired_differences():
    rows = [UnitOutcome("a", "r1", 0), UnitOutcome("b", "r1", 0)]
    rows.extend(UnitOutcome(str(i), f"r{i}", 1) for i in range(2, 6))
    compared = [UnitOutcome(row.id, row.unit, row.value - .25) for row in reversed(rows)]
    report = bootstrap_units(rows, compared, unit_type="recording", seed=37, resamples=50)
    assert report["independent_units"] == 5 and report["effective_population"] == 6
    assert report["point_estimate"] == .25
    assert report["interval"] == [.25, .25]
    assert report["warning"]
    assert report == bootstrap_units(reversed(rows), compared, unit_type="recording", seed=37, resamples=50)
    assert bootstrap_units(rows, unit_type="recording")["point_estimate"] == .8


def test_small_sample_and_misaligned_comparators():
    rows = [UnitOutcome("a", "site1", .5), UnitOutcome("b", "site2", None)]
    report = bootstrap_units(rows, unit_type="site")
    assert report["interval"] is None and report["independent_units"] == 1
    with pytest.raises(ValueError, match="same sample IDs"):
        bootstrap_units(rows, rows[:1], unit_type="site")
    with pytest.raises(ValueError, match="independent units"):
        bootstrap_units(rows, [UnitOutcome("a", "other", 1), rows[1]], unit_type="site")
