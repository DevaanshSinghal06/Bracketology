"""Join the four data files into teams.csv, one row per team.

names.csv says how each source spells a team. Torvik's spelling is used as
the team's name throughout. Teams without a team sheet keep blank KPI, SOR
and BPI cells; Rule 1 scores them on the measures they have.
"""
import sys

import pandas as pd


def read(path):
    """Read a CSV as plain text, so no name is turned into a number or a blank."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def keyed(path, column, names, source):
    """Read a data file and index it by team, using the names.csv column for that source."""
    table = read(path)
    known = {theirs: ours for theirs, ours in zip(names[source], names["torvik"]) if theirs}
    table["team"] = table[column].map(known)
    unknown = sorted(table.loc[table["team"].isna(), column])
    if unknown:
        print(f"{path}: left out, not in names.csv: {unknown}")
    return table.dropna(subset=["team"]).set_index("team")


def main():
    names = read("names.csv")
    torvik = keyed("torvik.csv", "Team", names, "torvik")
    kenpom = keyed("kenpom.csv", "Team", names, "kenpom")
    net = keyed("net.csv", "School", names, "net")
    sheets = keyed("teamsheets.csv", "Team", names, "teamsheets")

    # Every team must be in the three full sources, or the ranking would be lopsided.
    everyone = set(names["torvik"])
    for label, table in (("torvik.csv", torvik), ("kenpom.csv", kenpom), ("net.csv", net)):
        missing = sorted(everyone - set(table.index))
        if missing:
            print(f"{label} is missing {len(missing)} team(s): {missing}")
            return 1

    teams = pd.DataFrame(index=sorted(everyone, key=str.lower))
    teams.index.name = "team"
    teams["conf"] = net["Conf"]
    teams["w"] = net["Record_W"]  # record against Division I only
    teams["l"] = net["Record_L"]
    teams["net"] = net["Rank"]
    margin = pd.to_numeric(torvik["AdjOE"]) - pd.to_numeric(torvik["AdjDE"])
    teams["torvik_margin"] = margin.round(1)
    teams["torvik_wab"] = pd.to_numeric(torvik["WAB"])
    teams["kenpom_netrtg"] = pd.to_numeric(kenpom["NetRtg"])
    for column, source in (("bpi", "BPI"), ("sor", "SOR"), ("kpi", "KPI")):
        teams[column] = sheets[source]  # blank for teams with no team sheet
    for column, source in (
        ("q1", "Quad1"), ("q2", "Quad2"), ("q3", "Quad3"), ("q4", "Quad4"),
        ("road", "Road"), ("neutral", "Neutral"), ("home", "Home"),
    ):
        teams[column + "_w"] = net[source + "_W"]
        teams[column + "_l"] = net[source + "_L"]
    teams["torvik_w"] = torvik["W"]  # each source's own record, for the Rule 12 check
    teams["torvik_l"] = torvik["L"]
    teams["kenpom_w"] = kenpom["W"]
    teams["kenpom_l"] = kenpom["L"]
    teams["nondiv1_w"] = net["NonDivI_W"]
    teams["nondiv1_l"] = net["NonDivI_L"]
    teams["torvik_at"] = torvik["scraped_at"]
    teams["kenpom_at"] = kenpom["scraped_at"]
    teams["net_at"] = net["scraped_at"]

    teams.to_csv("teams.csv")
    print(f"Saved teams.csv with {len(teams)} teams, {int((teams['kpi'].fillna('') != '').sum())} with a team sheet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
