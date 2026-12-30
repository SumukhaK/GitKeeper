.pragma library
// Sample data for the design pages. Use these words as they are; invent no new ones in the app's name.
// mood: working, needsYou, ready, waiting, problem or none. seal/place: the repository's letters and colour.
var SD = { seal: "SD", repo: "setu-desktop", place: 1 }
var GK = { seal: "GK", repo: "GitKeeper", place: 0 }
var SM = { seal: "SM", repo: "setu-mobile", place: 2 }

function row(repo, mood, headline, model, line, timer, button) {
    return { seal: repo.seal, place: repo.place, mood: mood, headline: headline, model: model || "",
        line: line || "", timer: timer || "", button: button || "" }
}
var build = row(SD, "working", "Building #58 · Show a pairing QR code", "deepseek-v4.1-flash", "Editing DevicesPage.tsx · 3 s ago", "6:12")
var next = row(SM, "none", "Next in the queue · setu-mobile #311", "", "Starts when you press Start builder")

var activity = [
    { time: "11:38:02", who: "GitKeeper", text: "GitHub and OpenCode are signed in.", level: "OK" },
    { time: "11:41:17", who: "CI", text: "#606: CI green", level: "" },
    { time: "11:41:20", who: "Reviewer", text: "#606: reviewing with step-5", level: "" },
    { time: "11:47:55", who: "Reviewer", text: "#606: step-5 asked for 2 changes", level: "WARN" },
    { time: "11:48:01", who: "Builder", text: "#606: fixing with deepseek-v4.1-flash", level: "" },
    { time: "11:51:06", who: "Builder", text: "#58: editing DevicesPage.tsx", level: "" }
]
var usage = {
    meters: [
        { name: "OpenCode Go, 5h", percent: 12, note: "12% used · resets 3h25m", mood: "working" },
        { name: "Week", percent: 74, note: "74% used · resets Sun 11:51", mood: "waiting" },
        { name: "Month", percent: 93, note: "93% used · resets 20 Jan", mood: "problem" }
    ],
    models: [{ name: "opencode-go/step-5", note: "2 runs · $0.22" }, { name: "opencode-go/deepseek-v4.1-flash", note: "2 runs · $0.39" }],
    note: "Counts only runs GitKeeper started. Costs are estimates; subscription plans may show $0.",
    updated: "Updated 11:51:06 · official"
}
var words = { tabs: ["Home", "Reviews", "Settings"], account: "SumukhaK", autopilot: "Autopilot", close: "Close",
    stop: "Stop", start: "Start", startBuilder: "Start builder", queue: "Queue · 7", builders: "Builders", reviewer: "Reviewer",
    activity: "Activity", diagnostics: "All diagnostics", follow: "Auto-follow on", usage: "Usage", today: "Today", week: "7 days", refresh: "Refresh" }

// The situations of Home.
var home = {
    working: { mood: "working", headline: "Working · building #58 and fixing #606", footer: "Building #58 · fixing #606 with deepseek-v4.1-flash", problems: "", prs: "2 open PRs", badge: "",
        builders: { count: "2 working", start: false, rows: [build, row(GK, "working", "Fixing #606 · 2 points from step-5", "deepseek-v4.1-flash", "Editing home.py · 6 s ago", "3:10")] },
        reviewer: { count: "", rows: [row(GK, "waiting", "Waiting for the fix to #606", "step-5", "Then CI and review round 2 of 3"), row(SM, "waiting", "Waiting for CI on #610", "", "Checks are still running")] } },
    yourTurn: { mood: "ready", headline: "Your turn · #606 is ready to merge", footer: "Your turn · #606 is ready to merge", problems: "", prs: "1 open PR", badge: "1",
        builders: { count: "", start: true, rows: [row(GK, "none", "Next in the queue · GitKeeper #498", "", "Telegram: /next uses the same picker"), row(GK, "none", "", "", "")] },
        reviewer: { count: "1 ready", rows: [row(GK, "ready", "#606 is ready to merge", "step-5", "Clearer headline on Home · approved in round 1", "", "Review and merge"), row(GK, "none", "", "", "")] } },
    stuck: { mood: "working", headline: "Working · building #58", footer: "Building #58 with deepseek-v4.1-flash", problems: "1 problem", prs: "3 open PRs", badge: "1",
        builders: { count: "1 working", start: false, rows: [build, next] },
        reviewer: { count: "1 needs you, 1 stuck", rows: [row(SM, "needsYou", "#309 is blocked", "step-5", "Open point after 3 review rounds", "", "Why?"), row(GK, "problem", "#607 may be stuck", "step-5", "No sign of life for 5 min · stops at 15 min", "7:45")] } },
    idle: { mood: "none", headline: "Idle · nothing to do", footer: "Idle · nothing to do", problems: "", prs: "no open PRs", badge: "",
        builders: { count: "", start: true, rows: [row(GK, "none", "Next in the queue · GitKeeper #498", "", "Telegram: /next uses the same picker"), row(GK, "none", "", "", "")] },
        reviewer: { count: "", rows: [row(GK, "none", "No open PRs", "", "Reviews start when CI passes"), row(GK, "none", "", "", "")] } },
    // Long words: nothing may break, overlap or lose its button.
    german: { mood: "ready", headline: "Du bist dran · #606 kann zusammengeführt werden", footer: "Du bist dran · #606 kann zusammengeführt werden", problems: "4 Probleme", prs: "3 offene PRs", badge: "12",
        builders: { count: "1 arbeitet", start: true, rows: [row(SD, "working", "Baut #58 · QR-Code zum Koppeln der Geräte anzeigen", "deepseek-v4.1-flash", "Bearbeitet DevicesPage.tsx · vor 3 s", "1:06:12"), next] },
        reviewer: { count: "1 bereit, 1 hängt", rows: [row(GK, "ready", "#606 kann zusammengeführt werden", "step-5", "Klarere Überschrift auf der Startseite", "", "Prüfen und zusammenführen"), row(GK, "problem", "#607 hängt vielleicht", "step-5", "Seit 5 min kein Lebenszeichen", "7:45")] } }
}

