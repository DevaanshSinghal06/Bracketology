"""Rule 5: order the 76 teams and give each a seed line. Writes field.csv.

The field is the 32 automatic bids and 44 at-large bids in ranking_final.csv
order; that order is each team's overall seed, 1 to 76.

Twenty-four teams play in the Opening Round: the last 12 at-large teams and
the last 12 automatic bids. Each group is paired off in order (first with
second, third with fourth, and so on). A pair from the same conference trades
one team with the nearest game that leaves both games mixed (Rule 9).

The other 52 teams fill these places in order:
  lines 1 to 10   four teams each
  line 11         two teams, plus the first two at-large Opening Round games
  line 12         the other four at-large Opening Round games
  lines 13, 14    four teams each
  line 15         two teams, plus the first two automatic-bid Opening Round games
  line 16         the other four automatic-bid Opening Round games
"""
import sys

import pandas as pd

OPENING_ROUND_PER_GROUP = 12
# Seed line for each of the 52 teams that go straight into the bracket, in order.
DIRECT_LINES = [line for line in range(1, 11) for _ in range(4)] + [11] * 2 + [13] * 4 + [14] * 4 + [15] * 2
AT_LARGE_GAME_LINES = [11, 11, 12, 12, 12, 12]
AUTO_GAME_LINES = [15, 15, 16, 16, 16, 16]


def mixed(game):
    return game[0]["conf"] != game[1]["conf"]


def pair_up(teams):
    """Pair teams in order, then break up any same-conference game (Rule 9).

    A same-conference game trades one team with another game. The nearest
    game is tried first, the next one down before the one above, and the
    first trade that leaves both games mixed is used.
    """
    games = [[teams[i], teams[i + 1]] for i in range(0, len(teams), 2)]
    for i in range(len(games)):
        if mixed(games[i]):
            continue
        both = f"{games[i][0]['team']} and {games[i][1]['team']} are both {games[i][0]['conf']}"
        others = sorted((j for j in range(len(games)) if j != i), key=lambda j: (abs(j - i), j < i))
        # Prefer moving this game's second team; prefer taking the other game's first team.
        trades = [(j, mine, theirs) for j in others for mine in (1, 0) for theirs in (0, 1)]
        for j, mine, theirs in trades:
            games[i][mine], games[j][theirs] = games[j][theirs], games[i][mine]
            if mixed(games[i]) and mixed(games[j]):
                print(f"Re-paired: {both}. Traded with game {j + 1}.")
                break
            games[i][mine], games[j][theirs] = games[j][theirs], games[i][mine]  # undo
        else:
            raise ValueError(f"Rule 9 cannot be met: {both} and no trade separates them.")
    return games


def main():
    ranking = pd.read_csv("ranking_final.csv")
    auto = set(pd.read_csv("auto_bids.csv")["team"])
    at_large = pd.read_csv("at_large.csv")
    at_large = set(at_large[at_large["status"] == "in"]["team"])

    field = ranking[ranking["team"].isin(auto | at_large)].sort_values("final_rank")
    field = field[["team", "conf", "w", "l", "final_rank", "score", "net"]].copy()
    if len(field) != 76:
        print(f"The field has {len(field)} teams, not 76.")
        return 1
    field.insert(0, "overall", range(1, 77))
    field["bid"] = ["auto" if team in auto else "at-large" for team in field["team"]]
    teams = field.to_dict("records")

    last_at_large = [t for t in teams if t["bid"] == "at-large"][-OPENING_ROUND_PER_GROUP:]
    last_auto = [t for t in teams if t["bid"] == "auto"][-OPENING_ROUND_PER_GROUP:]
    playing = {t["team"] for t in last_at_large + last_auto}
    direct = [t for t in teams if t["team"] not in playing]

    for team, line in zip(direct, DIRECT_LINES):
        team["line"] = line
        team["game"] = ""
    number = 0
    for group, lines in ((last_at_large, AT_LARGE_GAME_LINES), (last_auto, AUTO_GAME_LINES)):
        for pair, line in zip(pair_up(group), lines):
            number += 1
            for team in pair:
                team["line"] = line
                team["game"] = number

    out = pd.DataFrame(teams)[["overall", "line", "team", "conf", "bid", "game", "w", "l", "final_rank", "score", "net"]]
    paired = out[out["game"] != ""].groupby("game")["conf"].nunique()
    if (paired < 2).any():
        print(f"Opening Round game(s) {list(paired[paired < 2].index)} are between teams from one conference.")
        return 1
    out.to_csv("field.csv", index=False)

    print(f"Saved field.csv with {len(out)} teams and {number} Opening Round games.")
    for line in range(1, 17):
        on_line = [t for t in teams if t["line"] == line]
        singles = [t["team"] for t in on_line if t["game"] == ""]
        games = {}
        for t in on_line:
            if t["game"] != "":
                games.setdefault(t["game"], []).append(t["team"])
        print(f"  {line:>2}: " + ", ".join(singles + ["/".join(pair) for pair in games.values()]))
    counts = out["conf"].value_counts()
    print("Most bids: " + ", ".join(f"{conf} {n}" for conf, n in counts.head(6).items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())