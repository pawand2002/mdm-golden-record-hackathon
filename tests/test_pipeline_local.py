"""Local check of the matching logic against planted ground truth.
Run:  python tests/test_pipeline_local.py
"""
import os
import sys
from collections import Counter
from itertools import combinations

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "src"))
import mdm_core as core  # noqa: E402
import mdm_sample as sample  # noqa: E402


def load():
    data, truth = sample.generate()
    recs = []
    for system, rows in data.items():
        for row in rows:
            u = sample.to_unified(system, row)
            u["source_system"] = system
            u["src_key"] = f"{system}:{u['src_record_id']}"
            recs.append(core.standardise(u))
    return recs, truth


def test_reject_splits_transitive_cluster():
    """Rejecting A~B must separate A and B even though both are strongly linked to C."""
    keys, edges = list("ABCD"), [("A", "C", 0.99), ("B", "C", 0.95), ("A", "B", 1.0)]
    assert len(set(core.cluster(keys, edges).values())) == 2
    m = core.cluster(keys, edges, [("A", "B")])
    assert m["A"] == m["C"] and m["B"] != m["A"], "cannot-link not honoured"


def main():
    test_reject_splits_transitive_cluster()
    recs, truth = load()
    pairs, stats = core.match_records(recs)
    print("records:", len(recs), "| stats:", stats)
    print("band counts:", Counter(p["band"] for p in pairs))

    true_pairs = {core.pair_id(a, b) for a, b in combinations(truth, 2) if truth[a] == truth[b]}
    auto = {p["pair_id"] for p in pairs if p["band"] == "AUTO_MERGE"}
    review = {p["pair_id"] for p in pairs if p["band"] == "REVIEW"}
    found = auto | review
    print(f"true duplicate pairs: {len(true_pairs)}")
    print(f"AUTO precision: {len(auto & true_pairs)}/{len(auto)}  | "
          f"recall (auto+review): {len(found & true_pairs)}/{len(true_pairs)}")
    print("missed true pairs:", sorted(true_pairs - found))
    print("false auto-merges:", sorted(auto - true_pairs))
    print("review pairs:")
    for p in pairs:
        if p["band"] == "REVIEW":
            print("  ", p["pair_id"], p["total_score"], "TRUE" if p["pair_id"] in true_pairs else "false")

    goldens, lineage, cmap = core.build_all_golden(recs, [tuple(i.split("~")) for i in auto])
    print("golden records:", len(goldens), "from", len(recs), "source records")
    ex = next(g for g in goldens if g["member_count"] >= 3)
    print("example golden:", ex)
    # regression gate (also run in CI)
    assert not (auto - true_pairs), "false auto-merge introduced"
    assert len(found & true_pairs) / len(true_pairs) >= 0.95, "recall regression"
    print("local gate passed")


if __name__ == "__main__":
    main()