var reviews = [
    { group: "Needs you", items: [
        { pr: "#606 · Clearer headline on Home", line: "CI passed · approved in round 1 · 4 files, +133 −9", seal: "GK", place: 0, mood: "ready", step: "merge", button: "Review and merge" },
        { pr: "#309 · Keep the session alive in the background", line: "Blocked: it still has an open point after 3 review rounds", seal: "SM", place: 2, mood: "problem", step: "review", button: "Why?", second: "Reset" }] },
    { group: "In progress", items: [
        { pr: "#64 · Retry pairing after a dropped connection", line: "hy4 is fixing 2 review points · 6 s ago", seal: "SD", place: 1, mood: "working", step: "fix", timer: "3:10", second: "More" },
        { pr: "#66 · Settings: show the engine and state of every model in both lists", line: "GitKeeper reviews this next · round 2 of 3", seal: "SD", place: 1, mood: "waiting", step: "review", second: "More" },
        { pr: "#312 · Show the host name in the title bar", line: "Waiting for CI", seal: "SM", place: 2, mood: "waiting", step: "ci", second: "More" }] },
    { group: "Finished today", items: [
        { pr: "#604 · Pausing between two models shows the build as failed", line: "Merged 11:05", seal: "GK", place: 0, mood: "none", step: "done" }] }
]
var steps = ["Build", "CI", "Review", "Merge"]

var queue = { title: "Queue", line: "7 waiting in 3 repositories", back: "Back", refresh: "Refresh", views: ["Mixed", "By repository"], repos: ["GitKeeper", "setu-desktop", "setu-mobile"], filter: "Filter tasks", arrange: "Arrange",
    menu: ["Open on GitHub", "Copy worker prompt", "Move to top", "Move up", "Move down", "Move to bottom"],
    items: [
        { title: "Telegram: /next uses the same picker", line: "GitKeeper · #498 · opened 20 days ago", seal: "GK", place: 0, tag: "Next" },
        { title: "Queue page: list tasks from every repository and keep the order that you chose, also after a restart", line: "GitKeeper · #521 · opened 14 days ago", seal: "GK", place: 0 },
        { title: "Connected desktops", line: "setu-mobile · #306 · opened 9 days ago", seal: "SM", place: 2 },
        { title: "Host tab: explain corporate enrollment", line: "setu-mobile · #311 · opened 6 days ago", seal: "SM", place: 2 },
        { title: "Audit log: filter by device", line: "setu-desktop · #61 · opened 5 days ago", seal: "SD", place: 1 },
        { title: "Diagnostics: export a support bundle", line: "setu-desktop · #63 · opened 2 days ago", seal: "SD", place: 1, blocked: "Blocked by #61" },
        { title: "Battery-aware session timeout", line: "setu-mobile · #315 · opened yesterday", seal: "SM", place: 2, blocked: "Blocked by #311" }] }

var settings = { sections: ["Models", "Repositories", "Notifications", "General", "Diagnostics"],
    engines: { title: "Engines", line: "The coding tools on this PC. Each uses its own sign-in, and GitKeeper never stores their keys.", button: "Check again", items: [
        { name: "OpenCode", line: "Signed in to opencode-go, opencode, openai · 8 models", mood: "working", button: "Refresh models" },
        { name: "Sarvam Code", line: "Installed · 0 tested models", mood: "working", button: "Sign in" }] },
    lists: [
        { title: "Build and fix", line: "Tried from the top. The next one takes over on a limit or a timeout.", button: "Add model", models: ["hy4", "qwen3.7-plus"] },
        { title: "Review", line: "Read-only. A review model never changes code.", button: "Add model", models: ["step-5", "claude-haiku-5-5"] }],
    engine: "OpenCode", state: "Ready", remove: "Remove",
    general: [
        { name: "Language", kind: "list", value: "English" }, { name: "Motion preference", kind: "list", value: "system" },
        { name: "Tell me when a PR is ready", kind: "switch", value: true }, { name: "Updates", line: "v0.2.0 · Not checked yet.", kind: "button", value: "Check" }] }

var merge = { seal: "合", title: "Merge #606 into develop?", facts: [["Change", "Clearer headline on Home"], ["Review", "Approved in round 1"], ["CI", "2 of 2 checks passed"], ["Commit", "4be17c0, the one that was reviewed"]], cancel: "Cancel", ok: "Merge" }
