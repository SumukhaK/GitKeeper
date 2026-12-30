"""Runtime translations for the GitKeeper interface.

QML binds to ``i18n.strings`` and ``i18n.language``, and the choice is kept in the
store's settings table so the next start opens in the same language.
"""

from PySide6.QtCore import Property, QObject, Signal, Slot

ENGLISH = "en"
LANGUAGE_SETTING = "language"

LANGUAGES = (
    (ENGLISH, "English"),
    ("es", "Español"),
    ("fr", "Français"),
    ("de", "Deutsch"),
    ("zh", "简体中文"),
)

_ENGLISH = {
    "app.tagline": "Your local PR companion",
    "home.hint": "Click the fox to open the panel",
    "home.start": "Start",
    "home.stop": "Stop",
    "home.builder": "Builder",
    "home.reviewer": "Reviewer",
    "home.stopping.fix": "Stopping… ending the {model} fix of #{n}",
    "home.stopping.review": "Stopping… ending the {model} review of #{n}",
    "home.stopping.build": "Stopping… ending the {model} build of #{n}",
    "home.nothingRuns": "Stopped. Nothing is running.",
    "headline.off": "Autopilot off",
    "headline.turn": "Your turn",
    "headline.working": "Working",
    "headline.waiting": "Waiting",
    "headline.review": "reviewing #{n}",
    "headline.fix": "fixing #{n}",
    "headline.build": "building #{n}",
    "headline.ci": "CI on #{n}",
    "headline.pickModels": "pick models in Settings",
    "headline.buildFailed": "Stopped · the build of #{n} failed",
    "headline.offline": "GitHub can't be reached",
    "headline.idle": "Idle · nothing to do",
    "headline.checking": "Authenticating · Checking",
    "headline.signIn": "Auth needed · Sign in",
    "headline.error": "Error",
    "headline.stopped": "Autopilot stopped",
    "footer.build": "Building #{n} with {model}",
    "footer.review": "Reviewing #{n} with {model}",
    "footer.fix": "Fixing #{n} with {model}",
    "footer.fix_ci": "Fixing CI on #{n} with {model}",
    "nextTask.stopped": "Stopped by you",
    "home.autoFollowOn": "Auto-follow on",
    "home.autoFollowOff": "Auto-follow off",
    "home.signInCommands": "Sign-in commands",
    "home.openTerminal": "Open terminal",
    "home.thirdRetry": "Third retry (runs locally)",
    "home.runRetry": "Run retry",
    "home.activity": "Activity",
    "home.noActivity": "Nothing has happened yet.",
    "home.openQueue": "Open the queue",
    "quota.header": "OpenCode Go plan · live",
    "usage.header": "Usage",
    "usage.none": "No model has run in this time.",
    "usage.today": "Today",
    "usage.week": "7 days",
    "usage.runs": "{runs} runs",
    "usage.runsOne": "1 run",
    "usage.limited": "{limited} limited",
    "usage.tokens": "{tokens} tokens",
    "usage.cached": "Cached: {read} read, {write} written",
    "usage.costUnknown": "n/a",
    "usage.resting": "resting until {time}",
    "usage.note": (
        "Counts only runs GitKeeper started. Costs are estimates; subscription plans may show $0."
    ),
    "quota.plan5h": "5h",
    "quota.planWeek": "week",
    "quota.planMonth": "month",
    "quota.percent": "{percent}% used",
    "quota.reset": "resets {time}",
    "quota.resetUnknown": "reset unknown",
    "quota.limitUnknown": "limit unknown",
    "quota.updated": "Updated {time}",
    "quota.refresh": "Refresh",
    "quota.stale": "Showing the last reading; live data is unavailable.",
    "quota.error.missingKey": "Add an OpenCode Go key in Settings to see live usage.",
    "quota.error.unauthorized": "OpenCode Go rejected the key. Update it in Settings.",
    "quota.error.unreachable": "OpenCode Go usage is unavailable. Try Refresh.",
    "quota.source.official": "official",
    "quota.source.server": "server",
    "reviews.unavailable": "reviews unavailable",
    "reviews.none": "no reviews waiting",
    "reviews.offline": "offline",
    "reviews.one": "{n} review waiting",
    "reviews.many": "{n} reviews waiting",
    "nav.home": "Home",
    "nav.reviews": "Reviews",
    "nav.settings": "Settings",
    "panel.close": "Close",
    "queue.empty": "no open PRs",
    "queue.one": "1 open PR",
    "queue.many": "{n} open PRs",
    "details.severity.build": "Build stopped",
    "details.severity.review": "Review blocked",
    "details.severity.fix": "Fix blocked",
    "details.severity.app": "GitKeeper stopped",
    "details.severity.warning": "Warning",
    "details.severity.info": "Note",
    "details.one": "1 problem",
    "details.many": "{n} problems",
    "details.happened": "What happened",
    "details.next": "What you can do",
    "details.seen": "seen {n} times",
    "details.solve": "Mark as solved",
    "details.start": "Start again",
    "details.signIn": "Sign in",
    "details.models": "Open model settings",
    "details.logs": "Open logs",
    "details.openPr": "Open PR",
    "runs.title": "Model runs",
    "runs.hint": "Click a run for its reply and log",
    "runs.empty": "No model runs kept yet.",
    "runs.copy": "Copy",
    "runs.time": "Time",
    "runs.kind": "Kind",
    "runs.task": "Task",
    "runs.model": "Model",
    "runs.result": "Result",
    "runs.tokens": "Tokens",
    "runs.cost": "Cost",
    "runs.kind.build": "build",
    "runs.kind.review": "review",
    "runs.kind.fix": "fix",
    "runs.result.ok": "done",
    "runs.result.limit": "limit reached",
    "runs.result.not_found": "model not found",
    "runs.result.timeout": "timed out",
    "runs.result.failed": "failed",
    "runs.result.stopped": "stopped",
    "diagnostics.back": "Back",
    "diagnostics.title": "Diagnostics",
    "diagnostics.folder": "Open log folder",
    "diagnostics.export": "Export",
    "settings.diagnostics.keep": "Keep model replies and logs",
    "settings.diagnostics.keepHint": "Only on this PC. Keys and tokens are removed first.",
    "settings.diagnostics.keepFor": "Keep for",
    "settings.diagnostics.days": "{n} days",
    "settings.diagnostics.used": "Using {n} of 200 MB",
    "settings.diagnostics.folder": "Open folder",
    "settings.diagnostics.clear": "Clear",
    "settings.diagnostics.clearTitle": "Clear diagnostics?",
    "settings.diagnostics.clearWarning": (
        "This deletes the saved model runs and the logs, and marks every problem as solved."
    ),
    "settings.diagnostics.cleared": "Cleared.",
    "settings.diagnostics.exported": "Exported.",
    "settings.diagnostics.failed": "That didn't work: {error}",
    "settings.diagnostics.exportTitle": "Export diagnostics",
    "settings.diagnostics.exportHint": (
        "One zip file with the logs, the problems and facts about the model runs. Nothing is sent."
    ),
    "settings.diagnostics.exportReplies": "Include model replies",
    "settings.diagnostics.saveAs": "Save as",
    "diagnostics.problems": "Problems",
    "diagnostics.open": "Open {n}",
    "diagnostics.solved": "Solved",
    "diagnostics.empty": "No problems. GitKeeper will list them here if something fails.",
    "diagnostics.all": "All diagnostics",
    "runs.notKept": "Not kept",
    "runs.unknown": "n/a",
    "details.show": "Details",
    "details.about": "Details: {what}",
    "details.tab.error": "Error",
    "details.tab.output": "Model output",
    "details.tab.log": "Log",
    "details.copy": "Copy report",
    "details.notKept": "The model's output was not kept.",
    "details.noLog": "The log has no lines from around this time.",
    "settings.repositories": "Repositories",
    "settings.models": "Models",
    "settings.notifications": "Notifications",
    "settings.general": "General",
    "settings.notifyWindows": "Windows notifications",
    "settings.notifyWindowsHint": "A PR is ready or blocked, or the builder stopped",
    "settings.notifyLimits": "Tell me when every model hits its limit",
    "settings.repositoriesNote": "All configured repositories are watched.",
    "settings.ownerHint": (
        "The PR author GitKeeper watches. Settings follows the signed-in GitHub "
        "account, not the repository owner."
    ),
    "settings.ownerFollowed": ("Watching PRs by @{account}, the signed-in GitHub account."),
    "settings.sha256Note": (
        "SHA-256 repositories: required checks need actions/checkout v6.0.3 or later; "
        "older versions cannot fetch 64-hex commits."
    ),
    "settings.remove": "Remove",
    "settings.repositoryPlaceholder": "owner/repo or https://github.com/owner/repo",
    "settings.checksPlaceholder": "build, test",
    "settings.addRepository": "Add repository",
    "settings.edit": "Edit",
    "settings.editNamed": "Edit {name}",
    "settings.checksNone": "No required checks, your choice",
    "settings.checksOne": "1 required check",
    "settings.checksMany": "{n} required checks",
    "settings.postsReview": "posts its review status",
    "settings.github": "GitHub: ",
    "settings.opencode": "OpenCode: ",
    "settings.goHeading": "OpenCode Go plan on Home",
    "settings.goKey": "OpenCode Go API key",
    "settings.goKeySaved": "Key saved in Windows Credential Manager.",
    "settings.goKeyReplace": "Replace key",
    "settings.goKeyCleared": "Key cleared.",
    "settings.goKeySaveFailed": "Couldn't save the key to Windows Credential Manager.",
    "settings.goKeyClearFailed": "Couldn't remove the key from Windows Credential Manager.",
    "settings.goKeyMissing": "No key",
    "settings.goKeySaveAccessible": "Save the OpenCode Go API key",
    "settings.goKeyClearAccessible": "Clear the OpenCode Go API key",
    "settings.checkAgain": "Check again",
    "home.enginesReady": "GitHub and your engines are ready: {engines}.",
    "home.engineNoModels": "No models. Sign in with: {command}",
    "settings.addModel.test": "Test",
    "settings.addModel.name": "Model name",
    "settings.addModel.replies": "Replies",
    "settings.addModel.reviewWrite": "Review mode refused a write",
    "settings.addModel.testedWith": "Tested with {label} {version}",
    "settings.addModel.reviewOnly": (
        "{label} can only review for now, so it can't go into Build and fix."
    ),
    "settings.addModel.add": "Add to {list}",
    "settings.addModel.choose": "Choose a model",
    "settings.addModel.testing": "Testing…",
    "settings.addModel.instead": "Use it for Review",
    "settings.addModel.reviewTag": "Review only",
    "settings.addModel.testHint": "Type {label}'s name for the model, then test it once.",
    "settings.addModel.empty": "OpenCode has no models yet. Sign in, then Refresh models.",
    "settings.engines": "Engines",
    "settings.enginesHint": (
        "The coding tools on this PC. Each uses its own sign-in, and GitKeeper never "
        "stores their keys."
    ),
    "settings.engineMissing": "Not installed",
    "settings.engineUpdate": "Needs update",
    "settings.engineRepair": "Requires repair",
    "settings.engineSignedIn": "Signed in to {providers} · {n} models",
    "settings.engineModels": "Installed · {n} models",
    "settings.engineTestedOne": "Installed · 1 tested model",
    "settings.engineTestedMany": "Installed · {n} tested models",
    "settings.engineHowInstall": "How to install",
    "settings.engineHowUpdate": "How to update",
    "settings.engineHowRepair": "How to repair",
    "settings.signIn": "Sign in",
    "settings.signOut": "Sign out",
    "settings.signOutTitle": "Sign out of GitHub CLI",
    "settings.signOutWarning": (
        "Sign out of the GitHub CLI? Other local tools will also lose access."
    ),
    "settings.configOwner": "Watching PRs by @{owner}",
    "settings.motion": "Motion preference",
    "settings.motionSystem": "system",
    "settings.motionReduced": "reduced",
    "settings.motionDisabled": "disabled",
    "settings.updates": "Updates",
    "settings.check": "Check",
    "settings.signedInAs": "Signed in as {account}",
    "settings.checkForUpdates": "Check for updates",
    "settings.updateNow": "Update now",
    "settings.openRelease": "Open release page",
    "settings.autopilot": "Autopilot",
    "settings.catalogHint": ("  Run `opencode auth login` for any provider, then Refresh models."),
    "settings.reviewModels": "Review",
    "settings.reviewModelsHint": "Read-only. A review model never changes code.",
    "settings.modelReady": "Ready",
    "settings.modelBack": "Back {time}",
    "settings.noReviewModels": "None of your review models are available. Pick models below.",
    "settings.noWorkerModels": "None of your worker models are available. Pick models below.",
    "settings.skippedModels": "Skipped, not available: {models}",
    "settings.notInPlan": "not in your model list",
    "settings.moveUpNamed": "Move {name} up",
    "settings.moveDownNamed": "Move {name} down",
    "settings.removeNamed": "Remove {name}",
    "settings.addModel": "Add model",
    "settings.fixModels": "Build and fix",
    "settings.fixModelsHint": (
        "Tried from the top. The next one takes over on a limit or a timeout."
    ),
    "settings.refresh": "Refresh models",
    "settings.save": "Save",
    "settings.unsavedOne": "1 change not saved",
    "settings.unsavedMany": "{n} changes not saved",
    "settings.reset": "Reset to config file",
    "reviews.autopilotState": "Autopilot: {state}",
    "reviews.building": "building #{n}",
    "reviews.stateOn": "on",
    "reviews.statePaused": "paused",
    "reviews.resting": "Resting: {models}",
    "reviews.sessionUnavailable": "Reviews are unavailable in this application session.",
    "reviews.empty": "No reviews waiting.",
    "reviews.copied": "Copied",
    "reviews.focus": "focus",
    "reviews.chip.fixing": "Fixing",
    "reviews.chip.reviewing": "Reviewing",
    "reviews.chip.ciRunning": "CI running",
    "reviews.chip.upNext": "Up next",
    "reviews.action.byHand": "Do it by hand",
    "reviews.byHandWarning": "GitKeeper may start on this at any moment.",
    "reviews.less": "Less",
    "reviews.owner.accessible": "PR {pr}, {chip}, {line}",
    "reviews.owner.minute": "{n} minute",
    "reviews.owner.minutes": "{n} minutes",
    "onItsWay.title": "On its way",
    "onItsWay.line": "{model} is building this one. Its PR appears here when it is done.",
    "onItsWay.build": "Build",
    "onItsWay.review": "Review",
    "reviews.step.fix": "Fix",
    "onItsWay.accessible": "On its way, {repo} issue {n}, {title}, building with {model}, {time}",
    "reviews.owner.runningFix": "{model} is fixing this now · {time}",
    "reviews.owner.runningReview": "{model} is reviewing this now · {time}",
    "reviews.owner.stopped": "GitKeeper is stopped. Start it on Home, or do this by hand.",
    "reviews.owner.restingReview": "Every review model is resting until {time}. "
    "Wait, or do this by hand.",
    "reviews.owner.restingFix": "Every build model is resting until {time}. "
    "Wait, or do this by hand.",
    "reviews.owner.waitingCi": "Waiting for CI",
    "reviews.owner.nextReview": "GitKeeper reviews this next · round {n} of {max}",
    "reviews.owner.noBuildModel": "This waits for a build model. "
    "Set one up in Settings, or fix it by hand.",
    "reviews.owner.nextFix": "GitKeeper fixes this next · {points}",
    "reviews.owner.nextCiFix": "GitKeeper fixes the failing checks next · attempt {n} of {max}",
    "reviews.verdictPlaceholder": "Paste the reviewer's reply — the VERDICT: line is read",
    "reviews.workerPrompt": "Worker prompt",
    "fox.open": "Open the GitKeeper panel",
    "app.switchAccount": "Switch account",
    "home.activityLog": "Activity log",
    "reviews.waiting": "Review waiting",
    "reviews.forPr": "{label} for PR #{n}",
    "reviews.headAccessible": "Current head {sha}",
    "reviews.verdict": "Review verdict",
    "reviews.promptExpand": "Expand worker prompt",
    "reviews.promptCollapse": "Collapse worker prompt",
    "reviews.action.packet": "Copy review packet",
    "reviews.action.verdict": "Record verdict",
    "reviews.action.ciPrompt": "Copy CI-fix prompt",
    "reviews.action.workerPrompt": "Copy worker prompt",
    "reviews.action.merge": "Merge",
    "reviews.action.merging": "Merging…",
    "reviews.action.reset": "Reset",
    "reviews.action.reReview": "Re-review",
    "merge.title": "Merge #{n} into {base}?",
    "merge.titleOnly": "Merge #{n}?",
    "merge.change": "Change",
    "merge.review": "Review",
    "merge.ci": "CI",
    "merge.commit": "Commit",
    "merge.approvedBy": "Approved by {model} in round {n}",
    "merge.approved": "Approved in round {n}",
    "merge.checks": "{passed} of {total} checks passed",
    "merge.checksOne": "1 check passed",
    "merge.checksPartial": "{passed} of {total} passed",
    "merge.checksMissing": "{checks} never ran",
    "merge.checksFailed": "{checks} failed",
    "merge.checksUnavailable": "GitHub can't be reached",
    "merge.checking": "Checking…",
    "merge.reviewedCommit": "{sha}, the one that was reviewed",
    "reviews.cancel": "Cancel",
    "state.signedIn": "signed in",
    "state.signedOut": "not signed in",
    "state.unknown": "unknown",
    "phase.ci_pending": "CI running",
    "phase.ci_failed": "CI failed",
    "phase.review_needed": "review needed",
    "phase.awaiting_verdict": "awaiting verdict",
    "phase.changes_requested": "changes requested",
    "phase.ready_to_merge": "ready to merge",
    "phase.blocked": "blocked",
    "phase.done": "done",
    "blocked.ci_attempts_exhausted": (
        "CI still fails after 3 fix attempts. Push a fix yourself, or press Reset for 3 more."
    ),
    "blocked.review_rounds_exhausted": (
        "The review still asks for changes after 3 rounds. Press Reset for 3 more."
    ),
    "blocked.ci_infrastructure": (
        "CI stopped before it could test the code. Re-run the failed jobs on GitHub."
    ),
    "blocked.sha256_checkout": (
        "CI cannot check out this SHA-256 repository. Use actions/checkout v6.0.3 or later."
    ),
    "blocked.checks_missing": (
        "These required checks never ran: {checks}. Compare their names in Settings with the "
        "workflow on GitHub."
    ),
    "blocked.worker_no_progress": (
        "The worker tried twice and pushed no fix. Push one yourself, or press Reset to try again."
    ),
    "blocked.size_cap": (
        "The fix needs about {size} lines; the limit is {limit}. Split the work into a second "
        "issue, or push a smaller fix yourself."
    ),
    "blocked.review_failing": (
        "The automatic review failed 3 times. Check the review models in Settings, then press "
        "Reset."
    ),
    "blocked.review_unreadable": (
        "The automatic review gave no clear verdict. Press Reset to review again."
    ),
    "blocked.asks_missing": (
        "The reviewer didn't say whether these earlier asks are done: {asks}. Press Reset to "
        "review again."
    ),
    "blocked.asks_invalid": (
        "The follow-up's ASKS list was invalid: {asks}. Press Reset to review again."
    ),
    "autopilot.off": "autopilot off",
    "autopilot.paused": "autopilot paused",
    "autopilot.stopped": "autopilot stopped",
    "autopilot.starting": "autopilot starting",
    "autopilot.idle": "idle: nothing to do",
    "update.unavailable": "Update check unavailable in this build.",
    "update.notChecked": "Not checked yet.",
    "update.checking": "Checking for updates…",
    "update.updating": "Updating…",
    "update.dirty": "Local changes — update manually.",
    "update.noUpstream": "This checkout has no upstream branch.",
    "update.noRelease": "No release published yet.",
    "update.releaseAvailable": "{tag} is available.",
    "update.packagedCurrent": "Up to date.",
    "update.current": "Up to date with {upstream}.",
    "update.behindOne": "1 commit behind {upstream}. Update, then restart.",
    "update.behindMany": "{n} commits behind {upstream}. Update, then restart.",
    "update.ahead": "Local build is ahead of {upstream}.",
    "update.checkFailed": "Could not check for updates: {error}",
    "update.updateFailed": "Could not update: {error}",
    "update.updated": "Updated to {sha} — restart GitKeeper.",
    "update.updatedReinstall": (
        "Updated to {sha}. Dependencies changed: "
        "run pip install -e again (README → Development), then restart GitKeeper."
    ),
    "update.download": ("Download the release from GitHub; this build cannot update itself."),
    "settings.language": "Language",
    "setup.title": "Set up GitKeeper",
    "setup.hint": "First run: enter your GitHub owner, one repository and its required checks.",
    "setup.owner": "Owner",
    "setup.repository": "Repository URL",
    "setup.checks": 'Required checks (comma separated, "a, b" for a name with a comma)',
    "setup.noChecks": "No required checks (this repository has no CI)",
    "setup.checksRequired": ("Enter at least one required check, or tick “No required checks”."),
    "setup.checksUnclosedQuote": "A required check starts with a quote that is not closed.",
    "setup.save": "Save and restart",
    "setup.saveAccessible": "Save the first configuration",
    "setup.saved": "Saved. Restart GitKeeper to use the new configuration.",
    "config.enterRepository": "Enter a repository such as owner/repo or a GitHub URL.",
    "config.enterOwnerRepo": "Enter owner/repo.",
    "config.invalidRepository": "{repository} is not a valid GitHub owner/repository.",
    "config.githubUrlsOnly": "Only github.com repository or pull request URLs are accepted.",
    "config.urlNeedsRepository": "The URL must name a repository: https://github.com/owner/repo",
    "config.urlKinds": "Only repository, tree or pull request URLs are accepted.",
    "config.prNumber": "The pull request number is missing or invalid.",
    "config.checksPerRepository": (
        "required_checks must contain non-empty names for every repository."
    ),
    "config.checksUnwatched": (
        "required_checks names {repository}, which is not watched. In config.toml, add it "
        "to repositories or delete its line under [required_checks]."
    ),
    "config.checksMissing": (
        "required_checks has no line for {repository}, so its checks are missing. In "
        "config.toml, add one under [required_checks]; [] means no checks."
    ),
    "config.ownerLogin": "owner must be a valid GitHub login.",
    "config.models": "{field} must be non-empty unique provider/model strings.",
    "tray.show": "Show GitKeeper",
    "tray.quit": "Quit GitKeeper",
    "start.noAnswer": "GitKeeper is already running but doesn't answer. Try again in a moment.",
    "start.failed": (
        "GitKeeper could not start.\n\n{reason}\n\nFile: {file}\n\n"
        "Fix or restore this file, then start GitKeeper again."
    ),
    "notify.approvedBy": "CI passed and {model} approved it.",
    "notify.approved": "CI passed and the review approved it.",
    "notify.reviewLimit": "Every review model is at its limit",
    "notify.buildLimit": "Every build model is at its limit",
    "notify.limitUntil": "GitKeeper carries on at {time}.",
    "nextTask.start": "Start builder",
    "nextTask.paused": "Autopilot is off. Turn it on to build.",
    "nextTask.signingIn": "Waiting for sign-in",
    "nextTask.signIn": "Sign in to build",
    "nextTask.noPrompt": "No worker prompt available.",
    "build.title": "Build {repository} #{n}?",
    "build.task": "Task",
    "build.model": "Model",
    "build.then": "{first}, then {second}",
    "build.branch": "Branch",
    "build.result": "Result",
    "build.onePr": "One PR. It never merges by itself.",
    "nextTask.busy": "Builder is running.",
    "builder.stuck": "#{n} may be stuck",
    "builder.stuckLine": "No sign of life for 5 min · stops at {timeout} min",
    "builder.building": "Building #{n} · {title}",
    "queuePage.title": "Queue",
    "queuePage.back": "Back",
    "queuePage.mixed": "Mixed",
    "queuePage.grouped": "By repository",
    "queuePage.loading": "Loading",
    "queuePage.waiting": "{n} waiting",
    "queuePage.waitingIn": "{n} waiting in {repositories} repositories",
    "queuePage.next": "Next",
    "queuePage.ready": "ready",
    "queuePage.new": "New",
    "queuePage.stale": "Not refreshed",
    "queuePage.blockedBy": "Blocked by {n}",
    "queuePage.row": "{position} of {total}, {repository} issue {n}, {title}, {state}",
    "queuePage.filter": "Filter tasks",
    "queuePage.show": "Show {repository}",
    "queuePage.parked": "Parked: {n} issues labelled queued. GitKeeper won't pick these.",
    "queuePage.parkedOne": "Parked: 1 issue labelled queued. GitKeeper won't pick it.",
    "queuePage.empty": "No open tasks. Give an issue the label task.",
    "queuePage.allBlocked": "Every task is blocked by another issue.",
    "queuePage.noMatch": "No task matches the filter.",
    "queuePage.offline": "GitHub can't be reached.",
    "queuePage.offlineSince": "GitHub can't be reached. This is the queue from {time}.",
    "queuePage.retry": "Retry",
    "queuePage.now": "Now",
    "queuePage.more": "More",
    "queuePage.open": "Open on GitHub",
    "queuePage.copied": "Worker prompt copied",
    "queuePage.noPrompt": "This repository has no task prompt",
    "queuePage.saved": "Saved",
    "queuePage.undo": "Undo",
    "queuePage.pickedUp": "Picked up. Arrow keys move it, Space drops it, Esc cancels.",
    "queuePage.moveToTop": "Move to top",
    "queuePage.moveUp": "Move up",
    "queuePage.moveDown": "Move down",
    "queuePage.moveToBottom": "Move to bottom",
    "queuePage.arrange": "Arrange",
    "queuePage.arrange.oldest": "Oldest first",
    "queuePage.arrange.take_turns": "Take turns",
    "queuePage.arrange.by_repository": "Repository by repository",
    "queuePage.arrange.ready_first": "Ready tasks first",
    "queuePage.moved": "Moved {task} to {position} of {total}",
    "queuePage.movedTo": "Moved to {position} of {total}",
    "queuePage.arranged": "Order changed",
    "queuePage.undone": "Order restored",
    "queue.openedToday": "opened today",
    "queue.openedYesterday": "opened yesterday",
    "queue.openedDays": "opened {n} days ago",
    "builder.secondsAgo": "{n} s ago",
    "builder.minutesAgo": "{n} min ago",
    "builder.stopped": "The build of #{n} stopped",
    "builder.pickModels": "No build model available. Pick one in Settings.",
    "builder.off": "Builds are off",
    "builder.off.missing": "{engine} builds and fixes, and it isn't installed",
    "builder.off.signedOut": "{engine} builds and fixes, and it isn't signed in",
    "builder.noModel": "No build model available",
    "builder.noModelLine": "Pick one in Settings",
    "builder.resting": "Models back at {time}",
    "builder.restingLine": "Every build model is resting",
    "builder.waiting": "Waiting on #{n} · every task is blocked",
    "builder.waitingLine": "Reorder or unblock a task in the queue",
    "builder.queue": "Queue · {n}",
    "builder.then": "Then {tasks}",
    "builder.skippedOne": "Skipped 1 blocked task: {tasks}",
    "builder.skipped": "Skipped {n} blocked tasks: {tasks}",
    "builder.ready": "Next up #{n} · {title}",
    "builder.readyLine": "On branch {branch}",
    "builder.empty": "Nothing to build",
    "builder.emptyLine": "Label an issue “task” and it joins the queue",
    "builder.tookOver": "took over from {model}",
    "problem.review.unreadable.title": "The review reply could not be read",
    "problem.review.unreadable.step": (
        "Press Reset to review again. If it keeps happening with this model, move it down the "
        "review ladder."
    ),
    "problem.review.asks_missing.title": "A review reply skipped an earlier ask",
    "problem.review.asks_missing.step": (
        "Press Reset to review again. If it keeps happening with this model, move it down the "
        "review ladder."
    ),
    "problem.review.failing.title": "The automatic review failed 3 times",
    "problem.review.failing.step": "Check the review models in Settings, then press Reset.",
    "problem.review.model_failed.title": "A model failed during a review",
    "problem.review.model_failed.step": (
        "Wait for the next try, which starts on its own. If this model keeps failing, move it "
        "down the review ladder."
    ),
    "problem.review.models_resting.title": "All review models are resting",
    "problem.review.models_resting.step": (
        "Wait until one is back, or add a model from another provider in Settings."
    ),
    "problem.model.limit.title": "A model reached its usage limit",
    "problem.model.limit.step": (
        "Wait until its limit resets, or add a model from another provider in Settings."
    ),
    "problem.model.timeout.title": "A model took too long and was stopped",
    "problem.model.timeout.step": (
        "Let GitKeeper try again. If this model is often too slow, move it down its ladder in "
        "Settings."
    ),
    "problem.opencode.version.title": "GitKeeper can't use the installed OpenCode version",
    "problem.opencode.version.step": "Install OpenCode version 1, then press Start.",
    "problem.worker.failed.title": "A model could not finish a fix",
    "problem.worker.failed.step": (
        "Open the log to see why. If this model keeps failing, move it down the fix models in "
        "Settings."
    ),
    "problem.worker.no_push.title": "A model finished without pushing a fix",
    "problem.worker.no_push.step": (
        "Open the pull request to see what is still asked. Push a fix yourself, or press Reset if "
        "the pull request is blocked."
    ),
    "problem.crash.thread.title": "GitKeeper's background work stopped",
    "problem.crash.thread.step": (
        "Press Start to resume. If it stops again, open the log to see why."
    ),
    "problem.ci.infra.title": "CI failed for a reason outside the code",
    "problem.ci.infra.step": (
        "Open the pull request and run the failed checks again on GitHub. Then press Reset."
    ),
    "problem.review.rounds.title": "Reviews still ask for changes after 3 rounds",
    "problem.review.rounds.step": (
        "Press Reset for 3 more rounds. If you push a fix yourself, press Reset after it."
    ),
    "problem.fix.size.title": "The fix is too big for one pull request",
    "problem.fix.size.step": (
        "Push a smaller fix yourself. Or move part of the work to a second issue, then press Reset."
    ),
    "problem.ci.attempts.title": "CI still fails after 3 fix attempts",
    "problem.ci.attempts.step": "Push a fix yourself, or press Reset for 3 more attempts.",
    "problem.ci.missing.title": "Required checks never ran",
    "problem.ci.missing.step": (
        "Compare the names of the required checks in Settings with the workflow on GitHub. "
        "Correct them, then press Reset."
    ),
    "problem.ci.checkout.title": "CI could not check out the repository",
    "problem.ci.checkout.step": (
        "Use actions/checkout v6.0.3 or later in the workflow, and push that change to the PR."
    ),
    "problem.github.auth.title": "GitHub did not accept your sign-in",
    "problem.github.auth.step": "Sign in to GitHub again, then press Start.",
    "problem.github.unavailable.title": "GitHub could not be reached",
    "problem.github.unavailable.step": (
        "Check your internet connection. GitKeeper tries again on its own."
    ),
    "problem.github.repository_missing.title": "{repository} can't be found",
    "problem.github.repository_missing.step": (
        "Correct the name under Settings, Repositories, or remove it."
    ),
    "problem.github.stale_head.title": "The pull request got new commits in the meantime",
    "problem.github.stale_head.step": (
        "Wait for its checks to finish. GitKeeper then reviews the newest commit."
    ),
    "problem.github.merge_refused.title": "GitHub refused the merge",
    "problem.github.merge_refused.step": (
        "Open the pull request to see what is missing, for example a check or a conflict. Fix it, "
        "then merge again."
    ),
    "problem.workspace.error.title": "GitKeeper could not prepare its copy of the repository",
    "problem.workspace.error.step": (
        "Open the log to see what failed. Check your disk space and your GitHub sign-in, then "
        "press Start."
    ),
    "problem.storage.error.title": "GitKeeper could not read or save its data",
    "problem.storage.error.step": (
        "Check your disk space and close any other GitKeeper window, then press Start."
    ),
    "problem.builder.failed.title": "The build of a task failed",
    "problem.builder.failed.step": (
        "Open the log to see why, then press Start builder to try again."
    ),
    "problem.unknown.title": "Something went wrong",
    "problem.unknown.step": (
        "Open the log to see the details. If work has stopped, press Start to resume."
    ),
    "reviewer.fixingCi": "Fixing CI on #{n}",
    "reviewer.fixing": "Fixing #{n} · {points}",
    "reviewer.point": "{n} review point",
    "reviewer.points": "{n} review points",
    "reviewer.reviewing": "Reviewing #{n} · {title}",
    "reviewer.attempt": "attempt {n} of {max}",
    "reviewer.round": "round {n} of {max}",
    "reviewer.buildModel": "fixes with a build model",
    "reviewer.stuckLine": "No sign of life for 5 min",
    "step.none": "Working · {engine} reports no steps",
    "reviewer.idle": "No open PRs",
    "reviewer.idleLine": "Reviews start when CI passes",
    "reviewer.ready": "#{n} is ready to merge",
    "reviewer.approved": "approved in round {n}",
    "reviewer.merge": "Review and merge",
    "reviewer.blocked": "#{n} is blocked",
    "reviewer.outOfRounds": "Open point after {n} review rounds",
    "reviews.why": "Why?",
    "reviews.whyBlocked": "Why is PR {n} blocked",
    "reviews.blocked": "Blocked: {line}",
    "reviews.group.needsYou": "Needs you",
    "reviews.group.inProgress": "In progress",
    "reviews.group.finished": "Finished today",
    "reviews.status.point": "{n} point",
    "reviews.status.points": "{n} points",
    "reviews.status.file": "{n} file",
    "reviews.status.files": "{n} files",
    "reviews.status.fixing": "{model} is fixing {points} from round {n} · {ago}",
    "reviews.status.fixingCi": "{model} is fixing the failing checks · {ago}",
    "reviews.status.reviewing": "{model} is reviewing round {n} · {ago}",
    "reviews.status.ciPassed": "CI passed",
    "reviews.status.approvedBy": "approved by {model} in round {n}",
    "reviews.status.outOfRounds": "Blocked: it still has an open point after {n} review rounds",
    "reviews.status.checks": "Waiting for CI · {done} of {total} checks done",
    "reviews.status.merged": "Merged {time}",
    "reviews.status.closed": "Closed {time}",
    "reviews.status.asked": "Round {n} · the review asked for",
    "reviews.status.askedBy": "Round {n} · {model} asked for",
    "reviewer.nextReview": "Up next · review #{n}",
    "reviewer.nextFix": "Up next · fix #{n}",
    "reviewer.stopped": "Stopped by you · {what}",
    "reviewer.waitsReview": "#{n} waits for review",
    "reviewer.waitsFix": "#{n} waits for a fix",
    "reviewer.stoppedLine": "Nothing runs until you start it",
    "reviewer.restingLine": "Every review model is resting",
    "reviewer.waitingCi": "Waiting for CI on #{n}",
    "reviewer.ciLine": "Checks are still running",
}

