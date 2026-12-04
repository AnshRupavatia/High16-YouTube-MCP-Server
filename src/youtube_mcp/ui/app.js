"use strict";

const number = (name, label, max, value = "", required = false) => ({
  name, label, type: "number", min: 1, max, value, required,
});
const text = (name, label, placeholder, options = {}) => ({name, label, placeholder, ...options});
const select = (name, label, options) => ({name, label, options});

const videoField = text("video", "YouTube video link or ID", "https://www.youtube.com/watch?v=…", {
  required: true, wide: true, sample: "vidsrc00001",
});
const views = {
  videos: {
    title: "Discover similar videos", intro: "Start with a YouTube video and find more like it.",
    heading: "Find similar videos", button: "Find videos", tool: "find_similar_videos",
    fields: [videoField, number("max_results", "Maximum results", 50, 5, true)],
  },
  channels: {
    title: "Discover similar channels", intro: "Find channels that cover related topics.",
    heading: "Find similar channels", button: "Find channels", tool: "find_similar_channels",
    fields: [
      text("channel", "YouTube channel link, handle or ID", "@channel", {
        required: true, wide: true, sample: "@opticsacademy",
      }),
      number("max_results", "Maximum results", 50, 5, true),
    ],
  },
  details: {
    title: "Look up a video", intro: "See a video's title, channel, duration and other metadata.",
    heading: "Video lookup", button: "Get details", tool: "get_video_details", fields: [videoField],
  },
  recommendations: {
    title: "Get recommendations", intro: "Discover videos based on likes, subscriptions and playlists.",
    heading: "Recommendation filters", button: "Get recommendations", tool: "recommend_videos",
    fields: [
      text("topic", "Topic (optional)", "e.g. optics", {sample: "optics", maxLength: 100}),
      number("max_seconds", "Max video duration (seconds)", 10800),
      text("language", "Language (optional)", "e.g. en", {maxLength: 35}),
      number("count", "Maximum results", 50, 5, true),
    ],
  },
  engagement: {
    title: "Explore your engagement", intro: "Review activity from likes, subscriptions and playlist items.",
    heading: "Engagement report", button: "View activity", tool: "analyze_engagement",
    fields: [
      select("granularity", "Group activity by", [["month", "Month"], ["quarter", "Quarter"]]),
      text("period_a", "First period (optional)", "YYYY-MM", {maxLength: 7}),
      text("period_b", "Second period (optional)", "YYYY-MM", {maxLength: 7}),
    ],
  },
  playlists: {
    title: "Build a playlist", intro: "Preview a playlist with your limits, then approve it in your terminal.",
    heading: "Playlist settings", button: "Preview playlist", tool: "propose_playlist",
    fields: [
      text("topic", "Topic", "e.g. laser interferometry", {required: true, sample: "Laser interferometry", maxLength: 100}),
      text("title", "Playlist title (optional)", "Uses the topic by default", {maxLength: 100}),
      select("visibility", "Visibility", [["private", "Private"], ["unlisted", "Unlisted"], ["public", "Public"]]),
      number("max_seconds", "Max video duration (seconds)", 10800, 600, true),
      number("min_seconds", "Min video duration (seconds)", 10800),
      {...number("target_seconds", "Target total (seconds)", 10800), sample: 590},
      {...number("count", "Exact video count (optional)", 20), sample: 1},
      text("language", "Language (optional)", "e.g. en", {sample: "en", maxLength: 35}),
      text("seed_video_ids", "Seed video IDs (optional)", "Separate IDs with commas", {sample: "vidsrch0001", maxLength: 260}),
    ],
  },
  status: {
    title: "Account and quota", intro: "Check saved account access and YouTube quota tracked by this server.",
    heading: "Server status", button: "Check status", fields: [],
  },
};

const $ = (id) => document.getElementById(id);
const form = $("tool-form");
const nav = [...document.querySelectorAll("[data-view]")];
const sessions = {};
let current = "videos";
let settings;
let busy = false;

// The terminal prints a one-time link with #token=…; keep it out of the address bar and history.
const sessionToken = (() => {
  const supplied = new URLSearchParams(location.hash.slice(1)).get("token");
  if (supplied) {
    sessionStorage.setItem("high16-token", supplied);
    history.replaceState(null, "", location.pathname + location.search);
  }
  return sessionStorage.getItem("high16-token") || "";
})();
const authHeaders = {"X-Session-Token": sessionToken};

