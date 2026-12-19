"""Exact blocked permutation analysis of a completed comparison CSV."""
import argparse
import csv
from fractions import Fraction
from itertools import combinations, product
import json
from pathlib import Path


def difference(values, group):
    return sum(values[i] for i in group) - sum(values) / 2


def analyze(rows, metric):
    observed = Fraction()
    differences = []
    summaries = []
    for block in ("t1", "t2", "t3"):
        sample = sorted((r for r in rows if r["bloque"] == block), key=lambda r: int(r["orden"]))
        if [r["orden"] for r in sample] != ["1", "2", "3", "4"]:
            raise ValueError(f"{block}: expected four ordered observations")
        if len({r["candidato"] for r in sample}) != 1:
            raise ValueError(f"{block}: mixed tasks")
        arms = [r["sistema"] for r in sample]
        if sorted(arms) != ["BMAD", "BMAD", "Core-V1", "Core-V1"]:
            raise ValueError(f"{block}: unbalanced treatments")
        values = []
        for row in sample:
            count, total = int(row[metric + "_ok"]), int(row[metric + "_total"])
            if not (0 <= count <= total and total > 0):
                raise ValueError(f"{block}: invalid {metric} counts")
            values.append(Fraction(count, total))
        group = [i for i, arm in enumerate(arms) if arm == "Core-V1"]
        delta = difference(values, group)
        observed += delta
        summaries.append({"block": block, "difference": float(delta)})
        differences.append([difference(values, pair) for pair in combinations(range(4), 2)])
    stats = [sum(parts) for parts in product(*differences)]
    p = Fraction(sum(abs(t) >= abs(observed) for t in stats), len(stats))
    return {"blocks": summaries, "T": float(observed), "permutations": len(stats),
            "p": float(p)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8-sig", newline="") as stream:
        formal = [r for r in csv.DictReader(stream) if r["bloque"] != "piloto"]
    if len(formal) != 12 or any(r["estado"] != "valida" or not r["evidencia"] for r in formal):
        parser.error("Expected 12 formal observations marked valida with evidence")
    result = {metric: analyze(formal, metric) for metric in ("F2P", "P2P")}
    first, second = sorted(result, key=lambda m: result[m]["p"])
    result[first]["p_holm"] = min(1, 2 * result[first]["p"])
    result[second]["p_holm"] = max(result[first]["p_holm"], result[second]["p"])
    print(json.dumps(result, indent=2))
