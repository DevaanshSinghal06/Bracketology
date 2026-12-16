"""Scrape KenPom ratings and Warren Nolan team sheets to CSV.

Each file is only replaced when the new scrape is complete, so a failed or
partial run leaves the previous CSV in place.

ESPN was removed on 2026-12-14: its site answers automated requests with a
bot challenge. Strength of record, KPI and BPI now come from the team sheets.
"""
import os
import re
import sys
from datetime import datetime, timezone
from io import StringIO

from bs4 import BeautifulSoup
from curl_cffi import requests
import pandas as pd

SEASON = 2027
TIMEOUT = 30
KENPOM_URL = "https://kenpom.com"
TEAMSHEETS_URL = f"https://www.warrennolan.com/basketball/{SEASON}/net-teamsheets-plus"
NET_URL = "https://www.ncaa.com/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings"
KENPOM_MIN_ROWS = 360      # Division I has 365 teams; allow a little slack
TEAMSHEETS_MIN_ROWS = 100  # the page lists about 125 teams
NET_MIN_ROWS = 360
TORVIK_FILE = "torvik.html"  # the T-Rank page, saved from a browser on bracket days
TORVIK_MIN_ROWS = 360
TORVIK_COLUMNS = ["Rank", "Team", "Conf", "W", "L", "AdjOE", "AdjDE", "Barthag", "WAB"]

# Fixed names by position, so rank columns no longer repeat the stat's name.
KENPOM_COLUMNS = [
    "Rk", "Team", "Conf", "W-L", "NetRtg",
    "ORtg", "ORtg_Rk", "DRtg", "DRtg_Rk", "AdjT", "AdjT_Rk", "Luck", "Luck_Rk",
    "SOS_NetRtg", "SOS_NetRtg_Rk", "SOS_ORtg", "SOS_ORtg_Rk", "SOS_DRtg", "SOS_DRtg_Rk",
    "NCSOS_NetRtg", "NCSOS_NetRtg_Rk",
]
TEAMSHEET_COLUMNS = [
    "NET", "Team", "Conf", "W", "L", "NonConf_W", "NonConf_L", "Road_W", "Road_L",
    "NET_SOS", "NET_NCSOS", "KPI", "SOR", "WAB", "BPI", "POM", "TRank",
]

# Columns on the NET page that hold a win-loss record such as "10-1".
NET_RECORD_COLUMNS = [
    "Record", "Road", "Neutral", "Home", "Non-Div I",
    "Quad 1", "Quad 2", "Quad 3", "Quad 4",
]

scraped_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def describe(response):
    """Short description of a response, for error messages."""
    snippet = " ".join(response.text[:300].split())
    return f"{response.url} (status {response.status_code}, {len(response.text)} chars): {snippet}"


def fetch_tables(url):
    """Return every HTML table on the page, or raise with a description of what came back."""
    response = requests.get(url, impersonate="chrome", timeout=TIMEOUT)
    response.raise_for_status()
    try:
        return pd.read_html(StringIO(response.text))
    except ValueError:
        raise ValueError(f"no tables at {describe(response)}") from None


def split_record(df, source, win_col, loss_col):
    """Add separate win and loss columns so a spreadsheet cannot read '8-1' as a date."""
    parts = df[source].astype(str).str.extract(r"^\s*(\d+)\s*-\s*(\d+)")
    df[win_col] = parts[0]
    df[loss_col] = parts[1]


def save(df, path, min_rows):
    """Write the CSV only if enough rows are present, replacing the old file in one step."""
    if len(df) < min_rows:
        raise ValueError(f"{path}: expected at least {min_rows} rows, got {len(df)}")
    df = df.copy()
    df["scraped_at"] = scraped_at
    tmp = path + ".tmp"
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)
    print(f"Saved {path} with {len(df)} rows.")


