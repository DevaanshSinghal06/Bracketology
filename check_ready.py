"""Rule 12 report: do the sources reflect the same games?

Reads teams.csv and compares each team's win-loss record across Torvik,
KenPom and the NET. Torvik and KenPom count every game; the NET page lists
Division I games and non-Division I games separately, so the two are added.
This only reports. It never stops the workflow.
"""
import sys

import pandas as pd

SHOWN = 12  # how many differing teams to list per comparison


def main():
    teams = pd.read_csv("teams.csv")
    records = {
        "Torvik": (teams["torvik_w"], teams["torvik_l"]),
        "KenPom": (teams["kenpom_w"], teams["kenpom_l"]),
        "NET": (teams["w"] + teams["nondiv1_w"], teams["l"] + teams["nondiv1_l"]),
    }
    for source, column in (("Torvik", "torvik_at"), ("KenPom", "kenpom_at"), ("NET", "net_at")):
        print(f"{source} data collected: {teams[column].max()}")

    differing = set()
    for first, second in (("Torvik", "KenPom"), ("Torvik", "NET"), ("KenPom", "NET")):
        (w1, l1), (w2, l2) = records[first], records[second]
        rows = teams[(w1 != w2) | (l1 != l2)]
        differing.update(rows["team"])
        print(f"{first} vs {second}: {len(rows)} team(s) differ.")
        for i in rows.index[:SHOWN]:
            print(f"  {teams['team'][i]}: {first} {w1[i]}-{l1[i]}, {second} {w2[i]}-{l2[i]}")
        if len(rows) > SHOWN:
            print(f"  ...and {len(rows) - SHOWN} more.")

    if differing:
        print(f"Rule 12: NOT READY. {len(differing)} team(s) have different records across sources.")
    else:
        print("Rule 12: READY. All three sources show the same record for every team.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
