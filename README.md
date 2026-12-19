# SIN-6 Patch Intelligence v1.0
Release: December 19, 2026 | Standalone | $0 expected monthly hosting cost

**Purpose:** one consolidated RSS feed for the existing SIN-6 | Intel Network (Readybot) integration, delivering official Steam patch notes and versioned game updates to the existing #patch-notes channel after owner authorization.

This is independent of the SIN-6 development bot. It contains no Discord API access, bot token, webhook, server ID, member data, or credentials. It cannot create, delete, or modify a Discord channel, role, publication or Readybot feed. All 21 existing feeds remain in place. No Discord administrator permission is needed. Do not turn off the existing bots.

## 1. What is included

- patch_intelligence.py — Python 3.10+ engine; standard library only.
- test_patch_intelligence.py — 40 offline regression tests.
- .github/workflows/patch-intelligence.yml — public GitHub Pages scheduled workflow. All four first-party actions pinned to verified commit SHAs.
- .gitignore — excludes local output, caches and common secret filenames.
- README.md — installation, operating and recovery instructions.
- VALIDATION.md — release evidence and known limitations.

The eight Steam Store app-news feeds use:
`https://store.steampowered.com/feeds/news/app/APP_ID/?l=english`

| Game | Steam app ID |
| --- | ---: |
| Call of Duty | 1938090 |
| Diablo IV | 2344520 |
| Overwatch | 2357570 |
| ARC Raiders | 1808500 |
| Aniimo | 4126040 |
| Palworld | 1623730 |
| ARK: Survival Ascended | 2399830 |
| Enshrouded | 1203620 |

Checks run at minute 17 of each hour. Scheduling and Readybot polling may be delayed. No local computer or separate development bot has to stay online.

## 2. Windows installation — browser method (no Git or Python installation needed)

### A — Extract

1. Download and extract the ZIP to a new folder, e.g. `C:\SIN6\SIN6_Patch_Intelligence_v1.0`.
2. Leave your existing bot folders untouched. This is a separate project.
3. Open the extracted project folder. You should see the Python files and README, plus a hidden or visible .github folder.

### B — Create your free public GitHub repository

1. Sign in at https://github.com/ (or create a free account directly at GitHub).
2. Go to https://github.com/new.
3. Repository name: `sin6-patch-intelligence`.
4. Description: `Official Steam patch intelligence for SIN-6 Gaming`.
5. Visibility: **Public**. Free GitHub Pages hosting requires a public repository on GitHub Free.
6. Initialize with a README so the repository has a default branch; create the repository.
7. Do not enter payment details, add paid runners, or upload any existing Discord bot files, secrets, or server inventories.

### C — Upload the package

1. In the new repository, open **Code → Add file → Upload files**.
2. Drag the following five files from the extracted project folder into the upload area:
   - patch_intelligence.py
   - test_patch_intelligence.py
   - README.md
   - VALIDATION.md
   - .gitignore (if omitted by your browser, create it using Add file → Create new file and paste its content; this file is recommended)
3. Commit directly to the default branch (normally main).
4. Add the workflow separately, so the hidden directory is not lost during web upload:
   - Open **Add file → Create new file**.
   - Name it exactly `.github/workflows/patch-intelligence.yml` (GitHub creates the directories).
   - Open the same file from the extracted package in Notepad. Copy its entire contents and paste it into GitHub's editor.
   - Commit directly to the default branch.
5. Confirm that the repository root has the two Python files, documentation and .gitignore, and that the workflow file is inside .github/workflows. Do not upload the ZIP itself, the local bot directory, or a Discord token.
   
Alternative for users who already use GitHub Desktop: clone the new repository, copy the entire extracted project contents into the cloned root including .github, commit and push. Do not copy the outer folder as a nested project.

### D — Enable free GitHub Pages hosting