_SPANISH = {
    "app.tagline": "Tu compañero local de PR",
    "home.hint": "Haz clic en el zorro para abrir el panel",
    "home.start": "Iniciar",
    "home.stop": "Detener",
    "home.builder": "Constructor",
    "home.reviewer": "Revisor",
    "home.stopping.fix": "Deteniendo… terminando la corrección de #{n} con {model}",
    "home.stopping.review": "Deteniendo… terminando la revisión de #{n} con {model}",
    "home.stopping.build": "Deteniendo… terminando la construcción de #{n} con {model}",
    "home.nothingRuns": "Detenido. No hay nada en marcha.",
    "headline.off": "Piloto automático desactivado",
    "headline.turn": "Tu turno",
    "headline.working": "Trabajando",
    "headline.waiting": "Esperando",
    "headline.review": "revisando #{n}",
    "headline.fix": "arreglando #{n}",
    "headline.build": "construyendo #{n}",
    "headline.ci": "la CI de #{n}",
    "headline.pickModels": "elige modelos en Ajustes",
    "headline.buildFailed": "Detenido · la construcción de #{n} falló",
    "headline.offline": "GitHub no está disponible",
    "headline.idle": "Inactivo · nada que hacer",
    "headline.checking": "Autenticando · Comprobando",
    "headline.signIn": "Falta autenticación · Inicia sesión",
    "headline.error": "Fallo",
    "headline.stopped": "Piloto automático detenido",
    "footer.build": "Construyendo #{n} con {model}",
    "footer.review": "Revisando #{n} con {model}",
    "footer.fix": "Arreglando #{n} con {model}",
    "footer.fix_ci": "Arreglando la CI de #{n} con {model}",
    "nextTask.stopped": "Detenido por ti",
    "home.autoFollowOn": "Seguimiento activo",
    "home.autoFollowOff": "Seguimiento inactivo",
    "home.signInCommands": "Comandos de acceso",
    "home.openTerminal": "Abrir terminal",
    "home.thirdRetry": "Tercer intento (en local)",
    "home.runRetry": "Ejecutar intento",
    "home.activity": "Actividad",
    "home.noActivity": "Todavía no ha pasado nada.",
    "home.openQueue": "Abrir la cola",
    "quota.header": "Plan OpenCode Go · en vivo",
    "usage.header": "Uso",
    "usage.none": "Ningún modelo se ha ejecutado en este periodo.",
    "usage.today": "Hoy",
    "usage.week": "7 días",
    "usage.runs": "{runs} ejecuciones",
    "usage.runsOne": "1 ejecución",
    "usage.limited": "{limited} limitadas",
    "usage.tokens": "{tokens} tokens",
    "usage.cached": "En caché: {read} leídos, {write} escritos",
    "usage.costUnknown": "n/d",
    "usage.resting": "en pausa hasta {time}",
    "usage.note": (
        "Solo cuenta lo que GitKeeper ejecutó. Costes estimados; "
        "las suscripciones pueden mostrar $0."
    ),
    "quota.plan5h": "5 h",
    "quota.planWeek": "semana",
    "quota.planMonth": "mes",
    "quota.percent": "{percent}% usado",
    "quota.reset": "se reinicia {time}",
    "quota.resetUnknown": "reinicio desconocido",
    "quota.limitUnknown": "límite desconocido",
    "quota.updated": "Actualizado {time}",
    "quota.refresh": "Actualizar",
    "quota.stale": "Se muestra la última lectura; los datos en vivo no están disponibles.",
    "quota.error.missingKey": "Añade una clave de OpenCode Go en Ajustes para ver el uso en vivo.",
    "quota.error.unauthorized": "OpenCode Go rechazó la clave. Actualízala en Ajustes.",
    "quota.error.unreachable": "El uso de OpenCode Go no está disponible. Prueba Actualizar.",
    "quota.source.official": "oficial",
    "quota.source.server": "servidor",
    "reviews.unavailable": "revisiones no disponibles",
    "reviews.none": "no hay revisiones pendientes",
    "reviews.offline": "sin conexión",
    "reviews.one": "{n} revisión pendiente",
    "reviews.many": "{n} revisiones pendientes",
    "nav.home": "Inicio",
    "nav.reviews": "Revisiones",
    "nav.settings": "Ajustes",
    "panel.close": "Cerrar",
    "queue.empty": "no hay PR abiertos",
    "queue.one": "1 PR abierto",
    "queue.many": "{n} PR abiertos",
    "details.severity.build": "Construcción detenida",
    "details.severity.review": "Revisión bloqueada",
    "details.severity.fix": "Arreglo bloqueado",
    "details.severity.app": "GitKeeper se detuvo",
    "details.severity.warning": "Aviso",
    "details.severity.info": "Nota",
    "details.one": "1 problema",
    "details.many": "{n} problemas",
    "details.happened": "Qué ha pasado",
    "details.next": "Qué puedes hacer",
    "details.seen": "visto {n} veces",
    "details.solve": "Marcar como resuelto",
    "details.start": "Iniciar de nuevo",
    "details.signIn": "Iniciar sesión",
    "details.models": "Abrir los ajustes de modelos",
    "details.logs": "Abrir los registros",
    "details.openPr": "Abrir el PR",
    "runs.title": "Ejecuciones de modelos",
    "runs.hint": "Haz clic en una ejecución para ver su respuesta y su registro",
    "runs.empty": "Aún no hay ejecuciones guardadas.",
    "runs.copy": "Copiar",
    "runs.time": "Hora",
    "runs.kind": "Tipo",
    "runs.task": "Tarea",
    "runs.model": "Modelo",
    "runs.result": "Resultado",
    "runs.tokens": "Tokens",
    "runs.cost": "Coste",
    "runs.kind.build": "construcción",
    "runs.kind.review": "revisión",
    "runs.kind.fix": "arreglo",
    "runs.result.ok": "terminada",
    "runs.result.limit": "límite alcanzado",
    "runs.result.not_found": "modelo no encontrado",
    "runs.result.timeout": "sin tiempo",
    "runs.result.failed": "fallida",
    "runs.result.stopped": "detenida",
    "diagnostics.back": "Volver",
    "diagnostics.title": "Diagnóstico",
    "diagnostics.folder": "Abrir la carpeta de registros",
    "diagnostics.export": "Exportar",
    "settings.diagnostics.keep": "Guardar respuestas y registros de los modelos",
    "settings.diagnostics.keepHint": "Solo en este PC. Las claves y los tokens se quitan antes.",
    "settings.diagnostics.keepFor": "Guardar durante",
    "settings.diagnostics.days": "{n} días",
    "settings.diagnostics.used": "{n} de 200 MB en uso",
    "settings.diagnostics.folder": "Abrir carpeta",
    "settings.diagnostics.clear": "Borrar",
    "settings.diagnostics.clearTitle": "¿Borrar los diagnósticos?",
    "settings.diagnostics.clearWarning": (
        "Esto borra las ejecuciones guardadas y los registros, y marca todos los problemas "
        "como resueltos."
    ),
    "settings.diagnostics.cleared": "Borrado.",
    "settings.diagnostics.exported": "Exportado.",
    "settings.diagnostics.failed": "No ha funcionado: {error}",
    "settings.diagnostics.exportTitle": "Exportar diagnósticos",
    "settings.diagnostics.exportHint": (
        "Un archivo zip con los registros, los problemas y datos de las ejecuciones. No se "
        "envía nada."
    ),
    "settings.diagnostics.exportReplies": "Incluir respuestas de los modelos",
    "settings.diagnostics.saveAs": "Guardar como",
    "diagnostics.problems": "Problemas",
    "diagnostics.open": "Abiertos {n}",
    "diagnostics.solved": "Resueltos",
    "diagnostics.empty": "No hay problemas. GitKeeper los mostrará aquí si algo falla.",
    "diagnostics.all": "Todo el diagnóstico",
    "runs.notKept": "No guardado",
    "runs.unknown": "n/d",
    "details.show": "Detalles",
    "details.about": "Detalles: {what}",
    "details.tab.error": "Error",
    "details.tab.output": "Respuesta del modelo",
    "details.tab.log": "Registro",
    "details.copy": "Copiar informe",
    "details.notKept": "La respuesta del modelo no se guardó.",
    "details.noLog": "El registro no tiene líneas de ese momento.",
    "settings.repositories": "Repositorios",
    "settings.models": "Modelos",
    "settings.notifications": "Notificaciones",
    "settings.general": "General",
    "settings.notifyWindows": "Notificaciones de Windows",
    "settings.notifyWindowsHint": "Un PR está listo o bloqueado, o el constructor se detuvo",
    "settings.notifyLimits": "Avisarme cuando todos los modelos lleguen a su límite",
    "settings.repositoriesNote": "Se vigilan todos los repositorios configurados.",
    "settings.ownerHint": (
        "El autor de los PR que GitKeeper vigila. Ajustes sigue la cuenta de GitHub "
        "con sesión iniciada, no al propietario del repositorio."
    ),
    "settings.ownerFollowed": (
        "Vigilando los PR de @{account}, la cuenta de GitHub con sesión iniciada."
    ),
    "settings.sha256Note": (
        "Repositorios SHA-256: las comprobaciones necesitan actions/checkout v6.0.3 o posterior; "
        "las versiones anteriores no obtienen commits de 64 hex."
    ),
    "settings.remove": "Quitar",
    "settings.repositoryPlaceholder": "propietario/repo o URL de GitHub",
    "settings.checksPlaceholder": "build, test",
    "settings.addRepository": "Añadir repositorio",
    "settings.edit": "Editar",
    "settings.editNamed": "Editar {name}",
    "settings.checksNone": "Sin comprobaciones requeridas, por decisión tuya",
    "settings.checksOne": "1 comprobación requerida",
    "settings.checksMany": "{n} comprobaciones requeridas",
    "settings.postsReview": "publica el estado de su revisión",
    "settings.github": "GitHub: ",
    "settings.opencode": "OpenCode: ",
    "settings.goHeading": "Plan OpenCode Go en Inicio",
    "settings.goKey": "Clave de API de OpenCode Go",
    "settings.goKeySaved": "Clave guardada en el Administrador de credenciales de Windows.",
    "settings.goKeyReplace": "Cambiar clave",
    "settings.goKeyCleared": "Clave borrada.",
    "settings.goKeySaveFailed": (
        "No se pudo guardar la clave en el Administrador de credenciales de Windows."
    ),
    "settings.goKeyClearFailed": (
        "No se pudo quitar la clave del Administrador de credenciales de Windows."
    ),
    "settings.goKeyMissing": "Sin clave",
    "settings.goKeySaveAccessible": "Guardar la clave de API de OpenCode Go",
    "settings.goKeyClearAccessible": "Borrar la clave de API de OpenCode Go",
    "settings.checkAgain": "Comprobar de nuevo",
    "home.enginesReady": "GitHub y tus motores están listos: {engines}.",
    "home.engineNoModels": "Sin modelos. Inicia sesión con: {command}",
    "settings.addModel.test": "Probar",
    "settings.addModel.name": "Nombre del modelo",
    "settings.addModel.replies": "Responde",
    "settings.addModel.reviewWrite": "El modo revisión rechazó una escritura",
    "settings.addModel.testedWith": "Probado con {label} {version}",
    "settings.addModel.reviewOnly": (
        "Por ahora, {label} solo puede revisar, así que no puede añadirse a «Construir y arreglar»."
    ),
    "settings.addModel.add": "Añadir a «{list}»",
    "settings.addModel.choose": "Elige un modelo",
    "settings.addModel.testing": "Probando…",
    "settings.addModel.instead": "Usarlo para Revisión",
    "settings.addModel.reviewTag": "Solo revisión",
    "settings.addModel.testHint": "Escribe cómo lo llama {label} y pruébalo una vez.",
    "settings.addModel.empty": "Sin modelos de OpenCode. Inicia sesión y usa Actualizar modelos.",
    "settings.engines": "Motores",
    "settings.enginesHint": "Cada herramienta usa su propia sesión; GitKeeper no guarda claves.",
    "settings.engineMissing": "No instalado",
    "settings.engineUpdate": "Necesita actualización",
    "settings.engineRepair": "Requiere reparación",
    "settings.engineSignedIn": "Sesión iniciada en {providers} · {n} modelos",
    "settings.engineModels": "Instalado · {n} modelos",
    "settings.engineTestedOne": "Instalado · 1 modelo probado",
    "settings.engineTestedMany": "Instalado · {n} modelos probados",
    "settings.engineHowInstall": "Cómo instalar",
    "settings.engineHowUpdate": "Cómo actualizar",
    "settings.engineHowRepair": "Cómo reparar",
    "settings.signIn": "Iniciar sesión",
    "settings.signOut": "Cerrar sesión",
    "settings.signOutTitle": "Cerrar sesión de GitHub CLI",
    "settings.signOutWarning": (
        "¿Cerrar la sesión de GitHub CLI? Otras herramientas locales también perderán el acceso."
    ),
    "settings.configOwner": "Vigilando los PR de @{owner}",
    "settings.motion": "Preferencia de movimiento",
    "settings.motionSystem": "sistema",
    "settings.motionReduced": "reducido",
    "settings.motionDisabled": "desactivado",
    "settings.updates": "Actualizaciones",
    "settings.check": "Buscar",
    "settings.signedInAs": "Sesión iniciada como {account}",
    "settings.checkForUpdates": "Buscar actualizaciones",
    "settings.updateNow": "Actualizar ahora",
    "settings.openRelease": "Abrir la página de la versión",
    "settings.autopilot": "Piloto automático",
    "settings.catalogHint": (
        "  Ejecuta `opencode auth login` para un proveedor y Actualizar modelos."
    ),
    "settings.reviewModels": "Revisión",
    "settings.reviewModelsHint": "Solo lectura. Un modelo de revisión nunca cambia el código.",
    "settings.modelReady": "Listo",
    "settings.modelBack": "Vuelve {time}",
    "settings.noReviewModels": (
        "Ninguno de tus modelos de revisión está disponible. Elige modelos abajo."
    ),
    "settings.noWorkerModels": (
        "Ninguno de tus modelos de trabajo está disponible. Elige modelos abajo."
    ),
    "settings.skippedModels": "Omitidos, no disponibles: {models}",
    "settings.notInPlan": "no está en tu lista de modelos",
    "settings.moveUpNamed": "Subir {name}",
    "settings.moveDownNamed": "Bajar {name}",
    "settings.removeNamed": "Quitar {name}",
    "settings.addModel": "Añadir modelo",
    "settings.fixModels": "Construir y arreglar",
    "settings.fixModelsHint": (
        "Se prueban desde arriba. El siguiente sigue si hay un límite o se agota el tiempo."
    ),
    "settings.refresh": "Actualizar modelos",
    "settings.save": "Guardar",
    "settings.unsavedOne": "1 cambio sin guardar",
    "settings.unsavedMany": "{n} cambios sin guardar",
    "settings.reset": "Restablecer al archivo de configuración",
    "reviews.autopilotState": "Piloto automático: {state}",
    "reviews.building": "construyendo #{n}",
    "reviews.stateOn": "activado",
    "reviews.statePaused": "en pausa",
    "reviews.resting": "En descanso: {models}",
    "reviews.sessionUnavailable": "Las revisiones no están disponibles en esta sesión.",
    "reviews.empty": "No hay revisiones pendientes.",
    "reviews.copied": "Copiado",
    "reviews.focus": "foco",
    "reviews.chip.fixing": "Arreglando",
    "reviews.chip.reviewing": "Revisando",
    "reviews.chip.ciRunning": "CI en curso",
    "reviews.chip.upNext": "A continuación",
    "reviews.action.byHand": "Hazlo a mano",
    "reviews.byHandWarning": "GitKeeper puede empezar con esto en cualquier momento.",
    "reviews.less": "Menos",
    "reviews.owner.accessible": "PR {pr}, {chip}, {line}",
    "reviews.owner.minute": "{n} minuto",
    "reviews.owner.minutes": "{n} minutos",
    "onItsWay.title": "En camino",
    "onItsWay.line": "{model} está construyendo esta tarea. Su PR aparecerá aquí al terminar.",
    "onItsWay.build": "Construcción",
    "onItsWay.review": "Revisión",
    "reviews.step.fix": "Arreglo",
    "onItsWay.accessible": "En camino, {repo} issue {n}, {title}, construyendo con {model}, {time}",
    "reviews.owner.runningFix": "{model} está arreglando esto ahora · {time}",
    "reviews.owner.runningReview": "{model} está revisando esto ahora · {time}",
    "reviews.owner.stopped": "GitKeeper está detenido. Inícialo en Inicio o hazlo a mano.",
    "reviews.owner.restingReview": "Todos los modelos de revisión descansan hasta las {time}. "
    "Espera o hazlo a mano.",
    "reviews.owner.restingFix": "Todos los modelos de arreglo descansan hasta las {time}. "
    "Espera o hazlo a mano.",
    "reviews.owner.waitingCi": "Esperando la CI",
    "reviews.owner.nextReview": "GitKeeper revisará esto a continuación · ronda {n} de {max}",
    "reviews.owner.noBuildModel": "Espera un modelo de construcción. "
    "Configura uno en Ajustes o arréglalo a mano.",
    "reviews.owner.nextFix": "GitKeeper arreglará esto a continuación · {points}",
    "reviews.owner.nextCiFix": "GitKeeper arreglará las comprobaciones fallidas a continuación · "
    "intento {n} de {max}",
    "reviews.verdictPlaceholder": "Pega la respuesta del revisor: se lee la línea VERDICT:",
    "reviews.workerPrompt": "Instrucción para el trabajador",
    "fox.open": "Abrir el panel de GitKeeper",
    "app.switchAccount": "Cambiar de cuenta",
    "home.activityLog": "Registro de actividad",
    "reviews.waiting": "Revisión pendiente",
    "reviews.forPr": "{label} del PR #{n}",
    "reviews.headAccessible": "Commit actual {sha}",
    "reviews.verdict": "Veredicto de la revisión",
    "reviews.promptExpand": "Mostrar la instrucción para el trabajador",
    "reviews.promptCollapse": "Ocultar la instrucción para el trabajador",
    "reviews.action.packet": "Copiar paquete de revisión",
    "reviews.action.verdict": "Registrar veredicto",
    "reviews.action.ciPrompt": "Copiar instrucción de arreglo de CI",
    "reviews.action.workerPrompt": "Copiar instrucción del trabajador",
    "reviews.action.merge": "Fusionar",
    "reviews.action.merging": "Fusionando…",
    "reviews.action.reset": "Restablecer",
    "reviews.action.reReview": "Volver a revisar",
    "merge.title": "¿Fusionar #{n} en {base}?",
    "merge.titleOnly": "¿Fusionar #{n}?",
    "merge.change": "Cambio",
    "merge.review": "Revisión",
    "merge.ci": "CI",
    "merge.commit": "Commit",
    "merge.approvedBy": "Aprobado por {model} en la ronda {n}",
    "merge.approved": "Aprobado en la ronda {n}",
    "merge.checks": "{passed} de {total} comprobaciones superadas",
    "merge.checksOne": "1 comprobación superada",
    "merge.checksPartial": "{passed} de {total} superadas",
    "merge.checksMissing": "{checks} nunca se ejecutó",
    "merge.checksFailed": "{checks} falló",
    "merge.checksUnavailable": "GitHub no está disponible",
    "merge.checking": "Comprobando…",
    "merge.reviewedCommit": "{sha}, el que se revisó",
    "reviews.cancel": "Cancelar",
    "state.signedIn": "sesión iniciada",
    "state.signedOut": "sesión no iniciada",
    "state.unknown": "desconocido",
    "phase.ci_pending": "CI pendiente",
    "phase.ci_failed": "CI fallida",
    "phase.review_needed": "revisión necesaria",
    "phase.awaiting_verdict": "esperando veredicto",
    "phase.changes_requested": "cambios solicitados",
    "phase.ready_to_merge": "lista para fusionar",
    "phase.blocked": "bloqueada",
    "phase.done": "terminada",
    "blocked.ci_attempts_exhausted": (
        "La CI sigue fallando tras 3 intentos. Sube una corrección o pulsa Restablecer para 3 más."
    ),
    "blocked.review_rounds_exhausted": (
        "La revisión aún pide cambios tras 3 rondas. Pulsa Restablecer para 3 más."
    ),
    "blocked.ci_infrastructure": (
        "La CI se detuvo antes de probar el código. Vuelve a ejecutar los trabajos fallidos en "
        "GitHub."
    ),
    "blocked.sha256_checkout": (
        "La CI no puede descargar este repositorio SHA-256. Usa actions/checkout v6.0.3 o "
        "posterior."
    ),
    "blocked.checks_missing": (
        "Estas comprobaciones obligatorias no se ejecutaron: {checks}. Compara sus nombres en "
        "Ajustes con el flujo de GitHub."
    ),
    "blocked.worker_no_progress": (
        "El agente lo intentó dos veces sin subir nada. Sube una corrección o pulsa "
        "Restablecer para reintentar."
    ),
    "blocked.size_cap": (
        "La corrección necesita unas {size} líneas; el límite es {limit}. Divide el trabajo en "
        "un segundo issue o sube tú una corrección más pequeña."
    ),
    "blocked.review_failing": (
        "La revisión automática falló 3 veces. Comprueba los modelos de revisión en Ajustes y "
        "pulsa Restablecer."
    ),
    "blocked.review_unreadable": (
        "La revisión automática no dio un veredicto claro. Pulsa Restablecer para revisar de nuevo."
    ),
    "blocked.asks_missing": (
        "El revisor no dijo si estas peticiones anteriores están hechas: {asks}. Pulsa "
        "Restablecer para revisar de nuevo."
    ),
    "blocked.asks_invalid": (
        "La lista ASKS del seguimiento no era válida: {asks}. Pulsa Restablecer para revisar "
        "de nuevo."
    ),
    "autopilot.off": "piloto automático desactivado",
    "autopilot.paused": "piloto automático en pausa",
    "autopilot.stopped": "piloto automático detenido",
    "autopilot.starting": "piloto automático iniciando",
    "autopilot.idle": "inactivo: nada que hacer",
    "update.unavailable": "No se pueden comprobar actualizaciones en esta compilación.",
    "update.notChecked": "Sin comprobar.",
    "update.checking": "Buscando actualizaciones…",
    "update.updating": "Actualizando…",
    "update.dirty": "Hay cambios locales: actualiza manualmente.",
    "update.noUpstream": "Esta copia no tiene rama remota.",
    "update.noRelease": "Aún no hay ninguna versión publicada.",
    "update.releaseAvailable": "Ya está disponible {tag}.",
    "update.packagedCurrent": "Al día.",
    "update.current": "Al día con {upstream}.",
    "update.behindOne": "1 commit por detrás de {upstream}. Actualiza y reinicia.",
    "update.behindMany": "{n} commits por detrás de {upstream}. Actualiza y reinicia.",
    "update.ahead": "La compilación local va por delante de {upstream}.",
    "update.checkFailed": "No se pudieron buscar actualizaciones: {error}",
    "update.updateFailed": "No se pudo actualizar: {error}",
    "update.updated": "Actualizado a {sha}: reinicia GitKeeper.",
    "update.updatedReinstall": (
        "Actualizado a {sha}. Las dependencias cambiaron: "
        "vuelve a ejecutar pip install -e (README → Development) y reinicia GitKeeper."
    ),
    "update.download": (
        "Descarga la versión desde GitHub; esta compilación no puede actualizarse sola."
    ),
    "settings.language": "Idioma",
    "setup.title": "Configura GitKeeper",
    "setup.hint": (
        "Primer uso: indica tu propietario de GitHub, un repositorio y sus comprobaciones "
        "requeridas."
    ),
    "setup.owner": "Propietario",
    "setup.repository": "URL del repositorio",
    "setup.checks": (
        'Comprobaciones requeridas (separadas por comas, "a, b" si el nombre lleva coma)'
    ),
    "setup.noChecks": "Sin comprobaciones requeridas (el repositorio no tiene CI)",
    "setup.checksRequired": (
        "Indica al menos una comprobación requerida o marca “Sin comprobaciones requeridas”."
    ),
    "setup.checksUnclosedQuote": (
        "Una comprobación requerida empieza con una comilla que no está cerrada."
    ),
    "setup.save": "Guardar y reiniciar",
    "setup.saveAccessible": "Guardar la primera configuración",
    "setup.saved": "Guardado. Reinicia GitKeeper para usar la nueva configuración.",
    "config.enterRepository": "Introduce un repositorio como owner/repo o una URL de GitHub.",
    "config.enterOwnerRepo": "Introduce owner/repo.",
    "config.invalidRepository": "{repository} no es un propietario/repositorio de GitHub válido.",
    "config.githubUrlsOnly": "Solo se aceptan URL de repositorio o PR de github.com.",
    "config.urlNeedsRepository": (
        "La URL debe indicar un repositorio: https://github.com/owner/repo"
    ),
    "config.urlKinds": "Solo se aceptan URL de repositorio, tree o pull request.",
    "config.prNumber": "Falta el número de pull request o no es válido.",
    "config.checksPerRepository": (
        "required_checks debe contener nombres no vacíos para cada repositorio."
    ),
    "config.checksUnwatched": (
        "required_checks nombra {repository}, que no se vigila. En config.toml, añádelo "
        "a repositories o borra su línea en [required_checks]."
    ),
    "config.checksMissing": (
        "required_checks no tiene ninguna línea para {repository}: faltan sus comprobaciones. "
        "En config.toml, añade una en [required_checks]; [] significa sin comprobaciones."
    ),
    "config.ownerLogin": "owner debe ser un inicio de sesión de GitHub válido.",
    "config.models": "{field} debe contener cadenas proveedor/modelo únicas y no vacías.",
    "tray.show": "Mostrar GitKeeper",
    "tray.quit": "Salir de GitKeeper",
    "start.noAnswer": "GitKeeper ya está abierto, pero no responde. Prueba en un momento.",
    "start.failed": (
        "GitKeeper no pudo iniciarse.\n\n{reason}\n\nArchivo: {file}\n\n"
        "Corrige o restaura este archivo y vuelve a iniciar GitKeeper."
    ),
    "notify.approvedBy": "La CI pasó y {model} lo aprobó.",
    "notify.approved": "La CI pasó y la revisión lo aprobó.",
    "notify.reviewLimit": "Todos los modelos de revisión llegaron a su límite",
    "notify.buildLimit": "Todos los modelos de construcción llegaron a su límite",
    "notify.limitUntil": "GitKeeper sigue a las {time}.",
    "nextTask.start": "Iniciar constructor",
    "nextTask.paused": "El piloto automático está desactivado. Actívalo para construir.",
    "nextTask.signingIn": "Esperando el inicio de sesión",
    "nextTask.signIn": "Inicia sesión para construir",
    "nextTask.noPrompt": "No hay prompt de worker disponible.",
    "build.title": "¿Construir {repository} #{n}?",
    "build.task": "Tarea",
    "build.model": "Modelo",
    "build.then": "{first}, luego {second}",
    "build.branch": "Rama",
    "build.result": "Resultado",
    "build.onePr": "Un PR. Nunca se fusiona solo.",
    "nextTask.busy": "El constructor está en marcha.",
    "builder.stuck": "#{n} puede estar atascado",
    "builder.stuckLine": "Sin señales de vida durante 5 min · se detiene a los {timeout} min",
    "builder.building": "Construyendo #{n} · {title}",
    "queuePage.title": "Cola",
    "queuePage.back": "Volver",
    "queuePage.mixed": "Mezclada",
    "queuePage.grouped": "Por repositorio",
    "queuePage.loading": "Cargando",
    "queuePage.waiting": "{n} en espera",
    "queuePage.waitingIn": "{n} en espera en {repositories} repositorios",
    "queuePage.next": "Siguiente",
    "queuePage.ready": "lista",
    "queuePage.new": "Nueva",
    "queuePage.stale": "Sin actualizar",
    "queuePage.blockedBy": "Bloqueada por {n}",
    "queuePage.row": "{position} de {total}, {repository} incidencia {n}, {title}, {state}",
    "queuePage.filter": "Filtrar tareas",
    "queuePage.show": "Mostrar {repository}",
    "queuePage.parked": "Aparcadas: {n} incidencias con queued. GitKeeper no las elegirá.",
    "queuePage.parkedOne": "Aparcada: 1 incidencia con queued. GitKeeper no la elegirá.",
    "queuePage.empty": "No hay tareas abiertas. Etiqueta una incidencia con task.",
    "queuePage.allBlocked": "Todas las tareas están bloqueadas por otra incidencia.",
    "queuePage.noMatch": "Ninguna tarea coincide con el filtro.",
    "queuePage.offline": "No se puede conectar con GitHub.",
    "queuePage.offlineSince": "No se puede conectar con GitHub. Esta es la cola de las {time}.",
    "queuePage.retry": "Reintentar",
    "queuePage.now": "Ahora",
    "queuePage.more": "Más",
    "queuePage.open": "Abrir en GitHub",
    "queuePage.copied": "Prompt del trabajador copiado",
    "queuePage.noPrompt": "Este repositorio no tiene prompt de tarea",
    "queuePage.saved": "Guardado",
    "queuePage.undo": "Deshacer",
    "queuePage.pickedUp": "Tarea tomada. Las flechas la mueven, Espacio la suelta, Esc cancela.",
    "queuePage.moveToTop": "Mover al principio",
    "queuePage.moveUp": "Subir",
    "queuePage.moveDown": "Bajar",
    "queuePage.moveToBottom": "Mover al final",
    "queuePage.arrange": "Ordenar",
    "queuePage.arrange.oldest": "Más antiguas primero",
    "queuePage.arrange.take_turns": "Por turnos",
    "queuePage.arrange.by_repository": "Repositorio por repositorio",
    "queuePage.arrange.ready_first": "Tareas listas primero",
    "queuePage.moved": "{task} movida a {position} de {total}",
    "queuePage.movedTo": "Movida a {position} de {total}",
    "queuePage.arranged": "Orden cambiado",
    "queuePage.undone": "Orden restaurado",
    "queue.openedToday": "abierta hoy",
    "queue.openedYesterday": "abierta ayer",
    "queue.openedDays": "abierta hace {n} días",
    "builder.secondsAgo": "hace {n} s",
    "builder.minutesAgo": "hace {n} min",
    "builder.stopped": "La construcción de #{n} se detuvo",
    "builder.pickModels": "Sin modelo de construcción. Elige uno en Ajustes.",
    "builder.off": "Las construcciones están desactivadas",
    "builder.off.missing": "{engine} construye y arregla, y no está instalado",
    "builder.off.signedOut": "{engine} construye y arregla, y no tiene la sesión iniciada",
    "builder.noModel": "Sin modelo de construcción",
    "builder.noModelLine": "Elige uno en Ajustes",
    "builder.resting": "Modelos de vuelta a las {time}",
    "builder.restingLine": "Todos los modelos de construcción descansan",
    "builder.waiting": "Esperando a #{n} · todas las tareas están bloqueadas",
    "builder.waitingLine": "Reordena o desbloquea una tarea en la cola",
    "builder.queue": "Cola · {n}",
    "builder.then": "Después {tasks}",
    "builder.skippedOne": "Se omitió 1 tarea bloqueada: {tasks}",
    "builder.skipped": "Se omitieron {n} tareas bloqueadas: {tasks}",
    "builder.ready": "A continuación #{n} · {title}",
    "builder.readyLine": "En la rama {branch}",
    "builder.empty": "Nada que construir",
    "builder.emptyLine": "Etiqueta un issue con «task» y entra en la cola",
    "builder.tookOver": "relevó a {model}",
    "problem.review.unreadable.title": "No se pudo leer la respuesta de la revisión",
    "problem.review.unreadable.step": (
        "Pulsa Restablecer para revisar de nuevo. Si vuelve a pasar con este modelo, bájalo en la "
        "lista de modelos de revisión."
    ),
    "problem.review.asks_missing.title": "Una respuesta de revisión omitió una petición anterior",
    "problem.review.asks_missing.step": (
        "Pulsa Restablecer para revisar de nuevo. Si vuelve a pasar con este modelo, bájalo en la "
        "lista de modelos de revisión."
    ),
    "problem.review.failing.title": "La revisión automática falló 3 veces",
    "problem.review.failing.step": (
        "Comprueba los modelos de revisión en Ajustes y pulsa Restablecer."
    ),
    "problem.review.model_failed.title": "Un modelo falló durante una revisión",
    "problem.review.model_failed.step": (
        "Espera al próximo intento, que empieza solo. Si este modelo sigue fallando, bájalo en la "
        "lista de modelos de revisión."
    ),
    "problem.review.models_resting.title": "Todos los modelos de revisión descansan",
    "problem.review.models_resting.step": (
        "Espera a que vuelva uno o añade un modelo de otro proveedor en Ajustes."
    ),
    "problem.model.limit.title": "Un modelo alcanzó su límite de uso",
    "problem.model.limit.step": (
        "Espera a que se renueve su límite o añade un modelo de otro proveedor en Ajustes."
    ),
    "problem.model.timeout.title": "Un modelo tardó demasiado y se detuvo",
    "problem.model.timeout.step": (
        "Deja que GitKeeper lo intente de nuevo. Si este modelo suele ser lento, bájalo en su "
        "lista en Ajustes."
    ),
    "problem.opencode.version.title": "GitKeeper no puede usar la versión instalada de OpenCode",
    "problem.opencode.version.step": "Instala la versión 1 de OpenCode y pulsa Iniciar.",
    "problem.worker.failed.title": "Un modelo no pudo terminar una corrección",
    "problem.worker.failed.step": (
        "Abre el registro para ver el motivo. Si este modelo sigue fallando, bájalo en los "
        "modelos de arreglo en Ajustes."
    ),
    "problem.worker.no_push.title": "Un modelo terminó sin subir una corrección",
    "problem.worker.no_push.step": (
        "Abre el PR para ver qué falta. Sube tú una corrección o pulsa Restablecer si el PR está "
        "bloqueado."
    ),
    "problem.crash.thread.title": "El trabajo en segundo plano de GitKeeper se detuvo",
    "problem.crash.thread.step": (
        "Pulsa Iniciar para continuar. Si vuelve a detenerse, abre el registro para ver el motivo."
    ),
    "problem.ci.infra.title": "La CI falló por un motivo ajeno al código",
    "problem.ci.infra.step": (
        "Abre el PR y vuelve a ejecutar en GitHub las comprobaciones fallidas. Después pulsa "
        "Restablecer."
    ),
    "problem.review.rounds.title": "Las revisiones aún piden cambios tras 3 rondas",
    "problem.review.rounds.step": (
        "Pulsa Restablecer para 3 rondas más. Si subes tú una corrección, púlsalo después."
    ),
    "problem.fix.size.title": "La corrección es demasiado grande para un solo PR",
    "problem.fix.size.step": (
        "Sube tú una corrección más pequeña. O pasa parte del trabajo a un segundo issue y pulsa "
        "Restablecer."
    ),
    "problem.ci.attempts.title": "La CI sigue fallando tras 3 intentos de corrección",
    "problem.ci.attempts.step": "Sube tú una corrección o pulsa Restablecer para 3 intentos más.",
    "problem.ci.missing.title": "Las comprobaciones obligatorias no se ejecutaron",
    "problem.ci.missing.step": (
        "Compara los nombres de las comprobaciones obligatorias en Ajustes con el flujo de "
        "GitHub. Corrígelos y pulsa Restablecer."
    ),
    "problem.ci.checkout.title": "La CI no pudo descargar el repositorio",
    "problem.ci.checkout.step": (
        "Usa actions/checkout v6.0.3 o posterior en el flujo y sube ese cambio al PR."
    ),
    "problem.github.auth.title": "GitHub no aceptó tu inicio de sesión",
    "problem.github.auth.step": "Inicia sesión en GitHub de nuevo y pulsa Iniciar.",
    "problem.github.unavailable.title": "No se pudo contactar con GitHub",
    "problem.github.unavailable.step": (
        "Comprueba tu conexión a internet. GitKeeper lo reintenta solo."
    ),
    "problem.github.repository_missing.title": "No se encuentra {repository}",
    "problem.github.repository_missing.step": (
        "Corrige el nombre en Ajustes, Repositorios, o elimínalo."
    ),
    "problem.github.stale_head.title": "El PR recibió commits nuevos mientras tanto",
    "problem.github.stale_head.step": (
        "Espera a que terminen sus comprobaciones. Después GitKeeper revisa el commit más reciente."
    ),
    "problem.github.merge_refused.title": "GitHub rechazó la fusión",
    "problem.github.merge_refused.step": (
        "Abre el PR para ver qué falta, por ejemplo una comprobación o un conflicto. Arréglalo y "
        "fusiona de nuevo."
    ),
    "problem.workspace.error.title": "GitKeeper no pudo preparar su copia del repositorio",
    "problem.workspace.error.step": (
        "Abre el registro para ver qué falló. Comprueba el espacio en disco y tu sesión de "
        "GitHub, y pulsa Iniciar."
    ),
    "problem.storage.error.title": "GitKeeper no pudo leer o guardar sus datos",
    "problem.storage.error.step": (
        "Comprueba el espacio en disco, cierra cualquier otra ventana de GitKeeper y pulsa Iniciar."
    ),
    "problem.builder.failed.title": "La construcción de una tarea falló",
    "problem.builder.failed.step": (
        "Abre el registro para ver el motivo y pulsa Iniciar constructor para reintentar."
    ),
    "problem.unknown.title": "Algo salió mal",
    "problem.unknown.step": (
        "Abre el registro para ver los detalles. Si el trabajo se detuvo, pulsa Iniciar para "
        "continuar."
    ),
    "reviewer.fixingCi": "Arreglando la CI de #{n}",
    "reviewer.fixing": "Arreglando #{n} · {points}",
    "reviewer.point": "{n} punto de revisión",
    "reviewer.points": "{n} puntos de revisión",
    "reviewer.reviewing": "Revisando #{n} · {title}",
    "reviewer.attempt": "intento {n} de {max}",
    "reviewer.round": "ronda {n} de {max}",
    "reviewer.buildModel": "arregla con un modelo de construcción",
    "reviewer.stuckLine": "Sin señales de vida durante 5 min",
    "step.none": "Trabajando · {engine} no informa de sus pasos",
    "reviewer.idle": "No hay PR abiertos",
    "reviewer.idleLine": "Las revisiones empiezan cuando pasa la CI",
    "reviewer.ready": "#{n} está listo para fusionar",
    "reviewer.approved": "aprobado en la ronda {n}",
    "reviewer.merge": "Revisar y fusionar",
    "reviewer.blocked": "#{n} está bloqueado",
    "reviewer.outOfRounds": "Punto abierto tras {n} rondas de revisión",
    "reviews.why": "¿Por qué?",
    "reviews.whyBlocked": "Por qué está bloqueado el PR {n}",
    "reviews.blocked": "Bloqueado: {line}",
    "reviews.group.needsYou": "Te necesita",
    "reviews.group.inProgress": "En curso",
    "reviews.group.finished": "Terminado hoy",
    "reviews.status.point": "{n} punto",
    "reviews.status.points": "{n} puntos",
    "reviews.status.file": "{n} archivo",
    "reviews.status.files": "{n} archivos",
    "reviews.status.fixing": "{model} está arreglando {points} de la ronda {n} · {ago}",
    "reviews.status.fixingCi": "{model} está arreglando las comprobaciones fallidas · {ago}",
    "reviews.status.reviewing": "{model} está revisando la ronda {n} · {ago}",
    "reviews.status.ciPassed": "CI superada",
    "reviews.status.approvedBy": "aprobado por {model} en la ronda {n}",
    "reviews.status.outOfRounds": "Bloqueado: queda un punto abierto tras {n} rondas de revisión",
    "reviews.status.checks": "Esperando la CI · {done} de {total} comprobaciones listas",
    "reviews.status.merged": "Fusionado a las {time}",
    "reviews.status.closed": "Cerrado a las {time}",
    "reviews.status.asked": "Ronda {n} · la revisión pidió",
    "reviews.status.askedBy": "Ronda {n} · {model} pidió",
    "reviewer.nextReview": "A continuación · revisar #{n}",
    "reviewer.nextFix": "A continuación · arreglar #{n}",
    "reviewer.stopped": "Detenido por ti · {what}",
    "reviewer.waitsReview": "#{n} espera revisión",
    "reviewer.waitsFix": "#{n} espera un arreglo",
    "reviewer.stoppedLine": "No se ejecuta nada hasta que lo inicies",
    "reviewer.restingLine": "Todos los modelos de revisión descansan",
    "reviewer.waitingCi": "Esperando la CI de #{n}",
    "reviewer.ciLine": "Las comprobaciones siguen en marcha",
}

