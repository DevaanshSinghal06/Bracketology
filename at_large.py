"""Rule 4: the 44 at-large bids. Writes at_large.csv.

The at-large bids go to the 44 highest teams in ranking_final.csv that do
not hold an automatic bid and have won at least as many Division I games as
they have lost. There is no limit on teams per conference. The next eight
eligible teams are kept in the file as "out", for the bubble.
"""
import sys

import pandas as pd

AT_LARGE_BIDS = 44
OUT_SHOWN = 8


def main():
    ranking = pd.read_csv("ranking_final.csv")
    auto = set(pd.read_csv("auto_bids.csv")["team"])

    others = ranking[~ranking["team"].isin(auto)].sort_values("final_rank")
    eligible = others[others["w"] >= others["l"]]
    if len(eligible) < AT_LARGE_BIDS:
        print(f"Only {len(eligible)} eligible teams for {AT_LARGE_BIDS} at-large bids.")
        return 1

    chosen = eligible.head(AT_LARGE_BIDS + OUT_SHOWN)[["team", "conf", "final_rank", "w", "l", "score"]].copy()
    chosen["status"] = ["in"] * AT_LARGE_BIDS + ["out"] * (len(chosen) - AT_LARGE_BIDS)
    chosen.to_csv("at_large.csv", index=False)

    last_in = chosen[chosen["status"] == "in"]["final_rank"].max()
    below_500 = others[(others["w"] < others["l"]) & (others["final_rank"] < last_in)]
    print(f"Saved at_large.csv with {AT_LARGE_BIDS} at-large bids and {len(chosen) - AT_LARGE_BIDS} teams out.")
    print("Last four in:   " + ", ".join(chosen[chosen["status"] == "in"]["team"].tail(4)))
    print("First four out: " + ", ".join(chosen[chosen["status"] == "out"]["team"].head(4)))
    print("Passed over for a losing record: " + (", ".join(below_500["team"]) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