1. In the new repository, choose **Settings → Pages**.
2. Under Build and deployment, choose **Source: GitHub Actions**.
3. You do not need to install a separate Pages theme, create a custom domain, purchase a plan, add secrets, or configure a personal access token.
4. Open **Actions**. If GitHub displays an enable-workflows prompt, enable Actions for this repository.
5. Choose **SIN-6 Patch Intelligence** in the left sidebar.
6. Select **Run workflow**, use the default branch, then select the green Run workflow button.
7. Open the run. The build and deploy jobs should both complete successfully. A first run may take several minutes.
8. In **Settings → Pages**, find the displayed site URL (or the deploy job's environment URL). Append `patch-notes.xml` to the site URL. Example (substitute your real GitHub username):
   `https://YOUR-GITHUB-USERNAME.github.io/sin6-patch-intelligence/patch-notes.xml`
9. Open the URL in your browser. It should return an XML feed with a channel named SIN-6 | Patch Intelligence. The project home page and /status.json also report the last successful poll.

**STOP HERE before any Discord/Readybot change.** Share only the public feed URL or a screenshot of the successful GitHub run with your project lead. The GitHub website is a public RSS delivery endpoint and does not modify Discord.

### E — Readybot (only AFTER owner authorizes connecting this new feed)

Leave all 21 existing feeds untouched. Use the existing Readybot / SIN-6 | Intel Network dashboard:

- Add one new custom RSS feed.
- Feed name: SIN-6 | Patch Intelligence
- URL: the actual public `patch-notes.xml` URL from step D.
- Destination: the existing #patch-notes channel.
- Do not select paid filters or configure account cookies.
- Save and refresh once. Confirm that Readybot accepts it and that #patch-notes receives only matching updates.
- If the free plan has no remaining custom feed slot or rejects the feed, stop. Do not delete, disable, or reroute any existing feed; do not upgrade to a paid plan.

Expected feed count: 21 → 22 if the new custom feed is accepted. Existing broad gaming-news feeds may also carry the same Steam patch announcements; that intentional cross-channel overlap is unavoidable without changing those feeds. The new feed deduplicates its own items, not existing Readybot or Discord content.

## 3. Operating logic

- Only direct HTTPS Steam Store news links matching each configured app ID are eligible. All third-party destination links are ignored; malformed official items cause a protective stop.
- Titles are checked for patch notes, version updates, hotfixes, changelogs and balance/gameplay updates. Marketing, store updates, award requests, trailers, livestreams, roadmaps, community roundups and explicit previews/maintenance notices are excluded.
- An ambiguously titled release can qualify if it explicitly announces a numbered game update in the Steam description. General season announcements alone do not qualify.
- The feed contains the title, game, stable original Steam URL/GUID, publication date and brief generated description. No copied full body, embedded HTML, scripts, or images; unsafe mention characters in titles are neutralized.
- First successful run includes at most one qualifying item per game from the past 30 days, records all other initially visible qualifying IDs as already seen, and thus avoids flooding the channel. If nothing qualifies the RSS feed is valid but empty.
- Later runs retain the newest 80 published items and keep a persistent duplicate ledger (state.json). Same official event URL, or the same normalized game/title/UTC date, is suppressed. Edits to an announcement with the same URL do not generate another entry. Same-day identical titles from distinct announcements may be conservatively suppressed.
- If any source is unavailable, malformed or has no valid app-specific Steam posts, the full refresh stops before changing the prior feed or state. The workflow shows failure and Pages retains the last successfully deployed artifact. It resumes on the next scheduled or manual run.
- Workflow tests run before the live reads. Successful state is committed before deploying the Pages artifact. If the deploy step fails, the state includes the same retained entries and the next run can regenerate the feed.
- The only GitHub write permissions are repository content for the duplicate ledger, and Pages/identity permissions for deployment. GitHub issues a temporary workflow token; there is no manually stored token. No untrusted PR workflows execute.
- The site publishes only the generated public files: index.html, patch-notes.xml and status.json. The public repository also contains source code and a public patch-link history ledger.

## 4. Important source and hosting limits

This is a Steam-only filter, not a guarantee that every developer's full patch log will appear. Steam's current public RSS window can be short (10 items in the validation run), and publisher posting practices vary. Hourly reads and retained history reduce but cannot eliminate missed posts. Diablo IV, Overwatch and ARK had no qualifying detailed patch announcements in the sampled Steam window. Their sources are active and will deliver qualifying Steam announcements when they appear. Separate publisher-specific automation would be a future capability, not silently added here.

The filter is deliberately conservative and can miss ambiguously worded announcements or occasionally admit a title that looks like a patch but is not one. It is not semantic AI filtering. No paid filtering services, unofficial scrapers, or SteamDB requests are used.

GitHub Free public repositories and standard hosted runners are eligible for free Pages and Actions use. Scheduled workflows can be delayed and GitHub may disable public-repository schedules after 60 days of inactivity. Periodically check the Actions tab and the site's status page. If scheduling stops, enable the workflow and run it manually. Do not use a paid larger runner or add billing details. The service's free terms may change.

## 5. Optional local run (not required for normal hosting)

If Python 3.10+ is already installed, open a PowerShell terminal in the extracted folder:

```powershell
py -3 -m unittest -v
py -3 patch_intelligence.py --base-url https://example.github.io/sin6-patch-intelligence/ --state local-check/state.json --out local-check/site
```

The example base URL is only for testing; use the actual Pages base for production. This reads Steam and creates local output only; it never connects to Discord. Do not upload local-check or its state to GitHub.

## 6. Recovery

- If source validation fails: inspect the failed Actions step and do not change Readybot. The next run attempts a fresh read.
- If git push fails: do not force-push or disable protections. Check that the new repository permits the workflow to write its state file, or ask for assistance. The package is intended for a dedicated owner-managed public repository.
- If Pages configuration/deploy fails: verify the source is GitHub Actions, the repo is public and the workflow is on the default branch. Rerun once after correcting the cause.
- Do not delete/reset state.json; this can reintroduce old items. If accidental edits occur, restore the last valid state from repository history.
- To pause hosting: Actions → SIN-6 Patch Intelligence → workflow menu → Disable workflow. Existing public RSS remains at its last successful snapshot. To disconnect later, remove only the new feed (after owner approval), never the other feeds.

Official references:
- GitHub Pages workflows: https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages
- Pages publishing: https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site
- Actions billing: https://docs.github.com/en/actions/concepts/billing-and-usage
- Schedules: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule

SIN-6 Gaming — More than a gaming clan, you are our people.