_FRENCH = {
    "app.tagline": "Votre compagnon local pour les PR",
    "home.hint": "Cliquez sur le renard pour ouvrir le panneau",
    "home.start": "Démarrer",
    "home.stop": "Arrêter",
    "home.builder": "Constructeur",
    "home.reviewer": "Relecteur",
    "home.stopping.fix": "Arrêt en cours… fin de la correction de #{n} par {model}",
    "home.stopping.review": "Arrêt en cours… fin de la revue de #{n} par {model}",
    "home.stopping.build": "Arrêt en cours… fin de la construction de #{n} par {model}",
    "home.nothingRuns": "Arrêté. Plus rien ne tourne.",
    "headline.off": "Pilote automatique désactivé",
    "headline.turn": "À vous",
    "headline.working": "Au travail",
    "headline.waiting": "En attente",
    "headline.review": "relit #{n}",
    "headline.fix": "corrige #{n}",
    "headline.build": "construit #{n}",
    "headline.ci": "la CI de #{n}",
    "headline.pickModels": "choisissez des modèles dans Paramètres",
    "headline.buildFailed": "Arrêté · la construction de #{n} a échoué",
    "headline.offline": "GitHub est injoignable",
    "headline.idle": "Inactif · rien à faire",
    "headline.checking": "Authentification · Vérification",
    "headline.signIn": "Authentification requise · Connectez-vous",
    "headline.error": "Erreur",
    "headline.stopped": "Pilote automatique arrêté",
    "footer.build": "Construit #{n} avec {model}",
    "footer.review": "Relit #{n} avec {model}",
    "footer.fix": "Corrige #{n} avec {model}",
    "footer.fix_ci": "Corrige la CI de #{n} avec {model}",
    "nextTask.stopped": "Arrêté par vous",
    "home.autoFollowOn": "Suivi auto activé",
    "home.autoFollowOff": "Suivi auto désactivé",
    "home.signInCommands": "Commandes de connexion",
    "home.openTerminal": "Ouvrir le terminal",
    "home.thirdRetry": "Troisième essai (en local)",
    "home.runRetry": "Lancer l'essai",
    "home.activity": "Activité",
    "home.noActivity": "Rien ne s'est encore passé.",
    "home.openQueue": "Ouvrir la file",
    "quota.header": "Offre OpenCode Go · en direct",
    "usage.header": "Utilisation",
    "usage.none": "Aucun modèle n'a tourné sur cette période.",
    "usage.today": "Aujourd'hui",
    "usage.week": "7 jours",
    "usage.runs": "{runs} exécutions",
    "usage.runsOne": "1 exécution",
    "usage.limited": "{limited} limitées",
    "usage.tokens": "{tokens} jetons",
    "usage.cached": "En cache : {read} lus, {write} écrits",
    "usage.costUnknown": "n/d",
    "usage.resting": "en pause jusqu'à {time}",
    "usage.note": (
        "Seules les exécutions de GitKeeper comptent. Coûts estimés ; "
        "un abonnement peut afficher 0 $."
    ),
    "quota.plan5h": "5 h",
    "quota.planWeek": "semaine",
    "quota.planMonth": "mois",
    "quota.percent": "{percent}% utilisé",
    "quota.reset": "réinitialisé {time}",
    "quota.resetUnknown": "réinitialisation inconnue",
    "quota.limitUnknown": "limite inconnue",
    "quota.updated": "Actualisé {time}",
    "quota.refresh": "Actualiser",
    "quota.stale": "Dernière lecture affichée ; les données en direct sont indisponibles.",
    "quota.error.missingKey": "Ajoutez une clé OpenCode Go dans Réglages pour voir l'usage.",
    "quota.error.unauthorized": "OpenCode Go a refusé la clé. Mettez-la à jour dans Réglages.",
    "quota.error.unreachable": "L'usage d'OpenCode Go est indisponible. Essayez Actualiser.",
    "quota.source.official": "officiel",
    "quota.source.server": "serveur",
    "reviews.unavailable": "revues indisponibles",
    "reviews.none": "aucune revue en attente",
    "reviews.offline": "hors ligne",
    "reviews.one": "{n} revue en attente",
    "reviews.many": "{n} revues en attente",
    "nav.home": "Accueil",
    "nav.reviews": "Revues",
    "nav.settings": "Réglages",
    "panel.close": "Fermer",
    "queue.empty": "aucune PR ouverte",
    "queue.one": "1 PR ouverte",
    "queue.many": "{n} PR ouvertes",
    "details.severity.build": "Construction arrêtée",
    "details.severity.review": "Revue bloquée",
    "details.severity.fix": "Correction bloquée",
    "details.severity.app": "GitKeeper s'est arrêté",
    "details.severity.warning": "Avertissement",
    "details.severity.info": "Remarque",
    "details.one": "1 problème",
    "details.many": "{n} problèmes",
    "details.happened": "Ce qui s'est passé",
    "details.next": "Ce que vous pouvez faire",
    "details.seen": "vu {n} fois",
    "details.solve": "Marquer comme résolu",
    "details.start": "Redémarrer",
    "details.signIn": "Se connecter",
    "details.models": "Ouvrir les réglages des modèles",
    "details.logs": "Ouvrir les journaux",
    "details.openPr": "Ouvrir la PR",
    "runs.title": "Exécutions des modèles",
    "runs.hint": "Cliquez sur une exécution pour voir sa réponse et son journal",
    "runs.empty": "Aucune exécution conservée pour l'instant.",
    "runs.copy": "Copier",
    "runs.time": "Heure",
    "runs.kind": "Type",
    "runs.task": "Tâche",
    "runs.model": "Modèle",
    "runs.result": "Résultat",
    "runs.tokens": "Jetons",
    "runs.cost": "Coût",
    "runs.kind.build": "construction",
    "runs.kind.review": "revue",
    "runs.kind.fix": "correction",
    "runs.result.ok": "terminée",
    "runs.result.limit": "limite atteinte",
    "runs.result.not_found": "modèle introuvable",
    "runs.result.timeout": "délai dépassé",
    "runs.result.failed": "échouée",
    "runs.result.stopped": "arrêtée",
    "diagnostics.back": "Retour",
    "diagnostics.title": "Diagnostic",
    "diagnostics.folder": "Ouvrir le dossier des journaux",
    "diagnostics.export": "Exporter",
    "settings.diagnostics.keep": "Conserver les réponses et journaux des modèles",
    "settings.diagnostics.keepHint": (
        "Seulement sur ce PC. Les clés et les jetons sont retirés avant."
    ),
    "settings.diagnostics.keepFor": "Conserver pendant",
    "settings.diagnostics.days": "{n} jours",
    "settings.diagnostics.used": "{n} Mo utilisés sur 200",
    "settings.diagnostics.folder": "Ouvrir le dossier",
    "settings.diagnostics.clear": "Effacer",
    "settings.diagnostics.clearTitle": "Effacer les diagnostics ?",
    "settings.diagnostics.clearWarning": (
        "Cela supprime les exécutions conservées et les journaux, et marque tous les problèmes "
        "comme résolus."
    ),
    "settings.diagnostics.cleared": "Effacé.",
    "settings.diagnostics.exported": "Exporté.",
    "settings.diagnostics.failed": "Échec : {error}",
    "settings.diagnostics.exportTitle": "Exporter les diagnostics",
    "settings.diagnostics.exportHint": (
        "Un fichier zip avec les journaux, les problèmes et des informations sur les "
        "exécutions. Rien n'est envoyé."
    ),
    "settings.diagnostics.exportReplies": "Inclure les réponses des modèles",
    "settings.diagnostics.saveAs": "Enregistrer sous",
    "diagnostics.problems": "Problèmes",
    "diagnostics.open": "Ouverts {n}",
    "diagnostics.solved": "Résolus",
    "diagnostics.empty": "Aucun problème. GitKeeper les listera ici si quelque chose échoue.",
    "diagnostics.all": "Tout le diagnostic",
    "runs.notKept": "Non conservé",
    "runs.unknown": "n/d",
    "details.show": "Détails",
    "details.about": "Détails : {what}",
    "details.tab.error": "Erreur",
    "details.tab.output": "Réponse du modèle",
    "details.tab.log": "Journal",
    "details.copy": "Copier le rapport",
    "details.notKept": "La réponse du modèle n'a pas été conservée.",
    "details.noLog": "Le journal n'a aucune ligne autour de ce moment.",
    "settings.repositories": "Dépôts",
    "settings.models": "Modèles",
    "settings.notifications": "Notifications",
    "settings.general": "Général",
    "settings.notifyWindows": "Notifications Windows",
    "settings.notifyWindowsHint": "Une PR est prête ou bloquée, ou le builder s'est arrêté",
    "settings.notifyLimits": "Me prévenir quand tous les modèles atteignent leur limite",
    "settings.repositoriesNote": "Tous les dépôts configurés sont surveillés.",
    "settings.ownerHint": (
        "L'auteur des PR que GitKeeper surveille. Les réglages suivent le compte GitHub "
        "connecté, pas le propriétaire du dépôt."
    ),
    "settings.ownerFollowed": ("Surveillance des PR de @{account}, le compte GitHub connecté."),
    "settings.sha256Note": (
        "Dépôts SHA-256 : les vérifications exigent actions/checkout v6.0.3 ou plus récent ; "
        "les versions antérieures ne récupèrent pas les commits de 64 hex."
    ),
    "settings.remove": "Retirer",
    "settings.repositoryPlaceholder": "propriétaire/dépôt ou URL GitHub",
    "settings.checksPlaceholder": "build, test",
    "settings.addRepository": "Ajouter un dépôt",
    "settings.edit": "Modifier",
    "settings.editNamed": "Modifier {name}",
    "settings.checksNone": "Aucune vérification requise, selon votre choix",
    "settings.checksOne": "1 vérification requise",
    "settings.checksMany": "{n} vérifications requises",
    "settings.postsReview": "publie l'état de sa revue",
    "settings.github": "GitHub : ",
    "settings.opencode": "OpenCode : ",
    "settings.goHeading": "Offre OpenCode Go sur l'accueil",
    "settings.goKey": "Clé API OpenCode Go",
    "settings.goKeySaved": "Clé enregistrée dans le Gestionnaire d'identification Windows.",
    "settings.goKeyReplace": "Remplacer la clé",
    "settings.goKeyCleared": "Clé effacée.",
    "settings.goKeySaveFailed": (
        "Impossible d'enregistrer la clé dans le Gestionnaire d'identification Windows."
    ),
    "settings.goKeyClearFailed": (
        "Impossible de retirer la clé du Gestionnaire d'identification Windows."
    ),
    "settings.goKeyMissing": "Aucune clé",
    "settings.goKeySaveAccessible": "Enregistrer la clé API OpenCode Go",
    "settings.goKeyClearAccessible": "Effacer la clé API OpenCode Go",
    "settings.checkAgain": "Vérifier à nouveau",
    "home.enginesReady": "GitHub et vos moteurs sont prêts : {engines}.",
    "home.engineNoModels": "Aucun modèle. Connectez-vous avec : {command}",
    "settings.addModel.test": "Tester",
    "settings.addModel.name": "Nom du modèle",
    "settings.addModel.replies": "Répond",
    "settings.addModel.reviewWrite": "Le mode revue a refusé une écriture",
    "settings.addModel.testedWith": "Testé avec {label} {version}",
    "settings.addModel.reviewOnly": (
        "Pour l'instant, {label} peut seulement relire ; il ne peut pas être ajouté "
        "à « Construire et corriger »."
    ),
    "settings.addModel.add": "Ajouter à « {list} »",
    "settings.addModel.choose": "Choisir un modèle",
    "settings.addModel.testing": "Test en cours…",
    "settings.addModel.instead": "L'utiliser pour Revue",
    "settings.addModel.reviewTag": "Revue seulement",
    "settings.addModel.testHint": "Saisissez son nom dans {label}, puis testez-le une fois.",
    "settings.addModel.empty": "OpenCode n'a pas de modèles. Connectez-vous, puis actualisez.",
    "settings.engines": "Moteurs",
    "settings.enginesHint": "Chaque outil a sa connexion; GitKeeper ne stocke jamais ses clés.",
    "settings.engineMissing": "Non installé",
    "settings.engineUpdate": "Mise à jour nécessaire",
    "settings.engineRepair": "Réparation nécessaire",
    "settings.engineSignedIn": "Connecté à {providers} · {n} modèles",
    "settings.engineModels": "Installé · {n} modèles",
    "settings.engineTestedOne": "Installé · 1 modèle testé",
    "settings.engineTestedMany": "Installé · {n} modèles testés",
    "settings.engineHowInstall": "Comment installer",
    "settings.engineHowUpdate": "Comment mettre à jour",
    "settings.engineHowRepair": "Comment réparer",
    "settings.signIn": "Se connecter",
    "settings.signOut": "Se déconnecter",
    "settings.signOutTitle": "Se déconnecter de GitHub CLI",
    "settings.signOutWarning": (
        "Se déconnecter de GitHub CLI ? D'autres outils locaux perdront aussi leur accès."
    ),
    "settings.configOwner": "Surveillance des PR de @{owner}",
    "settings.motion": "Préférence de mouvement",
    "settings.motionSystem": "système",
    "settings.motionReduced": "réduit",
    "settings.motionDisabled": "désactivé",
    "settings.updates": "Mises à jour",
    "settings.check": "Vérifier",
    "settings.signedInAs": "Connecté en tant que {account}",
    "settings.checkForUpdates": "Rechercher des mises à jour",
    "settings.updateNow": "Mettre à jour",
    "settings.openRelease": "Ouvrir la page de version",
    "settings.autopilot": "Pilote automatique",
    "settings.catalogHint": (
        "  Lancez `opencode auth login` pour un fournisseur, puis Actualiser les modèles."
    ),
    "settings.reviewModels": "Revue",
    "settings.reviewModelsHint": "Lecture seule. Un modèle de revue ne change jamais le code.",
    "settings.modelReady": "Prêt",
    "settings.modelBack": "Retour {time}",
    "settings.noReviewModels": (
        "Aucun de vos modèles de revue n'est disponible. Choisissez des modèles ci-dessous."
    ),
    "settings.noWorkerModels": (
        "Aucun de vos modèles de travail n'est disponible. Choisissez des modèles ci-dessous."
    ),
    "settings.skippedModels": "Ignorés, non disponibles : {models}",
    "settings.notInPlan": "absent de votre liste de modèles",
    "settings.moveUpNamed": "Monter {name}",
    "settings.moveDownNamed": "Descendre {name}",
    "settings.removeNamed": "Retirer {name}",
    "settings.addModel": "Ajouter un modèle",
    "settings.fixModels": "Construire et corriger",
    "settings.fixModelsHint": (
        "Essayés de haut en bas. Le suivant prend le relais en cas de limite ou de délai dépassé."
    ),
    "settings.refresh": "Actualiser les modèles",
    "settings.save": "Enregistrer",
    "settings.unsavedOne": "1 modification non enregistrée",
    "settings.unsavedMany": "{n} modifications non enregistrées",
    "settings.reset": "Rétablir le fichier de configuration",
    "reviews.autopilotState": "Pilote automatique : {state}",
    "reviews.building": "construit #{n}",
    "reviews.stateOn": "actif",
    "reviews.statePaused": "en pause",
    "reviews.resting": "Au repos : {models}",
    "reviews.sessionUnavailable": "Les revues sont indisponibles dans cette session.",
    "reviews.empty": "Aucune revue en attente.",
    "reviews.copied": "Copié",
    "reviews.focus": "suivi",
    "reviews.chip.fixing": "Correction",
    "reviews.chip.reviewing": "Revue en cours",
    "reviews.chip.ciRunning": "CI en cours",
    "reviews.chip.upNext": "À suivre",
    "reviews.action.byHand": "Faire à la main",
    "reviews.byHandWarning": "GitKeeper peut s'en occuper à tout moment.",
    "reviews.less": "Moins",
    "reviews.owner.accessible": "PR {pr}, {chip}, {line}",
    "reviews.owner.minute": "{n} minute",
    "reviews.owner.minutes": "{n} minutes",
    "onItsWay.title": "En route",
    "onItsWay.line": "{model} construit cette tâche. Sa PR apparaîtra ici à la fin.",
    "onItsWay.build": "Construction",
    "onItsWay.review": "Revue",
    "reviews.step.fix": "Correction",
    "onItsWay.accessible": "En route, {repo} issue {n}, {title}, construction avec {model}, {time}",
    "reviews.owner.runningFix": "{model} corrige ceci maintenant · {time}",
    "reviews.owner.runningReview": "{model} relit ceci maintenant · {time}",
    "reviews.owner.stopped": "GitKeeper est arrêté. Démarrez-le sur l'accueil ou "
    "faites-le à la main.",
    "reviews.owner.restingReview": "Tous les modèles de revue sont en pause jusqu'à {time}. "
    "Attendez ou faites-le à la main.",
    "reviews.owner.restingFix": "Tous les modèles de correction sont en pause jusqu'à {time}. "
    "Attendez ou faites-le à la main.",
    "reviews.owner.waitingCi": "En attente de la CI",
    "reviews.owner.nextReview": "GitKeeper s'occupe de la revue ensuite · ronde {n} sur {max}",
    "reviews.owner.noBuildModel": "Attend un modèle de construction. "
    "Configurez-en un dans Réglages ou corrigez à la main.",
    "reviews.owner.nextFix": "GitKeeper corrige ensuite · {points}",
    "reviews.owner.nextCiFix": "GitKeeper corrige les vérifications en échec ensuite · "
    "tentative {n} sur {max}",
    "reviews.verdictPlaceholder": "Collez la réponse du relecteur — la ligne VERDICT: est lue",
    "reviews.workerPrompt": "Consigne pour l'agent",
    "fox.open": "Ouvrir le panneau GitKeeper",
    "app.switchAccount": "Changer de compte",
    "home.activityLog": "Journal d’activité",
    "reviews.waiting": "Revue en attente",
    "reviews.forPr": "{label}, PR #{n}",
    "reviews.headAccessible": "Commit actuel {sha}",
    "reviews.verdict": "Verdict de la revue",
    "reviews.promptExpand": "Afficher la consigne pour l'agent",
    "reviews.promptCollapse": "Masquer la consigne pour l'agent",
    "reviews.action.packet": "Copier le dossier de revue",
    "reviews.action.verdict": "Enregistrer le verdict",
    "reviews.action.ciPrompt": "Copier la consigne de correction CI",
    "reviews.action.workerPrompt": "Copier la consigne de l'agent",
    "reviews.action.merge": "Fusionner",
    "reviews.action.merging": "Fusion en cours…",
    "reviews.action.reset": "Réinitialiser",
    "reviews.action.reReview": "Relancer la revue",
    "merge.title": "Fusionner #{n} dans {base} ?",
    "merge.titleOnly": "Fusionner #{n} ?",
    "merge.change": "Changement",
    "merge.review": "Revue",
    "merge.ci": "CI",
    "merge.commit": "Commit",
    "merge.approvedBy": "Approuvé par {model} à la ronde {n}",
    "merge.approved": "Approuvé à la ronde {n}",
    "merge.checks": "{passed} vérifications réussies sur {total}",
    "merge.checksOne": "1 vérification réussie",
    "merge.checksPartial": "{passed} sur {total} réussies",
    "merge.checksMissing": "{checks} ne s'est jamais lancé",
    "merge.checksFailed": "{checks} a échoué",
    "merge.checksUnavailable": "GitHub est injoignable",
    "merge.checking": "Vérification…",
    "merge.reviewedCommit": "{sha}, celui qui a été relu",
    "reviews.cancel": "Annuler",
    "state.signedIn": "connecté",
    "state.signedOut": "non connecté",
    "state.unknown": "inconnu",
    "phase.ci_pending": "CI en attente",
    "phase.ci_failed": "CI échouée",
    "phase.review_needed": "revue nécessaire",
    "phase.awaiting_verdict": "en attente du verdict",
    "phase.changes_requested": "modifications demandées",
    "phase.ready_to_merge": "prête à fusionner",
    "phase.blocked": "bloquée",
    "phase.done": "terminée",
    "blocked.ci_attempts_exhausted": (
        "La CI échoue encore après 3 tentatives. Poussez un correctif ou cliquez sur "
        "Réinitialiser pour 3 de plus."
    ),
    "blocked.review_rounds_exhausted": (
        "La revue demande encore des modifications après 3 tours. Cliquez sur Réinitialiser pour "
        "3 de plus."
    ),
    "blocked.ci_infrastructure": (
        "La CI s'est arrêtée avant de tester le code. Relancez les tâches échouées sur GitHub."
    ),
    "blocked.sha256_checkout": (
        "La CI ne peut pas récupérer ce dépôt SHA-256. Utilisez actions/checkout v6.0.3 ou "
        "plus récent."
    ),
    "blocked.checks_missing": (
        "Ces vérifications requises n'ont jamais démarré : {checks}. Comparez leurs noms dans "
        "les réglages avec le workflow GitHub."
    ),
    "blocked.worker_no_progress": (
        "L'agent a essayé deux fois sans rien pousser. Poussez un correctif ou cliquez sur "
        "Réinitialiser."
    ),
    "blocked.size_cap": (
        "Le correctif demande environ {size} lignes ; la limite est de {limit}. Répartissez le "
        "travail dans un second ticket ou poussez vous-même un correctif plus petit."
    ),
    "blocked.review_failing": (
        "La revue automatique a échoué 3 fois. Vérifiez les modèles de revue dans les "
        "réglages, puis cliquez sur Réinitialiser."
    ),
    "blocked.review_unreadable": (
        "La revue automatique n'a pas donné de verdict clair. Cliquez sur Réinitialiser pour "
        "recommencer."
    ),
    "blocked.asks_missing": (
        "Le relecteur n'a pas dit si ces demandes précédentes sont faites : {asks}. Cliquez "
        "sur Réinitialiser pour recommencer."
    ),
    "blocked.asks_invalid": (
        "La liste ASKS du suivi était invalide : {asks}. Cliquez sur Réinitialiser pour "
        "recommencer."
    ),
    "autopilot.off": "pilote automatique désactivé",
    "autopilot.paused": "pilote automatique en pause",
    "autopilot.stopped": "pilote automatique arrêté",
    "autopilot.starting": "démarrage du pilote",
    "autopilot.idle": "inactif : rien à faire",
    "update.unavailable": "La vérification des mises à jour n'est pas disponible ici.",
    "update.notChecked": "Pas encore vérifié.",
    "update.checking": "Recherche de mises à jour…",
    "update.updating": "Mise à jour…",
    "update.dirty": "Modifications locales — mettez à jour manuellement.",
    "update.noUpstream": "Cette copie n'a pas de branche amont.",
    "update.noRelease": "Aucune version publiée pour l'instant.",
    "update.releaseAvailable": "{tag} est disponible.",
    "update.packagedCurrent": "À jour.",
    "update.current": "À jour par rapport à {upstream}.",
    "update.behindOne": "1 commit de retard sur {upstream}. Mettez à jour, puis redémarrez.",
    "update.behindMany": "{n} commits de retard sur {upstream}. Mettez à jour, puis redémarrez.",
    "update.ahead": "La version locale est en avance sur {upstream}.",
    "update.checkFailed": "Impossible de vérifier les mises à jour : {error}",
    "update.updateFailed": "Impossible de mettre à jour : {error}",
    "update.updated": "Mis à jour vers {sha} — redémarrez GitKeeper.",
    "update.updatedReinstall": (
        "Mis à jour vers {sha}. Les dépendances ont changé : "
        "relancez pip install -e (README → Development), puis redémarrez GitKeeper."
    ),
    "update.download": (
        "Téléchargez la version depuis GitHub ; elle ne peut pas se mettre à jour seule."
    ),
    "settings.language": "Langue",
    "setup.title": "Configurer GitKeeper",
    "setup.hint": (
        "Premier lancement : saisissez votre propriétaire GitHub, un dépôt et ses "
        "vérifications requises."
    ),
    "setup.owner": "Propriétaire",
    "setup.repository": "URL du dépôt",
    "setup.checks": (
        'Vérifications requises (séparées par des virgules, "a, b" si le nom en contient)'
    ),
    "setup.noChecks": "Aucune vérification requise (ce dépôt n’a pas de CI)",
    "setup.checksRequired": (
        "Indiquez au moins une vérification requise ou cochez « Aucune vérification requise »."
    ),
    "setup.checksUnclosedQuote": (
        "Une vérification requise commence par un guillemet qui n’est pas fermé."
    ),
    "setup.save": "Enregistrer et redémarrer",
    "setup.saveAccessible": "Enregistrer la première configuration",
    "setup.saved": "Enregistré. Redémarrez GitKeeper pour utiliser la nouvelle configuration.",
    "config.enterRepository": "Saisissez un dépôt comme owner/repo ou une URL GitHub.",
    "config.enterOwnerRepo": "Saisissez owner/repo.",
    "config.invalidRepository": "{repository} n'est pas un propriétaire/dépôt GitHub valide.",
    "config.githubUrlsOnly": "Seules les URL de dépôt ou de PR github.com sont acceptées.",
    "config.urlNeedsRepository": "L'URL doit indiquer un dépôt : https://github.com/owner/repo",
    "config.urlKinds": "Seules les URL de dépôt, tree ou pull request sont acceptées.",
    "config.prNumber": "Le numéro de pull request manque ou n'est pas valide.",
    "config.checksPerRepository": (
        "required_checks doit contenir des noms non vides pour chaque dépôt."
    ),
    "config.checksUnwatched": (
        "required_checks cite {repository}, qui n’est pas surveillé. Dans config.toml, "
        "ajoutez-le à repositories ou supprimez sa ligne sous [required_checks]."
    ),
    "config.checksMissing": (
        "required_checks n’a pas de ligne pour {repository} : ses vérifications manquent. "
        "Dans config.toml, ajoutez-en une sous [required_checks] ; [] signifie aucune."
    ),
    "config.ownerLogin": "owner doit être un identifiant GitHub valide.",
    "config.models": "{field} doit contenir des chaînes fournisseur/modèle uniques.",
    "tray.show": "Afficher GitKeeper",
    "tray.quit": "Quitter GitKeeper",
    "start.noAnswer": "GitKeeper est déjà ouvert, mais ne répond pas. Réessayez dans un instant.",
    "start.failed": (
        "GitKeeper n'a pas pu démarrer.\n\n{reason}\n\nFichier : {file}\n\n"
        "Corrigez ou restaurez ce fichier, puis relancez GitKeeper."
    ),
    "notify.approvedBy": "La CI est passée et {model} l'a approuvée.",
    "notify.approved": "La CI est passée et la revue l'a approuvée.",
    "notify.reviewLimit": "Tous les modèles de revue ont atteint leur limite",
    "notify.buildLimit": "Tous les modèles de construction ont atteint leur limite",
    "notify.limitUntil": "GitKeeper reprend à {time}.",
    "nextTask.start": "Démarrer le builder",
    "nextTask.paused": "Le pilote automatique est désactivé. Activez-le pour construire.",
    "nextTask.signingIn": "En attente de la connexion",
    "nextTask.signIn": "Connectez-vous pour construire",
    "nextTask.noPrompt": "Aucun prompt worker disponible.",
    "build.title": "Construire {repository} #{n} ?",
    "build.task": "Tâche",
    "build.model": "Modèle",
    "build.then": "{first}, puis {second}",
    "build.branch": "Branche",
    "build.result": "Résultat",
    "build.onePr": "Un PR. Il ne fusionne jamais tout seul.",
    "nextTask.busy": "Le builder est en cours.",
    "builder.stuck": "#{n} est peut-être bloqué",
    "builder.stuckLine": "Aucun signe de vie depuis 5 min · arrêt à {timeout} min",
    "builder.building": "Construction de #{n} · {title}",
    "queuePage.title": "File",
    "queuePage.back": "Retour",
    "queuePage.mixed": "Mélangée",
    "queuePage.grouped": "Par dépôt",
    "queuePage.loading": "Chargement",
    "queuePage.waiting": "{n} en attente",
    "queuePage.waitingIn": "{n} en attente dans {repositories} dépôts",
    "queuePage.next": "Suivante",
    "queuePage.ready": "prête",
    "queuePage.new": "Nouvelle",
    "queuePage.stale": "Non actualisée",
    "queuePage.blockedBy": "Bloquée par {n}",
    "queuePage.row": "{position} sur {total}, {repository} ticket {n}, {title}, {state}",
    "queuePage.filter": "Filtrer les tâches",
    "queuePage.show": "Afficher {repository}",
    "queuePage.parked": "En réserve : {n} tickets queued. GitKeeper ne les choisira pas.",
    "queuePage.parkedOne": "En réserve : 1 ticket queued. GitKeeper ne le choisira pas.",
    "queuePage.empty": "Aucune tâche ouverte. Ajoutez le label task à un ticket.",
    "queuePage.allBlocked": "Chaque tâche est bloquée par un autre ticket.",
    "queuePage.noMatch": "Aucune tâche ne correspond au filtre.",
    "queuePage.offline": "GitHub est injoignable.",
    "queuePage.offlineSince": "GitHub est injoignable. Voici la file de {time}.",
    "queuePage.retry": "Réessayer",
    "queuePage.now": "En cours",
    "queuePage.more": "Plus",
    "queuePage.open": "Ouvrir sur GitHub",
    "queuePage.copied": "Prompt de l'agent copié",
    "queuePage.noPrompt": "Ce dépôt n'a pas de prompt de tâche",
    "queuePage.saved": "Enregistré",
    "queuePage.undo": "Annuler",
    "queuePage.pickedUp": "Tâche saisie. Les flèches la déplacent, Espace la dépose, Échap annule.",
    "queuePage.moveToTop": "Placer en premier",
    "queuePage.moveUp": "Monter",
    "queuePage.moveDown": "Descendre",
    "queuePage.moveToBottom": "Placer en dernier",
    "queuePage.arrange": "Organiser",
    "queuePage.arrange.oldest": "Les plus anciennes d'abord",
    "queuePage.arrange.take_turns": "À tour de rôle",
    "queuePage.arrange.by_repository": "Dépôt par dépôt",
    "queuePage.arrange.ready_first": "Tâches prêtes d'abord",
    "queuePage.moved": "{task} déplacé en {position} sur {total}",
    "queuePage.movedTo": "Déplacé en {position} sur {total}",
    "queuePage.arranged": "Ordre modifié",
    "queuePage.undone": "Ordre rétabli",
    "queue.openedToday": "ouverte aujourd'hui",
    "queue.openedYesterday": "ouverte hier",
    "queue.openedDays": "ouverte il y a {n} jours",
    "builder.secondsAgo": "il y a {n} s",
    "builder.minutesAgo": "il y a {n} min",
    "builder.stopped": "La construction de #{n} s'est arrêtée",
    "builder.pickModels": "Aucun modèle de construction. Choisissez-en un (Réglages).",
    "builder.off": "Les constructions sont désactivées",
    "builder.off.missing": "{engine} construit et corrige, et n'est pas installé",
    "builder.off.signedOut": "{engine} construit et corrige, et n'est pas connecté",
    "builder.noModel": "Aucun modèle de construction",
    "builder.noModelLine": "Choisissez-en un dans Réglages",
    "builder.resting": "Modèles de retour à {time}",
    "builder.restingLine": "Tous les modèles de construction sont en pause",
    "builder.waiting": "En attente de #{n} · toutes les tâches sont bloquées",
    "builder.waitingLine": "Réordonnez ou débloquez une tâche dans la file",
    "builder.queue": "File · {n}",
    "builder.then": "Ensuite {tasks}",
    "builder.skippedOne": "1 tâche bloquée ignorée : {tasks}",
    "builder.skipped": "{n} tâches bloquées ignorées : {tasks}",
    "builder.ready": "À suivre #{n} · {title}",
    "builder.readyLine": "Sur la branche {branch}",
    "builder.empty": "Rien à construire",
    "builder.emptyLine": "Étiquetez un ticket « task » et il rejoint la file",
    "builder.tookOver": "a pris le relais de {model}",
    "problem.review.unreadable.title": "La réponse de la revue est illisible",
    "problem.review.unreadable.step": (
        "Cliquez sur Réinitialiser pour relancer la revue. Si cela se répète avec ce modèle, "
        "descendez-le dans la liste des modèles de revue."
    ),
    "problem.review.asks_missing.title": "Une réponse de revue a oublié une demande précédente",
    "problem.review.asks_missing.step": (
        "Cliquez sur Réinitialiser pour relancer la revue. Si cela se répète avec ce modèle, "
        "descendez-le dans la liste des modèles de revue."
    ),
    "problem.review.failing.title": "La revue automatique a échoué 3 fois",
    "problem.review.failing.step": (
        "Vérifiez les modèles de revue dans les réglages, puis cliquez sur Réinitialiser."
    ),
    "problem.review.model_failed.title": "Un modèle a échoué pendant une revue",
    "problem.review.model_failed.step": (
        "Attendez le prochain essai, qui démarre tout seul. Si ce modèle échoue encore, "
        "descendez-le dans la liste des modèles de revue."
    ),
    "problem.review.models_resting.title": "Tous les modèles de revue sont en pause",
    "problem.review.models_resting.step": (
        "Attendez le retour de l'un d'eux ou ajoutez un modèle d'un autre fournisseur dans les "
        "réglages."
    ),
    "problem.model.limit.title": "Un modèle a atteint sa limite d'utilisation",
    "problem.model.limit.step": (
        "Attendez le renouvellement de sa limite ou ajoutez un modèle d'un autre fournisseur dans "
        "les réglages."
    ),
    "problem.model.timeout.title": "Un modèle a pris trop de temps et a été arrêté",
    "problem.model.timeout.step": (
        "Laissez GitKeeper réessayer. Si ce modèle est souvent trop lent, descendez-le dans sa "
        "liste dans les réglages."
    ),
    "problem.opencode.version.title": (
        "GitKeeper ne peut pas utiliser la version d'OpenCode installée"
    ),
    "problem.opencode.version.step": (
        "Installez la version 1 d'OpenCode, puis cliquez sur Démarrer."
    ),
    "problem.worker.failed.title": "Un modèle n'a pas pu terminer une correction",
    "problem.worker.failed.step": (
        "Ouvrez le journal pour voir pourquoi. Si ce modèle échoue encore, descendez-le dans les "
        "modèles de correction des réglages."
    ),
    "problem.worker.no_push.title": "Un modèle a terminé sans pousser de correction",
    "problem.worker.no_push.step": (
        "Ouvrez la PR pour voir ce qui reste demandé. Poussez vous-même une correction, ou "
        "cliquez sur Réinitialiser si la PR est bloquée."
    ),
    "problem.crash.thread.title": "Le travail en arrière-plan de GitKeeper s'est arrêté",
    "problem.crash.thread.step": (
        "Cliquez sur Démarrer pour reprendre. S'il s'arrête encore, ouvrez le journal pour voir "
        "pourquoi."
    ),
    "problem.ci.infra.title": "La CI a échoué pour une raison extérieure au code",
    "problem.ci.infra.step": (
        "Ouvrez la PR et relancez sur GitHub les vérifications en échec. Cliquez ensuite sur "
        "Réinitialiser."
    ),
    "problem.review.rounds.title": "Les revues demandent encore des modifications après 3 tours",
    "problem.review.rounds.step": (
        "Cliquez sur Réinitialiser pour 3 tours de plus. Si vous poussez vous-même un correctif, "
        "cliquez ensuite sur Réinitialiser."
    ),
    "problem.fix.size.title": "Le correctif est trop gros pour une seule PR",
    "problem.fix.size.step": (
        "Poussez vous-même un correctif plus petit. Ou déplacez une partie du travail dans un "
        "second ticket, puis cliquez sur Réinitialiser."
    ),
    "problem.ci.attempts.title": "La CI échoue encore après 3 tentatives de correction",
    "problem.ci.attempts.step": (
        "Poussez vous-même un correctif, ou cliquez sur Réinitialiser pour 3 tentatives de plus."
    ),
    "problem.ci.missing.title": "Des vérifications requises n'ont jamais démarré",
    "problem.ci.missing.step": (
        "Comparez les noms des vérifications requises dans les réglages avec le workflow GitHub. "
        "Corrigez-les, puis cliquez sur Réinitialiser."
    ),
    "problem.ci.checkout.title": "La CI n'a pas pu récupérer le dépôt",
    "problem.ci.checkout.step": (
        "Utilisez actions/checkout v6.0.3 ou plus récent dans le workflow, et poussez ce "
        "changement sur la PR."
    ),
    "problem.github.auth.title": "GitHub a refusé votre connexion",
    "problem.github.auth.step": "Reconnectez-vous à GitHub, puis cliquez sur Démarrer.",
    "problem.github.unavailable.title": "GitHub est injoignable",
    "problem.github.unavailable.step": (
        "Vérifiez votre connexion internet. GitKeeper réessaie tout seul."
    ),
    "problem.github.repository_missing.title": "Impossible de trouver {repository}",
    "problem.github.repository_missing.step": (
        "Corrigez le nom dans Paramètres, Dépôts, ou supprimez-le."
    ),
    "problem.github.stale_head.title": "La PR a reçu de nouveaux commits entre-temps",
    "problem.github.stale_head.step": (
        "Attendez la fin de ses vérifications. GitKeeper relit ensuite le dernier commit."
    ),
    "problem.github.merge_refused.title": "GitHub a refusé la fusion",
    "problem.github.merge_refused.step": (
        "Ouvrez la PR pour voir ce qui manque, par exemple une vérification ou un conflit. "
        "Corrigez-le, puis fusionnez à nouveau."
    ),
    "problem.workspace.error.title": "GitKeeper n'a pas pu préparer sa copie du dépôt",
    "problem.workspace.error.step": (
        "Ouvrez le journal pour voir ce qui a échoué. Vérifiez l'espace disque et votre connexion "
        "à GitHub, puis cliquez sur Démarrer."
    ),
    "problem.storage.error.title": "GitKeeper n'a pas pu lire ou enregistrer ses données",
    "problem.storage.error.step": (
        "Vérifiez l'espace disque et fermez toute autre fenêtre GitKeeper, puis cliquez sur "
        "Démarrer."
    ),
    "problem.builder.failed.title": "La construction d'une tâche a échoué",
    "problem.builder.failed.step": (
        "Ouvrez le journal pour voir pourquoi, puis cliquez sur Démarrer le builder pour réessayer."
    ),
    "problem.unknown.title": "Un problème est survenu",
    "problem.unknown.step": (
        "Ouvrez le journal pour voir les détails. Si le travail s'est arrêté, cliquez sur "
        "Démarrer pour reprendre."
    ),
    "reviewer.fixingCi": "Correction de la CI de #{n}",
    "reviewer.fixing": "Correction de #{n} · {points}",
    "reviewer.point": "{n} point de revue",
    "reviewer.points": "{n} points de revue",
    "reviewer.reviewing": "Revue de #{n} · {title}",
    "reviewer.attempt": "essai {n} sur {max}",
    "reviewer.round": "ronde {n} sur {max}",
    "reviewer.buildModel": "corrige avec un modèle de construction",
    "reviewer.stuckLine": "Aucun signe de vie depuis 5 min",
    "step.none": "En cours · {engine} n'indique pas ses étapes",
    "reviewer.idle": "Aucune PR ouverte",
    "reviewer.idleLine": "Les revues commencent quand la CI passe",
    "reviewer.ready": "#{n} est prête à fusionner",
    "reviewer.approved": "approuvée à la ronde {n}",
    "reviewer.merge": "Relire et fusionner",
    "reviewer.blocked": "#{n} est bloquée",
    "reviewer.outOfRounds": "Point ouvert après {n} rondes de revue",
    "reviews.why": "Pourquoi ?",
    "reviews.whyBlocked": "Pourquoi la PR {n} est bloquée",
    "reviews.blocked": "Bloquée : {line}",
    "reviews.group.needsYou": "À vous de jouer",
    "reviews.group.inProgress": "En cours",
    "reviews.group.finished": "Terminé aujourd'hui",
    "reviews.status.point": "{n} point",
    "reviews.status.points": "{n} points",
    "reviews.status.file": "{n} fichier",
    "reviews.status.files": "{n} fichiers",
    "reviews.status.fixing": "{model} corrige {points} de la ronde {n} · {ago}",
    "reviews.status.fixingCi": "{model} corrige les vérifications en échec · {ago}",
    "reviews.status.reviewing": "{model} fait la revue de la ronde {n} · {ago}",
    "reviews.status.ciPassed": "CI réussie",
    "reviews.status.approvedBy": "approuvée par {model} à la ronde {n}",
    "reviews.status.outOfRounds": "Bloquée : il reste un point ouvert après {n} rondes de revue",
    "reviews.status.checks": "En attente de la CI · {done} vérifications sur {total} terminées",
    "reviews.status.merged": "Fusionnée à {time}",
    "reviews.status.closed": "Fermée à {time}",
    "reviews.status.asked": "Ronde {n} · la revue a demandé",
    "reviews.status.askedBy": "Ronde {n} · {model} a demandé",
    "reviewer.nextReview": "À suivre · revue de #{n}",
    "reviewer.nextFix": "À suivre · correction de #{n}",
    "reviewer.stopped": "Arrêté par vous · {what}",
    "reviewer.waitsReview": "#{n} attend une revue",
    "reviewer.waitsFix": "#{n} attend une correction",
    "reviewer.stoppedLine": "Rien ne tourne tant que vous ne démarrez pas",
    "reviewer.restingLine": "Tous les modèles de revue sont en pause",
    "reviewer.waitingCi": "En attente de la CI de #{n}",
    "reviewer.ciLine": "Les vérifications sont encore en cours",
}

