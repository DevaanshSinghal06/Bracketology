"""Rules 6 to 11: put the 76 teams into the bracket. Writes bracket.json.

Reads field.csv (the seeded field), locations.csv, sites.csv and bans.csv.

  Rule 6   Regions for seed lines 1 to 4, closest region first in seed order.
           A conference's first four teams on those lines go to four
           different regions, and the regions' top-four totals stay within 6.
  Rule 7   Each top-16 team takes the closest first-round site with an open
           pod (two pods per site). Lines 5 to 16 then go where the trip is
           shortest.
  Rule 8   No same-conference game in the first round. A possible
           second-round meeting is avoided, but allowed for a conference
           with nine or more teams in the field.
  Rule 9   A conflict that remains is fixed by re-placing two lines together,
           then, if needed, by trading the last team on one line with the
           first team on the next.
  Rule 10  Opening Round games that feed Thursday sites are played Tuesday,
           the rest Wednesday, three per building per day by shortest travel.
           Only six games fit on Tuesday, so a seventh game feeding a
           Thursday site is treated as a conflict and fixed under Rule 9.
  Rule 11  A team never plays in a building listed against it in bans.csv.
"""
import itertools
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

import pandas as pd

REGIONS = ["East", "Midwest", "South", "West"]
BALANCE_LIMIT = 6
BIG_CONFERENCE = 9  # teams in the field at which Rule 8 relaxes

# The four pods in a region: each is two first-round games at one site.
POD = {1: "A", 16: "A", 8: "A", 9: "A", 4: "B", 13: "B", 5: "B", 12: "B",
       2: "C", 15: "C", 7: "C", 10: "C", 3: "D", 14: "D", 6: "D", 11: "D"}
POD_LINES = {"A": [1, 16, 8, 9], "B": [5, 12, 4, 13], "C": [7, 10, 2, 15], "D": [6, 11, 3, 14]}
FIRST_ROUND = {1: 16, 16: 1, 8: 9, 9: 8, 5: 12, 12: 5, 4: 13, 13: 4,
               6: 11, 11: 6, 3: 14, 14: 3, 7: 10, 10: 7, 2: 15, 15: 2}
HALF = {"A": 0, "B": 0, "C": 1, "D": 1}  # pods that could meet in the regional semifinal

# How bad each kind of problem is. Bigger numbers are settled first.
BANNED = 1e7
FIRST_ROUND_CLASH = 1e6
SECOND_ROUND_CLASH = 2e5
SECOND_ROUND_CLASH_BIG = 2e3
SAME_HALF = 1500
SAME_HALF_BIG = 150
TUESDAY_OVERFLOW = 3e5  # per Opening Round game beyond the Tuesday limit
NOT_ALLOWED = 2e5  # anything at or above this must be fixed
TUESDAY_GAMES = 6  # Opening Round games that can be played on Tuesday


