import pytest

from training.evaluation.clustering import ClusterMember, evaluate_clustering


def test_geometry_and_multilabel_reference_are_separate():
    rows = [
        ClusterMember("a", "g", {"x", "y"}, "r1", "s1", "day1", embedding=(1, 0)),
        ClusterMember("b", "g", {"y"}, "r1", "s1", "day1", True, (0, 1)),
        ClusterMember("c", "g", set(), "r2", "s1", "day2", embedding=(1, 0)),
        ClusterMember("d", None, {"x"}, "r2"),
    ]
    report = evaluate_clustering(rows, representatives={"g": "a"}, edges=[("c", "a")])
    assert report["cluster_sizes"] == {1: 1, 3: 1}
    assert report["clustered_coverage"] == .75
    assert report["purity"] == 1 and report["labelled_coverage"] == .75
    assert report["fragmentation"] == {"x": 2, "y": 1}
    group = report["groups"]["g"]
    assert group["pairwise_cosine_mean"] == pytest.approx(1 / 3)
    assert group["pairwise_cosine_min"] == 0
    assert group["representative_cosine_mean"] == .5
    assert group["representative_member_cosines"] == {"b": 0, "c": 1}
    assert group["direct_neighbour_density"] == pytest.approx(1 / 3)
    assert group["distinct_recordings"] == 2 and group["distinct_site_days"] == 2
    assert group["flagged"] == 1


def test_missing_embeddings_and_invalid_geometry():
    rows = [ClusterMember("a", "g"), ClusterMember("b", "g")]
    group = evaluate_clustering(rows)["groups"]["g"]
    assert group["pairwise_cosine_mean"] is None
    assert group["direct_neighbour_density"] is None
    assert group["purity"] is None
    with pytest.raises(ValueError, match="edge"):
        evaluate_clustering(rows, edges=[("a", "absent")])
    with pytest.raises(ValueError, match="representative"):
        evaluate_clustering(rows, representatives={"g": "unknown"})