_GERMAN = {
    "app.tagline": "Dein lokaler PR-Begleiter",
    "home.hint": "Klicke auf den Fuchs, um das Panel zu öffnen",
    "home.start": "Starten",
    "home.stop": "Stoppen",
    "home.builder": "Builder",
    "home.reviewer": "Reviewer",
    "home.stopping.fix": "Wird gestoppt… der Fix von #{n} mit {model} endet",
    "home.stopping.review": "Wird gestoppt… das Review von #{n} mit {model} endet",
    "home.stopping.build": "Wird gestoppt… der Bau von #{n} mit {model} endet",
    "home.nothingRuns": "Gestoppt. Es läuft nichts mehr.",
    "headline.off": "Autopilot aus",
    "headline.turn": "Du bist dran",
    "headline.working": "Arbeitet",
    "headline.waiting": "Wartet",
    "headline.review": "prüft #{n}",
    "headline.fix": "behebt #{n}",
    "headline.build": "baut #{n}",
    "headline.ci": "CI von #{n}",
    "headline.pickModels": "wähle Modelle in den Einstellungen",
    "headline.buildFailed": "Gestoppt · der Bau von #{n} ist fehlgeschlagen",
    "headline.offline": "GitHub ist nicht erreichbar",
    "headline.idle": "Bereit · nichts zu tun",
    "headline.checking": "Anmeldung · wird geprüft",
    "headline.signIn": "Anmeldung nötig · Bitte anmelden",
    "headline.error": "Fehler",
    "headline.stopped": "Autopilot gestoppt",
    "footer.build": "Baut #{n} mit {model}",
    "footer.review": "Prüft #{n} mit {model}",
    "footer.fix": "Behebt #{n} mit {model}",
    "footer.fix_ci": "Behebt die CI von #{n} mit {model}",
    "nextTask.stopped": "Von dir gestoppt",
    "home.autoFollowOn": "Auto-Follow an",
    "home.autoFollowOff": "Auto-Follow aus",
    "home.signInCommands": "Anmeldebefehle",
    "home.openTerminal": "Terminal öffnen",
    "home.thirdRetry": "Dritter Versuch (lokal)",
    "home.runRetry": "Versuch starten",
    "home.activity": "Aktivität",
    "home.noActivity": "Bisher ist nichts passiert.",
    "home.openQueue": "Warteschlange öffnen",
    "quota.header": "OpenCode-Go-Plan · live",
    "usage.header": "Nutzung",
    "usage.none": "In dieser Zeit lief kein Modell.",
    "usage.today": "Heute",
    "usage.week": "7 Tage",
    "usage.runs": "{runs} Läufe",
    "usage.runsOne": "1 Lauf",
    "usage.limited": "{limited} begrenzt",
    "usage.tokens": "{tokens} Tokens",
    "usage.cached": "Im Cache: {read} gelesen, {write} geschrieben",
    "usage.costUnknown": "k. A.",
    "usage.resting": "pausiert bis {time}",
    "usage.note": "Zählt nur Läufe von GitKeeper. Kosten sind Schätzungen; Abos können $0 zeigen.",
    "quota.plan5h": "5 Std.",
    "quota.planWeek": "Woche",
    "quota.planMonth": "Monat",
    "quota.percent": "{percent}% verbraucht",
    "quota.reset": "Reset {time}",
    "quota.resetUnknown": "Reset unbekannt",
    "quota.limitUnknown": "Limit unbekannt",
    "quota.updated": "Aktualisiert {time}",
    "quota.refresh": "Aktualisieren",
    "quota.stale": "Letzter Stand wird angezeigt; Live-Daten sind nicht verfügbar.",
    "quota.error.missingKey": "Füge in den Einstellungen einen OpenCode-Go-Schlüssel hinzu.",
    "quota.error.unauthorized": "OpenCode Go hat den Schlüssel abgelehnt. Aktualisiere ihn.",
    "quota.error.unreachable": "OpenCode-Go-Nutzung ist nicht verfügbar. Versuche Aktualisieren.",
    "quota.source.official": "offiziell",
    "quota.source.server": "Server",
    "reviews.unavailable": "Reviews nicht verfügbar",
    "reviews.none": "keine Reviews in der Warteschlange",
    "reviews.offline": "offline",
    "reviews.one": "{n} Review wartet",
    "reviews.many": "{n} Reviews warten",
    "nav.home": "Start",
    "nav.reviews": "Reviews",
    "nav.settings": "Einstellungen",
    "panel.close": "Schließen",
    "queue.empty": "keine offenen PRs",
    "queue.one": "1 offener PR",
    "queue.many": "{n} offene PRs",
    "details.severity.build": "Build gestoppt",
    "details.severity.review": "Review blockiert",
    "details.severity.fix": "Fix blockiert",
    "details.severity.app": "GitKeeper gestoppt",
    "details.severity.warning": "Warnung",
    "details.severity.info": "Hinweis",
    "details.one": "1 Problem",
    "details.many": "{n} Probleme",
    "details.happened": "Was passiert ist",
    "details.next": "Was du tun kannst",
    "details.seen": "{n}-mal aufgetreten",
    "details.solve": "Als gelöst markieren",
    "details.start": "Erneut starten",
    "details.signIn": "Anmelden",
    "details.models": "Modell-Einstellungen öffnen",
    "details.logs": "Protokolle öffnen",
    "details.openPr": "PR öffnen",
    "runs.title": "Modellläufe",
    "runs.hint": "Klicke auf einen Lauf, um Antwort und Protokoll zu sehen",
    "runs.empty": "Noch keine Modellläufe aufbewahrt.",
    "runs.copy": "Kopieren",
    "runs.time": "Zeit",
    "runs.kind": "Art",
    "runs.task": "Aufgabe",
    "runs.model": "Modell",
    "runs.result": "Ergebnis",
    "runs.tokens": "Tokens",
    "runs.cost": "Kosten",
    "runs.kind.build": "Build",
    "runs.kind.review": "Review",
    "runs.kind.fix": "Korrektur",
    "runs.result.ok": "fertig",
    "runs.result.limit": "Limit erreicht",
    "runs.result.not_found": "Modell nicht gefunden",
    "runs.result.timeout": "Zeit abgelaufen",
    "runs.result.failed": "fehlgeschlagen",
    "runs.result.stopped": "gestoppt",
    "diagnostics.back": "Zurück",
    "diagnostics.title": "Diagnose",
    "diagnostics.folder": "Protokollordner öffnen",
    "diagnostics.export": "Exportieren",
    "settings.diagnostics.keep": "Modellantworten und Protokolle aufbewahren",
    "settings.diagnostics.keepHint": (
        "Nur auf diesem PC. Schlüssel und Tokens werden vorher entfernt."
    ),
    "settings.diagnostics.keepFor": "Aufbewahren für",
    "settings.diagnostics.days": "{n} Tage",
    "settings.diagnostics.used": "{n} von 200 MB belegt",
    "settings.diagnostics.folder": "Ordner öffnen",
    "settings.diagnostics.clear": "Löschen",
    "settings.diagnostics.clearTitle": "Diagnose löschen?",
    "settings.diagnostics.clearWarning": (
        "Das löscht die gespeicherten Modellläufe und die Protokolle und markiert alle "
        "Probleme als gelöst."
    ),
    "settings.diagnostics.cleared": "Gelöscht.",
    "settings.diagnostics.exported": "Exportiert.",
    "settings.diagnostics.failed": "Das hat nicht geklappt: {error}",
    "settings.diagnostics.exportTitle": "Diagnose exportieren",
    "settings.diagnostics.exportHint": (
        "Eine Zip-Datei mit den Protokollen, den Problemen und Angaben zu den Modellläufen. "
        "Nichts wird gesendet."
    ),
    "settings.diagnostics.exportReplies": "Modellantworten einschließen",
    "settings.diagnostics.saveAs": "Speichern unter",
    "diagnostics.problems": "Probleme",
    "diagnostics.open": "Offen {n}",
    "diagnostics.solved": "Gelöst",
    "diagnostics.empty": "Keine Probleme. GitKeeper listet sie hier auf, wenn etwas fehlschlägt.",
    "diagnostics.all": "Alle Diagnosen",
    "runs.notKept": "Nicht aufbewahrt",
    "runs.unknown": "k. A.",
    "details.show": "Details",
    "details.about": "Details: {what}",
    "details.tab.error": "Fehler",
    "details.tab.output": "Modellausgabe",
    "details.tab.log": "Protokoll",
    "details.copy": "Bericht kopieren",
    "details.notKept": "Die Ausgabe des Modells wurde nicht aufbewahrt.",
    "details.noLog": "Das Protokoll hat keine Zeilen aus dieser Zeit.",
    "settings.repositories": "Repositories",
    "settings.models": "Modelle",
    "settings.notifications": "Benachrichtigungen",
    "settings.general": "Allgemein",
    "settings.notifyWindows": "Windows-Benachrichtigungen",
    "settings.notifyWindowsHint": "Ein PR ist bereit oder blockiert, oder der Builder hat gestoppt",
    "settings.notifyLimits": "Melden, wenn alle Modelle an ihrem Limit sind",
    "settings.repositoriesNote": "Alle konfigurierten Repositories werden überwacht.",
    "settings.ownerHint": (
        "Der Autor der PRs, die GitKeeper beobachtet. Die Einstellungen folgen dem "
        "angemeldeten GitHub-Konto, nicht dem Repository-Eigentümer."
    ),
    "settings.ownerFollowed": (
        "PRs von @{account}, dem angemeldeten GitHub-Konto, werden beobachtet."
    ),
    "settings.sha256Note": (
        "SHA-256-Repositories: Pflicht-Checks brauchen actions/checkout v6.0.3 oder neuer; "
        "ältere Versionen holen keine 64-Hex-Commits."
    ),
    "settings.remove": "Entfernen",
    "settings.repositoryPlaceholder": "besitzer/repo oder https://github.com/besitzer/repo",
    "settings.checksPlaceholder": "build, test",
    "settings.addRepository": "Repository hinzufügen",
    "settings.edit": "Bearbeiten",
    "settings.editNamed": "{name} bearbeiten",
    "settings.checksNone": "Keine erforderlichen Checks, deine Wahl",
    "settings.checksOne": "1 erforderlicher Check",
    "settings.checksMany": "{n} erforderliche Checks",
    "settings.postsReview": "meldet den Review-Status",
    "settings.github": "GitHub: ",
    "settings.opencode": "OpenCode: ",
    "settings.goHeading": "OpenCode-Go-Plan auf der Startseite",
    "settings.goKey": "OpenCode-Go-API-Schlüssel",
    "settings.goKeySaved": "Schlüssel in der Windows-Anmeldeinformationsverwaltung gespeichert.",
    "settings.goKeyReplace": "Schlüssel ersetzen",
    "settings.goKeyCleared": "Schlüssel gelöscht.",
    "settings.goKeySaveFailed": (
        "Schlüssel konnte nicht in der Windows-Anmeldeinformationsverwaltung gespeichert werden."
    ),
    "settings.goKeyClearFailed": (
        "Schlüssel konnte nicht aus der Windows-Anmeldeinformationsverwaltung entfernt werden."
    ),
    "settings.goKeyMissing": "Kein Schlüssel",
    "settings.goKeySaveAccessible": "OpenCode-Go-API-Schlüssel speichern",
    "settings.goKeyClearAccessible": "OpenCode-Go-API-Schlüssel löschen",
    "settings.checkAgain": "Erneut prüfen",
    "home.enginesReady": "GitHub und deine Code-Tools sind bereit: {engines}.",
    "home.engineNoModels": "Keine Modelle. Anmelden mit: {command}",
    "settings.addModel.test": "Testen",
    "settings.addModel.name": "Modellname",
    "settings.addModel.replies": "Antwortet",
    "settings.addModel.reviewWrite": "Review-Modus hat ein Schreiben verweigert",
    "settings.addModel.testedWith": "Getestet mit {label} {version}",
    "settings.addModel.reviewOnly": (
        "{label} kann vorerst nur reviewen und passt deshalb nicht in „Bauen und beheben“."
    ),
    "settings.addModel.add": "Zu „{list}“ hinzufügen",
    "settings.addModel.choose": "Modell wählen",
    "settings.addModel.testing": "Test läuft…",
    "settings.addModel.instead": "Für Review verwenden",
    "settings.addModel.reviewTag": "Nur Review",
    "settings.addModel.testHint": "Gib den Namen aus {label} ein und teste ihn einmal.",
    "settings.addModel.empty": "OpenCode hat keine Modelle. Anmelden, dann Modelle aktualisieren.",
    "settings.engines": "Code-Tools",
    "settings.enginesHint": "Jedes Tool hat seine Anmeldung; GitKeeper speichert keine Schlüssel.",
    "settings.engineMissing": "Nicht installiert",
    "settings.engineUpdate": "Update nötig",
    "settings.engineRepair": "Reparatur nötig",
    "settings.engineSignedIn": "Angemeldet bei {providers} · {n} Modelle",
    "settings.engineModels": "Installiert · {n} Modelle",
    "settings.engineTestedOne": "Installiert · 1 getestetes Modell",
    "settings.engineTestedMany": "Installiert · {n} getestete Modelle",
    "settings.engineHowInstall": "So installieren",
    "settings.engineHowUpdate": "So aktualisieren",
    "settings.engineHowRepair": "So reparieren",
    "settings.signIn": "Anmelden",
    "settings.signOut": "Abmelden",
    "settings.signOutTitle": "Von GitHub CLI abmelden",
    "settings.signOutWarning": (
        "Von der GitHub CLI abmelden? Andere lokale Tools verlieren dann auch den Zugriff."
    ),
    "settings.configOwner": "PRs von @{owner} werden beobachtet",
    "settings.motion": "Bewegungspräferenz",
    "settings.motionSystem": "System",
    "settings.motionReduced": "reduziert",
    "settings.motionDisabled": "aus",
    "settings.updates": "Updates",
    "settings.check": "Prüfen",
    "settings.signedInAs": "Angemeldet als {account}",
    "settings.checkForUpdates": "Nach Updates suchen",
    "settings.updateNow": "Jetzt aktualisieren",
    "settings.openRelease": "Release-Seite öffnen",
    "settings.autopilot": "Autopilot",
    "settings.catalogHint": (
        "  `opencode auth login` für einen Anbieter, dann Modelle aktualisieren."
    ),
    "settings.reviewModels": "Review",
    "settings.reviewModelsHint": "Nur lesend. Ein Review-Modell ändert nie Code.",
    "settings.modelReady": "Bereit",
    "settings.modelBack": "Zurück {time}",
    "settings.noReviewModels": "Keines deiner Review-Modelle ist verfügbar. Wähle unten Modelle.",
    "settings.noWorkerModels": "Keines deiner Worker-Modelle ist verfügbar. Wähle unten Modelle.",
    "settings.skippedModels": "Übersprungen, nicht verfügbar: {models}",
    "settings.notInPlan": "nicht in deiner Modellliste",
    "settings.moveUpNamed": "{name} nach oben",
    "settings.moveDownNamed": "{name} nach unten",
    "settings.removeNamed": "{name} entfernen",
    "settings.addModel": "Modell hinzufügen",
    "settings.fixModels": "Bauen und beheben",
    "settings.fixModelsHint": (
        "Von oben an probiert. Bei Limit oder Zeitüberschreitung übernimmt das nächste."
    ),
    "settings.refresh": "Modelle aktualisieren",
    "settings.save": "Speichern",
    "settings.unsavedOne": "1 Änderung nicht gespeichert",
    "settings.unsavedMany": "{n} Änderungen nicht gespeichert",
    "settings.reset": "Auf Konfigurationsdatei zurücksetzen",
    "reviews.autopilotState": "Autopilot: {state}",
    "reviews.building": "baut #{n}",
    "reviews.stateOn": "an",
    "reviews.statePaused": "pausiert",
    "reviews.resting": "Ruhend: {models}",
    "reviews.sessionUnavailable": "Reviews sind in dieser Sitzung nicht verfügbar.",
    "reviews.empty": "Keine Reviews in der Warteschlange.",
    "reviews.copied": "Kopiert",
    "reviews.focus": "Fokus",
    "reviews.chip.fixing": "Wird behoben",
    "reviews.chip.reviewing": "Wird geprüft",
    "reviews.chip.ciRunning": "CI läuft",
    "reviews.chip.upNext": "Als Nächstes",
    "reviews.action.byHand": "Von Hand erledigen",
    "reviews.byHandWarning": "GitKeeper kann jederzeit damit beginnen.",
    "reviews.less": "Weniger",
    "reviews.owner.accessible": "PR {pr}, {chip}, {line}",
    "reviews.owner.minute": "{n} Minute",
    "reviews.owner.minutes": "{n} Minuten",
    "onItsWay.title": "Unterwegs",
    "onItsWay.line": "{model} baut diese Aufgabe. Der PR erscheint hier, sobald er fertig ist.",
    "onItsWay.build": "Bau",
    "onItsWay.review": "Review",
    "reviews.step.fix": "Fix",
    "onItsWay.accessible": "Unterwegs, {repo} Issue {n}, {title}, Bau mit {model}, {time}",
    "reviews.owner.runningFix": "{model} behebt das gerade · {time}",
    "reviews.owner.runningReview": "{model} prüft das gerade · {time}",
    "reviews.owner.stopped": "GitKeeper ist gestoppt. Starte es auf der Startseite oder "
    "mach es von Hand.",
    "reviews.owner.restingReview": "Alle Review-Modelle pausieren bis {time}. "
    "Warte oder mach es von Hand.",
    "reviews.owner.restingFix": "Alle Fix-Modelle pausieren bis {time}. "
    "Warte oder mach es von Hand.",
    "reviews.owner.waitingCi": "Warten auf CI",
    "reviews.owner.nextReview": "GitKeeper prüft als Nächstes · Runde {n} von {max}",
    "reviews.owner.noBuildModel": "Das wartet auf ein Build-Modell. "
    "Richte eins in den Einstellungen ein oder behebe es von Hand.",
    "reviews.owner.nextFix": "GitKeeper behebt als Nächstes · {points}",
    "reviews.owner.nextCiFix": "GitKeeper behebt die fehlgeschlagenen Checks als Nächstes · "
    "Versuch {n} von {max}",
    "reviews.verdictPlaceholder": "Reviewer-Antwort einfügen – die VERDICT:-Zeile zählt",
    "reviews.workerPrompt": "Worker-Prompt",
    "fox.open": "GitKeeper-Panel öffnen",
    "app.switchAccount": "Konto wechseln",
    "home.activityLog": "Aktivitätsprotokoll",
    "reviews.waiting": "Review ausstehend",
    "reviews.forPr": "{label} für PR #{n}",
    "reviews.headAccessible": "Aktueller Commit {sha}",
    "reviews.verdict": "Review-Urteil",
    "reviews.promptExpand": "Worker-Prompt einblenden",
    "reviews.promptCollapse": "Worker-Prompt ausblenden",
    "reviews.action.packet": "Review-Paket kopieren",
    "reviews.action.verdict": "Verdikt erfassen",
    "reviews.action.ciPrompt": "CI-Fix-Prompt kopieren",
    "reviews.action.workerPrompt": "Worker-Prompt kopieren",
    "reviews.action.merge": "Mergen",
    "reviews.action.merging": "Wird gemergt…",
    "reviews.action.reset": "Zurücksetzen",
    "reviews.action.reReview": "Erneut prüfen",
    "merge.title": "#{n} in {base} mergen?",
    "merge.titleOnly": "#{n} mergen?",
    "merge.change": "Änderung",
    "merge.review": "Review",
    "merge.ci": "CI",
    "merge.commit": "Commit",
    "merge.approvedBy": "Genehmigt von {model} in Runde {n}",
    "merge.approved": "Genehmigt in Runde {n}",
    "merge.checks": "{passed} von {total} Checks bestanden",
    "merge.checksOne": "1 Check bestanden",
    "merge.checksPartial": "{passed} von {total} bestanden",
    "merge.checksMissing": "{checks} wurde nie ausgeführt",
    "merge.checksFailed": "{checks} ist fehlgeschlagen",
    "merge.checksUnavailable": "GitHub ist nicht erreichbar",
    "merge.checking": "Wird geprüft…",
    "merge.reviewedCommit": "{sha}, genau der geprüfte",
    "reviews.cancel": "Abbrechen",
    "state.signedIn": "angemeldet",
    "state.signedOut": "nicht angemeldet",
    "state.unknown": "unbekannt",
    "phase.ci_pending": "CI läuft",
    "phase.ci_failed": "CI fehlgeschlagen",
    "phase.review_needed": "Review nötig",
    "phase.awaiting_verdict": "wartet auf Verdikt",
    "phase.changes_requested": "Änderungen angefordert",
    "phase.ready_to_merge": "bereit zum Mergen",
    "phase.blocked": "blockiert",
    "phase.done": "fertig",
    "blocked.ci_attempts_exhausted": (
        "Die CI schlägt nach 3 Versuchen weiter fehl. Pushe selbst eine Korrektur oder klicke "
        "auf Zurücksetzen."
    ),
    "blocked.review_rounds_exhausted": (
        "Das Review verlangt nach 3 Runden noch Änderungen. Klicke auf Zurücksetzen für 3 weitere."
    ),
    "blocked.ci_infrastructure": (
        "Die CI brach ab, bevor sie den Code testen konnte. Starte die fehlgeschlagenen Jobs "
        "auf GitHub neu."
    ),
    "blocked.sha256_checkout": (
        "Die CI kann dieses SHA-256-Repository nicht auschecken. Nutze actions/checkout ab v6.0.3."
    ),
    "blocked.checks_missing": (
        "Diese Pflicht-Checks liefen nie: {checks}. Vergleiche ihre Namen in den Einstellungen "
        "mit dem Workflow auf GitHub."
    ),
    "blocked.worker_no_progress": (
        "Der Agent hat es zweimal versucht und nichts gepusht. Pushe selbst eine Korrektur "
        "oder klicke auf Zurücksetzen."
    ),
    "blocked.size_cap": (
        "Die Korrektur braucht etwa {size} Zeilen; das Limit ist {limit}. Teile die Arbeit in "
        "ein zweites Issue auf oder pushe selbst eine kleinere Korrektur."
    ),
    "blocked.review_failing": (
        "Das automatische Review schlug 3-mal fehl. Prüfe die Review-Modelle in den "
        "Einstellungen und klicke auf Zurücksetzen."
    ),
    "blocked.review_unreadable": (
        "Das automatische Review ergab kein klares Verdikt. Klicke auf Zurücksetzen, um es zu "
        "wiederholen."
    ),
    "blocked.asks_missing": (
        "Das Review sagt nicht, ob diese früheren Bitten erledigt sind: {asks}. Klicke auf "
        "Zurücksetzen, um es zu wiederholen."
    ),
    "blocked.asks_invalid": (
        "Die ASKS-Liste der Nachfrage war ungültig: {asks}. Klicke auf Zurücksetzen, um es zu "
        "wiederholen."
    ),
    "autopilot.off": "Autopilot aus",
    "autopilot.paused": "Autopilot pausiert",
    "autopilot.stopped": "Autopilot gestoppt",
    "autopilot.starting": "Autopilot startet",
    "autopilot.idle": "inaktiv: nichts zu tun",
    "update.unavailable": "Die Update-Prüfung ist in diesem Build nicht verfügbar.",
    "update.notChecked": "Noch nicht geprüft.",
    "update.checking": "Suche nach Updates…",
    "update.updating": "Aktualisiere…",
    "update.dirty": "Lokale Änderungen – bitte manuell aktualisieren.",
    "update.noUpstream": "Dieser Checkout hat keinen Upstream-Branch.",
    "update.noRelease": "Noch kein Release veröffentlicht.",
    "update.releaseAvailable": "{tag} ist verfügbar.",
    "update.packagedCurrent": "Aktuell.",
    "update.current": "Aktuell mit {upstream}.",
    "update.behindOne": "1 Commit hinter {upstream}. Aktualisieren und neu starten.",
    "update.behindMany": "{n} Commits hinter {upstream}. Aktualisieren und neu starten.",
    "update.ahead": "Der lokale Build ist {upstream} voraus.",
    "update.checkFailed": "Updates konnten nicht geprüft werden: {error}",
    "update.updateFailed": "Update fehlgeschlagen: {error}",
    "update.updated": "Auf {sha} aktualisiert – GitKeeper neu starten.",
    "update.updatedReinstall": (
        "Auf {sha} aktualisiert. Abhängigkeiten geändert: "
        "pip install -e erneut ausführen (README → Development), dann GitKeeper neu starten."
    ),
    "update.download": (
        "Lade das Release von GitHub herunter; dieser Build kann sich nicht selbst aktualisieren."
    ),
    "settings.language": "Sprache",
    "setup.title": "GitKeeper einrichten",
    "setup.hint": (
        "Erster Start: gib deinen GitHub-Besitzer, ein Repository und dessen erforderliche "
        "Checks ein."
    ),
    "setup.owner": "Besitzer",
    "setup.repository": "Repository-URL",
    "setup.checks": 'Erforderliche Checks (kommagetrennt, "a, b" für einen Namen mit Komma)',
    "setup.noChecks": "Keine erforderlichen Checks (Repository ohne CI)",
    "setup.checksRequired": (
        "Mindestens einen erforderlichen Check eingeben "
        "oder „Keine erforderlichen Checks“ ankreuzen."
    ),
    "setup.checksUnclosedQuote": (
        "Ein erforderlicher Check beginnt mit einem Anführungszeichen, das nicht geschlossen ist."
    ),
    "setup.save": "Speichern und neu starten",
    "setup.saveAccessible": "Die erste Konfiguration speichern",
    "setup.saved": "Gespeichert. Starte GitKeeper neu, um die neue Konfiguration zu verwenden.",
    "config.enterRepository": "Gib ein Repository wie owner/repo oder eine GitHub-URL ein.",
    "config.enterOwnerRepo": "Gib owner/repo ein.",
    "config.invalidRepository": "{repository} ist kein gültiges GitHub-Besitzer/Repository.",
    "config.githubUrlsOnly": "Nur Repository- oder PR-URLs von github.com werden akzeptiert.",
    "config.urlNeedsRepository": (
        "Die URL muss ein Repository nennen: https://github.com/owner/repo"
    ),
    "config.urlKinds": "Nur Repository-, tree- oder Pull-Request-URLs werden akzeptiert.",
    "config.prNumber": "Die Pull-Request-Nummer fehlt oder ist ungültig.",
    "config.checksPerRepository": "required_checks braucht nicht-leere Namen für jedes Repository.",
    "config.checksUnwatched": (
        "required_checks nennt {repository}, das nicht überwacht wird. Trage es in config.toml "
        "unter repositories ein oder lösche seine Zeile unter [required_checks]."
    ),
    "config.checksMissing": (
        "required_checks hat keine Zeile für {repository}, seine Prüfungen fehlen. Ergänze in "
        "config.toml eine unter [required_checks]; [] heißt keine Prüfungen."
    ),
    "config.ownerLogin": "owner muss ein gültiger GitHub-Login sein.",
    "config.models": "{field} braucht nicht-leere, eindeutige Anbieter/Modell-Strings.",
    "tray.show": "GitKeeper anzeigen",
    "tray.quit": "GitKeeper beenden",
    "start.noAnswer": "GitKeeper läuft bereits, antwortet aber nicht. Versuch es gleich noch mal.",
    "start.failed": (
        "GitKeeper konnte nicht starten.\n\n{reason}\n\nDatei: {file}\n\n"
        "Repariere oder stelle diese Datei wieder her und starte GitKeeper dann erneut."
    ),
    "notify.approvedBy": "Die CI ist grün und {model} hat ihn genehmigt.",
    "notify.approved": "Die CI ist grün und das Review hat ihn genehmigt.",
    "notify.reviewLimit": "Alle Review-Modelle sind an ihrem Limit",
    "notify.buildLimit": "Alle Build-Modelle sind an ihrem Limit",
    "notify.limitUntil": "GitKeeper macht um {time} weiter.",
    "nextTask.start": "Builder starten",
    "nextTask.paused": "Autopilot ist aus. Schalte ihn zum Bauen ein.",
    "nextTask.signingIn": "Wartet auf die Anmeldung",
    "nextTask.signIn": "Zum Bauen anmelden",
    "nextTask.noPrompt": "Kein Worker-Prompt verfügbar.",
    "build.title": "{repository} #{n} bauen?",
    "build.task": "Aufgabe",
    "build.model": "Modell",
    "build.then": "{first}, dann {second}",
    "build.branch": "Branch",
    "build.result": "Ergebnis",
    "build.onePr": "Ein PR. Er wird nie von selbst gemergt.",
    "nextTask.busy": "Builder läuft.",
    "builder.stuck": "#{n} steckt vielleicht fest",
    "builder.stuckLine": "Seit 5 min kein Lebenszeichen · Stopp bei {timeout} min",
    "builder.building": "Bau von #{n} · {title}",
    "queuePage.title": "Warteschlange",
    "queuePage.back": "Zurück",
    "queuePage.mixed": "Gemischt",
    "queuePage.grouped": "Nach Repository",
    "queuePage.loading": "Lädt",
    "queuePage.waiting": "{n} wartend",
    "queuePage.waitingIn": "{n} wartend in {repositories} Repositorys",
    "queuePage.next": "Nächste",
    "queuePage.ready": "bereit",
    "queuePage.new": "Neu",
    "queuePage.stale": "Nicht aktualisiert",
    "queuePage.blockedBy": "Blockiert durch {n}",
    "queuePage.row": "{position} von {total}, {repository} Issue {n}, {title}, {state}",
    "queuePage.filter": "Aufgaben filtern",
    "queuePage.show": "{repository} anzeigen",
    "queuePage.parked": "Geparkt: {n} Issues mit dem Label queued. GitKeeper wählt sie nicht aus.",
    "queuePage.parkedOne": "Geparkt: 1 Issue mit dem Label queued. GitKeeper wählt es nicht aus.",
    "queuePage.empty": "Keine offenen Aufgaben. Gib einem Issue das Label task.",
    "queuePage.allBlocked": "Jede Aufgabe ist durch ein anderes Issue blockiert.",
    "queuePage.noMatch": "Keine Aufgabe passt zum Filter.",
    "queuePage.offline": "GitHub ist nicht erreichbar.",
    "queuePage.offlineSince": "GitHub ist nicht erreichbar. Dies ist die Warteschlange von {time}.",
    "queuePage.retry": "Erneut versuchen",
    "queuePage.now": "Jetzt",
    "queuePage.more": "Mehr",
    "queuePage.open": "Auf GitHub öffnen",
    "queuePage.copied": "Worker-Prompt kopiert",
    "queuePage.noPrompt": "Dieses Repository hat keinen Aufgaben-Prompt",
    "queuePage.saved": "Gespeichert",
    "queuePage.undo": "Rückgängig",
    "queuePage.pickedUp": "Aufgenommen. Pfeiltasten verschieben, Leertaste legt ab, Esc bricht ab.",
    "queuePage.moveToTop": "Ganz nach oben",
    "queuePage.moveUp": "Nach oben",
    "queuePage.moveDown": "Nach unten",
    "queuePage.moveToBottom": "Ganz nach unten",
    "queuePage.arrange": "Anordnen",
    "queuePage.arrange.oldest": "Älteste zuerst",
    "queuePage.arrange.take_turns": "Abwechselnd",
    "queuePage.arrange.by_repository": "Repository für Repository",
    "queuePage.arrange.ready_first": "Bereite Aufgaben zuerst",
    "queuePage.moved": "{task} auf {position} von {total} verschoben",
    "queuePage.movedTo": "Auf {position} von {total} verschoben",
    "queuePage.arranged": "Reihenfolge geändert",
    "queuePage.undone": "Reihenfolge wiederhergestellt",
    "queue.openedToday": "heute eröffnet",
    "queue.openedYesterday": "gestern eröffnet",
    "queue.openedDays": "vor {n} Tagen eröffnet",
    "builder.secondsAgo": "vor {n} s",
    "builder.minutesAgo": "vor {n} min",
    "builder.stopped": "Der Bau von #{n} wurde gestoppt",
    "builder.pickModels": "Kein Build-Modell verfügbar. Wähle eins in Einstellungen.",
    "builder.off": "Builds sind aus",
    "builder.off.missing": "{engine} baut und behebt, ist aber nicht installiert",
    "builder.off.signedOut": "{engine} baut und behebt, ist aber nicht angemeldet",
    "builder.noModel": "Kein Build-Modell verfügbar",
    "builder.noModelLine": "Wähle eins in den Einstellungen",
    "builder.resting": "Modelle zurück um {time}",
    "builder.restingLine": "Alle Build-Modelle pausieren",
    "builder.waiting": "Wartet auf #{n} · alle Aufgaben sind blockiert",
    "builder.waitingLine": "Aufgabe in der Warteschlange verschieben oder freigeben",
    "builder.queue": "Warteschlange · {n}",
    "builder.then": "Danach {tasks}",
    "builder.skippedOne": "1 blockierte Aufgabe übersprungen: {tasks}",
    "builder.skipped": "{n} blockierte Aufgaben übersprungen: {tasks}",
    "builder.ready": "Als Nächstes #{n} · {title}",
    "builder.readyLine": "Auf Branch {branch}",
    "builder.empty": "Nichts zu bauen",
    "builder.emptyLine": "Versieh ein Issue mit dem Label „task“ und es kommt in die Warteschlange",
    "builder.tookOver": "hat von {model} übernommen",
    "problem.review.unreadable.title": "Die Review-Antwort war nicht lesbar",
    "problem.review.unreadable.step": (
        "Klicke auf Zurücksetzen, um das Review zu wiederholen. Passiert es mit diesem Modell "
        "öfter, setze es bei den Review-Modellen weiter nach unten."
    ),
    "problem.review.asks_missing.title": "Eine Review-Antwort ließ eine frühere Bitte aus",
    "problem.review.asks_missing.step": (
        "Klicke auf Zurücksetzen, um das Review zu wiederholen. Passiert es mit diesem Modell "
        "öfter, setze es bei den Review-Modellen weiter nach unten."
    ),
    "problem.review.failing.title": "Das automatische Review schlug 3-mal fehl",
    "problem.review.failing.step": (
        "Prüfe die Review-Modelle in den Einstellungen und klicke auf Zurücksetzen."
    ),
    "problem.review.model_failed.title": "Ein Modell ist bei einem Review fehlgeschlagen",
    "problem.review.model_failed.step": (
        "Warte auf den nächsten Versuch, er startet von selbst. Schlägt dieses Modell weiter "
        "fehl, setze es bei den Review-Modellen weiter nach unten."
    ),
    "problem.review.models_resting.title": "Alle Review-Modelle pausieren",
    "problem.review.models_resting.step": (
        "Warte, bis eines zurück ist, oder füge in den Einstellungen ein Modell eines anderen "
        "Anbieters hinzu."
    ),
    "problem.model.limit.title": "Ein Modell hat sein Nutzungslimit erreicht",
    "problem.model.limit.step": (
        "Warte, bis das Limit zurückgesetzt wird, oder füge in den Einstellungen ein Modell eines "
        "anderen Anbieters hinzu."
    ),
    "problem.model.timeout.title": "Ein Modell brauchte zu lange und wurde gestoppt",
    "problem.model.timeout.step": (
        "Lass GitKeeper es erneut versuchen. Ist dieses Modell oft zu langsam, setze es in den "
        "Einstellungen in seiner Liste weiter nach unten."
    ),
    "problem.opencode.version.title": (
        "GitKeeper kann die installierte OpenCode-Version nicht verwenden"
    ),
    "problem.opencode.version.step": "Installiere OpenCode Version 1 und klicke dann auf Starten.",
    "problem.worker.failed.title": "Ein Modell konnte einen Fix nicht abschließen",
    "problem.worker.failed.step": (
        "Öffne das Protokoll, um den Grund zu sehen. Schlägt dieses Modell weiter fehl, setze es "
        "bei den Fix-Modellen in den Einstellungen weiter nach unten."
    ),
    "problem.worker.no_push.title": "Ein Modell war fertig, ohne einen Fix zu pushen",
    "problem.worker.no_push.step": (
        "Öffne den PR, um zu sehen, was noch verlangt wird. Pushe selbst einen Fix oder klicke "
        "auf Zurücksetzen, wenn der PR blockiert ist."
    ),
    "problem.crash.thread.title": "Die Hintergrundarbeit von GitKeeper wurde gestoppt",
    "problem.crash.thread.step": (
        "Klicke auf Starten, um fortzufahren. Stoppt sie erneut, öffne das Protokoll, um den "
        "Grund zu sehen."
    ),
    "problem.ci.infra.title": "Die CI schlug aus einem Grund außerhalb des Codes fehl",
    "problem.ci.infra.step": (
        "Öffne den PR und starte die fehlgeschlagenen Checks auf GitHub neu. Klicke danach auf "
        "Zurücksetzen."
    ),
    "problem.review.rounds.title": "Reviews verlangen nach 3 Runden noch Änderungen",
    "problem.review.rounds.step": (
        "Klicke auf Zurücksetzen für 3 weitere Runden. Wenn du selbst einen Fix pushst, klicke "
        "danach auf Zurücksetzen."
    ),
    "problem.fix.size.title": "Der Fix ist zu groß für einen einzelnen PR",
    "problem.fix.size.step": (
        "Pushe selbst einen kleineren Fix. Oder verschiebe einen Teil der Arbeit in ein zweites "
        "Issue und klicke dann auf Zurücksetzen."
    ),
    "problem.ci.attempts.title": "Die CI schlägt nach 3 Fix-Versuchen weiter fehl",
    "problem.ci.attempts.step": (
        "Pushe selbst einen Fix oder klicke auf Zurücksetzen für 3 weitere Versuche."
    ),
    "problem.ci.missing.title": "Pflicht-Checks sind nie gelaufen",
    "problem.ci.missing.step": (
        "Vergleiche die Namen der Pflicht-Checks in den Einstellungen mit dem Workflow auf "
        "GitHub. Korrigiere sie und klicke dann auf Zurücksetzen."
    ),
    "problem.ci.checkout.title": "Die CI konnte das Repository nicht auschecken",
    "problem.ci.checkout.step": (
        "Nutze im Workflow actions/checkout ab v6.0.3 und pushe diese Änderung in den PR."
    ),
    "problem.github.auth.title": "GitHub hat deine Anmeldung nicht akzeptiert",
    "problem.github.auth.step": "Melde dich erneut bei GitHub an und klicke dann auf Starten.",
    "problem.github.unavailable.title": "GitHub war nicht erreichbar",
    "problem.github.unavailable.step": (
        "Prüfe deine Internetverbindung. GitKeeper versucht es von selbst erneut."
    ),
    "problem.github.repository_missing.title": "{repository} wurde nicht gefunden",
    "problem.github.repository_missing.step": (
        "Korrigiere den Namen unter Einstellungen, Repositories, oder entferne es."
    ),
    "problem.github.stale_head.title": "Der PR hat inzwischen neue Commits bekommen",
    "problem.github.stale_head.step": (
        "Warte, bis seine Checks fertig sind. Danach prüft GitKeeper den neuesten Commit."
    ),
    "problem.github.merge_refused.title": "GitHub hat den Merge abgelehnt",
    "problem.github.merge_refused.step": (
        "Öffne den PR, um zu sehen, was fehlt, zum Beispiel ein Check oder ein Konflikt. Behebe "
        "es und merge dann erneut."
    ),
    "problem.workspace.error.title": (
        "GitKeeper konnte seine Kopie des Repositorys nicht vorbereiten"
    ),
    "problem.workspace.error.step": (
        "Öffne das Protokoll, um zu sehen, was fehlschlug. Prüfe den Speicherplatz und deine "
        "GitHub-Anmeldung und klicke dann auf Starten."
    ),
    "problem.storage.error.title": "GitKeeper konnte seine Daten nicht lesen oder speichern",
    "problem.storage.error.step": (
        "Prüfe den Speicherplatz, schließe andere GitKeeper-Fenster und klicke dann auf Starten."
    ),
    "problem.builder.failed.title": "Das Bauen einer Aufgabe schlug fehl",
    "problem.builder.failed.step": (
        "Öffne das Protokoll, um den Grund zu sehen, und klicke dann auf Builder starten, um es "
        "erneut zu versuchen."
    ),
    "problem.unknown.title": "Etwas ist schiefgelaufen",
    "problem.unknown.step": (
        "Öffne das Protokoll, um die Details zu sehen. Wurde die Arbeit gestoppt, klicke auf "
        "Starten, um fortzufahren."
    ),
    "reviewer.fixingCi": "Behebt die CI von #{n}",
    "reviewer.fixing": "Behebt #{n} · {points}",
    "reviewer.point": "{n} Review-Punkt",
    "reviewer.points": "{n} Review-Punkte",
    "reviewer.reviewing": "Prüft #{n} · {title}",
    "reviewer.attempt": "Versuch {n} von {max}",
    "reviewer.round": "Runde {n} von {max}",
    "reviewer.buildModel": "behebt mit einem Build-Modell",
    "reviewer.stuckLine": "Seit 5 min kein Lebenszeichen",
    "step.none": "Arbeitet · {engine} meldet keine Schritte",
    "reviewer.idle": "Keine offenen PRs",
    "reviewer.idleLine": "Reviews starten, sobald die CI grün ist",
    "reviewer.ready": "#{n} ist bereit zum Mergen",
    "reviewer.approved": "genehmigt in Runde {n}",
    "reviewer.merge": "Prüfen und mergen",
    "reviewer.blocked": "#{n} ist blockiert",
    "reviewer.outOfRounds": "Offener Punkt nach {n} Review-Runden",
    "reviews.why": "Warum?",
    "reviews.whyBlocked": "Warum PR {n} blockiert ist",
    "reviews.blocked": "Blockiert: {line}",
    "reviews.group.needsYou": "Braucht dich",
    "reviews.group.inProgress": "In Arbeit",
    "reviews.group.finished": "Heute fertig",
    "reviews.status.point": "{n} Punkt",
    "reviews.status.points": "{n} Punkte",
    "reviews.status.file": "{n} Datei",
    "reviews.status.files": "{n} Dateien",
    "reviews.status.fixing": "{model} behebt {points} aus Runde {n} · {ago}",
    "reviews.status.fixingCi": "{model} behebt die fehlgeschlagenen Checks · {ago}",
    "reviews.status.reviewing": "{model} prüft Runde {n} · {ago}",
    "reviews.status.ciPassed": "CI bestanden",
    "reviews.status.approvedBy": "genehmigt von {model} in Runde {n}",
    "reviews.status.outOfRounds": "Blockiert: nach {n} Review-Runden ist noch ein Punkt offen",
    "reviews.status.checks": "Warten auf CI · {done} von {total} Checks fertig",
    "reviews.status.merged": "Gemergt um {time}",
    "reviews.status.closed": "Geschlossen um {time}",
    "reviews.status.asked": "Runde {n} · das Review verlangte",
    "reviews.status.askedBy": "Runde {n} · {model} verlangte",
    "reviewer.nextReview": "Als Nächstes · Review von #{n}",
    "reviewer.nextFix": "Als Nächstes · Fix für #{n}",
    "reviewer.stopped": "Von dir gestoppt · {what}",
    "reviewer.waitsReview": "#{n} wartet auf ein Review",
    "reviewer.waitsFix": "#{n} wartet auf einen Fix",
    "reviewer.stoppedLine": "Es läuft nichts, bis du startest",
    "reviewer.restingLine": "Alle Review-Modelle pausieren",
    "reviewer.waitingCi": "Warten auf die CI von #{n}",
    "reviewer.ciLine": "Die Checks laufen noch",
}

