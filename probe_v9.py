"""Direct one- and two-claimant matchups with exact and adaptive releases."""
from dataclasses import replace
from itertools import permutations
from statistics import fmean
from pathlib import Path

from benchmark_v9 import BASE, DURATIONS
from followup import finite_claim, run
from opponents import fixed, variant
from optimize import ENTRY, dump_csv

rows = []
for duration in DURATIONS:
    for version in (6, 8, 9):
        for blockers in (1, 2):
            for rival_duration in (25, 75, 150, 250):
                for release in ("EV", "exit"):
                    c = replace(BASE, version=version, commitment=duration)
                    first = finite_claim(rival_duration, release)
                    second = (replace(first, name=first.name + " copy") if blockers == 2
                              else fixed("B"))
                    games = [run(seats, 50111)
                             for seats in permutations((variant(ENTRY, c), first, second))]
                    rows.append(dict(version=version, commitment=duration, blockers=blockers,
                                     opponent_claim=rival_duration, release=release,
                                     points=fmean(game.focus["points"] for game in games)))
dump_csv(Path("results/v9_claimants.csv"), rows)
