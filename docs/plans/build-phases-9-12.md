# Build prompt: upgrade phases 9 to 12 on the laptop

2 December 2026

## How to use this

Claude Code on your laptop builds phases 9 to 12 one at a time. Each phase goes on its own branch and pull request, is pushed to GitHub, merged into main and installed on your desktop before the next phase starts.

1. Wait until phases 5b to 8 are merged into main. They're built in the project thread, and this prompt checks for them first.
2. Open a terminal and run `cd ~/Desktop/Clipping && git checkout main && git pull && claude`.
3. Paste the short prompt from **The prompt** below. It points Claude at `docs/plans/build-phases-9-12.md`, a copy of this whole doc that goes into the repo with phase 5b. If that file isn't on main yet, copy this whole doc from **The prompt** to the end and paste that instead.
4. Answer when Claude asks. It stops for four things only: a Google sign-in in your browser (phase 10), a choice it can't make for you, a test it can't fix, and the private test post in phase 9.
5. If the session ends partway, start Claude again and paste the prompt again. It checks which phases are already on main and carries on from the next one.

Each phase takes roughly an evening of Claude's time on the EliteBook (an estimate). The tests take about 5 minutes per run. Keep the laptop plugged in and on Wi-Fi.

## The prompt

Paste this into Claude in the Clipping folder. The rules in it apply to all four phases; the phase sections after it say what to build.

```text
You are building the last four phases of the Clipping Studio upgrade in this repo (GitHub: Zomby010/clipping), on my laptop, one phase at a time: 9 daily plan, 10 earnings in KSh and title tests, 11 trend finder and searchable library, 12 phone companion. The full brief is docs/plans/build-phases-9-12.md. Read all of it before you write any code, and follow it exactly. If that file is missing, the brief is the text I pasted after this prompt.

Before you start:
1. git checkout main && git pull. Check that CHANGELOG.md has entries for upgrade phases 5b, 6, 7 and 8. If any is missing, stop and tell me which.
2. Check which of phases 9 to 12 are already on main (CHANGELOG "Upgrade phase N"). Start with the first one that isn't.
3. Read README.md, CHANGELOG.md, AGENTS.md, CLAUDE.md, docs/ and the modules the brief names. Follow the existing architecture and conventions; reuse what exists before adding new code.
4. Run the full test suite once on main and write down which tests already fail, so you never blame them on your work.

For each phase, in order:
a. git checkout main && git pull && git checkout -b upgrade/phase-N-<short-name>.
b. Tell me your plan for the phase in a few lines, then build it without waiting for an answer unless the brief says to ask.
c. Build it as the brief says: code, tests, README section, CHANGELOG entry under [Unreleased] > Added, and the HTML hands-on checklist in docs/plans/.
d. Run the new tests, then the full suite (xvfb-run -a .venv/bin/python -m pytest -q tests). Fix every new failure. Never skip, delete or weaken a test.
e. Run each app you changed for a few seconds (python clipping_home.py, python clip_editor.py, python clipping_studio.py) and make sure it opens with no errors.
f. Commit with a clear message, git push -u origin <branch>, and open a pull request with gh pr create (title "Upgrade phase N: ...", body: what's new, how it works, files, tests, what I should check by hand).
g. Merge it: gh pr merge <number> --merge. Then git checkout main && git pull && bash scripts/install_desktop_app.sh.
h. Tell me in one line: "Phase N merged and installed: <PR link>", and go on to the next phase.

Rules for every phase:
- Never force push, never rewrite main's history, never commit secrets (.env, .credentials/, tokens, cookies).
- No test may touch the internet: fake every web call (YouTube, Postiz, exchange rate, Claude) with saved JSON.
- Old edits, settings files and command lines keep working; new settings default to off.
- Only free tools and free API quotas. No paid services, no new accounts except the Google sign-in in phase 10.
- The laptop is a 2-core EliteBook with no graphics card: run heavy work at low priority (nice), at most 2 ffmpeg or Whisper workers, and through the phase 6 job list where that fits.
- All times shown to me are Africa/Nairobi. Money is shown in KSh.
- Plain English in the apps: short sentences, no jargon, same look as the other screens (clipping/ui/theme.py).
- Never post anything public while testing. Test posts are private or unlisted, and only after I say yes.
- If something in the brief can't be done as written, pick the closest working way, say what you changed and why in the pull request, and carry on.

When all four are done, give me a short list: each phase, its pull request, anything you couldn't do, and what I should check by hand.
```