_CHINESE = {
    "app.tagline": "你的本地 PR 助手",
    "home.hint": "点击狐狸打开面板",
    "home.start": "开始",
    "home.stop": "停止",
    "home.builder": "构建",
    "home.reviewer": "审查",
    "home.stopping.fix": "正在停止… 正在结束 {model} 对 #{n} 的修复",
    "home.stopping.review": "正在停止… 正在结束 {model} 对 #{n} 的审查",
    "home.stopping.build": "正在停止… 正在结束 {model} 对 #{n} 的构建",
    "home.nothingRuns": "已停止。没有任何任务在运行。",
    "headline.off": "自动驾驶已关闭",
    "headline.turn": "轮到你了",
    "headline.working": "工作中",
    "headline.waiting": "等待中",
    "headline.review": "正在审查 #{n}",
    "headline.fix": "正在修复 #{n}",
    "headline.build": "正在构建 #{n}",
    "headline.ci": "#{n} 的 CI",
    "headline.pickModels": "请在设置中选择模型",
    "headline.buildFailed": "已停止 · #{n} 的构建失败",
    "headline.offline": "无法连接 GitHub",
    "headline.idle": "空闲 · 无事可做",
    "headline.checking": "正在验证 · 检查中",
    "headline.signIn": "需要验证 · 请登录",
    "headline.error": "错误",
    "headline.stopped": "自动驾驶已停止",
    "footer.build": "正在用 {model} 构建 #{n}",
    "footer.review": "正在用 {model} 审查 #{n}",
    "footer.fix": "正在用 {model} 修复 #{n}",
    "footer.fix_ci": "正在用 {model} 修复 #{n} 的 CI",
    "nextTask.stopped": "已由你停止",
    "home.autoFollowOn": "自动跟随已开启",
    "home.autoFollowOff": "自动跟随已关闭",
    "home.signInCommands": "登录命令",
    "home.openTerminal": "打开终端",
    "home.thirdRetry": "第三次重试（本地）",
    "home.runRetry": "运行重试",
    "home.activity": "动态",
    "home.noActivity": "还没有任何动态。",
    "home.openQueue": "打开队列",
    "quota.header": "OpenCode Go 套餐 · 实时",
    "usage.header": "用量",
    "usage.none": "这段时间没有模型运行。",
    "usage.today": "今天",
    "usage.week": "7 天",
    "usage.runs": "{runs} 次运行",
    "usage.runsOne": "1 次运行",
    "usage.limited": "{limited} 次受限",
    "usage.tokens": "{tokens} 个令牌",
    "usage.cached": "缓存：读取 {read}，写入 {write}",
    "usage.costUnknown": "不适用",
    "usage.resting": "休息至 {time}",
    "usage.note": "只统计 GitKeeper 发起的运行。费用为估算；订阅套餐可能显示 $0。",
    "quota.plan5h": "5小时",
    "quota.planWeek": "周",
    "quota.planMonth": "月",
    "quota.percent": "已用 {percent}%",
    "quota.reset": "{time} 重置",
    "quota.resetUnknown": "重置时间未知",
    "quota.limitUnknown": "限额未知",
    "quota.updated": "更新于 {time}",
    "quota.refresh": "刷新",
    "quota.stale": "正在显示上次读数；实时数据不可用。",
    "quota.error.missingKey": "请在设置中添加 OpenCode Go 密钥以查看实时用量。",
    "quota.error.unauthorized": "OpenCode Go 拒绝了该密钥。请在设置中更新。",
    "quota.error.unreachable": "OpenCode Go 用量不可用，请尝试刷新。",
    "quota.source.official": "官方",
    "quota.source.server": "服务器",
    "reviews.unavailable": "审查不可用",
    "reviews.none": "没有待处理的审查",
    "reviews.offline": "离线",
    "reviews.one": "{n} 个审查待处理",
    "reviews.many": "{n} 个审查待处理",
    "nav.home": "主页",
    "nav.reviews": "审查",
    "nav.settings": "设置",
    "panel.close": "关闭",
    "queue.empty": "没有打开的 PR",
    "queue.one": "1 个打开的 PR",
    "queue.many": "{n} 个打开的 PR",
    "details.severity.build": "构建已停止",
    "details.severity.review": "审查受阻",
    "details.severity.fix": "修复受阻",
    "details.severity.app": "GitKeeper 已停止",
    "details.severity.warning": "警告",
    "details.severity.info": "提示",
    "details.one": "1 个问题",
    "details.many": "{n} 个问题",
    "details.happened": "发生了什么",
    "details.next": "你可以做什么",
    "details.seen": "出现 {n} 次",
    "details.solve": "标记为已解决",
    "details.start": "重新开始",
    "details.signIn": "登录",
    "details.models": "打开模型设置",
    "details.logs": "打开日志",
    "details.openPr": "打开 PR",
    "runs.title": "模型运行",
    "runs.hint": "点击一次运行可查看其回复和日志",
    "runs.empty": "还没有保留的模型运行。",
    "runs.copy": "复制",
    "runs.time": "时间",
    "runs.kind": "类型",
    "runs.task": "任务",
    "runs.model": "模型",
    "runs.result": "结果",
    "runs.tokens": "Token",
    "runs.cost": "费用",
    "runs.kind.build": "构建",
    "runs.kind.review": "审查",
    "runs.kind.fix": "修复",
    "runs.result.ok": "完成",
    "runs.result.limit": "达到上限",
    "runs.result.not_found": "找不到模型",
    "runs.result.timeout": "超时",
    "runs.result.failed": "失败",
    "runs.result.stopped": "已停止",
    "diagnostics.back": "返回",
    "diagnostics.title": "诊断",
    "diagnostics.folder": "打开日志文件夹",
    "diagnostics.export": "导出",
    "settings.diagnostics.keep": "保留模型回复和日志",
    "settings.diagnostics.keepHint": "仅保存在这台电脑上，密钥和令牌会先被移除。",
    "settings.diagnostics.keepFor": "保留时间",
    "settings.diagnostics.days": "{n} 天",
    "settings.diagnostics.used": "已使用 {n} / 200 MB",
    "settings.diagnostics.folder": "打开文件夹",
    "settings.diagnostics.clear": "清除",
    "settings.diagnostics.clearTitle": "清除诊断数据？",
    "settings.diagnostics.clearWarning": "这会删除保存的模型运行和日志，并把所有问题标记为已解决。",
    "settings.diagnostics.cleared": "已清除。",
    "settings.diagnostics.exported": "已导出。",
    "settings.diagnostics.failed": "操作失败：{error}",
    "settings.diagnostics.exportTitle": "导出诊断数据",
    "settings.diagnostics.exportHint": "包含日志、问题和模型运行信息的 zip 文件，不会被发送。",
    "settings.diagnostics.exportReplies": "包含模型回复",
    "settings.diagnostics.saveAs": "另存为",
    "diagnostics.problems": "问题",
    "diagnostics.open": "未解决 {n}",
    "diagnostics.solved": "已解决",
    "diagnostics.empty": "没有问题。如果出错，GitKeeper 会在这里列出。",
    "diagnostics.all": "全部诊断",
    "runs.notKept": "未保留",
    "runs.unknown": "无",
    "details.show": "详情",
    "details.about": "详情：{what}",
    "details.tab.error": "错误",
    "details.tab.output": "模型输出",
    "details.tab.log": "日志",
    "details.copy": "复制报告",
    "details.notKept": "模型输出未保留。",
    "details.noLog": "日志中没有这段时间的内容。",
    "settings.repositories": "仓库",
    "settings.models": "模型",
    "settings.notifications": "通知",
    "settings.general": "通用",
    "settings.notifyWindows": "Windows 通知",
    "settings.notifyWindowsHint": "PR 已就绪或受阻，或构建器已停止",
    "settings.notifyLimits": "所有模型达到限额时通知我",
    "settings.repositoriesNote": "所有已配置的仓库都会被监视。",
    "settings.ownerHint": (
        "GitKeeper 监听的 PR 作者。设置会跟随已登录的 GitHub 账户，而不是仓库所有者。"
    ),
    "settings.ownerFollowed": "正在监听 @{account}（已登录的 GitHub 账户）的 PR。",
    "settings.sha256Note": (
        "SHA-256 仓库：必需检查需要 actions/checkout v6.0.3 或更高版本；"
        "旧版本无法获取 64 位十六进制提交。"
    ),
    "settings.remove": "移除",
    "settings.repositoryPlaceholder": "所有者/仓库 或 https://github.com/所有者/仓库",
    "settings.checksPlaceholder": "build, test",
    "settings.addRepository": "添加仓库",
    "settings.edit": "编辑",
    "settings.editNamed": "编辑 {name}",
    "settings.checksNone": "无必需的检查（你的选择）",
    "settings.checksOne": "1 项必需的检查",
    "settings.checksMany": "{n} 项必需的检查",
    "settings.postsReview": "会发布审查状态",
    "settings.github": "GitHub： ",
    "settings.opencode": "OpenCode： ",
    "settings.goHeading": "首页上的 OpenCode Go 套餐",
    "settings.goKey": "OpenCode Go API 密钥",
    "settings.goKeySaved": "密钥已保存到 Windows 凭据管理器。",
    "settings.goKeyReplace": "替换密钥",
    "settings.goKeyCleared": "密钥已清除。",
    "settings.goKeySaveFailed": "无法将密钥保存到 Windows 凭据管理器。",
    "settings.goKeyClearFailed": "无法从 Windows 凭据管理器中移除密钥。",
    "settings.goKeyMissing": "未配置密钥",
    "settings.goKeySaveAccessible": "保存 OpenCode Go API 密钥",
    "settings.goKeyClearAccessible": "清除 OpenCode Go API 密钥",
    "settings.checkAgain": "重新检查",
    "home.enginesReady": "GitHub 和你的引擎已就绪：{engines}。",
    "home.engineNoModels": "没有模型。登录命令：{command}",
    "settings.addModel.test": "测试",
    "settings.addModel.name": "模型名称",
    "settings.addModel.replies": "能回复",
    "settings.addModel.reviewWrite": "审查模式拒绝了写入",
    "settings.addModel.testedWith": "已用 {label} {version} 测试",
    "settings.addModel.reviewOnly": "{label} 目前只能审查，因此不能加入“构建和修复”。",
    "settings.addModel.add": "添加到“{list}”",
    "settings.addModel.choose": "选择模型",
    "settings.addModel.testing": "正在测试…",
    "settings.addModel.instead": "改用于审查",
    "settings.addModel.reviewTag": "仅审查",
    "settings.addModel.testHint": "输入 {label} 使用的模型名称，再测试一次即可添加。",
    "settings.addModel.empty": "OpenCode 还没有模型。请先登录，然后刷新模型。",
    "settings.engines": "引擎",
    "settings.enginesHint": (
        "此电脑上的编程工具。每个工具使用自己的登录方式，GitKeeper 从不保存它们的密钥。"
    ),
    "settings.engineMissing": "未安装",
    "settings.engineUpdate": "需要更新",
    "settings.engineRepair": "需要修复",
    "settings.engineSignedIn": "已登录 {providers} · {n} 个模型",
    "settings.engineModels": "已安装 · {n} 个模型",
    "settings.engineTestedOne": "已安装 · 1 个已测试模型",
    "settings.engineTestedMany": "已安装 · {n} 个已测试模型",
    "settings.engineHowInstall": "如何安装",
    "settings.engineHowUpdate": "如何更新",
    "settings.engineHowRepair": "如何修复",
    "settings.signIn": "登录",
    "settings.signOut": "退出登录",
    "settings.signOutTitle": "退出 GitHub CLI",
    "settings.signOutWarning": "要退出 GitHub CLI 吗？其他本地工具也将失去访问权限。",
    "settings.configOwner": "正在监听 @{owner} 的 PR",
    "settings.motion": "动效偏好",
    "settings.motionSystem": "跟随系统",
    "settings.motionReduced": "精简",
    "settings.motionDisabled": "关闭",
    "settings.updates": "更新",
    "settings.check": "检查",
    "settings.signedInAs": "已登录为 {account}",
    "settings.checkForUpdates": "检查更新",
    "settings.updateNow": "立即更新",
    "settings.openRelease": "打开发布页面",
    "settings.autopilot": "自动驾驶",
    "settings.catalogHint": "  为任一提供商运行 `opencode auth login`，然后刷新模型。",
    "settings.reviewModels": "审查",
    "settings.reviewModelsHint": "只读。审查模型从不改动代码。",
    "settings.modelReady": "就绪",
    "settings.modelBack": "{time} 恢复",
    "settings.noReviewModels": "你的审查模型都不可用。请在下方选择模型。",
    "settings.noWorkerModels": "你的工作模型都不可用。请在下方选择模型。",
    "settings.skippedModels": "已跳过，不可用：{models}",
    "settings.notInPlan": "不在你的模型列表中",
    "settings.moveUpNamed": "上移 {name}",
    "settings.moveDownNamed": "下移 {name}",
    "settings.removeNamed": "移除 {name}",
    "settings.addModel": "添加模型",
    "settings.fixModels": "构建和修复",
    "settings.fixModelsHint": "从上往下依次尝试。达到限额或超时后由下一个接手。",
    "settings.refresh": "刷新模型",
    "settings.save": "保存",
    "settings.unsavedOne": "1 项更改未保存",
    "settings.unsavedMany": "{n} 项更改未保存",
    "settings.reset": "重置为配置文件",
    "reviews.autopilotState": "自动驾驶：{state}",
    "reviews.building": "正在构建 #{n}",
    "reviews.stateOn": "开启",
    "reviews.statePaused": "已暂停",
    "reviews.resting": "休息中：{models}",
    "reviews.sessionUnavailable": "本次会话无法使用审查。",
    "reviews.empty": "没有待处理的审查。",
    "reviews.copied": "已复制",
    "reviews.focus": "焦点",
    "reviews.chip.fixing": "修复中",
    "reviews.chip.reviewing": "审查中",
    "reviews.chip.ciRunning": "CI 运行中",
    "reviews.chip.upNext": "接下来",
    "reviews.action.byHand": "手动处理",
    "reviews.byHandWarning": "GitKeeper 随时可能开始处理。",
    "reviews.less": "收起",
    "reviews.owner.accessible": "PR {pr}，{chip}，{line}",
    "reviews.owner.minute": "{n} 分钟",
    "reviews.owner.minutes": "{n} 分钟",
    "onItsWay.title": "即将到来",
    "onItsWay.line": "{model} 正在构建此任务。完成后，它的 PR 会显示在这里。",
    "onItsWay.build": "构建",
    "onItsWay.review": "审查",
    "reviews.step.fix": "修复",
    "onItsWay.accessible": "即将到来，{repo} issue {n}，{title}，正在用 {model} 构建，{time}",
    "reviews.owner.runningFix": "{model} 正在修复 · {time}",
    "reviews.owner.runningReview": "{model} 正在审查 · {time}",
    "reviews.owner.stopped": "GitKeeper 已停止。请在“主页”启动，或手动处理。",
    "reviews.owner.restingReview": "所有审查模型都在休息，直到 {time}。请等待或手动处理。",
    "reviews.owner.restingFix": "所有构建模型都在休息，直到 {time}。请等待或手动处理。",
    "reviews.owner.waitingCi": "等待 CI",
    "reviews.owner.nextReview": "GitKeeper 接下来审查 · 第 {n} 轮，共 {max} 轮",
    "reviews.owner.noBuildModel": "正在等待构建模型。请在设置中配置，或手动修复。",
    "reviews.owner.nextFix": "GitKeeper 接下来修复 · {points}",
    "reviews.owner.nextCiFix": "GitKeeper 接下来修复失败的检查 · 第 {n} 次，共 {max} 次",
    "reviews.verdictPlaceholder": "粘贴审查者的回复 — 会读取 VERDICT: 行",
    "reviews.workerPrompt": "工作提示",
    "fox.open": "打开 GitKeeper 面板",
    "app.switchAccount": "切换账号",
    "home.activityLog": "活动日志",
    "reviews.waiting": "有待处理的审查",
    "reviews.forPr": "PR #{n}：{label}",
    "reviews.headAccessible": "当前提交 {sha}",
    "reviews.verdict": "审查结论",
    "reviews.promptExpand": "展开工作提示",
    "reviews.promptCollapse": "收起工作提示",
    "reviews.action.packet": "复制审查包",
    "reviews.action.verdict": "记录结论",
    "reviews.action.ciPrompt": "复制 CI 修复提示",
    "reviews.action.workerPrompt": "复制工作提示",
    "reviews.action.merge": "合并",
    "reviews.action.merging": "正在合并…",
    "reviews.action.reset": "重置",
    "reviews.action.reReview": "重新审查",
    "merge.title": "将 #{n} 合并到 {base}？",
    "merge.titleOnly": "合并 #{n}？",
    "merge.change": "变更",
    "merge.review": "审查",
    "merge.ci": "CI",
    "merge.commit": "提交",
    "merge.approvedBy": "{model} 在第 {n} 轮通过",
    "merge.approved": "第 {n} 轮通过",
    "merge.checks": "{total} 项检查中 {passed} 项通过",
    "merge.checksOne": "1 项检查已通过",
    "merge.checksPartial": "{total} 项中 {passed} 项通过",
    "merge.checksMissing": "{checks} 未运行",
    "merge.checksFailed": "{checks} 失败",
    "merge.checksUnavailable": "无法连接 GitHub",
    "merge.checking": "正在检查…",
    "merge.reviewedCommit": "{sha}，即已审查的提交",
    "reviews.cancel": "取消",
    "state.signedIn": "已登录",
    "state.signedOut": "未登录",
    "state.unknown": "未知",
    "phase.ci_pending": "CI 进行中",
    "phase.ci_failed": "CI 失败",
    "phase.review_needed": "需要审查",
    "phase.awaiting_verdict": "等待结论",
    "phase.changes_requested": "已请求修改",
    "phase.ready_to_merge": "可以合并",
    "phase.blocked": "已阻塞",
    "phase.done": "已完成",
    "blocked.ci_attempts_exhausted": (
        "3 次修复后 CI 仍然失败。请自行推送修复，或点击“重置”再试 3 次。"
    ),
    "blocked.review_rounds_exhausted": "3 轮审查后仍需修改。点击“重置”再审查 3 轮。",
    "blocked.ci_infrastructure": "CI 在测试代码之前就中断了。请在 GitHub 上重新运行失败的任务。",
    "blocked.sha256_checkout": (
        "CI 无法检出此 SHA-256 仓库。请使用 actions/checkout v6.0.3 或更高版本。"
    ),
    "blocked.checks_missing": (
        "以下必需检查从未运行：{checks}。请将设置中的名称与 GitHub 工作流核对。"
    ),
    "blocked.worker_no_progress": "代理尝试了两次，但没有推送修复。请自行推送，或点击“重置”重试。",
    "blocked.size_cap": (
        "修复大约需要 {size} 行，上限是 {limit} 行。请把工作拆分到第二个 issue，"
        "或自行推送更小的修复。"
    ),
    "blocked.review_failing": "自动审查失败了 3 次。请在设置中检查审查模型，然后点击“重置”。",
    "blocked.review_unreadable": "自动审查没有给出明确结论。点击“重置”重新审查。",
    "blocked.asks_missing": "审查者没有说明这些之前的要求是否已完成：{asks}。点击“重置”重新审查。",
    "blocked.asks_invalid": "后续回复的 ASKS 列表无效：{asks}。点击“重置”重新审查。",
    "autopilot.off": "自动驾驶已关闭",
    "autopilot.paused": "自动驾驶已暂停",
    "autopilot.stopped": "自动驾驶已停止",
    "autopilot.starting": "自动驾驶启动中",
    "autopilot.idle": "空闲：无事可做",
    "update.unavailable": "此版本无法检查更新。",
    "update.notChecked": "尚未检查。",
    "update.checking": "正在检查更新…",
    "update.updating": "正在更新…",
    "update.dirty": "有本地改动 — 请手动更新。",
    "update.noUpstream": "此检出版本没有上游分支。",
    "update.noRelease": "尚未发布版本。",
    "update.releaseAvailable": "{tag} 已可用。",
    "update.packagedCurrent": "已是最新。",
    "update.current": "已与 {upstream} 同步。",
    "update.behindOne": "落后 {upstream} 1 个提交。请更新后重启。",
    "update.behindMany": "落后 {upstream} {n} 个提交。请更新后重启。",
    "update.ahead": "本地版本领先于 {upstream}。",
    "update.checkFailed": "无法检查更新：{error}",
    "update.updateFailed": "无法更新：{error}",
    "update.updated": "已更新到 {sha} — 请重启 GitKeeper。",
    "update.updatedReinstall": (
        "已更新到 {sha}。依赖已变更："
        "请重新运行 pip install -e（README → Development），然后重启 GitKeeper。"
    ),
    "update.download": "请从 GitHub 下载版本；此版本无法自行更新。",
    "settings.language": "语言",
    "setup.title": "设置 GitKeeper",
    "setup.hint": "首次运行：输入你的 GitHub 所有者、一个仓库及其必需的检查。",
    "setup.owner": "所有者",
    "setup.repository": "仓库 URL",
    "setup.checks": '必需的检查（用逗号分隔，含逗号的名称写成 "a, b"）',
    "setup.noChecks": "无必需的检查（此仓库没有 CI）",
    "setup.checksRequired": ("请至少输入一个必需的检查，或勾选“无必需的检查”。"),
    "setup.checksUnclosedQuote": "必需的检查以未闭合的引号开头。",
    "setup.save": "保存并重启",
    "setup.saveAccessible": "保存首次配置",
    "setup.saved": "已保存。重启 GitKeeper 以使用新配置。",
    "config.enterRepository": "请输入 owner/repo 形式的仓库或 GitHub URL。",
    "config.enterOwnerRepo": "请输入 owner/repo。",
    "config.invalidRepository": "{repository} 不是有效的 GitHub 所有者/仓库。",
    "config.githubUrlsOnly": "只接受 github.com 的仓库或 pull request URL。",
    "config.urlNeedsRepository": "URL 必须指明仓库：https://github.com/owner/repo",
    "config.urlKinds": "只接受仓库、tree 或 pull request URL。",
    "config.prNumber": "缺少 pull request 编号或编号无效。",
    "config.checksPerRepository": "required_checks 必须为每个仓库提供非空名称。",
    "config.checksUnwatched": (
        "required_checks 中的 {repository} 未被监视。请在 config.toml 中将其加入 repositories，"
        "或删除 [required_checks] 下对应的行。"
    ),
    "config.checksMissing": (
        "required_checks 中没有 {repository} 的行，缺少其检查。请在 config.toml 的 "
        "[required_checks] 下添加一行；[] 表示没有检查。"
    ),
    "config.ownerLogin": "owner 必须是有效的 GitHub 登录名。",
    "config.models": "{field} 必须是非空且唯一的 提供方/模型 字符串。",
    "tray.show": "显示 GitKeeper",
    "tray.quit": "退出 GitKeeper",
    "start.noAnswer": "GitKeeper 已在运行，但没有响应。请稍后再试。",
    "start.failed": (
        "GitKeeper 无法启动。\n\n{reason}\n\n文件：{file}\n\n"
        "请修复或恢复此文件，然后重新启动 GitKeeper。"
    ),
    "notify.approvedBy": "CI 已通过，{model} 已批准。",
    "notify.approved": "CI 已通过，审查已批准。",
    "notify.reviewLimit": "所有审查模型都已达到限额",
    "notify.buildLimit": "所有构建模型都已达到限额",
    "notify.limitUntil": "GitKeeper 将在 {time} 继续。",
    "nextTask.start": "启动构建器",
    "nextTask.paused": "自动驾驶已关闭。开启后才能构建。",
    "nextTask.signingIn": "正在等待登录",
    "nextTask.signIn": "请登录后再构建",
    "nextTask.noPrompt": "没有可用的 worker 提示。",
    "build.title": "构建 {repository} #{n}？",
    "build.task": "任务",
    "build.model": "模型",
    "build.then": "{first}，然后 {second}",
    "build.branch": "分支",
    "build.result": "结果",
    "build.onePr": "一个 PR，绝不会自动合并。",
    "nextTask.busy": "构建器正在运行。",
    "builder.stuck": "#{n} 可能卡住了",
    "builder.stuckLine": "5 分钟没有动静 · {timeout} 分钟后停止",
    "builder.building": "正在构建 #{n} · {title}",
    "queuePage.title": "队列",
    "queuePage.back": "返回",
    "queuePage.mixed": "混合",
    "queuePage.grouped": "按仓库",
    "queuePage.loading": "正在加载",
    "queuePage.waiting": "{n} 个等待中",
    "queuePage.waitingIn": "{n} 个等待中，来自 {repositories} 个仓库",
    "queuePage.next": "下一个",
    "queuePage.ready": "就绪",
    "queuePage.new": "新",
    "queuePage.stale": "未刷新",
    "queuePage.blockedBy": "被 {n} 阻塞",
    "queuePage.row": "第 {position} 个，共 {total} 个，{repository} 议题 {n}，{title}，{state}",
    "queuePage.filter": "筛选任务",
    "queuePage.show": "显示 {repository}",
    "queuePage.parked": "已搁置：{n} 个带有 queued 标签的议题。GitKeeper 不会选择它们。",
    "queuePage.parkedOne": "已搁置：1 个带有 queued 标签的议题。GitKeeper 不会选择它。",
    "queuePage.empty": "没有待办任务。请给议题添加 task 标签。",
    "queuePage.allBlocked": "所有任务都被其他议题阻塞。",
    "queuePage.noMatch": "没有任务符合筛选条件。",
    "queuePage.offline": "无法连接 GitHub。",
    "queuePage.offlineSince": "无法连接 GitHub。这是 {time} 的队列。",
    "queuePage.retry": "重试",
    "queuePage.now": "正在进行",
    "queuePage.more": "更多",
    "queuePage.open": "在 GitHub 上打开",
    "queuePage.copied": "已复制工作提示",
    "queuePage.noPrompt": "此仓库没有任务提示",
    "queuePage.saved": "已保存",
    "queuePage.undo": "撤销",
    "queuePage.pickedUp": "已拿起。方向键移动，空格键放下，Esc 取消。",
    "queuePage.moveToTop": "移到最前",
    "queuePage.moveUp": "上移",
    "queuePage.moveDown": "下移",
    "queuePage.moveToBottom": "移到最后",
    "queuePage.arrange": "排列",
    "queuePage.arrange.oldest": "最早的在前",
    "queuePage.arrange.take_turns": "轮流",
    "queuePage.arrange.by_repository": "按仓库依次",
    "queuePage.arrange.ready_first": "可开始的在前",
    "queuePage.moved": "已将 {task} 移到第 {position} 位，共 {total} 个",
    "queuePage.movedTo": "已移到第 {position} 位，共 {total} 个",
    "queuePage.arranged": "顺序已更改",
    "queuePage.undone": "顺序已恢复",
    "queue.openedToday": "今天创建",
    "queue.openedYesterday": "昨天创建",
    "queue.openedDays": "{n} 天前创建",
    "builder.secondsAgo": "{n} 秒前",
    "builder.minutesAgo": "{n} 分钟前",
    "builder.stopped": "#{n} 的构建已停止",
    "builder.pickModels": "没有可用的构建模型。请在设置中选择。",
    "builder.off": "构建已关闭",
    "builder.off.missing": "{engine} 负责构建和修复，但尚未安装",
    "builder.off.signedOut": "{engine} 负责构建和修复，但尚未登录",
    "builder.noModel": "没有可用的构建模型",
    "builder.noModelLine": "请在设置中选择",
    "builder.resting": "模型将于 {time} 恢复",
    "builder.restingLine": "所有构建模型都在休息",
    "builder.waiting": "等待 #{n} · 所有任务都被阻塞",
    "builder.waitingLine": "在队列中调整顺序或解除阻塞",
    "builder.queue": "队列 · {n}",
    "builder.then": "接下来 {tasks}",
    "builder.skippedOne": "已跳过 1 个被阻塞的任务：{tasks}",
    "builder.skipped": "已跳过 {n} 个被阻塞的任务：{tasks}",
    "builder.ready": "接下来 #{n} · {title}",
    "builder.readyLine": "在分支 {branch} 上",
    "builder.empty": "没有可构建的任务",
    "builder.emptyLine": "给 Issue 加上“task”标签，它就会加入队列",
    "builder.tookOver": "接管自 {model}",
    "problem.review.unreadable.title": "无法读取审查回复",
    "problem.review.unreadable.step": (
        "点击“重置”重新审查。如果这个模型经常这样，请在审查模型列表中把它下移。"
    ),
    "problem.review.asks_missing.title": "审查回复漏掉了之前的一项要求",
    "problem.review.asks_missing.step": (
        "点击“重置”重新审查。如果这个模型经常这样，请在审查模型列表中把它下移。"
    ),
    "problem.review.failing.title": "自动审查失败了 3 次",
    "problem.review.failing.step": "请在设置中检查审查模型，然后点击“重置”。",
    "problem.review.model_failed.title": "模型在审查时失败",
    "problem.review.model_failed.step": (
        "请等待下一次尝试，它会自动开始。如果这个模型一直失败，请在审查模型列表中把它下移。"
    ),
    "problem.review.models_resting.title": "所有审查模型都在休息",
    "problem.review.models_resting.step": "请等待其中一个恢复，或在设置中添加其他提供商的模型。",
    "problem.model.limit.title": "模型达到了使用上限",
    "problem.model.limit.step": "请等待上限重置，或在设置中添加其他提供商的模型。",
    "problem.model.timeout.title": "模型用时过长，已被停止",
    "problem.model.timeout.step": (
        "让 GitKeeper 再试一次。如果这个模型经常太慢，请在设置中把它在列表里下移。"
    ),
    "problem.opencode.version.title": "GitKeeper 无法使用已安装的 OpenCode 版本",
    "problem.opencode.version.step": "请安装 OpenCode 1 版，然后点击“开始”。",
    "problem.worker.failed.title": "模型未能完成修复",
    "problem.worker.failed.step": (
        "打开日志查看原因。如果这个模型一直失败，请在设置的修复模型中把它下移。"
    ),
    "problem.worker.no_push.title": "模型结束时没有推送修复",
    "problem.worker.no_push.step": (
        "打开 PR 查看还需要什么。请自行推送修复；如果 PR 被阻塞，请点击“重置”。"
    ),
    "problem.crash.thread.title": "GitKeeper 的后台工作已停止",
    "problem.crash.thread.step": "点击“开始”继续。如果再次停止，请打开日志查看原因。",
    "problem.ci.infra.title": "CI 因代码以外的原因失败",
    "problem.ci.infra.step": "打开 PR，在 GitHub 上重新运行失败的检查，然后点击“重置”。",
    "problem.review.rounds.title": "3 轮审查后仍需修改",
    "problem.review.rounds.step": (
        "点击“重置”再审查 3 轮。如果你自行推送了修复，请在推送后点击“重置”。"
    ),
    "problem.fix.size.title": "修复太大，一个 PR 放不下",
    "problem.fix.size.step": (
        "请自行推送更小的修复。或者把部分工作移到第二个 issue，然后点击“重置”。"
    ),
    "problem.ci.attempts.title": "3 次修复后 CI 仍然失败",
    "problem.ci.attempts.step": "请自行推送修复，或点击“重置”再试 3 次。",
    "problem.ci.missing.title": "必需的检查从未运行",
    "problem.ci.missing.step": "请将设置中必需检查的名称与 GitHub 工作流核对。更正后点击“重置”。",
    "problem.ci.checkout.title": "CI 无法检出仓库",
    "problem.ci.checkout.step": (
        "请在工作流中使用 actions/checkout v6.0.3 或更高版本，并将该更改推送到 PR。"
    ),
    "problem.github.auth.title": "GitHub 未接受你的登录",
    "problem.github.auth.step": "请重新登录 GitHub，然后点击“开始”。",
    "problem.github.unavailable.title": "无法连接 GitHub",
    "problem.github.unavailable.step": "请检查网络连接。GitKeeper 会自动重试。",
    "problem.github.repository_missing.title": "找不到 {repository}",
    "problem.github.repository_missing.step": "请在“设置 → 仓库”中更正名称，或将其移除。",
    "problem.github.stale_head.title": "PR 在此期间有了新提交",
    "problem.github.stale_head.step": "请等待检查完成。之后 GitKeeper 会审查最新的提交。",
    "problem.github.merge_refused.title": "GitHub 拒绝了合并",
    "problem.github.merge_refused.step": "打开 PR 查看缺少什么，例如检查或冲突。解决后再次合并。",
    "problem.workspace.error.title": "GitKeeper 无法准备仓库副本",
    "problem.workspace.error.step": (
        "打开日志查看失败原因。请检查磁盘空间和 GitHub 登录，然后点击“开始”。"
    ),
    "problem.storage.error.title": "GitKeeper 无法读取或保存数据",
    "problem.storage.error.step": "请检查磁盘空间，关闭其他 GitKeeper 窗口，然后点击“开始”。",
    "problem.builder.failed.title": "任务构建失败",
    "problem.builder.failed.step": "打开日志查看原因，然后点击“启动构建器”重试。",
    "problem.unknown.title": "出了点问题",
    "problem.unknown.step": "打开日志查看详情。如果工作已停止，请点击“开始”继续。",
    "reviewer.fixingCi": "正在修复 #{n} 的 CI",
    "reviewer.fixing": "正在修复 #{n} · {points}",
    "reviewer.point": "{n} 个审查意见",
    "reviewer.points": "{n} 个审查意见",
    "reviewer.reviewing": "正在审查 #{n} · {title}",
    "reviewer.attempt": "第 {n} 次，共 {max} 次",
    "reviewer.round": "第 {n} 轮，共 {max} 轮",
    "reviewer.buildModel": "用构建模型修复",
    "reviewer.stuckLine": "5 分钟没有动静",
    "step.none": "运行中 · {engine} 不报告步骤",
    "reviewer.idle": "没有打开的 PR",
    "reviewer.idleLine": "CI 通过后开始审查",
    "reviewer.ready": "#{n} 可以合并了",
    "reviewer.approved": "第 {n} 轮通过",
    "reviewer.merge": "查看并合并",
    "reviewer.blocked": "#{n} 已受阻",
    "reviewer.outOfRounds": "{n} 轮审查后仍有未解决的意见",
    "reviews.why": "为什么？",
    "reviews.whyBlocked": "PR {n} 为什么受阻",
    "reviews.blocked": "受阻：{line}",
    "reviews.group.needsYou": "需要你处理",
    "reviews.group.inProgress": "进行中",
    "reviews.group.finished": "今天完成",
    "reviews.status.point": "{n} 个意见",
    "reviews.status.points": "{n} 个意见",
    "reviews.status.file": "{n} 个文件",
    "reviews.status.files": "{n} 个文件",
    "reviews.status.fixing": "{model} 正在修复第 {n} 轮的 {points} · {ago}",
    "reviews.status.fixingCi": "{model} 正在修复失败的检查 · {ago}",
    "reviews.status.reviewing": "{model} 正在进行第 {n} 轮审查 · {ago}",
    "reviews.status.ciPassed": "CI 已通过",
    "reviews.status.approvedBy": "{model} 在第 {n} 轮批准",
    "reviews.status.outOfRounds": "受阻：{n} 轮审查后仍有未解决的意见",
    "reviews.status.checks": "等待 CI · 已完成 {done}/{total} 项检查",
    "reviews.status.merged": "{time} 已合并",
    "reviews.status.closed": "{time} 已关闭",
    "reviews.status.asked": "第 {n} 轮 · 审查要求",
    "reviews.status.askedBy": "第 {n} 轮 · {model} 要求",
    "reviewer.nextReview": "接下来 · 审查 #{n}",
    "reviewer.nextFix": "接下来 · 修复 #{n}",
    "reviewer.stopped": "已由你停止 · {what}",
    "reviewer.waitsReview": "#{n} 等待审查",
    "reviewer.waitsFix": "#{n} 等待修复",
    "reviewer.stoppedLine": "在你启动之前不会运行任何任务",
    "reviewer.restingLine": "所有审查模型都在休息",
    "reviewer.waitingCi": "等待 #{n} 的 CI",
    "reviewer.ciLine": "检查仍在运行",
}

