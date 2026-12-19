"""Rule 3: one automatic bid per conference. Writes auto_bids.csv.

Until a conference tournament is decided, its bid goes to the conference's
highest team in ranking_final.csv. Once a champion is known, add a line to
champions.csv (conf,team) and that team takes the bid instead.
"""
import sys

import pandas as pd


def main():
    ranking = pd.read_csv("ranking_final.csv")
    champions = pd.read_csv("champions.csv")

    wrong = champions[~champions["team"].isin(ranking["team"]) | ~champions["conf"].isin(ranking["conf"])]
    if len(wrong):
        print(f"champions.csv has entries that match no team or conference: {wrong.values.tolist()}")
        return 1
    decided = dict(zip(champions["conf"], champions["team"]))

    rows = []
    for conf, members in ranking.groupby("conf", sort=True):
        if conf in decided:
            team = members[members["team"] == decided[conf]]
            if team.empty:
                print(f"champions.csv: {decided[conf]} is not in the {conf}.")
                return 1
            how = "champion"
        else:
            team = members.sort_values("final_rank").head(1)
            how = "highest ranked"
        rows.append(team.iloc[0][["team", "final_rank", "w", "l"]].to_dict() | {"conf": conf, "how": how})

    bids = pd.DataFrame(rows)[["conf", "team", "final_rank", "w", "l", "how"]].sort_values("final_rank")
    bids.to_csv("auto_bids.csv", index=False)
    print(f"Saved auto_bids.csv with {len(bids)} automatic bids.")
    print(bids.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
