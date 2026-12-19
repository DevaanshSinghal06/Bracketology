"""Check that every team in the four data files has a row in names.csv.

names.csv has one row per team and one column per source, holding that
source's spelling of the team. A team this script cannot place would be
left out of the bracket, so it exits with an error and names the team.
"""
import sys

import pandas as pd

# (data file, its team-name column, the matching column in names.csv)
SOURCES = [
    ("torvik.csv", "Team", "torvik"),
    ("kenpom.csv", "Team", "kenpom"),
    ("net.csv", "School", "net"),
    ("teamsheets.csv", "Team", "teamsheets"),
]


def read(path):
    """Read a CSV as plain text, so no name is turned into a number or a blank."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def main():
    names = read("names.csv")
    problems = 0
    for path, column, source in SOURCES:
        known = names[source][names[source] != ""]
        repeated = sorted(known[known.duplicated()].unique())
        if repeated:
            problems += len(repeated)
            print(f"names.csv lists these more than once under '{source}': {repeated}")
        teams = read(path)[column]
        unknown = sorted(set(teams) - set(known))
        if unknown:
            problems += len(unknown)
            print(f"{path}: {len(unknown)} team(s) not in the '{source}' column of names.csv: {unknown}")
        else:
            print(f"{path}: all {len(teams)} teams matched.")
    if problems:
        print(f"{problems} name problem(s). Add each spelling to the right row of names.csv.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
