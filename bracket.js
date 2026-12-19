// The bracket file written by place.py.
const DATA_FILE = "bracket.json";

// When each Opening Round day is played.
const OPENING_DATES = { Tuesday: "March 16", Wednesday: "March 17" };

// Seed lines in the order they appear down a region: 1 v 16, 8 v 9, 5 v 12, ...
const BRACKET_ORDER = [1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15];

// Make an element with a class and, optionally, some text.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// One team row. A seed line holds one team, or two if an Opening Round
// game decides it. With no teams, it is a blank row.
function teamRow(seed, teams) {
  const row = el("div", "team");
  if (teams) {
    const names = teams.map((team) => team.name).join(" / ");
    row.append(el("span", "seed", seed), " " + names);
    // Hovering over a row shows each team's details.
    row.title = teams.map(describe).join("\n");
  } else {
    row.textContent = " ";
  }
  return row;
}

// One line of detail about a team, for the hover text.
function describe(team) {
  const parts = [
    team.name + " (" + team.conf + ") " + team.record,
    "overall " + team.overall,
    team.bid + " bid",
    "NET " + team.net,
  ];
  if (team.quad1) parts.push("Quad 1 " + team.quad1);
  if (team.roadNeutral) parts.push("road and neutral " + team.roadNeutral);
  return parts.join(" · ");
}

// One game box holding two team rows.
function game(topSeed, topTeams, bottomSeed, bottomTeams) {
  const box = el("div", "game");
  box.append(teamRow(topSeed, topTeams), teamRow(bottomSeed, bottomTeams));
  return box;
}

// A game whose rows are placeholders, such as "Midwest winner".
function placeholderGame(topText, bottomText) {
  const box = el("div", "game");
  box.append(
    el("div", "team pending", topText),
    el("div", "team pending", bottomText)
  );
  return box;
}

function buildRegion(region, side) {
  const section = el("section", "region " + side);
  section.append(
    el("h2", "", region.name),
    el("p", "site", region.city + " · " + region.venue)
  );
  const rounds = el("div", "rounds");

  // First round: eight games from the sixteen seed lines.
  const first = el("div", "round");
  for (let i = 0; i < BRACKET_ORDER.length; i += 2) {
    const a = BRACKET_ORDER[i];
    const b = BRACKET_ORDER[i + 1];
    first.append(game(a, region.teams[a], b, region.teams[b]));
  }
  rounds.append(first);

  // Later rounds: 4, 2 and 1 empty games.
  for (const count of [4, 2, 1]) {
    const round = el("div", "round");
    for (let i = 0; i < count; i++) round.append(game());
    rounds.append(round);
  }

  section.append(rounds);
  return section;
}

// The middle column: two semifinals and the championship.
function buildCenter(byRank) {
  const center = el("div", "center");
  center.append(
    el("h2", "", "Final Four"),
    el("p", "site", "Detroit · April 3 and 5"),
    el("h3", "", "Semifinal"),
    placeholderGame(byRank(1).name + " winner", byRank(4).name + " winner"),
    el("h3", "", "Championship"),
    placeholderGame("Semifinal winner", "Semifinal winner"),
    el("h3", "", "Semifinal"),
    placeholderGame(byRank(2).name + " winner", byRank(3).name + " winner")
  );
  return center;
}

// The Opening Round: twelve games, grouped by day and site.
function buildOpening(games) {
  const groups = new Map();
  for (const g of games) {
    const title = g.day + ", " + OPENING_DATES[g.day] + " · " + g.site;
    if (!groups.has(title)) groups.set(title, []);
    groups.get(title).push(g);
  }

  const nodes = [];
  for (const [title, list] of groups) {
    const group = el("div", "opening-group");
    group.append(el("h3", "", title));
    for (const g of list) {
      const box = el("div", "game");
      for (const name of g.teams) {
        const row = el("div", "team");
        row.append(el("span", "seed", g.seed), " " + name);
        box.append(row);
      }
      const note = "Winner to the " + g.region + ", plays in " + g.winnerPlaysIn;
      group.append(box, el("p", "note", note));
    }
    nodes.push(group);
  }
  return nodes;
}

// The bubble: four short lists.
function buildBubble(bubble) {
  const lists = [
    ["Last four byes", bubble.lastFourByes],
    ["Last four in", bubble.lastFourIn],
    ["First four out", bubble.firstFourOut],
    ["Next four out", bubble.nextFourOut],
  ];
  const nodes = [];
  for (const [title, teams] of lists) {
    if (!teams) continue;
    const group = el("div", "bubble-group");
    const list = el("ol");
    for (const name of teams) list.append(el("li", "", name));
    group.append(el("h3", "", title), list);
    nodes.push(group);
  }
  return nodes;
}

// What the rules did to this bracket, in plain sentences.
function buildNotes(data) {
  const lines = [];
  if (data.trade === "as seeded") {
    lines.push("Every team is on the seed line its ranking gave it.");
  } else {
    lines.push("Rule 9 trade: " + data.trade + ".");
  }
  lines.push(...data.notes);
  for (const item of data.relaxed) {
    lines.push("Allowed under Rule 8: " + item + ".");
  }
  const bids = Object.entries(data.bids).filter(([, count]) => count > 1);
  lines.push("Bids: " + bids.map(([conf, count]) => conf + " " + count).join(", ") + ".");
  return lines.map((line) => el("li", "", line));
}

// "2026-12-19 21:15 UTC" becomes "December 19, 2026".
function longDate(stamp) {
  return new Date(stamp.slice(0, 10) + "T12:00:00").toLocaleDateString("en-US", {
    month: "long", day: "numeric", year: "numeric",
  });
}

// Draw the whole bracket from one data file.
function draw(data) {
  // Regions are placed by the overall rank of their 1 seed:
  // 1st and 4th on the left, 2nd and 3rd on the right.
  const byRank = (rank) =>
    data.regions.find((region) => region.topSeedRank === rank);

  const bracket = document.getElementById("bracket");
  const left = el("div", "side left");
  const right = el("div", "side right");
  left.append(buildRegion(byRank(1), "left"), buildRegion(byRank(4), "left"));
  right.append(buildRegion(byRank(2), "right"), buildRegion(byRank(3), "right"));
  bracket.replaceChildren(left, buildCenter(byRank), right);

  document.getElementById("opening").replaceChildren(...buildOpening(data.openingRound));
  document.getElementById("bubble").replaceChildren(...buildBubble(data.bubble));
  document.getElementById("notes").replaceChildren(...buildNotes(data));
  document.getElementById("summary").textContent = "Built " + longDate(data.built);
}

fetch(DATA_FILE)
  .then((response) => {
    if (!response.ok) throw new Error("Could not load " + DATA_FILE);
    return response.json();
  })
  .then(draw)
  .catch((error) => {
    document.getElementById("bracket").textContent = error.message;
  });

// Rule 12: say plainly whether the sources agreed when this bracket was built.
function showStatus(report) {
  const status = document.getElementById("status");
  const dates = Object.entries(report.collected)
    .map(([source, stamp]) => source + " " + longDate(stamp))
    .join(", ");
  if (report.ready) {
    status.className = "ready";
    status.textContent =
      "Official bracket. Torvik, KenPom and the NET show the same record for every team. Data: " + dates + ".";
  } else {
    status.className = "not-ready";
    status.textContent =
      "Not an official bracket. The sources show different records for " + report.differing +
      " teams, so they do not reflect the same games (Rule 12). Data: " + dates + ".";
  }
}

fetch("ready.json")
  .then((response) => (response.ok ? response.json() : null))
  .then((report) => { if (report) showStatus(report); })
  .catch(() => {});