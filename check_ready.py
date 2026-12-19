"""Rule 12 report: do the sources reflect the same games?

Reads teams.csv and compares each team's win-loss record across Torvik,
KenPom and the NET. Torvik and KenPom count every game; the NET page lists
Division I games and non-Division I games separately, so the two are added.

The test is strict: one team with different records means NOT READY. A
source's known mistake can be listed in exceptions.csv, which adds the stated
wins and losses to that source's record for that team before comparing. The
team is still checked, so a real missing game still shows up.

This only reports. It never stops the workflow. The verdict is also saved in
ready.json so the bracket page can show it.
"""
import json
import sys

import pandas as pd

SHOWN = 12  # how many differing teams to list per comparison


def main():
    teams = pd.read_csv("teams.csv").set_index("team")
    records = {
        "Torvik": teams[["torvik_w", "torvik_l"]].copy(),
        "KenPom": teams[["kenpom_w", "kenpom_l"]].copy(),
        "NET": pd.DataFrame({
            "w": teams["w"] + teams["nondiv1_w"],
            "l": teams["l"] + teams["nondiv1_l"],
        }),
    }
    for record in records.values():
        record.columns = ["w", "l"]
    collected = {}
    for source, column in (("Torvik", "torvik_at"), ("KenPom", "kenpom_at"), ("NET", "net_at")):
        collected[source] = teams[column].max()
        print(f"{source} data collected: {collected[source]}")

    exceptions = pd.read_csv("exceptions.csv")
    for row in exceptions.itertuples():
        if row.source not in records or row.team not in teams.index:
            print(f"exceptions.csv: skipped '{row.team}' / '{row.source}', not a known team and source.")
            continue
        records[row.source].loc[row.team, "w"] += row.wins
        records[row.source].loc[row.team, "l"] += row.losses
        print(f"Exception applied: {row.team}, {row.source} {row.wins:+d} wins {row.losses:+d} losses ({row.reason})")

    differing = set()
    for first, second in (("Torvik", "KenPom"), ("Torvik", "NET"), ("KenPom", "NET")):
        a, b = records[first], records[second]
        rows = a.index[(a["w"] != b["w"]) | (a["l"] != b["l"])]
        differing.update(rows)
        print(f"{first} vs {second}: {len(rows)} team(s) differ.")
        for team in rows[:SHOWN]:
            print(f"  {team}: {first} {a['w'][team]}-{a['l'][team]}, {second} {b['w'][team]}-{b['l'][team]}")
        if len(rows) > SHOWN:
            print(f"  ...and {len(rows) - SHOWN} more.")

    with open("ready.json", "w") as handle:
        json.dump({"ready": not differing, "differing": len(differing), "collected": collected}, handle, indent=1)

    if differing:
        print(f"Rule 12: NOT READY. {len(differing)} team(s) have different records across sources.")
    else:
        print("Rule 12: READY. All three sources show the same record for every team.")
    return 0


if __name__ == "__main__":
    sys.exit(main())