function node(tag, content, className) {
  const element = document.createElement(tag);
  if (content !== undefined) element.textContent = content;
  if (className) element.className = className;
  return element;
}

function fieldInput(field, prior) {
  const label = node("label", field.label, "field" + (field.wide ? " wide" : ""));
  const input = node(field.options ? "select" : "input");
  if (field.options) {
    for (const [value, title] of field.options) {
      const option = node("option", title);
      option.value = value;
      input.append(option);
    }
  } else {
    input.type = field.type || "text";
    input.placeholder = field.placeholder || "";
    if (field.type === "number") {
      input.min = field.min;
      input.max = field.max;
      input.step = 1;
    }
    if (field.maxLength) input.maxLength = field.maxLength;
  }
  input.name = field.name;
  input.required = Boolean(field.required);
  input.value = prior ?? (settings.demo ? field.sample : undefined) ?? field.value ?? input.value;
  label.append(input);
  return label;
}

function showView(name, focus = false) {
  const previous = sessions[current];
  if (previous) previous.fields = Object.fromEntries(new FormData(form));
  current = name;
  const session = sessions[name] ??= {};
  const view = views[name];
  for (const button of nav) {
    if (button.dataset.view === name) {
      button.setAttribute("aria-current", "page");
      $("location").textContent = button.textContent.replace(button.firstElementChild.textContent, "").trim();
    } else {
      button.removeAttribute("aria-current");
    }
  }
  $("heading").textContent = view.title;
  $("intro").textContent = view.intro;
  $("form-title").textContent = view.heading;
  $("fields").replaceChildren(...view.fields.map((field) => fieldInput(field, session.fields?.[field.name])));
  $("submit").replaceChildren(view.button, node("span", "→"));
  $("submit").lastElementChild.setAttribute("aria-hidden", "true");
  render(session);
  if (focus) $("heading").focus({preventScroll: true});
}

