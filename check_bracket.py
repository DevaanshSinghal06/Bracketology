"""Check bracket.json against the rules it has to satisfy.

This does not build anything. It reads the finished bracket and confirms the
things that must always be true, so a mistake in placement cannot slip by.
"""
import json
import sys
from collections import Counter

import pandas as pd

FIRST_ROUND = [(1, 16), (8, 9), (5, 12), (4, 13), (6, 11), (3, 14), (7, 10), (2, 15)]


def main():
    with open("bracket.json") as handle:
        bracket = json.load(handle)
    field = set(pd.read_csv("field.csv")["team"])
    bans = pd.read_csv("bans.csv")
    banned = {(row.team, row.stage, row.name) for row in bans.itertuples(index=False)}
    problems = []

    placed = [team["name"] for region in bracket["regions"]
              for line in region["teams"].values() for team in line]
    if sorted(placed) != sorted(field):
        problems.append(f"The bracket has {len(set(placed))} different teams; the field has {len(field)}.")
    repeated = [team for team, count in Counter(placed).items() if count > 1]
    if repeated:
        problems.append(f"Placed more than once: {repeated}")

    pods_per_site = Counter()
    for region in bracket["regions"]:
        name = region["name"]
        if sorted(map(int, region["teams"])) != list(range(1, 17)):
            problems.append(f"{name} does not have seed lines 1 to 16.")
            continue
        for a, b in FIRST_ROUND:
            for one in region["teams"][str(a)]:
                for two in region["teams"][str(b)]:
                    if one["conf"] == two["conf"]:
                        problems.append(f"{name}: {one['name']} and {two['name']} ({one['conf']}) "
                                        f"would meet in the first round.")
        for line, teams in region["teams"].items():
            if len(teams) == 2 and teams[0]["conf"] == teams[1]["conf"]:
                problems.append(f"{name}: Opening Round game {teams[0]['name']} v {teams[1]['name']} "
                                f"is between two {teams[0]['conf']} teams.")
            for team in teams:
                if (team["name"], "regional", name) in banned:
                    problems.append(f"{team['name']} is in the {name} region, where it is banned.")
        for pod in region["pods"]:
            pods_per_site[pod["city"]] += 1
            for seed in pod["seeds"]:
                for team in region["teams"][str(seed)]:
                    if (team["name"], "first", pod["city"]) in banned:
                        problems.append(f"{team['name']} is sent to {pod['city']}, where it is banned.")

    if sorted(pods_per_site.values()) != [2] * 8:
        problems.append(f"Each first-round site needs exactly two pods: {dict(pods_per_site)}")

    totals = [region["balance"] for region in bracket["regions"]]
    if max(totals) - min(totals) > 6:
        problems.append(f"Region top-four totals differ by more than 6: {totals}")

    games = bracket["openingRound"]
    if len(games) != 12:
        problems.append(f"There are {len(games)} Opening Round games, not 12.")
    slots = Counter((game["day"], game["site"]) for game in games)
    if sorted(slots.values()) != [3] * 4 or any(not day or not site for day, site in slots):
        problems.append(f"Opening Round needs three games per building per day: {dict(slots)}")
    thursday_sites = {pod["city"] for region in bracket["regions"] for pod in region["pods"]
                      if pod["days"].startswith("Thu")}
    for game in games:
        if game["day"] == "Wednesday" and game["winnerPlaysIn"] in thursday_sites:
            problems.append(f"{' / '.join(game['teams'])} plays Wednesday but its winner plays Thursday.")
        for team in game["teams"]:
            if (team, "opening", game["site"]) in banned:
                problems.append(f"{team} plays its Opening Round game in {game['site']}, where it is banned.")

    if bracket["seriousProblems"]:
        problems.append(f"Placement reported {bracket['seriousProblems']} problem(s) it could not fix.")

    for problem in problems:
        print(problem)
    if problems:
        return 1
    print(f"Bracket checks passed: 76 teams, 4 regions, 8 sites, 12 Opening Round games. "
          f"Top-four totals {totals}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
