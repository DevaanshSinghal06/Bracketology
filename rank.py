"""Rule 1: score every team and write ranking.csv.

Score = 35% power + 45% resume + 20% NET.
  Power  = average of Torvik efficiency margin, KenPom net rating, BPI rank.
  Resume = average of Torvik wins above bubble, SOR rank, KPI rank.
Measured values are standardized across all teams (z-scores). Rank-only
inputs are standardized as ranks. A team with no team sheet has no BPI, SOR
or KPI and is scored on the measures it has.

This is the order before tiebreakers. Rule 2 is applied in a later step.
"""
import sys

import pandas as pd

POWER_WEIGHT = 0.35
RESUME_WEIGHT = 0.45
NET_WEIGHT = 0.20
RANK_MIDDLE = 183     # middle of ranks 1 to 365
RANK_SPREAD = 105.366  # standard deviation of ranks 1 to 365


def standardize(values):
    """Z-score: how many standard deviations a value sits above the average team."""
    return (values - values.mean()) / values.std(ddof=0)


def from_rank(ranks):
    """Put a rank on the same scale as a z-score. Rank 1 is best, so the sign flips."""
    return -(ranks - RANK_MIDDLE) / RANK_SPREAD


def main():
    teams = pd.read_csv("teams.csv")
    power = pd.DataFrame({
        "torvik": standardize(teams["torvik_margin"]),
        "kenpom": standardize(teams["kenpom_netrtg"]),
        "bpi": from_rank(teams["bpi"]),
    })
    resume = pd.DataFrame({
        "wab": standardize(teams["torvik_wab"]),
        "sor": from_rank(teams["sor"]),
        "kpi": from_rank(teams["kpi"]),
    })
    out = teams[["team", "conf", "w", "l", "net"]].copy()
    out["power"] = power.mean(axis=1)    # blanks are skipped, so the average
    out["resume"] = resume.mean(axis=1)  # uses only the measures a team has
    out["net_score"] = from_rank(teams["net"])
    out["score"] = (
        POWER_WEIGHT * out["power"] + RESUME_WEIGHT * out["resume"] + NET_WEIGHT * out["net_score"]
    )
    out["measures"] = power.notna().sum(axis=1) + resume.notna().sum(axis=1) + 1
    out = out.sort_values("score", ascending=False).reset_index(drop=True)
    out.insert(0, "rank", out.index + 1)
    for column in ("power", "resume", "net_score", "score"):
        out[column] = out[column].round(4)
    out.to_csv("ranking.csv", index=False)

    print(f"Saved ranking.csv with {len(out)} teams.")
    print(out.head(16)[["rank", "team", "w", "l", "power", "resume", "score"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