def miles(a, b):
    """Great-circle distance between two (latitude, longitude) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3959 * 2 * math.asin(math.sqrt(h))


class Places:
    """Everything read from the location files."""

    def __init__(self):
        campuses = pd.read_csv("locations.csv")
        self.campus = {row.team: (row.lat, row.lon) for row in campuses.itertuples()}
        sites = pd.read_csv("sites.csv")
        self.info = {(row.stage, row.name): row for row in sites.itertuples(index=False)}
        self.point = {key: (row.lat, row.lon) for key, row in self.info.items()}
        self.first_sites = [name for stage, name in self.info if stage == "first"]
        self.opening_sites = [name for stage, name in self.info if stage == "opening"]
        bans = pd.read_csv("bans.csv")
        self.banned = {(row.team, row.stage, row.name) for row in bans.itertuples(index=False)}

    def to_region(self, team, region):
        return miles(self.campus[team], self.point[("regional", region)])

    def to_site(self, team, site):
        return miles(self.campus[team], self.point[("first", site)])


def make_lines(direct, games, trade_games):
    """The four places on each seed line. A place is a list of one team, or two for a game."""
    games = list(games)
    if trade_games:  # Rule 9: last game on the 11 line trades with the first on the 12 line
        games[1], games[2] = games[2], games[1]
    lines = {line: [[team] for team in direct[4 * (line - 1):4 * line]] for line in range(1, 11)}
    lines[11] = [[team] for team in direct[40:42]] + games[0:2]
    lines[12] = games[2:6]
    lines[13] = [[team] for team in direct[42:46]]
    lines[14] = [[team] for team in direct[46:50]]
    lines[15] = [[team] for team in direct[50:52]] + games[6:8]
    lines[16] = games[8:12]
    return lines


def build(direct, games, trade_games, places, conf_count):
    """Place every line. Returns the bracket and a list of what is wrong with it."""
    lines = make_lines(direct, games, trade_games)
    bracket = {region: {} for region in REGIONS}  # region -> line -> place

    def confs(place):
        return [team["conf"] for team in place]

    # ---- Rule 6: regions for lines 1 to 4 -------------------------------
    def spread_ok():
        """A conference's first four teams on lines 1 to 4 are in different regions."""
        seen = defaultdict(list)
        for region in REGIONS:
            for line in (1, 2, 3, 4):
                if line in bracket[region]:
                    team = bracket[region][line][0]
                    seen[team["conf"]].append((team["overall"], region))
        for members in seen.values():
            first_four = [region for _, region in sorted(members)[:4]]
            if len(set(first_four)) < len(first_four):
                return False
        return True

    def balance():
        return {region: sum(bracket[region][line][0]["overall"] for line in (1, 2, 3, 4)) for region in REGIONS}

    def place_top(line):
        if line == 5:
            totals = balance().values()
            return max(totals) - min(totals) <= BALANCE_LIMIT
        options = []
        for order in itertools.permutations(REGIONS):
            if any((place[0]["team"], "regional", region) in places.banned
                   for region, place in zip(order, lines[line])):
                continue
            # Distances in seed order, so the best team's trip is shortened first.
            trip = tuple(round(places.to_region(place[0]["team"], region))
                         for region, place in zip(order, lines[line]))
            options.append((trip, order))
        options.sort(key=lambda option: option[0])
        for _, order in options:
            for region, place in zip(order, lines[line]):
                bracket[region][line] = place
            if spread_ok() and place_top(line + 1):
                return True
            for region in order:
                del bracket[region][line]
        return False

    if not place_top(1):
        raise ValueError("Rule 6 cannot be met: no arrangement of lines 1 to 4 satisfies it.")
    totals = balance()

    # ---- Rule 7: first-round sites for the top 16, in seed order ---------
    open_pods = {site: 2 for site in places.first_sites}
    pod_site = {}  # (region, pod) -> site
    top16 = sorted((bracket[region][line][0]["overall"], region, line)
                   for region in REGIONS for line in (1, 2, 3, 4))
    for _, region, line in top16:
        team = bracket[region][line][0]["team"]
        choices = sorted((places.to_site(team, site), site) for site in places.first_sites
                         if open_pods[site] > 0 and (team, "first", site) not in places.banned)
        site = choices[0][1]
        open_pods[site] -= 1
        pod_site[(region, POD[line])] = site

    def clash(line, place, other_line, other_place):
        """Cost of two places sharing a region, a description if it matters,
        and whether the rules forbid it."""
        shared = [conf for conf in confs(place) if conf in confs(other_place)]
        if not shared:
            return 0, None, False
        big = any(conf_count[conf] >= BIG_CONFERENCE for conf in shared)
        # Name the two teams involved, which in a pairing may not be the first one listed.
        one = next(team["team"] for team in place if team["conf"] == shared[0])
        two = next(team["team"] for team in other_place if team["conf"] == shared[0])
        if FIRST_ROUND[line] == other_line:
            return FIRST_ROUND_CLASH, f"{one} and {two} ({shared[0]}) would meet in the first round", True
        if POD[line] == POD[other_line]:
            note = f"{one} and {two} ({shared[0]}) could meet in the second round"
            return (SECOND_ROUND_CLASH_BIG, note, False) if big else (SECOND_ROUND_CLASH, note, True)
        if HALF[POD[line]] == HALF[POD[other_line]]:
            return (SAME_HALF_BIG if big else SAME_HALF), None, False
        return 0, None, False

    def feeds_thursday(region, line):
        return places.info[("first", pod_site[(region, POD[line])])].days.startswith("Thu")

    def thursday_games():
        """Opening Round games whose winner plays at a Thursday site."""
        return sum(1 for region in REGIONS for line, place in bracket[region].items()
                   if len(place) == 2 and feeds_thursday(region, line))

    def overflow(games_count):
        return TUESDAY_OVERFLOW * max(0, games_count - TUESDAY_GAMES)

    def ban_cost(region, line, place):
        site = pod_site[(region, POD[line])]
        cost = 0
        for team in place:
            if (team["team"], "regional", region) in places.banned:
                cost += BANNED
            if (team["team"], "first", site) in places.banned:
                cost += BANNED
        return cost

    # ---- Rules 7 and 8: lines 5 to 16, one line at a time ----------------
    for line in range(5, 17):
        best = None
        for order in itertools.permutations(REGIONS):
            cost = 0
            trip = []
            for region, place in zip(order, lines[line]):
                cost += ban_cost(region, line, place)
                for other_line, other_place in bracket[region].items():
                    cost += clash(line, place, other_line, other_place)[0]
                site = pod_site[(region, POD[line])]
                trip.append(round(sum(places.to_site(team["team"], site) for team in place) / len(place)))
            key = (round(cost), tuple(trip))
            if best is None or key < best[0]:
                best = (key, order)
        for region, place in zip(best[1], lines[line]):
            bracket[region][line] = place

    def audit():
        """Total cost of the whole bracket, and the problems worth reporting."""
        total = 0
        problems = []
        for region in REGIONS:
            placed = sorted(bracket[region])
            for line in placed:
                place = bracket[region][line]
                site = pod_site[(region, POD[line])]
                for team in place:
                    if (team["team"], "first", site) in places.banned or \
                            (team["team"], "regional", region) in places.banned:
                        total += BANNED
                        problems.append((line, team["team"], f"{team['team']} cannot play in {site}", True))
                for other_line in placed:
                    if other_line <= line:
                        continue
                    other_place = bracket[region][other_line]
                    cost, note, serious = clash(line, place, other_line, other_place)
                    total += cost
                    if note:
                        problems.append((other_line, other_place[0]["team"], note, serious))
        count = thursday_games()
        if count > TUESDAY_GAMES:
            total += overflow(count)
            problems.append((0, "Opening Round", f"{count} Opening Round games feed Thursday sites "
                             f"and only {TUESDAY_GAMES} can be played on Tuesday", True))
        return total, problems

    def travel():
        return sum(places.to_site(team["team"], pod_site[(region, POD[line])])
                   for region in REGIONS for line, place in bracket[region].items() for team in place)

    # ---- Rule 9, first step: re-place two lines together ------------------
    def ban_count(region, line, place):
        """As audit() counts a ban: once per team that may not play there."""
        site = pod_site[(region, POD[line])]
        return BANNED * sum(1 for team in place
                            if (team["team"], "first", site) in places.banned
                            or (team["team"], "regional", region) in places.banned)

    def line_costs(line, choices, skip):
        """For each region and each place that could go on this line there:
        its cost against the lines that are staying put, and its travel."""
        cost = [[0.0] * 4 for _ in REGIONS]
        trip = [[0.0] * 4 for _ in REGIONS]
        tuesday = [[0] * 4 for _ in REGIONS]  # 1 if this would be a game feeding a Thursday site
        for i, region in enumerate(REGIONS):
            site = pod_site[(region, POD[line])]
            for a, place in enumerate(choices):
                cost[i][a] = ban_count(region, line, place) + sum(
                    clash(line, place, other_line, other_place)[0]
                    for other_line, other_place in bracket[region].items() if other_line not in skip)
                trip[i][a] = sum(places.to_site(team["team"], site) for team in place)
                tuesday[i][a] = int(len(place) == 2 and feeds_thursday(region, line))
        return cost, trip, tuesday

    notes = []
    orders = list(itertools.permutations(range(4)))
    same = tuple(range(4))
    for _ in range(4):
        current, _problems = audit()
        if current < NOT_ALLOWED:
            break
        current_travel = travel()
        current_games = thursday_games()
        best = (current, round(current_travel, 6), None)
        for line1 in range(5, 17):
            for line2 in range(line1 + 1, 17):
                was1 = [bracket[region][line1] for region in REGIONS]
                was2 = [bracket[region][line2] for region in REGIONS]
                cost1, trip1, tue1 = line_costs(line1, was1, (line1, line2))
                cost2, trip2, tue2 = line_costs(line2, was2, (line1, line2))
                both = [[clash(line1, a, line2, b)[0] for b in was2] for a in was1]
                # What the rest of the bracket costs with these two lines taken out.
                rest = current - overflow(current_games) - sum(cost1[i][i] + cost2[i][i] + both[i][i] for i in same)
                rest_travel = current_travel - sum(trip1[i][i] + trip2[i][i] for i in same)
                rest_games = current_games - sum(tue1[i][i] + tue2[i][i] for i in same)
                for order1 in orders:
                    part1 = sum(cost1[i][order1[i]] for i in same)
                    go1 = sum(trip1[i][order1[i]] for i in same)
                    games1 = rest_games + sum(tue1[i][order1[i]] for i in same)
                    for order2 in orders:
                        cost = rest + part1 + sum(cost2[i][order2[i]] + both[order1[i]][order2[i]] for i in same)
                        cost += overflow(games1 + sum(tue2[i][order2[i]] for i in same))
                        if cost < best[0] - 1:
                            trip = round(rest_travel + go1 + sum(trip2[i][order2[i]] for i in same), 6)
                            best = (cost, trip, (line1, line2, order1, order2))
                        elif abs(cost - best[0]) <= 1 and best[2] is not None:
                            trip = round(rest_travel + go1 + sum(trip2[i][order2[i]] for i in same), 6)
                            if trip < best[1]:
                                best = (cost, trip, (line1, line2, order1, order2))
        if best[2] is None:
            break
        line1, line2, order1, order2 = best[2]
        was1 = [bracket[region][line1] for region in REGIONS]
        was2 = [bracket[region][line2] for region in REGIONS]
        for i, region in enumerate(REGIONS):
            bracket[region][line1] = was1[order1[i]]
            bracket[region][line2] = was2[order2[i]]
        notes.append(f"Lines {line1} and {line2} were re-placed together to clear a conflict.")

    cost, problems = audit()

    # ---- Rule 10: Opening Round days and buildings -----------------------
    opening = []
    for region in REGIONS:
        for line, place in bracket[region].items():
            if len(place) == 2:
                site = pod_site[(region, POD[line])]
                days = places.info[("first", site)].days
                opening.append({"region": region, "line": line, "teams": [team["team"] for team in place],
                                "feeds": site, "feeds_thursday": days.startswith("Thu")})
    thursday = [game for game in opening if game["feeds_thursday"]]
    friday = [game for game in opening if not game["feeds_thursday"]]
    if len(thursday) <= TUESDAY_GAMES:
        # Friday-feeding games fill the remaining Tuesday slots, 16 lines last.
        friday.sort(key=lambda game: (game["line"] == 16, game["line"]))
        spare = TUESDAY_GAMES - len(thursday)
        schedule = (("Tuesday", thursday + friday[:spare]), ("Wednesday", friday[spare:]))
        first, second = places.opening_sites

        def trip(game, building):
            if any((team, "opening", building) in places.banned for team in game["teams"]):
                return math.inf  # Rule 11
            there = sum(miles(places.campus[team], places.point[("opening", building)]) for team in game["teams"])
            return there + miles(places.point[("opening", building)], places.point[("first", game["feeds"])])

        for day, day_games in schedule:
            best = None
            for at_first in itertools.combinations(range(len(day_games)), len(day_games) // 2):
                total = sum(trip(game, first if i in at_first else second) for i, game in enumerate(day_games))
                if best is None or total < best[0]:
                    best = (total, at_first)
            for i, game in enumerate(day_games):
                game["day"] = day
                game["site"] = first if i in best[1] else second

    serious = sum(1 for problem in problems if problem[3])
    return {"bracket": bracket, "pod_site": pod_site, "balance": totals, "opening": opening,
            "problems": problems, "notes": notes, "serious": serious, "cost": cost}


def choose(direct, games, places, conf_count):
    """Rule 9, second step: try the bracket as seeded, then each allowed trade."""
    attempts = [("as seeded", direct, False)]
    for line in range(4, 11):
        i = 4 * line
        traded = list(direct)
        traded[i - 1], traded[i] = traded[i], traded[i - 1]
        attempts.append((f"{direct[i]['team']} moved up to the {line} line and "
                         f"{direct[i - 1]['team']} down to the {line + 1} line", traded, False))
    attempts.append(("the last Opening Round game on the 11 line traded places with the first on the 12 line",
                     direct, True))

    results = []
    for name, order, trade_games in attempts:
        result = build(order, games, trade_games, places, conf_count)
        result["trade"] = name
        changed = 0 if name == "as seeded" else 1
        # Fewest serious problems first. A clean bracket as seeded beats any trade.
        rank = (result["serious"], changed if result["serious"] == 0 else 0, round(result["cost"]))
        results.append((rank, len(results), result))
        print(f"  {name}: {result['serious']} serious problem(s), cost {round(result['cost'])}")
    return min(results, key=lambda item: (item[0], item[1]))[2]


def describe(team, extra):
    more = extra.get(team["team"], {})
    return {"name": team["team"], "conf": team["conf"], "record": f"{team['w']}-{team['l']}",
            "overall": team["overall"], "bid": team["bid"], "net": team["net"], **more}


def main():
    places = Places()
    field = pd.read_csv("field.csv").sort_values("overall")
    teams = field.to_dict("records")
    conf_count = Counter(team["conf"] for team in teams)

    missing = sorted(team["team"] for team in teams if team["team"] not in places.campus)
    if missing:
        print(f"locations.csv has no campus for: {missing}")
        return 1

    direct = [team for team in teams if pd.isna(team["game"])]
    by_game = defaultdict(list)
    for team in teams:
        if not pd.isna(team["game"]):
            by_game[int(team["game"])].append(team)
    games = [by_game[number] for number in sorted(by_game)]
    if len(direct) != 52 or len(games) != 12 or any(len(game) != 2 for game in games):
        print(f"field.csv should have 52 direct teams and 12 games of two; found {len(direct)} and {len(games)}.")
        return 1

    print("Trying each arrangement Rule 9 allows:")
    result = choose(direct, games, places, conf_count)

    # Extra details for the page, when the ranking files are present.
    extra = {}
    try:
        ranking = pd.read_csv("ranking_final.csv")
        details = pd.read_csv("teams.csv").set_index("team")
        ranking["power_rank"] = ranking["power"].rank(ascending=False, method="first").astype(int)
        ranking["resume_rank"] = ranking["resume"].rank(ascending=False, method="first").astype(int)
        for row in ranking.itertuples():
            d = details.loc[row.team]
            extra[row.team] = {
                "power": row.power_rank, "resume": row.resume_rank,
                "quad1": f"{d.q1_w}-{d.q1_l}",
                "roadNeutral": f"{d.road_w + d.neutral_w}-{d.road_l + d.neutral_l}",
            }
    except FileNotFoundError:
        pass

    regions = []
    for region in REGIONS:
        home = places.info[("regional", region)]
        pods = []
        for pod, pod_lines in POD_LINES.items():
            site = places.info[("first", result["pod_site"][(region, pod)])]
            pods.append({"seeds": pod_lines, "city": site.city, "venue": site.venue, "days": site.days})
        regions.append({
            "name": region, "city": home.city, "venue": home.venue, "days": home.days,
            "topSeedRank": result["bracket"][region][1][0]["overall"],
            "balance": result["balance"][region],
            "pods": pods,
            "teams": {str(line): [describe(team, extra) for team in result["bracket"][region][line]]
                      for line in range(1, 17)},
        })

    opening = [{"day": game.get("day", ""), "site": game.get("site", ""), "region": game["region"],
                "seed": game["line"], "teams": game["teams"], "winnerPlaysIn": game["feeds"]}
               for game in sorted(result["opening"], key=lambda g: (g.get("day", ""), g.get("site", ""), g["line"]))]

    bubble = {}
    try:
        at_large = pd.read_csv("at_large.csv")
        chosen = list(at_large[at_large["status"] == "in"]["team"])
        out = list(at_large[at_large["status"] == "out"]["team"])
        bubble = {"lastFourByes": chosen[-16:-12], "lastFourIn": chosen[-4:],
                  "firstFourOut": out[:4], "nextFourOut": out[4:8]}
    except FileNotFoundError:
        pass

    relaxed = sorted({note for _, _, note, serious in result["problems"]
                      if "second round" in note and not serious})
    output = {
        "built": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "trade": result["trade"],
        "notes": result["notes"],
        "relaxed": relaxed,
        "seriousProblems": result["serious"],
        "bids": dict(conf_count.most_common()),
        "regions": regions,
        "openingRound": opening,
        "bubble": bubble,
    }
    with open("bracket.json", "w") as handle:
        json.dump(output, handle, indent=1)

    print(f"Saved bracket.json. Arrangement used: {result['trade']}.")
    for note in result["notes"]:
        print("  " + note)
    for region in regions:
        ones = " / ".join(team["name"] for team in region["teams"]["1"])
        print(f"  {region['name']} ({region['city']}), top-four total {region['balance']}: 1 seed {ones}")
        for pod in region["pods"]:
            names = [" / ".join(team["name"] for team in region["teams"][str(seed)]) for seed in pod["seeds"]]
            print(f"    {pod['city']} {pod['days']}: " + ", ".join(f"{s} {n}" for s, n in zip(pod["seeds"], names)))
    print("  Opening Round:")
    for game in opening:
        print(f"    {game['day']} {game['site']}: {' / '.join(game['teams'])} "
              f"({game['seed']} {game['region']}, winner to {game['winnerPlaysIn']})")
    if relaxed:
        print("  Second-round meetings allowed under Rule 8: " + "; ".join(relaxed))
    if result["serious"]:
        print(f"  WARNING: {result['serious']} serious problem(s) remain:")
        for line, team, note, serious in result["problems"]:
            if serious:
                print(f"    {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())