## Phase 9: daily plan and calendar

After this phase, one screen shows the day's 6 posts (3 channels, 2 slots each) and schedules them on YouTube, and on TikTok, Reels and Facebook through Postiz. Build it as two pull requests: 9a the plan and scheduling, 9b the series tracker and pinned comments.

**9a: the plan**

- A "Today's plan" screen, opened from a new card on the Home screen (`clipping/gui/home_app.py`). Three columns: Kids, Sports, GTA 6 ("Other" can be switched on in Settings). Two slots per channel per day. Arrows move between days; a week view shows 7 days × 6 slots.
- Starting slot times, in Nairobi time: 12:30 and 19:30. Each slot's time can be changed. Show beside each time what it is in Lagos (2 hours behind) and Johannesburg (1 hour behind).
- Each slot shows the Short's cover, title, length, its phase 7 check (green, amber or red, with the reason on hover) and where it will go (YouTube, TikTok, Reels, Facebook ticks).
- Filling slots: the plan reads finished Shorts from `Ready to post/upload_manifest.json` (every export already joins it). **Fill the day** puts unposted Shorts of the right channel into empty slots, oldest first, never the same source moment twice in a day. Shorts can be dragged between slots, or picked from a list.
- **Schedule the day**: YouTube through `youtube_uploader/` with `privacyStatus` private and `publishAt` at the slot time; Postiz through `clipping/integrations/postiz.py` (`build_post`, `schedule_times`, `send_manifest`). It is a dry run first: show exactly what goes where and when, then schedule only after I press **Yes, schedule**.
- A Short is never sent to YouTube twice: check the manifest's sent list, and the results files of `run_upload.py` and `run_fb_upload.py`, before sending.
- Kids Shorts are marked made for kids on YouTube (`selfDeclaredMadeForKids`).
- While here, finish `youtube_uploader/`: English messages, default time zone Africa/Nairobi (it is still Asia/Makassar in places). Keep its command-line options working.
- Store slots and posts in the shared SQLite file `~/.local/share/clipping/clipping.db` (open it with `clipping/downloader/history.py` `connect()`; add tables with a small migration that runs once).
- Files: `clipping/plan/calendar.py`, `clipping/plan/slots.py`, `clipping/plan/gui.py`, tests in `tests/test_plan.py`.

**9b: series tracker and pinned comments**

- A series is a run of Shorts on one story (for example a GTA 6 heist in parts). Mark an edit as part of a series in the Clip Editor (Upload tab): series name, part number filled in for you (last part + 1).
- The part number feeds the title bar's "Part N" (phase 5a, `project.frame["part"]`), the title ("... (Part 3)") and an ending line: Claude writes a short "Part 4 tomorrow" teaser for the last caption or voice line, which I can edit.
- The plan keeps a series' parts in order on following days, and warns when a part would post before the one before it.
- Pinned comment: Claude drafts one per Short (a question that gets replies, or the link to the next part). The YouTube API can't pin a comment, so show the draft with **Copy** and a link to the video in YouTube Studio. Use the existing Claude helper the editor uses, with a plain fallback text when Claude isn't available.
- Files: `clipping/plan/series.py`, editor Upload tab changes, tests in `tests/test_series.py`.

**Check on the laptop:** schedule one day of 6 posts as private or unlisted, then look in YouTube Studio and Postiz that each landed in the right slot.

## Phase 10: earnings in KSh and title tests

After this phase, an Earnings screen shows what each Short and channel earned in KSh, the plan's slot times learn from my own viewers, and weak titles get swapped for better ones.

**Sign-in (stop and ask me here)**

- One Google sign-in per channel, read-only for analytics. Extend `youtube_uploader/generate_youtube_token.py` with `--channel "GTA 6"` so each channel gets its own token in `.credentials/youtube_token_<channel>.json`. Add the scopes `yt-analytics.readonly` and `yt-analytics-monetary.readonly` (earnings), and `youtube.force-ssl` only for the title swaps. Keep the old single token working.
- Walk me through it in the terminal: which command to run, what to click in the browser. Never print or commit tokens.

**Earnings screen**