def scrape_kenpom():
    df = fetch_tables(KENPOM_URL)[0]
    if len(df.columns) != len(KENPOM_COLUMNS):
        raise ValueError(f"KenPom layout changed: {len(df.columns)} columns")
    df.columns = KENPOM_COLUMNS
    # Drop the header rows repeated inside the table.
    df = df[df["Rk"].notna() & (df["Rk"].astype(str) != "Rk")].copy()
    # In March, KenPom appends a tournament seed to the team name ("Duke 1").
    df["Team"] = df["Team"].astype(str).str.replace(r"\s+\d+$", "", regex=True)
    split_record(df, "W-L", "W", "L")
    return df


def _lines(tag):
    """Text of a tag as a list of non-empty lines (the page separates values with <br>)."""
    return [line.strip() for line in tag.get_text("\n").split("\n") if line.strip()]


def _labelled(sheet, first_label, count):
    """Values that sit beside a label column starting with first_label, e.g. 'KPI:'."""
    for labels in sheet.find_all("div", class_=["ts-data-right", "ts-title-right"]):
        if _lines(labels)[:1] == [first_label]:
            values = labels.find_next_sibling("div")
            found = _lines(values) if values else []
            return (found + [""] * count)[:count]
    return [""] * count


def _record(text):
    match = re.match(r"^(\d+)-(\d+)$", text or "")
    return (match.group(1), match.group(2)) if match else ("", "")


def _rank(text):
    return text if re.fullmatch(r"\d+", text or "") else ""


def parse_teamsheets(html):
    """Turn the team sheets page into one row per team."""
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for sheet in soup.find_all("div", class_="ts-wrapper"):
        name_box = sheet.find("div", class_="ts-teamname")
        rank_box = sheet.find("div", class_="ts-rank")
        if name_box is None or rank_box is None:
            continue
        conf_span = name_box.find("span")
        conf = re.sub(r"\s*\(\d+-\d+\)\s*$", "", conf_span.get_text(" ", strip=True)) if conf_span else ""
        team = _lines(name_box)[0]

        records = [""] * 3
        for box in sheet.find_all("div", class_="ts-data-center"):
            lines = _lines(box)
            if lines[:1] == ["RECORD"]:
                records[0:2] = (lines[1:3] + ["", ""])[:2]
            elif lines[:1] == ["ROAD RECORD"]:
                records[2] = (lines[1:2] + [""])[0]
        (w, l), (ncw, ncl), (rw, rl) = (_record(r) for r in records)

        net_sos, net_ncsos = _labelled(sheet, "NET SOS", 2)
        kpi, sor, wab = _labelled(sheet, "KPI:", 3)
        bpi, pom, trank = _labelled(sheet, "BPI:", 3)
        rows.append([
            _rank(rank_box.get_text(strip=True)), team, conf, w, l, ncw, ncl, rw, rl,
            _rank(net_sos), _rank(net_ncsos),
            _rank(kpi), _rank(sor), _rank(wab), _rank(bpi), _rank(pom), _rank(trank),
        ])
    df = pd.DataFrame(rows, columns=TEAMSHEET_COLUMNS)
    # A sheet with no team name or no metrics means the layout changed.
    complete = df[(df["Team"] != "") & (df["KPI"] != "") & (df["SOR"] != "") & (df["BPI"] != "")]
    if len(df) and len(complete) < 0.9 * len(df):
        raise ValueError(f"team sheets layout changed: only {len(complete)} of {len(df)} sheets parsed")
    return df.drop_duplicates(subset="Team")


def scrape_teamsheets():
    response = requests.get(TEAMSHEETS_URL, timeout=TIMEOUT)
    response.raise_for_status()
    df = parse_teamsheets(response.text)
    if df.empty:
        raise ValueError(f"no team sheets at {describe(response)}")
    return df