_CATALOGUES = {
    ENGLISH: _ENGLISH,
    "es": _SPANISH,
    "fr": _FRENCH,
    "de": _GERMAN,
    "zh": _CHINESE,
}


class Translator(QObject):
    """Holds the chosen language and the catalogue QML binds to."""

    changed = Signal()

    def __init__(self, store=None, *, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._store = store
        saved = store.get_setting(LANGUAGE_SETTING, ENGLISH) if store is not None else ENGLISH
        self._language = saved if saved in _CATALOGUES else ENGLISH
        self._labels = [label for _, label in LANGUAGES]

    @Property(str, notify=changed)
    def language(self) -> str:
        return self._language

    @language.setter
    def language(self, code: str) -> None:
        self.set_language(code)

    @Slot(str)
    def set_language(self, code: str) -> None:
        code = code if code in _CATALOGUES else ENGLISH
        if code == self._language:
            return
        self._language = code
        if self._store is not None:
            self._store.set_setting(LANGUAGE_SETTING, code)
        self.changed.emit()

    @Slot(int)
    def select_language(self, index: int) -> None:
        if 0 <= index < len(LANGUAGES):
            self.set_language(LANGUAGES[index][0])

    @Property(int, notify=changed)
    def languageIndex(self) -> int:
        return [code for code, _ in LANGUAGES].index(self._language)

    @Property("QStringList", notify=changed)
    def languageLabels(self) -> list[str]:
        return self._labels

    @Property("QVariantMap", notify=changed)
    def strings(self) -> dict[str, str]:
        catalogue = _CATALOGUES[self._language]
        return {key: catalogue.get(key, text) for key, text in _ENGLISH.items()}

    def text(self, key: str) -> str:
        """Catalogue lookup for the view models; unknown keys pass through."""
        catalogue = _CATALOGUES[self._language]
        return catalogue.get(key, _ENGLISH.get(key, key))

    def message(self, key: str, values: dict | None = None) -> str:
        text = self.text(key)
        for name, value in (values or {}).items():
            text = text.replace("{" + name + "}", str(value))
        return text
