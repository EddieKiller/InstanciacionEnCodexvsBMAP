"""Reproduce the candidate order and print provisional blocks for a one-GPU host."""
import csv
from pathlib import Path
import random

catalog = Path(__file__).with_name("candidatos.csv")
with catalog.open(newline="", encoding="utf-8") as stream:
    published = list(csv.DictReader(stream))
ranked = sorted(published, key=lambda row: row["instance_id"])
random.Random(2026).shuffle(ranked)
if published != ranked:
    raise ValueError("Published ranking differs from the seeded draw")
compatible = [row for row in ranked if int(row["gpu_requeridas"]) <= 1]
formal = []
used_repos = set()
for row in compatible:
    if row["repo"] not in used_repos:
        formal.append(row)
        used_repos.add(row["repo"])
    if len(formal) == 3:
        break
pilot = next(row for row in compatible if row not in formal)
for block, row in zip(("t1", "t2", "t3", "piloto"), formal + [pilot], strict=True):
    print(block, row["instance_id"])