def parse_net(html):
    """Turn the NCAA NET rankings page into one row per team, with records split into wins and losses."""
    table = pd.read_html(StringIO(html))[0]
    # The page has shown its headers in both "Quad 1" and "QUAD 1" form.
    table.columns = [str(column).strip().title() for column in table.columns]
    needed = ["Rank", "School", "Conf"] + NET_RECORD_COLUMNS
    missing = [column for column in needed if column not in table.columns]
    if missing:
        raise ValueError(f"NET layout changed: missing {missing}, found {list(table.columns)}")
    df = table[["Rank", "School", "Conf"]].copy()
    for column in NET_RECORD_COLUMNS:
        name = column.replace("-", "").replace(" ", "")  # "Quad 1" -> "Quad1"
        parts = table[column].astype(str).str.extract(r"^\s*(\d+)\s*-\s*(\d+)")
        df[name + "_W"] = parts[0]
        df[name + "_L"] = parts[1]
    return df


def scrape_net():
    response = requests.get(NET_URL, timeout=TIMEOUT)
    response.raise_for_status()
    try:
        return parse_net(response.text)
    except ValueError as error:
        raise ValueError(f"{error}; page was {describe(response)}") from None

def _cell(row, name):
    """First piece of text in the cell with this class (the value; its rank sits underneath)."""
    cell = row.find("td", class_=name)
    return next(cell.stripped_strings, "") if cell else ""


def parse_torvik(html):
    """Turn Torvik's T-Rank page into one row per team."""
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for row in soup.find_all("tr", class_="seedrow"):
        cells = row.find_all("td")
        if len(cells) < 3:
            continue
        rank = cells[0].get_text(strip=True)
        conf = cells[2].get_text(strip=True)
        w, l = _record(_cell(row, "5"))
        rows.append([
            _rank(rank), _cell(row, "teamname"), conf, w, l,
            _cell(row, "1"), _cell(row, "2"), _cell(row, "3"), _cell(row, "34"),
        ])
    df = pd.DataFrame(rows, columns=TORVIK_COLUMNS)
    if df.empty:
        raise ValueError("Torvik layout changed: no team rows found")
    # Every team needs a name, a record and the three numbers Rule 1 uses.
    numbers = df[["AdjOE", "AdjDE", "WAB"]].apply(pd.to_numeric, errors="coerce")
    complete = df[(df["Team"] != "") & (df["W"] != "") & numbers.notna().all(axis=1)]
    if len(complete) < len(df):
        raise ValueError(f"Torvik layout changed: only {len(complete)} of {len(df)} rows parsed")
    df[["AdjOE", "AdjDE", "WAB"]] = numbers  # "+2.8" -> 2.8
    return df.drop_duplicates(subset="Team")


def scrape_torvik():
    """Read the saved Torvik page from the repo. Returns None when there is nothing new."""
    if not os.path.exists(TORVIK_FILE):
        print(f"No {TORVIK_FILE} in the repo, skipped Torvik.")
        return None
    with open(TORVIK_FILE, encoding="utf-8", errors="replace") as page:
        df = parse_torvik(page.read())
    if os.path.exists("torvik.csv"):
        # Compare as text so the timestamp only moves when the numbers do.
        old = pd.read_csv("torvik.csv", dtype=str).drop(columns="scraped_at", errors="ignore")
        new = pd.read_csv(StringIO(df.to_csv(index=False)), dtype=str)
        if old.equals(new):
            print(f"{TORVIK_FILE} has not changed, kept torvik.csv.")
            return None
    return df

def main():
    failed = False
    for name, scrape, path, min_rows in (
        ("KenPom", scrape_kenpom, "kenpom.csv", KENPOM_MIN_ROWS),
        ("Team sheets", scrape_teamsheets, "teamsheets.csv", TEAMSHEETS_MIN_ROWS),
        ("NET", scrape_net, "net.csv", NET_MIN_ROWS),
        ("Torvik", scrape_torvik, "torvik.csv", TORVIK_MIN_ROWS),
    ):
        try:
            df = scrape()
            if df is not None:
                save(df, path, min_rows)
        except Exception as error:  # keep the old file and report
            failed = True
            print(f"{name} failed, kept the previous {path}: {error}", file=sys.stderr)
    # A non-zero exit marks the run as failed in GitHub. The workflow's save step
    # uses "if: always()", so any file that did scrape is still published.
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())