- Fetch once a day, from the YouTube Analytics API v2 (`google-api-python-client`, already installed): per video and per day, views, watch time (`estimatedMinutesWatched`), average view duration, subscribers gained, and `estimatedRevenue`. YouTube's numbers are 2 to 3 days behind; say so on the screen. Before a channel is in the Partner Programme, revenue is empty: show "Not earning yet" instead of KSh 0.
- Run the fetch when the Home screen opens and the last fetch is over 20 hours old, or as a phase 6 overnight job. Store results in `clipping.db` (tables for videos, daily numbers and rates).
- KSh: convert USD earnings at the day's rate from a free service that needs no key (for example `open.er-api.com/v6/latest/USD`), fetched once a day and kept. Settings has a manual KSh rate that is used when the fetch fails, and the screen says which rate it used.
- Show per channel and in total: today, this week, this month, in KSh, with views and watch time. "Best 10 this week" by earnings and by views. "Which creators earn most": join each Short to its source creator (the Downloader's history and `<video>.clipping.json` notes) and rank creators by KSh per Short.
- Files: `clipping/analytics/youtube.py`, `clipping/analytics/money.py`, an Earnings panel opened from a Home screen card; tests in `tests/test_analytics.py` with saved API answers.

**Best times**

- For each post, record its slot and its views in the first 48 hours. After 4 weeks of posts, suggest moving a slot toward the hours where that channel's posts do best (the Analytics API has no hour-of-day report, so learn from my own posts). Show the suggestion on the plan screen; never move a slot without my OK.

**Title and cover tests**

- At export, Claude writes 3 titles for the Short and the plan keeps the 3 best covers from phase 4 (`frames_strip.best_frames`). The first title and cover go out.
- After 24 hours, and again at 48, compare the Short's views with that channel's usual views at the same age (median of its last 20 Shorts). If it is below, swap to the next title with `videos.update`, and the next cover with `thumbnails.set`. If YouTube refuses a cover on a Short, note it and only swap titles.
- Ask me before the first swap on each channel. A Settings tick "Swap titles by itself" lets it carry on alone.
- Record which title and cover won, and show a short summary ("questions beat statements on Sports, 7 tests").
- Files: `clipping/analytics/titles.py`; tests in `tests/test_title_tests.py`.

**Check on the laptop:** compare the Earnings screen with YouTube Studio for the same week (views within a few percent; earnings equal after conversion).

## Phase 11: trend finder and searchable library

After this phase, each morning starts with a list of what to clip and for which channel, and any line said in any video I have can be found in seconds.

**Trend finder**

- A "Trends" screen, from a Home screen card, filled each morning: the first time the Home screen opens after 6 AM Nairobi time, or as a phase 6 overnight job. It must load in under 30 seconds.
- Most popular videos in Kenya, Nigeria and South Africa: YouTube Data API v3 `videos.list` with `chart=mostPopular` and `regionCode` KE, NG and ZA, overall and for Gaming (category 20) and Sports (17). This costs 1 unit of the free 10,000 a day. Use an API key `YOUTUBE_API_KEY` from `.env`; add it to the Studio's keys tab (`clipping/gui/settings.py` `API_KEYS`) with its link.
- New uploads from my saved Sources (phase 2: `clipping/downloader/lists.py` and "Check sources"), with their filters.
- Rising searches: optional. Use `pytrends` only if it installs and works; it is unofficial and breaks often, so the screen must work without it and say "Rising searches not available today".
- Claude reads the list and suggests the top 10 to clip, each with the channel it fits, why, and the moment to look for. Fallback without Claude: sort by views per hour since upload.
- Each row: thumbnail, title, creator, views, age, country flags, and buttons **Download** (adds it to the Downloader queue), **Skip** and "Already used" (greyed out when the Downloader history has it).
- Files: `clipping/trends/youtube_popular.py`, `clipping/trends/sources_watch.py`, `clipping/trends/gui.py`; tests in `tests/test_trends.py` with saved API answers.

**Searchable library**

- Every transcript the apps make is kept in a full-text index: SQLite FTS5 in `clipping.db`, one row per caption line with the video's path, source link, creator, start and end time and the words.
- Find where the Studio and the Clip Editor make transcripts (Whisper results, `.srt` files in `My Clips/.../Captions/`, the editor's captions, the Downloader's subtitles) and add each one to the index when it is made. A **Rebuild the index** button adds everything already on disk.
- A search box on the Home screen and in the Clip Editor: "six stars" lists every moment it is said, with the video, the time and a few words around it. Phrases in quotes, and a channel or creator filter. Buttons: **Open in Clip Editor** at that time, **Add as a moment** to the open edit.
- Name the package `clipping/transcripts/` (search.py, index.py). Do not use `clipping/library/`: `clipping/library.py` already exists and a folder of the same name would break its imports.
- Tests in `tests/test_transcript_search.py`: index a few made-up caption files, find a phrase, open at the right time.

**Check on the laptop:** the morning trends for KE, NG and ZA load in under 30 seconds; searching a line I remember from an old video finds it.

## Phase 12: phone companion

After this phase, I can open a page on my phone over home Wi-Fi, see today's plan, watch each Short, and approve, mark for fixing or post it. The laptop does all the work.

- A small local web server: FastAPI and uvicorn (already installed) with Jinja2 pages. No React, no build step, no internet calls from the page; plain HTML, a little CSS and JavaScript, readable on a 360 px wide phone, light and dark like the apps.
- Start and stop it from the Home screen with a **Phone** button. It shows a QR code (`qrcode` package, BSD licence, add it to `requirements.txt`) with the laptop's Wi-Fi address and port, for example `http://192.168.1.20:8765/?key=...`.
- Home Wi-Fi only: listen on the Wi-Fi address, never on a public one. Every request needs the key from the QR code (a random token made on first start and kept in settings, with a **New key** button that changes it). Say plainly on the screen that it works only on the same Wi-Fi.
- Pages:
  - **Today**: the phase 9 plan, 3 channels × 2 slots, each with cover, title, time and its green, amber or red check.
  - **Watch**: plays the exported Short from the laptop, streamed in chunks (HTTP range requests) so it starts fast.
  - Buttons on each Short: **Approve**, **Fix later** (with a note I type, which shows in the Clip Editor next time the edit is opened) and **Post** (uses the phase 9 scheduling, with the same dry-run confirm step on the phone).
  - **Jobs**: what the phase 6 job list is doing, with progress.
- Approving or posting from the phone updates the same `clipping.db` rows the laptop apps use, so the plan screen on the laptop shows it straight away.
- Optional, off by default: a note in Settings on how to reach it away from home with Tailscale (free). Don't install or turn on anything for that.
- Files: `clipping/companion/server.py`, `clipping/companion/templates/`, `clipping/companion/static/`, the Home screen button; tests in `tests/test_companion.py` with FastAPI's `TestClient` (no key is refused, range requests work, approve changes the database row).

**Check on the laptop:** open the page on my phone over Wi-Fi, approve one Short, and post one private Short from the phone.

## Done means

A phase is pushed and merged only when every line below is true.

- [ ] New tests for everything the phase adds, next to the others in `tests/`. Web calls are faked with saved JSON; test videos are made by ffmpeg inside the test (colour bars, a tone), as `tests/test_layouts.py` does.
- [ ] Window tests open each new screen under `xvfb-run` at 1366×768 and 1366×700 and check nothing is cut off, like `test_timeline_always_on_screen_and_panel_is_roomy`. Editor window tests reuse the `app` fixture from `tests/test_editor_phase2_fixes.py`.
- [ ] The full suite passes, apart from tests that already failed on main before the phase (listed in the pull request).
- [ ] Old edits, settings files, `studio_settings.json` and command lines work as before; a test opens an edit saved before the phase.
- [ ] README: a short numbered entry per new feature in the right app's list, in the same plain style. CHANGELOG: an "Upgrade phase N" entry under \[Unreleased\] > Added.
- [ ] A hands-on checklist page `docs/plans/upgrade-<name>-tests.html`, copied from `docs/plans/upgrade-layouts-tests.html` (Pass, Fail and a note per step), with the "Check on the laptop" steps from this brief.
- [ ] New packages are free, added to `requirements.txt`, and named with their licence in the pull request.
- [ ] The apps open with no errors, and the desktop install (`bash scripts/install_desktop_app.sh`) is run after the merge.

| Phase | Branch | Pull request title | Stop and ask me |
| --- | --- | --- | --- |
| 9a | `upgrade/phase-9a-daily-plan` | Upgrade phase 9a: daily plan and calendar | Before the first real scheduling (private test day) |
| 9b | `upgrade/phase-9b-series` | Upgrade phase 9b: series tracker and pinned comments | No |
| 10 | `upgrade/phase-10-earnings` | Upgrade phase 10: earnings in KSh and title tests | The Google sign-in per channel; the first title swap per channel |
| 11 | `upgrade/phase-11-trends-search` | Upgrade phase 11: trend finder and searchable library | The YouTube API key, if `.env` has none |
| 12 | `upgrade/phase-12-phone` | Upgrade phase 12: phone companion | Before posting from the phone |
