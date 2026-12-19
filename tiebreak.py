"""Rule 2: apply tiebreakers to ranking.csv and write ranking_final.csv.

Two teams next to each other in the ranking are tied when their scores are
within 0.03. Going down the list once from the top, the lower team of a tied
pair moves up one place if it wins the first tiebreaker that separates them:
  1. head-to-head result (any site)
  2. more Quad 1 wins
  3. fewer Quad 3 and Quad 4 losses
  4. better road and neutral winning percentage
  5. otherwise the higher score keeps its place
Only neighbours are compared. A team that is passed can be passed again by
the next team down; a team moving up passes only the one team above it.

Head-to-head results come from head_to_head.csv, which is kept by hand.
"""
import sys

import pandas as pd

MARGIN = 0.03


def head_to_head(games, lower, upper):
    """Wins by the lower team over the upper team, minus the reverse."""
    return games.count((lower, upper)) - games.count((upper, lower))


def road_neutral(team):
    wins = team["road_w"] + team["neutral_w"]
    played = wins + team["road_l"] + team["neutral_l"]
    return wins / played if played else 0.0


def lower_wins(games, lower, upper):
    """The tiebreaker that lets the lower team pass the upper one, or None."""
    result = head_to_head(games, lower["team"], upper["team"])
    if result:
        return "head-to-head" if result > 0 else None
    if lower["q1_w"] != upper["q1_w"]:
        return "more Quad 1 wins" if lower["q1_w"] > upper["q1_w"] else None
    low_bad = lower["q3_l"] + lower["q4_l"]
    up_bad = upper["q3_l"] + upper["q4_l"]
    if low_bad != up_bad:
        return "fewer Quad 3 and 4 losses" if low_bad < up_bad else None
    if abs(road_neutral(lower) - road_neutral(upper)) > 1e-9:
        return "better road and neutral record" if road_neutral(lower) > road_neutral(upper) else None
    return None


def main():
    ranking = pd.read_csv("ranking.csv")
    details = pd.read_csv("teams.csv")[
        ["team", "q1_w", "q1_l", "q3_l", "q4_l", "road_w", "road_l", "neutral_w", "neutral_l"]
    ]
    order = ranking.merge(details, on="team").to_dict("records")

    results = pd.read_csv("head_to_head.csv")
    known = set(ranking["team"])
    unknown = sorted((set(results["winner"]) | set(results["loser"])) - known)
    if unknown:
        print(f"head_to_head.csv has names that are not teams: {unknown}")
        return 1
    games = list(zip(results["winner"], results["loser"]))

    moves = []
    for i in range(len(order) - 1):
        upper, lower = order[i], order[i + 1]
        gap = round(upper["score"] - lower["score"], 4)
        if gap > MARGIN:
            continue
        reason = lower_wins(games, lower, upper)
        if reason:
            order[i], order[i + 1] = lower, upper
            moves.append((i + 1, lower["team"], upper["team"], reason, gap))

    final = pd.DataFrame(order)
    final.insert(0, "final_rank", range(1, len(final) + 1))
    final = final.rename(columns={"rank": "score_rank"})
    final.to_csv("ranking_final.csv", index=False)

    print(f"Saved ranking_final.csv with {len(final)} teams. {len(moves)} tiebreaker move(s).")
    shown = [move for move in moves if move[0] <= 80]
    print(f"Moves in the top 80: {len(shown)}")
    for place, up, down, reason, gap in shown:
        print(f"  {place}. {up} passes {down}: {reason} (gap {gap})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
