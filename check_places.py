"""Check the three files that Rules 6 to 11 depend on.

locations.csv  where each team's campus is
sites.csv      the tournament buildings
bans.csv       teams that may not play in a building (Rule 11)

A missing campus or a mistyped site would quietly send a team to the wrong
place, so this stops with an error and says what is wrong.
"""
import sys

import pandas as pd

EXPECTED_SITES = {"opening": 2, "first": 8, "regional": 4, "final": 1}


def read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def main():
    problems = []
    teams = set(read("names.csv")["torvik"])
    places = read("locations.csv")
    sites = read("sites.csv")
    bans = read("bans.csv")

    missing = sorted(teams - set(places["team"]))
    if missing:
        problems.append(f"locations.csv has no row for: {missing}")
    extra = sorted(set(places["team"]) - teams)
    if extra:
        problems.append(f"locations.csv has rows for names that are not teams: {extra}")
    repeated = sorted(places["team"][places["team"].duplicated()])
    if repeated:
        problems.append(f"locations.csv lists these more than once: {repeated}")

    for path, table, label in (("locations.csv", places, "team"), ("sites.csv", sites, "name")):
        lat = pd.to_numeric(table["lat"], errors="coerce")
        lon = pd.to_numeric(table["lon"], errors="coerce")
        # Every campus and building is in the United States, Hawaii included.
        wrong = table[label][~(lat.between(18, 50) & lon.between(-161, -66))]
        if len(wrong):
            problems.append(f"{path} has a latitude or longitude that cannot be right for: {sorted(wrong)}")

    counts = sites["stage"].value_counts().to_dict()
    if counts != EXPECTED_SITES:
        problems.append(f"sites.csv should have {EXPECTED_SITES}, found {counts}")
    first = sites[sites["stage"] == "first"]["days"].value_counts().to_dict()
    if first != {"Thu/Sat": 4, "Fri/Sun": 4}:
        problems.append(f"sites.csv needs four Thu/Sat and four Fri/Sun first-round sites, found {first}")

    known_sites = set(zip(sites["stage"], sites["name"]))
    for row in bans.itertuples():
        if row.team not in teams:
            problems.append(f"bans.csv: '{row.team}' is not a team")
        if (row.stage, row.name) not in known_sites:
            problems.append(f"bans.csv: no site '{row.name}' at stage '{row.stage}'")

    for problem in problems:
        print(problem)
    if problems:
        return 1
    print(f"Places are complete: {len(places)} campuses, {len(sites)} buildings, {len(bans)} venue bans.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