function duration(seconds) {
  if (!Number.isFinite(seconds)) return "";
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function metrics(entries) {
  const list = node("dl", undefined, "metrics");
  for (const [label, value] of entries) {
    const pair = node("div");
    pair.append(node("dt", label), node("dd", value ?? "Unavailable"));
    list.append(pair);
  }
  return list;
}

function safeLink(label, url) {
  if (!url || settings.demo) return node("span", label);
  const destination = new URL(url, location.origin);
  if (destination.protocol !== "https:" || destination.hostname !== "www.youtube.com") return node("span", label);
  const link = node("a", label);
  link.href = destination.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function itemRow(item, channel = false) {
  const row = node("article", undefined, "result-row");
  const icon = node("span", channel ? "▤" : "▶", "result-icon");
  icon.setAttribute("aria-hidden", "true");
  const info = node("div", undefined, "result-name");
  const label = item.youtube_metadata?.title || item.title || item.video_id || item.channel_id;
  const heading = node("h3");
  heading.append(safeLink(label, item.url));
  const note = channel
    ? [item.handle, item.shared_topics?.join(", "), item.low_confidence ? "Low confidence" : ""]
    : [item.youtube_metadata?.channel_title || item.youtube_metadata?.channel || item.channel_title,
      duration(item.duration_seconds), item.language, item.reasons?.join(" · ")];
  info.append(heading, node("p", note.filter(Boolean).join(" · ")));
  row.append(icon, info);
  if (Number.isFinite(item.score)) row.append(node("span", "Score " + item.score.toFixed(2), "score"));
  return row;
}

function panel(title, ...content) {
  const card = node("div", undefined, "result-card");
  card.append(node("h3", title), ...content);
  return card;
}

function rawDetails(value) {
  const details = node("details", undefined, "result-card");
  details.append(node("summary", "Tool response"), node("pre", JSON.stringify(value, null, 2)));
  return details;
}

function playlistPreview(data, session) {
  const card = panel(data.title, metrics([
    ["Visibility", data.visibility], ["Videos", data.videos.length],
    ["Total duration", duration(data.total_seconds)], ["Estimated insertion units", data.insertion_units],
  ]));
  if (data.failed_constraints.length) {
    const failed = node("ul");
    for (const issue of data.failed_constraints) failed.append(node("li", issue));
    card.append(node("p", "Adjust these limits and preview again.", "is-error"), failed);
  }
  const items = data.videos.map((video) => itemRow(video));
  if (data.failed_constraints.length) return [card, ...items];

  const approval = panel("Approve this playlist in your terminal",
    node("p", "Run the approval command with the database path and proposal ID below. Review the exact playlist, then type the proposal ID to confirm."),
    node("p", 'uv run python -m youtube_mcp.approval --db "DATABASE_PATH" PROPOSAL_ID'));
  const identifiers = metrics([["Database path", settings.database], ["Proposal ID", data.proposal_id]]);
  approval.append(identifiers);
  if (!settings.demo) {
    approval.append(node("p", "If prompted for write access, run the following in the same terminal with your OAuth configuration."));
    approval.append(node("code", "uv run youtube-mcp authorize-write " + data.proposal_id));
  }
  const create = node("button", settings.demo ? "Create simulated playlist" : "Create approved playlist", "primary");
  create.type = "button";
  create.disabled = Boolean(session.creation?.data);
  create.addEventListener("click", async () => {
    if (busy) return;
    setBusy(true);
    try {
      session.creation = await callTool("create_playlist", {proposal_id: data.proposal_id});
    } catch {
      session.creation = {summary: "Could not reach the local server. Check the saved outcome before continuing."};
    } finally {
      setBusy(false);
      render(session);
      $("creation-result")?.focus();
    }
  });
  approval.append(create);
  if (session.creation) {
    const outcome = session.creation;
    const result = panel(outcome.data ? "Creation result" : "Action required", node("p", outcome.summary));
    result.id = "creation-result";
    result.tabIndex = -1;
    if (outcome.error?.recovery_hint) result.append(node("p", outcome.error.recovery_hint));
    if (outcome.data) {
      result.append(metrics([
        ["State", outcome.data.state],
        ["Videos added", outcome.data.outcomes.filter((item) => item.status === "added").length],
      ]));
      if (outcome.data.url && !settings.demo) result.append(safeLink("Open playlist on YouTube", outcome.data.url));
      result.append(rawDetails(outcome));
    }
    return [card, ...items, approval, result];
  }
  return [card, ...items, approval];
}

function engagementCards(data) {
  const overview = panel("Activity collected", metrics([
    ["Likes", data.denominators.likes], ["Subscriptions", data.denominators.subscriptions],
    ["Playlist items", data.denominators.playlist_items], ["Unique videos", data.denominators.unique_videos],
  ]));
  if (data.message) overview.append(node("p", data.message));
  const {likes, subscriptions, playlist_items: playlistItems} = data.trends;
  const periods = [...new Set([...Object.keys(likes), ...Object.keys(subscriptions), ...Object.keys(playlistItems)])].sort();
  if (!periods.length) return [overview];
  const trends = panel("Activity by " + data.trends.granularity);
  const entries = node("ul");
  for (const period of periods) {
    entries.append(node("li", period + " · " + (likes[period] ?? 0) + " likes · "
      + (subscriptions[period] ?? 0) + " subscriptions · " + (playlistItems[period] ?? 0) + " playlist items"));
  }
  trends.append(entries);
  if (data.provenance.likes_date_source.includes("video_publish_date_proxy")) {
    trends.append(node("p", "Where a like date is unavailable, the trend uses the video's publish date."));
  }
  return [overview, trends];
}

function statusCards({auth, quota}) {
  const yesNo = (value) => value ? "Yes" : "No";
  const account = cardForStatus("YouTube access", auth, (data) => metrics([
    ["Saved login", settings.demo ? "Fixture account" : yesNo(data.stored_credentials)],
    ["Write access", yesNo(data.can_write)],
  ]));
  const budget = cardForStatus("Remaining quota", quota, (data) => metrics(
    typeof data.remaining === "number" ? [["Course units", data.remaining]] : [
      ["Course units", data.remaining.course_units], ["Search calls", data.remaining.searches],
      ["General units", data.remaining.general_units], ["Resets", data.resets_at],
    ],
  ));
  return [account, budget];
}

function cardForStatus(title, response, content) {
  return panel(title, response.data ? content(response.data) : node("p", response.summary, "is-error"));
}

function render(session) {
  const result = session.result;
  const target = $("result-body");
  const status = $("result-status");
  $("result-count").textContent = "";
  target.replaceChildren();
  status.classList.toggle("is-error", Boolean(result && !result.data));
  status.textContent = result?.summary || "Results will appear here.";
  if (!result) return;
  if (!result.data) {
    if (result.error?.recovery_hint) target.append(node("p", result.error.recovery_hint, "result-status"));
    return;
  }
  const data = result.data;
  if (current === "playlists") {
    target.append(...playlistPreview(data, session));
  } else if (current === "engagement") {
    target.append(...engagementCards(data));
  } else if (current === "status") {
    target.append(...statusCards(data));
  } else if (current === "details") {
    const metadata = data.youtube_metadata;
    target.append(itemRow(data), panel("Video metadata",
      metrics([["Category", data.category], ["Language", data.language], ["Published", data.published_at?.slice(0, 10)]]),
      node("p", metadata.description || "No description available."),
    ));
  } else {
    const rows = data.results ?? data.recommendations;
    $("result-count").textContent = rows.length + (rows.length === 1 ? " result" : " results");
    if (data.notice) status.textContent = data.notice;
    if (data.low_confidence) status.textContent = "The source channel has limited upload data. Treat these scores as low confidence.";
    if (rows.length) target.append(...rows.map((row) => itemRow(row, current === "channels")));
    else target.append(node("p", "No matching items were found.", "result-status"));
  }
  target.append(rawDetails(result));
}

async function callTool(tool, args = {}) {
  const response = await fetch("/api/tool", {
    method: "POST",
    headers: {"Content-Type": "application/json", ...authHeaders},
    body: JSON.stringify({tool, arguments: args}),
  });
  return response.json();
}

function argumentsFromForm(fields) {
  const data = new FormData(form);
  const args = {};
  for (const field of fields) {
    const value = data.get(field.name).trim();
    if (!value) continue;
    if (field.type === "number") args[field.name] = Number(value);
    else if (field.name === "seed_video_ids") args[field.name] = value.split(/[\s,]+/).filter(Boolean);
    else args[field.name] = value;
  }
  return args;
}

function setBusy(value) {
  busy = value;
  for (const button of [...nav, $("submit"), ...$("result-body").querySelectorAll("button")]) {
    button.disabled = value;
  }
  $("result-body").setAttribute("aria-busy", String(value));
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy || !settings) return;
  const view = views[current];
  const session = sessions[current];
  const args = argumentsFromForm(view.fields);
  if (current === "engagement" && Boolean(args.period_a) !== Boolean(args.period_b)) {
    $("result-count").textContent = "";
    $("result-body").replaceChildren();
    session.result = {summary: "Enter both periods to compare them, or leave both blank."};
    render(session);
    return;
  }
  setBusy(true);
  $("result-body").replaceChildren();
  $("result-count").textContent = "";
  $("result-status").classList.remove("is-error");
  $("result-status").textContent = "Working…";
  session.creation = undefined;
  try {
    if (current === "status") {
      const [auth, quota] = await Promise.all([callTool("auth_status"), callTool("quota_status")]);
      session.result = {summary: "Account and quota status", data: {auth, quota}};
    } else {
      session.result = await callTool(view.tool, args);
    }
  } catch {
    session.result = {summary: "Could not reach the local server. Check the terminal and try again."};
  } finally {
    setBusy(false);
    render(session);
  }
});

for (const button of nav) {
  button.disabled = true;
  button.addEventListener("click", () => showView(button.dataset.view, true));
}

async function start() {
  try {
    const response = await fetch("/api/settings", {headers: authHeaders});
    if (response.status === 401) {
      $("mode").textContent = "Locked";
      $("result-status").textContent = "Open the UI from the link printed in the terminal.";
      return;
    }
    if (!response.ok) throw new Error("Settings unavailable");
    settings = await response.json();
  } catch {
    $("mode").textContent = "Disconnected";
    $("result-status").textContent = "Could not reach the local server. Check the terminal and reload.";
    return;
  }
  $("mode").textContent = settings.demo ? "Offline demo" : "YouTube account";
  $("notice").hidden = !settings.demo;
  $("notice").textContent = "This demo uses sample data. Playlist creation is simulated.";
  showView("videos");
  setBusy(false);
  if (settings.demo) form.requestSubmit();
}

start();
