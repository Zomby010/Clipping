# Changelog

All notable changes to the **OpenSource Clipping** project will be documented in this file.

**The Standard Structure (SemVer)**
- **Major (X.y.z)**: Incremented for incompatible API changes (breaking changes).
- **Minor (x.Y.z)**: Incremented for new functionality introduced in a backward-compatible manner.
- **Patch (x.y.Z)**: Incremented for backward-compatible bug fixes or minor patches.


## [Unreleased]

### Added
- Upgrade phase 12, **phone companion** (`clipping/companion/`):
  - **Phone** button on Home starts a local FastAPI page (Jinja2 templates, plain HTML, CSS and JavaScript, light and dark, readable on 360 px) on the laptop's home Wi-Fi address only, with a QR code (`qrcode`, BSD licence, added to `requirements.txt` with `jinja2`). Every request needs the key from the QR code (kept in `clipping.db`; **New key** changes it).
  - Pages: **Today** (the phase 9 plan with cover, title, time and check), **Watch** (HTTP range requests), **Jobs** (the phase 6 job list with progress). Buttons: **Approve**, **Fix later** (a note, shown in the Clip Editor when that edit is opened) and **Post** (dry run, then **Yes, schedule**, optionally as a private test).
  - Approving, fixing and posting use the same `clipping.db` rows as the laptop; Today's plan on the laptop follows within a few seconds.
- Upgrade phase 11, **trend finder and searchable library**:
  - **Trends** (`clipping/trends/`, button on Home): the first time Home opens after 6 AM Nairobi time (or **Get today's list**), the most popular videos in KE, NG and ZA (YouTube Data API v3 `mostPopular`, overall, Gaming 20 and Sports 17: 9 units a day), new uploads from your saved Sources with their filters, optional rising searches (`pytrends`, used only if it works), and Claude's top 10 with channel, why and the moment to look for (views per hour without Claude). **Download** adds to the Downloader queue, **Skip** is remembered, **Already used** is greyed from the Downloader history. `YOUTUBE_API_KEY` is in the Studio's keys tab.
  - **Find a line** (`clipping/transcripts/`, Home and the Clip Editor's Export tab): SQLite FTS5 index in `clipping.db` of every transcript (Whisper words in the editor, `.srt` in My Clips and exported edits, the Downloader's subtitles), one row per caption line with the video, source link, creator, times and words. Phrases in quotes, creator and channel filters; **Open in Clip Editor** at that time (`clip_editor.py --video ... --at SECONDS`) and **Add as a moment**; **Rebuild the index** for what is already on disk.
- Upgrade phase 10, **earnings in KSh, best times and title tests** (`clipping/analytics/`):
  - **Earnings** screen (button on Home): per channel and in total, today, this week and this month in KSh with views and watch time; best 10 by earnings or views; which creators earn most per Short (joined to the Downloader's notes). Fetched from the YouTube Analytics API v2 once a day (when Home opens and the last fetch is over 20 hours old) and kept in `clipping.db`. "Not earning yet" before the Partner Programme. KSh from `open.er-api.com` once a day, with a manual rate in the screen when that fails; the screen says which rate it used.
  - `generate_youtube_token.py --channel "GTA 6"` makes one token per channel in `.credentials/youtube_token_<channel>.json` with the analytics and earnings scopes (read-only), and `--titles` adds `youtube.force-ssl`. Without options it works as before.
  - **Best times**: the plan suggests moving a slot toward the hour where that channel's posts get the most first-48-hour views, after 4 weeks of posts; only with your Yes.
  - **Title and cover tests**: Claude writes 3 titles and the 3 best covers are kept at export; at 24 and 48 hours a Short below the channel's usual views gets the next title (`videos.update`) and cover (`thumbnails.set`; a refused cover only notes it). The first swap per channel asks you; **Swap titles by itself** carries on alone. The winners are summed up on the Earnings screen.
- Upgrade phase 9b, **series tracker and pinned comments** (`clipping/plan/series.py`, Upload tab of the Clip Editor):
  - An edit can be part of a **series** (name and part; the next number is filled in, kept in `clipping.db` `series_parts`, saved in the edit as `series`). The part feeds the title bar's Part number, the title ("... (Part 3)") and an ending line ("Part 4 tomorrow", written by Claude with a plain fallback, editable) at the end of the description. Exports carry `series` and `series_part` in the upload list.
  - Today's plan keeps parts in order on following days (**Fill the day** only uses a part after the one before it is posted or planned on an earlier day) and warns, in the plan and in the dry run, when a part would post before the one before it.
  - **Pinned comment**: Claude drafts one per Short (plain fallback without Claude), with **Copy** in the Upload tab and **Comment…** on each plan slot, plus a link to the video in YouTube Studio. YouTube's API can't pin it.
  - Edits saved before open unchanged (no series).
- Upgrade phase 9a, **daily plan and calendar** (`clipping/plan/`):
  - **Today's plan** (card on Home): Kids, Sports and GTA 6 (and Other, in Settings), two slots a day at 12:30 and 19:30 Nairobi time, each changeable, with Lagos and Johannesburg times. Day and week views; slots and posts are kept in `clipping.db` (`plan_slots`, `plan_posts`).
  - **Fill the day** from the upload list (oldest first, right channel, never the same source moment twice a day), drag between slots, or pick from a list. Each slot shows the cover, title, length, its phase 7 check and where it goes.
  - **Schedule the day**: a dry run first, then **Yes, schedule**. YouTube as private with `publishAt` (kids Shorts made for kids), TikTok, Reels and Facebook through Postiz (`postiz.send_row` is now shared). A Short is never sent to YouTube twice (upload list, plan record and the results files of `run_upload.py` and `run_fb_upload.py` are checked). A **Private test** mode sends nothing public.
  - `youtube_uploader/`: English messages, default time zone Africa/Nairobi (also the Facebook uploader), `run_upload.py` starts again without the removed safety module; command-line options unchanged.
- Upgrade phase 8, **local languages** (`clipping/languages.py`):
  - English, Swahili, Sheng, Nigerian Pidgin and Zulu, each with what Claude is told when it writes or translates and the free voices that read it. New voices: Daudi and Rehema (Tanzanian Swahili), Themba and Thando (Zulu).
  - Clip Editor: **Language** in the Voice tab (the script is written in it; a voice that can read it is picked, and picking a voice that can't read it changes the language). Caption **Translate** adds Sheng and Pidgin and tells Claude how each is spoken.
  - Per channel: brand kits keep `voice_language` and `captions_language` (**Speaks** and **Captions in**); new edits start in them and the translate box starts on the captions language. Kits saved before keep working (the language of their voice).
  - Studio: `--voiceover-lang` takes `sw`, `sheng`, `pcm` and `zu`; the storyline and the voice-over script follow it, and the brand kit picker sets it.
- Upgrade phase 7, **checks before posting** (`clipping/editor/post_checks.py`, Check tab of the Clip Editor):
  - **Ready to post?** panel: hook, own work and repeats, each green, amber or red, with the worst as the overall colour. Export and Export tonight run it and ask before exporting anything red.
  - **Hook score**: Claude scores the first 3 seconds 1 to 10 with one fix (pictures, hook, captions, first voice line). Saved in the edit (`review.hook`, stale once the start changes) and in `hook_scores` in `clipping.db`, with the exported video's path; past scores with real "stayed to watch" numbers are shown to Claude.
  - **Own-work meter** (0 to 100): voice-over share, original sound on its own, longest untouched stretch, music in the source sound (a short sound scan), own captions, own layout; with the top three things to change.
  - **Repeat checker**: every export remembers its moments (`posted_moments`: the source by the Downloader's site and id, the time range and small picture fingerprints). The same moment on any channel is red, a look-alike picture amber.
  - Tests now keep `clipping.db` in a temporary folder (`CLIPPING_DATA_DIR` in `tests/conftest.py`).
- Upgrade phase 6, **overnight mode and watch folder** (`clipping/jobs/`, `clipping/gui/jobs_window.py`):
  - A **job list** in `clipping.db` (make clips, export, download): waiting now or tonight, running, done, failed, stopped; reorder, stop, try again, remove, one log per job.
  - **Job worker** (`python -m clipping.jobs.worker`): one at a time (lock file), low priority (nice 10, idle disk), started in the background by the apps and wrapped in `systemd-inhibit` so the laptop doesn't sleep; jobs left running by a crash are marked failed.
  - **Work tonight**: night start and end (default 23:00 to 07:00), armed for one night; the worker waits for it and stops starting new jobs when it ends.
  - **Watch folder**: every video dropped in it becomes a Make clips job once it has stopped growing, each file once.
  - **Morning report** in `reports/`, shown on Home and in the Jobs window.
  - Buttons: **Jobs…** on Home, in the Studio and the Clip Editor; **Do it tonight** in the Studio; **Export tonight** in the Clip Editor. Nothing changes for jobs started the usual way.
- Upgrade phase 5b, **brand kit per channel** (`clipping/brand_kits.py`, `clipping/editor/gui/brand_kit_panel.py`):
  - One kit per channel in `brand_kits.json` (move it with `$CLIPPING_BRAND_KITS`): caption font, colours and position; title bar, accent and border colours and font; logo; intro and outro stings; voice and voice effect; the layout new moments start with; the Studio's caption style. Logo and stings are copied into `brand/<channel>/`.
  - Clip Editor: **Brand kit…** window (take from this edit, save, save and use, starting look). A saved kit is used on every new edit of its channel; the intro stays first and the outro last.
  - Studio: **Brand kit** picker fills the voice, caption style and logo watermark.
  - Channels without a saved kit look exactly as before. Caption style overrides can now also set the font and colours.
- Build brief for phases 9 to 12 on the laptop: `docs/plans/build-phases-9-12.md`.
- Upgrade phase 5a, **layouts, title bar and border** in the Clip Editor (`clipping/editor/layouts.py`, `clipping/editor/gui/layout_panels.py`):
  - Two new framings per moment: **Split screen** (gameplay box on top, face box below; share of the height and face-on-top can be changed) and **Picture in picture** (face box in a corner, size and corner can be changed, clear of the platform's buttons).
  - **Set the boxes…** window to drag the gameplay and face boxes on a still; **Find the face** (OpenCV); boxes remembered per creator (from the Downloader's note) in the editor's settings.
  - **Title bar** for the whole edit (the hook, "Part N" or your own words, top or bottom) and a **channel border**, in each channel's colours. Saved in `project.json` as `frame`; old edits open unchanged.
- Upgrade phase 4, **frame strip** in the Clip Editor (`clipping/editor/frames_strip.py`, `clipping/editor/gui/frame_strip_panel.py`):
  - Small pictures of the video on screen under the player, every 5 s, 1 s, ½ s or every frame (kept in `~/.cache/clipping/frames/`, the last 40 videos). Click to go there; Left/Right (or , and .) step one frame.
  - **Mark start / Mark end** land on whole frames; the marks show on the strip.
  - **Cover**: use this frame, or **Find the 3 best cover frames** of your cut (sharpness, faces, movement; dark or flat frames lose), each one press away from being the cover.
  - **Stills…**: this frame, every N seconds of a moment, or the best covers, full size as PNG or JPG.
  - The strip can be hidden (**Frames** tick box); it starts hidden on screens 820 px high or less.
- Upgrade phase 3, **new look and Home screen**:
  - **Clipping Home** (`clipping_home.py`, `clipping/gui/home_app.py`): one window with three big tiles, **Download**, **Make clips** and **Edit and post**; **Waiting for you** (downloads in the queue and failed, edits made today, exported videos not posted yet); **Latest downloads** with **Make clips** and **Edit** for each. It refreshes when you come back to it.
  - **Light or dark look and a colour per channel** (`clipping/ui/theme.py`): Kids orange, Sports green, GTA 6 purple, or the usual orange for all channels. Chosen on Home, kept in `look_settings.json`, and used by Home, Clipping Studio, Clip Editor and the Downloader (a thin bar in the channel colour along the top of each window). The light look with no channel is the same colours as before.
  - Bigger buttons and tabs in Clipping Studio and the Downloader (the Clip Editor keeps its sizes, it is packed tight).
  - The installer puts one **Clipping** icon on the Desktop; the other apps stay in the app menu, and Desktop icons you already have are kept.
- Upgrade phase 2, **Downloader queue, lists and sign-in**:
  - **Queue** tab (`download_queue.py`): many videos, one or two at a time, Pause, Carry on (yt-dlp continues the `.part` file), Stop, Retry, Up/Down, Remove, Clear finished, Pause all, speed limit; kept in the history database, so it is still there (and carries on) after the Downloader is closed. With no internet it waits and tries again every minute.
  - **Only on Wi-Fi** (`network.py`): the queue holds on mobile data or a Wi-Fi NetworkManager marks as metered (a phone hotspot).
  - **Many links…** (and pasting several lines) adds each link to the queue.
  - **Playlists and channels** (`lists.py`): the newest 200 videos (a YouTube channel's Videos and Shorts tabs too), filtered by last N days, over N views (1M, 500K), length, title words and newest N, skipping videos already downloaded; a missing date or view count is read from the video's page only when the filter needs it. Tick and untick, then **Download ticked**.
  - **Sources** tab: save a channel or playlist with its filter, and **Check for new videos** any day.
  - **Sign-in check** (`signin.py`): which sites you look logged in to in the browser you picked (no site is visited); Snap Chromium and Brave profiles are found.
  - **yt-dlp updates** (`updater.py`): checked once a day, installed into the app's Python, with **Go back** to the version before, and **Update yt-dlp and retry** on a failure that looks like the site changed.
- Upgrade phase 1, **Downloader** (`clipping_downloader.py`, `clipping/downloader/`, `clipping/gui/downloader_app.py`):
  - Keeps the videos you download in your own folder, `~/Videos/Clipping Downloads/<site>/<creator>/<date> - <title>.mp4`, with a `.jpg` cover, optional `.srt` subtitles and a `.clipping.json` note (link, creator, date, quality).
  - **Preview card** before downloading: cover, title, creator, length, views, date, whether the site needs you signed in, and the size of each choice (best, 1080p, 720p, 480p, MP3, M4A), with the cost in KSh at your data price (`formats.estimate`, `formats.cost_ksh`).
  - Subtitles in the languages you pick, **no watermark** where the site offers it (TikTok), AV1 avoided when another codec is offered, speed limit, Stop and carry on later, sign-in cookies from your browser.
  - **History** in `~/.local/share/clipping/clipping.db` (`history.py`): the same video is never downloaded twice without asking; your `youtube_tracker` list is imported once.
  - **Make clips**, **Open in Clip Editor**, **Play** and **Show in folder** for every downloaded video.
  - `scripts/check_sites.py` checks which sites work on your computer; the installer adds a Clipping Downloader icon.
- Clipping Studio takes **videos already on your computer** as well as links (`engine.local_video`): the link box keeps file paths with spaces (`settings.split_links`), **From my downloads…** adds them, and `clipping_studio.py --add VIDEO` opens with them. Your file is linked or copied into `outputs/`, never moved, and the creator names from the Downloader's note are kept out of tags.
- Clip Editor: `clip_editor.py --video VIDEO` starts a new edit with that video (`open_video_as_new_edit`).
- Clip Editor phase E, **extras**:
  - **Shapes** 1:1, 4:5 and 16:9 as well as 9:16 (`Project.shape`), with **Export in several shapes**. Text keeps the same size for tall videos and scales by area for the others (`styles.text_scale`).
  - **Stickers** from `assets/stickers/` (18 starter stickers made by `scripts/make_stickers.py`) and your own; anchored to their moment and placed with Place on video.
  - **Green screen** (chromakey) and **background removal** (MediaPipe selfie model, downloaded once on request) for reactions laid over the video (`cutout.py`).
  - **Caption translation** with Claude, keeping the original; show the original, the translation or both; `captions.<language>.srt` on export (`translate.py`).
  - **Template gallery**: named templates with a picture in `My Edits/Templates/Gallery/`, apply or delete (`templates.save_named`, `apply_full`).
- Clip Editor phase D, **motion and effects**:
  - **Visual effects**: shake, glitch, blur, flash and zoom punch, anchored to their moment (`overlays` type `effect`, `motion.py`).
  - **Keyframes**: zoom, position and volume per moment (`Segment.keys`), opacity for pop-ups, arrows, circles and the logo (`opacity_keys`); straight lines in between.
  - **Speed ramps** (`Segment.speed_to`, played as 8 small steps), **reverse** (up to 15 s), **flip**, **turn** 90/180/270 and **steadying** with ffmpeg's vidstab (`Segment.stabilise`, first pass kept in `<edit>/Stabilise/`).
  - Captions, voices and effects follow ramped and reversed moments.
- Clip Editor phase C, **sound**:
  - **Noise reduction** per moment (`Segment.denoise`) and for mic recordings (`voices["mic_denoise"]`), with ffmpeg's afftdn.
  - **Remove silences**: find quiet parts (`sound.find_silences`), see them on the timeline, untick any, cut the rest in one Undo step; warns about captions and voice lines inside.
  - **Voice effects**: deep, high, robot, echo, radio, per line (`line["effect"]`) or for every line (`voices["effect"]`).
  - **Beats**: find the music's beats with numpy (`beats.py`), show them on the Music lane, snap drags and cuts to them.
  - **Save sound only** as MP3 or WAV, the same mix as the export (`sound.export_audio`).
- Clip Editor phase B, **most wanted features** (Framing tab):
  - **Freeze frame** at the playhead, 0.3 to 5 s: the moment splits, the frame holds in between (`Segment.freeze`), its own sound pauses, music and voices carry on. Deleting it joins the moment again.
  - **Transitions** between moments: cut, fade through black, dissolve, slide, zoom, 0.2 to 1 s (`Segment.join`, `Segment.join_seconds`), drawn with ffmpeg's xfade and a sound crossfade. They overlap the moments, so the cut list shows how much shorter the video gets, and everything placed on a moment follows. A transition never takes more than half of either moment.
  - **Colour and filters**: looks (Vivid, Warm, Cool, Black and white, Faded, Punchy) and brightness, contrast, saturation and warmth sliders per moment or for all (`Segment.look`, `clipping/editor/looks.py`).
  - Edits with only cuts and no looks render with exactly the same ffmpeg command as before.
- Clip Editor phase A, **easier editing**:
  - Timeline: drag a moment's edges to trim it and its middle to move it; zoom with Ctrl + wheel or − / + / Fit, scroll when zoomed; edges snap to the playhead and the other moments (Shift or the **Snap** box turns it off); Esc cancels; one Undo step per drag. The buttons are unchanged.
  - Faster previews: each moment is cached in `<edit>/Preview/pieces/`, joined without re-encoding, then one pass adds text, reactions, logo and the sound mix. On a 37 s cut of 6 moments the wait after trimming a moment went from about 12 s to 6 s, after a text change from 12 s to 4 s, and after moving a moment from 12 s to 5 s; the very first preview takes about the same as before (13 to 15 s). The export is still one pass from the original videos.
  - **Place on video**: drag the hook, pop-ups, arrows, circles, corner reactions and the logo on a still of the cut to move them, and drag the corner to resize; right-click puts one back. New optional fields: hook and pop-up `x`, `y`, `scale`; corner reaction `x`, `y`, `width`; logo `x`, `y`. Without them everything renders exactly as before.
  - Drag a reaction thumbnail from the Reactions picker onto the timeline to put it in there.

### Changed
- Clip Editor: **Left** and **Right** now step one frame; **Shift+Left** and **Shift+Right** step one second (what plain Left and Right did before).
- Clip Editor: the player gives up height before the rows under it, so on a small screen the buttons under the player are never pushed out of sight.
- Clip Editor: pop-up text is now anchored to its moment (like captions and sound effects), so it follows when moments are dragged, trimmed or reordered. Pop-ups in older edits are anchored where they show, so those edits look the same.

### Added
- Clip Editor, **reactions inside your cut**: put a reaction (video, GIF or picture) in at any point of My cut. The moment there is split, the reaction plays in between, and the video gets longer by its length. Move it, make it shorter or longer, or delete it (the split halves join again).
- Clip Editor **Reactions** tab: thumbnail picker by mood, **★ Favourites**, **Play**, **Add your own…**. Pictures and GIFs in `assets/reactions/` are now listed, not only videos.
- Clip Editor: **Replace it completely** silences the original sound; **Use my own picture…** for the cover; **Open in a big window** shows the whole script.
- Clip Editor layout: draggable columns with a wider tool panel, folding sections, text that wraps to the panel, and the timeline always on screen. The smallest window is now 1060x680.
- Clip Editor, **Voice** tab: pick a voice for a single line, and set the voice-over volume (0 to 200 %).

### Fixed
- Clip Editor: a cut with no sound at all (videos without sound, or muted, and no voice, music or effects) failed to export; loudness is now left alone when there is nothing to hear.
- Clip Editor: indented help text (the Story mode notes) wraps inside the panel at 1366x700.
- Clip Editor, from the 28 November 2026 test notes:
  - **Voice-over volume** now makes an audible difference. Above 100 % the other sounds turn down while the voice speaks.
  - Speed and pitch have their own **Apply speed** and **Apply pitch** buttons, each undone with one Undo.
  - **Remove** (character) works from the list or the name box.
  - A mic recording that is almost silent is refused with advice on the computer's input device; good ones are levelled so they can be heard.
  - **Make captions** offers the script in every mode.
  - Script lines no longer start with `{"text": ...`; older edits are cleaned when opened.
  - The picked line is edited in a box that wraps.
  - The hook can last longer than 4 seconds, up to the whole video.
- Clip Editor, from the phase 2 retests and phase 3 hands-on test (27 November 2026):
  - A hook made only of emoji now moves (Pop, Bounce, Slide down, Shake) and gets the box. Changing the hook while watching My cut replays it.
  - The hook box can be any colour (**Colour…**); the words turn black on a light box.
  - The Story and Voice lists have scrollbars and the mouse wheel scrolls the list, not the page. Angles and the whole script are shown in full.
  - **Export** tab shows the cover picture, with ◀ / ▶ to change its frame.
  - The timeline has an **Original video** lane (click it to go there) above a **Moments** lane.
  - **Make captions** switches to My cut, where the captions are drawn.
  - **Speed up this line** no longer silences a line you recorded yourself.
  - My cut now says when script lines have no voice yet, instead of playing silently without a word.
  - Changing the words of a line you recorded with the mic no longer leaves it silent: **Make voices** speaks it again (or record it again).
- Clip Editor, from the phase 2 hands-on test (27 November 2026):
  - A clip opened from My Clips starts with one whole-clip moment. Adding your own moments from that video now takes it out (Undo brings it back), so your cut is only what you picked. A whole-clip moment you trimmed or split is kept.
  - My cut stops at the end of each moment (**Stop after each moment**, on by default). The player says **ORIGINAL VIDEO** or **YOUR CUT · moment N of M**.
  - **Move up** / **Move down**, also Alt+↑ / Alt+↓. Button labels that were cut off now fit.
  - **Make captions** only listens to moments that have none yet and keeps your fixes on the rest. It warns when the clip already has captions in the picture. The caption list is taller, scrolls on its own and shows the moment number.
  - The emoji menu shows colour pictures.
  - Hook line: **Movement** (Pop, Bounce, Slide down, Shake) and an optional orange box.
- Clip Editor, from the phase 1 hands-on test (26 November 2026):
  - **Open…** on a video now starts a new edit with it (a Clipping Studio clip brings its upload details). Any other file shows "That isn't a saved edit" instead of a technical error.
  - In **The video I'm cutting from**, playing a selected moment stops at its end. Play again replays it; outside the moment the video plays freely.
  - A typed moment that lies outside the video is refused with the video's length, and nothing from that line is added.
  - Removing the last video empties the player.
  - **My cut** now shows the selected moment after the preview is remade, instead of jumping to the start.
  - **Space** plays and pauses even when a button has focus.
  - Framing: the position sliders are greyed out when they can't change the picture, with a note for videos that are already 9:16.
  - Cut list: From, To and Length come first and are shown in full, with the selected moment written out under the list.

### Added
- **Joined videos** (`--join`, "Join links into one story" in Clipping Studio, on by default there): two or more links become one video, so a clip can use moments from all of them. In story angles, `V2 11:40` means 11:40 in the second link. Videos that differ in size or format are converted first.
- **Storyline cuts** (`--storyline-cuts`, "Follow my story times"; always on when joining): the clip picker now sees your story angles, and one clip can use moments from anywhere, in story order. Not supported with the self-hosted vLLM provider.
- Clipping Studio main screen: drop-downs for subtitles (Whisper or the video's own), download quality and Whisper model.
- Clipping Studio **Story angles**: more than one story direction. Add as many angle boxes as you like (up to 8, **+ Add angle**) next to the Story direction box; the new `--story-angles` option takes the same list for the command line. Each Short is told through its own angle, spread over the Shorts in order (a Short can get more than one when there are more angles than Shorts, so no angle is dropped). Series mode stays one continuing story with each part leaning into its angle. The angle for each part is saved in `Storyline.txt`. The Story direction box still works as the overall direction.
- Clip Editor **Voice** tab and Clipping Studio **Voice** setting: the voice pickers now list the most popular free voices on Shorts first (Guy, Aria, Jenny, Brian, Andrew, Christopher, Ava, Ryan, Sonia and more, including the "Multilingual" variants), so you can pick a voice you already know. All are free edge-tts voices. The Kenyan, Nigerian and Swahili voices and each channel's default voice are unchanged.

### Fixed
- A video saved from an earlier link could be reused for a new link. Saved files are now tied to their link(s) and download quality and deleted when these differ; a saved AI answer is only reused for the same link(s).

### Changed
- Everything you see while the tool runs is now in English: progress messages, warnings and errors in the clipping pipeline, providers and render steps.
- The AI instructions (clip picking and voice-over script) are now written in English, and all titles, captions and descriptions are requested in English for an English-speaking African and worldwide audience. Field names in the JSON stay the same.
- The downloaded source video and the cached glitch transition now live in `outputs/` instead of the project folder.
- Voice-over now plays over the moving clip by default (`--voiceover-mode overlay`). The original audio ducks to `--original-volume` (now 0.3) while the narrator talks, and captions show the narrator's words during that window. The previous freeze-frame intro is still available with `--voiceover-mode intro`.

### Added
- ClipsAI and Postiz, run by Claude. `clipping/integrations/clipsai_tool.py` finds clips from the speech and follows the speaker (optional install: `requirements-clipsai.txt`; results cached in `outputs/clipsai/`). `clipping/integrations/postiz.py` sends the Clip Editor's upload list to TikTok, Instagram Reels, YouTube and Facebook through the Postiz public API (dry run unless asked, one upload per video, never twice to the same account, schedules in Nairobi time). Clip Editor: **Find clips…**, **Follow the speaker (ClipsAI)** and **Send to Postiz…**; the Framing tab now scrolls. Claude Code gets the jobs as tools (`clipping/claude_tools.py`, `clipping_mcp.py`, `.mcp.json`, `.claude/settings.json`, `CLAUDE.md`, `scripts/connect_claude.sh`). Upload list rows gain `instagram_caption`, and rows sent through Postiz count as uploaded. Clipping Studio's API keys include `POSTIZ_API_KEY` and `POSTIZ_URL`. Claude can also watch an edit (`clipping/editor/watch.py`: numbered contact sheets of the cut with speech and script times), look at the reaction clips, and add or remove reactions; the Clip Editor reloads an open edit when its file was changed outside the window.
- Clip Editor phase 6: **Other platforms** on the Export tab with TikTok, Instagram Reels and Facebook Reels text that follows the YouTube text until you change it (character counters and limits, **Write them with Claude**, **Follow YouTube**), saved next to the video as `TikTok.txt`, `Instagram.txt` and `Facebook.txt`. The player can shade one app's button areas or all of them. **Export several edits…** exports today's edits one after another, skipping broken ones. Every export is added to `Ready to post/upload_manifest.json` in the shape the YouTube and Facebook uploaders already read (rows that were uploaded are never changed), and **Copy YouTube command** / **Copy Facebook command** give the command to post them. **My Clips…** and `python clip_editor.py --clip <video>` open a Clipping Studio clip as a new edit with its upload details.
- Clip Editor phase 5: **Check** tab. **Check my edit** runs the app's own checks: hook in the first 2 s, length per platform, text in the button areas, caption timing, music level and dip, licence note, loudness, title, hashtags and description, missing files, emoji font, and the Kids reminder. **Fix it** handles the simple ones. **Ask Claude to check** returns suggestions for captions, hook, pop-ups, title, description and hashtags (child-safety notes on Kids), with tick boxes and **Apply ticked** as one undo step. **Suggest a cut** asks Claude for a 15, 30, 45 or 60 s version, checks it, previews it and applies it. **Channel templates** live in `My Edits/Templates/<channel>.json` (caption look, hook length, music, logo, loudness, framing, hashtags, description footer) and new edits start from them. Export runs the checks first. Claude is reached through `clipping.providers.claude` (the Claude Code program or an API key).
- Clip Editor phase 4: **Music and SFX** tab with music by mood from `assets/bgm/` (volume, start point, fades, repeat, a licence note that goes into the YouTube description), music that dips under voices and speech, 10 starter sound effects in `assets/sfx/` (made by `scripts/make_sfx.py`, free to use) placed at the player's time, and loudness evened out to about −14 LUFS on every export (the measured value is in the export log). **Reactions** tab with reaction clips as a full-screen cut-away (the video keeps playing underneath, never frozen) or a rounded corner box, arrows and circles, a channel logo remembered per channel, and **Use Claude's cues** for script cues. Sound effects, reactions, arrows and circles follow their moment when the cut changes. Everything is drawn and mixed in the same single ffmpeg pass, and the Music, SFX and Reactions timeline lanes show them. `assets/bgm/README.md` is now in English.
- Clip Editor phase 3: **Claude storyline and voice**. **Ask Claude to watch** reads the speech and a sheet of frames and writes a timed scene log with viral scores (★ for 7 or more; **Add to cut** puts a scene in your cut; cached per video). Pick **Explain**, **React** or **New story** (with characters) plus an angle (or **Suggest 3 angles**); the channel sets the tone. **Write the script** gives lines timed to your exact cut that fit the time they have, stay with their moments when you reorder, trim, split or delete, and can be edited, moved 0.5 s, rewritten with a note, or removed. Series memory per channel in `My Edits/series-<channel>.md`. **Voice** tab: free edge-tts voices (Kenyan and Nigerian English, Swahili, US and UK English) with samples, a voice per character, speed and pitch, cached files in `<edit>/Voice/`, **Record with mic**, **Play line**, **Speed up this line** and **Shorten with Claude**. Voices are mixed in the same single ffmpeg pass as the preview and export (the footage never freezes). The original sound has a per-moment slider (Explain 100 % and dips to 25 % under the voice, React 100 %, New story muted) and **Keep game sounds, remove talking**. **Make captions** can take the words from the script with the voice's word timings. A **Voice-over** lane on the timeline shows each line. The **Ask Claude** button does the next step (watch, angle, script, voices). `voice.voice_clips(project)` gives every voice line in edit time for the sound phase's mixer.
- Clip Editor phase 2: **Make captions** turns the speech in your moments into captions with faster-whisper (small, on the CPU, cached per moment), and they follow the cut when you reorder, split or trim. Fix words, split, join, delete and nudge lines in the Captions panel; each channel has its own caption look with size, position, highlight and capitals settings, kept clear of the platform buttons. Add a hook line (1 to 4 s), pop-up text and emoji (needs `fonts-noto-color-emoji`). Captions and text are burned in with one ffmpeg pass, the same in the preview and the export. Export now also writes `cover.jpg` from a frame you pick (with optional text), `captions.srt` and `YouTube.txt`, and reminds you about "made for kids" on Kids edits.
- Clip Editor desktop app, phase 1 (`python clip_editor.py`, or the Desktop icon from `bash scripts/install_desktop_app.sh`): add full videos, pick your own moments by typing ranges (`1:02-1:10, 2:38-2:49`) or with I/O while watching, reorder, split, delete and nudge them, see the total length against 15/30/45/60 s and platform limits, frame each moment for 9:16 (automatic crop that follows people, manual crop, blurred-background fit, zoom, speed), watch a quick 540x960 preview with the platform button areas shaded, and export one 1080x1920 video to `Ready to post/`. Edits autosave to `My Edits/<date> - <name>/project.json` with undo and redo. Code in `clipping/editor/`.
- Claude is the main AI (`--ai-provider claude`, now the default) with Gemini as automatic backup. Claude looks at contact sheets of the video when picking clips, and is reached through the installed Claude Code program or an Anthropic API key (`--claude-backend`, `--claude-model`, `--no-claude-frames`, `--claude-max-sheets`).
- Storyline voice-overs written from the full captions: `--story-mode series` (one continuing story across the Shorts from a video), `standalone` (a separate story per Short) or `classic`; `--story-brief` for your direction. Saved as `Voice-overs/Storyline.txt`.
- Clipping Studio desktop app (`python clipping_studio.py`, or `bash scripts/install_desktop_app.sh` for an app-menu and Desktop icon on Ubuntu): links, quick choices, Start/Stop with live progress, every option under All settings with search, API keys saved to `.env`, and named profiles.
- `--min-length` and `--max-length` set how short or long the AI's clips may be (default 20 to 179 seconds).
- Finished clips are sorted into `My Clips/<date time - title>/` with Videos, Thumbnails, Captions (.srt), Voice-overs (audio + script) and Upload details folders. `--no-library` keeps the old layout; `--library-dir` moves it.
- `--voiceover-offset` and a per-clip `voiceover_offset` to choose when the narrator starts.
- Reaction clips: drop short clips into `assets/reactions/<mood>/` (laugh, shock, hype, sad, cringe or your own). The AI marks moments in each clip (`reaction_inserts`), the clip pauses, the reaction plays for about a second with its own sound, and the clip carries on. Never during the voice-over, near the start or end, or closer than 4 seconds apart. `--max-reactions` (2), `--reaction-seconds` (1.2), `--reaction-volume`, `--reactions-dir`, `--no-reactions`.

## [v1.16.7]

### Added
- Studio Settings accepts YouTube cookies exported in Netscape TXT format for downloads on the connected backend. Users can replace or remove the session upload. The Studio notebook can reference an attached cookie file in place.

### Fixed
- vLLM context errors now distinguish oversized prompts from requests that can fit with a smaller output budget and retain the measured counts in job diagnostics.

## [v1.16.6]

### Changed
- The Studio and vLLM notebooks place managed Python and package installations in temporary session storage by default and report free space before Studio starts. Users can select the previous checkout locations or a smaller Studio installation with CPU Torch. GPU Torch remains the default.

## [v1.16.5]

### Fixed
- **Kaggle vLLM native imports**: Pin official TorchCodec 0.17.0 CPU wheels with checksums for the isolated Python 3.11/3.12 server environment, addressing the reported `libnvrtc.so.13` failure before model loading on the CUDA 12.9 preset. Setup now checks CLI imports after `pip check` and retains diagnostics in `logs/kaggle-vllm-import.log`; vLLM inference remains on GPU. Existing environments need setup rerun after stopping the managed server. Added mocked regression coverage and recovery instructions; runtime validation remains pending in Kaggle, with no tests or installations run on the user's PC.
- **Kaggle model switching**: Select the matching reasoning parser for recognized official Gemma 4 and Qwen3 checkpoints instead of applying the Gemma parser to every model. Other models do not inherit a parser automatically; the helper accepts an explicit parser override or `none`. Documented an experimental Qwen3 4B AWQ configuration without claiming validated T4 capacity or clip quality.

## [v1.16.4]

### Added
- **GitHub Pages Studio languages**: English (`en`, default) and Indonesian (`id`) across the Dashboard, New Job, Job Detail, Settings, and connection dialogs. The sidebar language selector remembers an explicit browser preference and updates labels, validation, statuses, and dates immediately while preserving form values, progress subscriptions, and video elements. Backend payloads, generated content, and raw server diagnostics retain their existing behavior. Added localization regression tests and usage/contributor documentation.

## [v1.16.3]

### Fixed
- **Regular Studio notebook on Python 3.13 kernels (#12)**: Reuse the shared Prepare Python 3.12 bootstrap before application setup, passing the selected interpreter and isolated bootstrap environment instead of the notebook kernel's Python. The application dependency guard remains unchanged; unsupported direct setup now points to the preparation cell. Updated Studio setup documentation and notebook regression coverage. No tests or runtime installs were executed on the user's PC; the revised notebook still needs validation in Kaggle/Colab.

### Added
- **Optional local vLLM in the regular Studio notebook**: `START_LOCAL_VLLM=True` prepares the existing separate Gemma 4 Q4 server environment, performs GPU preflight/startup and a short-transcript evaluation, and provides a managed-server stop cell. The default remains off for Gemini/NVIDIA or an existing vLLM endpoint. The supplied Kaggle T4 log confirms one successful short evaluation with the prior dedicated vLLM notebook and T4 workaround; full video/Studio validation remains pending.

## [v1.16.2]

### Fixed
- **Kaggle Gemma 4 on T4**: The supplied server log identified a Triton attention kernel requesting 96 KiB shared memory on hardware limited to 64 KiB, causing the first inference to terminate the server. Start now applies a bounded tile-size workaround in the isolated vLLM 0.32.0 server environment on SM 7.5, with source/version checks, an original-file backup and atomic/idempotent writes. Model, memory budget and single-GPU selection stay the same. Added mocked regression coverage and recovery instructions; the workaround still needs inference validation in Kaggle, and no tests were run on the user's PC.
- **vLLM failure diagnostics**: Preserve bounded per-attempt stage/HTTP-status history and the final failed stage in run metadata. An inference error followed by a failed tokenization connection no longer loses its original diagnostic context. The Kaggle eval cell now displays the server log tail on failure. Added mocked regression tests and log-retrieval instructions.

## [v1.16.1]

### Fixed
- **Kaggle vLLM bootstrap with a Python 3.13 kernel**: GPU preflight and process-control commands no longer reject the notebook's Python version. A new Prepare Python cell reuses CPython 3.12 or installs it under the checkout cache through checksum-pinned uv, then runs application/server setup using that interpreter. The kernel, system Python and dependency constraints remain unchanged. Added mocked regression coverage; execution is deferred to Kaggle at the user's request.

## [v1.16.0]

### Added
- **Self-hosted vLLM provider**: CLI and both Studio interfaces support a served model/alias and output-token budget. Operator environment configures the endpoint and optional key. Local analysis and CLI voiceover do not fall back to cloud providers. Added exact token preflight, structured JSON, temporal validation, bounded retries, and `ai_run_meta.json` provenance while retaining the legacy response-cache filename.
- **Kaggle Gemma 4 Q4 setup**: Separate server environment, pinned official QAT W4A16 model and vLLM version, managed process helper, notebook, short-transcript evaluation and opt-in live test. This is an experimental single-GPU preset; memory fit, quality and performance still require Kaggle validation. Tests were authored but not executed on the development PC at the user's request.

### Changed
- Extracted Gemini and NVIDIA transports into `clipping/providers/`, sharing the clip schema while preserving Gemini's dialect, public engine functions, retry patch points, NIM request and existing cloud fallback behavior. Added frozen schema/request contract tests.

### Fixed
- Declare the OpenAI client dependency in the main manifests so NIM works outside the Kaggle requirements. Validate credentials for the selected provider instead of requiring a Google key for every CLI job. Cache-only analysis does not require provider credentials or a reachable server; missing cache fails clearly.

## [v1.15.7]

### Fixed
- **MediaPipe render failure**: Use the pinned BlazeFace short-range model supported by the MediaPipe 0.10.21 Tasks graph. The previous full-range model could initialize but failed on its first image with a tensor box-count assertion. CLI and Studio now share a new cache filename so existing full-range files are not reused or deleted. Short-range detection may be less effective for distant/small faces; the existing YOLO option remains available.
- **Face detector validation and diagnostics**: Test inference before caching a detector, close failed candidates without hiding the original error, and record the fixed `mediapipe_model_mismatch` category without raw provider/model error text. Correct the MediaPipe image namespace used by automatic speaker counting. Added regression tests and updated both READMEs, the face-tracking Wiki page, and Kaggle troubleshooting instructions.

## [v1.15.6]

### Fixed
- **Gemini API routing**: Explicitly use the API-key Developer API and `v1beta` for transcript analysis and voiceover, including fallback models. Google GenAI SDK 3 defaults to `v1`, which caused preview-model 404 errors followed by rejection of JSON mode. Model selection, JSON schemas, CLI arguments, and the existing retry policy are preserved. Added offline tests using the real SDK request builder.
- **Gemini diagnostics**: Record the installed `google-genai` version in Studio readiness diagnostics and preserve numeric Gemini HTTP error codes in saved exception chains without response bodies or credentials.

## [v1.15.5]

### Fixed
- **Kaggle ngrok startup**: Use a full HTTP upstream URL and select HTTPS options for pyngrok's v3 Endpoints or legacy v2 Tunnels API. This prevents pyngrok 9 from constructing `http://localhost:127.0.0.1:8000`, preserves older supported SDKs, and rejects non-HTTPS public URLs.
- **Tunnel failure diagnostics**: Preserve safe HTTP status, ngrok/agent error codes, and SDK version in flow logs without response bodies or secrets. Cleanup failures no longer hide the original tunnel rejection. Added offline regression tests using the real SDK request builder.

## [v1.15.4]

### Added
- **Persistent Studio flow logs**: Rotating JSONL files record Kaggle setup/startup, API requests, readiness, job stages, cancellation, per-clip rendering and recoverable fallbacks. Run/request/job IDs, durations, exception locations and numeric exit codes enable tracing without storing credentials, payloads or raw library output. A managed ASGI launcher records API import failures before lifespan starts; notebook instructions explain downloading logs and backups.

### Fixed
- **Kaggle renderer startup**: Select Matplotlib's non-interactive `Agg` backend in the managed subprocess environment. Inherited notebook inline backends can raise `ValueError` when MediaPipe imports Matplotlib in a venv without Jupyter packages. The notebook kernel and CLI environment are unchanged.
- **Readiness diagnostics**: Preserve the failed import module, safe exception categories/traceback locations, nested causes, and renderer dependency versions in startup failures. Raw exception text, source lines, local variables, and filesystem paths remain excluded; an unspecified import failure no longer automatically recommends recreating the environment.

## [v1.15.3]

### Fixed
- **Kaggle startup hooks**: Include `wrapt` in the isolated Kaggle requirements and disable Kaggle's automatic Gemini proxy patch for the managed backend, preserving Studio's configured provider behavior.
- **Notebook Secrets diagnostics**: Stop in Configure API Keys when the ngrok token is unavailable, explain exact-label/notebook-attachment requirements, and report only reader error classes without exposing secret values or provider response bodies.

## [v1.15.2]

### Fixed
- **Kaggle venv bootstrap**: Create isolated environments without invoking distro `ensurepip`. Validate the actual target interpreter, recover missing pip through host pip or the official PyPA bootstrap, and repair a valid partially created venv on rerun without deleting project outputs or installing into the notebook kernel.

## [v1.15.1]

### Fixed
- **Kaggle Studio dependencies and startup**: Run the backend in an isolated environment and a fresh Python process, with compatible NumPy/native-library constraints, checked installation, and renderer readiness checks before publishing the tunnel URL. Setup no longer deletes the notebook working directory or hides installer failures.
- **Web API readiness**: Added `/api/ready` to verify actual native imports and FFmpeg. Job admission fails early when the runtime is broken; `/api/health` remains the liveness endpoint.
- **Worker correctness**: Forward detected YouTube cookies, validate the selected AI provider, honor the Bypass AI toggle, validate job reuse and uploaded paths, and report failed renders accurately. Non-MP4 diarization no longer risks deleting the uploaded source.
- **Job lifecycle**: Cancel requests are cooperative and retained until the worker stops. Job snapshots are written atomically, interrupted jobs become failed after restart, and terminal SSE events include the final job state. API jobs are serialized to avoid collisions in shared renderer temporary files.
- **Web Studio connection and results**: Preserve the last working URL when a connection attempt fails, refresh pages after reconnect, send the ngrok bypass header on SSE requests, and fetch final clip results before stopping progress updates.
- Corrected the current notebook path in both READMEs and added Kaggle setup/troubleshooting documentation and regression tests. Existing CLI arguments and general CLI dependency files are unchanged.

## [v1.15.0] - 2026-09-26

### Added
- **YouTube Cookies Support**: Added `--yt-cookies` flag to solve 403 Forbidden / bot detection errors from YouTube. You can now pass cookies from your browser (e.g. `--yt-cookies chrome`) or point to a exported `cookies.txt` file (e.g. `--yt-cookies /path/to/youtube_cookies.txt`).
- **Jupyter Notebook Auto-Detection**: In Kaggle and Google Colab, `youtube_cookies.txt` is automatically detected and applied without needing to modify commands.
- **Web Studio Auto-Detection**: The backend API will automatically use `youtube_cookies.txt` if it exists in the project root.

---

## [v1.14.0] - 2026-09-25

### Added
- **Batch Multi-URL Processing**: You can now pass multiple URLs to the `--url` argument (e.g. `--url "link1" "link2" "link3"`). 
  - Each video is processed sequentially.
  - Generates a combined `batch_manifest.json` report at the end.
  - Automatically isolates outputs per URL into separate subdirectories (e.g., `outputs/video_1_ID/`) to prevent file collisions.
  - If a video fails, the pipeline automatically skips it and proceeds to the next video instead of crashing completely.
- **Whisper Pre-loading**: In batch mode, the heavy `faster-whisper` model is loaded only once and reused across all videos to drastically reduce subsequent initialization times.
- **Auto-Cleanup**: Added `--cleanup-source` flag to automatically delete the downloaded source video and subtitles immediately after a render finishes, saving significant disk space during large batch runs.

---

## [v1.13.4] - 2026-08-01

### Added
- **Web Studio Backend Shutdown**: Added a dedicated `POST /api/shutdown` endpoint to gracefully terminate the Uvicorn server in Kaggle/Colab environments.
- **Stop Server UI**: Added a "Stop Server" button directly into the main Studio sidebar (visible when connected) and the Connect Modal, allowing users to safely shut down the remote Kaggle notebook instance directly from the static frontend.

---

## [v1.13.3] - 2026-08-01

### Fixed
- **Web Studio Ngrok Block**: Added the `ngrok-skip-browser-warning: true` header to all `fetch` requests in `docs/studio/api.js` to automatically bypass the ngrok free-tier warning page that previously broke the API client.
- **Kaggle Server Event Loop Crash**: Modified `notebooks/Kaggle_Studio_Server.ipynb` to launch Uvicorn safely within Jupyter's existing asyncio event loop using `await server.serve()`, and removed the background threading and redundant status checks. The server now runs in the foreground reliably without throwing `RuntimeError`.

---

## [v1.13.2] - 2026-08-01

### Fixed
- **Web API BGM Import Error**: Fixed a breaking `ImportError` in `web/api/config_adapter.py` that caused the FastAPI server to fail on startup. Synchronized the API imports with the latest BGM refactoring in `clipping/config.py` (replaced `BGM_POOL` with `BGM_MODE`, `BGM_MOODS`, and `BGM_DIR`).

---

## [v1.13.1] - 2026-08-01

### Fixed
- **Web API Path Resolution**: Fixed a path resolution bug in the FastAPI backend (`os.getcwd()`) that caused 404 errors when downloading or previewing clips. The backend now reliably calculates absolute paths (`OUTPUTS_DIR`, `UPLOAD_DIR`, and `PERSIST_PATH`) relative to the project root, ensuring file serving works perfectly regardless of the working directory the server was launched from.

---

## [v1.13.0] - 2026-08-01

### Added
- **Web Studio (GitHub Pages + Remote GPU)**: A full browser-based Clipping Studio dashboard hosted on GitHub Pages that connects to a Kaggle/Colab notebook backend via ngrok tunnel.
  - **Dashboard** (`pages/studio/index.html`): Real-time job overview with stats cards (total jobs, completed, total clips, system status), job list with status badges, and auto-polling.
  - **New Job** (`pages/studio/new-job.html`): Full job creation form with URL/Reuse mode toggle, platform selector, clip count, aspect ratio, font style, AI provider, Whisper model, device selection, and 9 feature toggles (B-Roll, Hook Glitch, BGM, Karaoke, Hook V2, Silence Trim, YouTube Subs, No Subs, Bypass AI).
  - **Job Detail** (`pages/studio/job.html`): Real-time progress tracking via SSE + polling fallback, step indicators (Download → Transcribe → AI Analysis → Metadata → Render → Done), clip results with video preview and download links, and activity log viewer.
  - **Settings** (`pages/studio/settings.html`): API key management (Google Gemini, Pexels, HuggingFace, NVIDIA) with show/hide toggle, system info display (GPU, Whisper model, AI provider), and connection management.
  - **Connect Modal**: Paste tunnel URL, test connection with health check, auto-save to localStorage.
  - **Shared API Client** (`pages/studio/api.js`): IIFE module handling all backend communication — no build tools required.
  - **Kaggle Notebook** (`notebooks/Kaggle_Studio_Server.ipynb`): Ready-to-run notebook that starts the FastAPI backend and creates an ngrok tunnel. Compatible with both Kaggle Secrets and Colab userdata.
  - **Design**: Pure HTML/CSS/JS with Tailwind CDN, Inter/Outfit fonts, Lucide icons, glassmorphism cards, light/dark mode toggle, responsive sidebar layout, and smooth micro-animations.
  - Added `https://naufalrizqullah.github.io` to CORS origins in `web/api/app.py`.
  - Added "🎬 Clipping Studio" navigation link and "Open Studio" button to landing page (`pages/index.html`).

---

## [v1.12.0] - 2026-08-01

### Added
- **Image Watermark Support**: The watermark engine now fully supports image-based watermarks in addition to text watermarks.
  - Supported formats: **PNG** (with alpha transparency), **JPG**, **JPEG**, **WEBP**, **BMP**, **TIFF**.
  - Auto-scaling via `--watermark-scale` (default: 15% of frame height) with aspect ratio preservation.
  - Transparent PNG files render with proper alpha blending — ideal for logos and branding.
  - Non-alpha images (JPG) are automatically converted to RGBA for consistent compositing.
  - Image is loaded and converted once, then cached per frame-size for optimal per-frame performance.
  - File format validation at CLI parse time with clear error messages.
  - Usage: `--watermark --image "logo.png" --position top-right --padding 20 --opacity 50 --watermark-scale 10`

---

## [v1.11.0] - 2026-07-31

### Added
- **Watermark Feature**: Added support for customizable text watermarks overlaid on all rendered clips across all modes (Hybrid, Split-Screen, Camera-Switch).
  - Configurable text via `--text "Your Watermark"`.
  - Configurable position (`--position`) with 9 standard alignments (e.g., `center-right`, `top-left`).
  - Configurable padding from edges (`--padding`) and opacity (`--opacity`).
  - Auto-scaling font size with manual override via `--watermark-font-size`.
  - Built with a modular engine `clipping/studio/watermark.py` to support future image watermark capabilities.

---

## [v1.10.4] - 2026-07-20

### Added
- **YouTube Tracker: Random Unused Video**: Added a "Random Picker" feature in the YouTube Tracker to randomly select 1 unused video (prioritizing newer ones) from all playlists or manually added videos. Includes a new `#/random` route, detail view with sources, and a quick "Mark as Used" button.

---

## [v1.10.3] - 2026-07-18

### Fixed
- **Edge Glow Loop Stutter**: Fixed visual stutter/flash at 10-second loop points. The generator now mathematically adjusts the rotation speed so that color rotation aligns perfectly at the boundary.

### Added
- **Edge Glow Mode (`--edge-glow-mode`)**: Added a new CLI option with choices `['default', 'smooth', 'full']`. Defaults to `smooth` for automatic seamless loop rendering. Set to `full` to render glow across the full duration of a video without looping, or `default` to keep the original behavior.

---

## [v1.10.2] - 2026-07-16

### Improved
- **Unified Reel Status Polling**: Simplified `poll_reel_status` by removing the `wait_for` parameter. Both `PUBLISHED` and `SCHEDULED` reels now wait for `publishing_phase.status == "complete"` — Meta confirms this phase completes for both modes. The `publish_status` field (`"published"` or `"scheduled"`) from `publishing_phase` now determines the final manifest status, aligning with the official [Meta Video API Reels Publishing docs](https://developers.facebook.com/docs/video-api/guides/reels-publishing).
- **Post ID Storage**: `post_id` returned by `finish_reel` is now stored in manifest (`fb_post_id`) and upload results for referencing the actual Facebook Page post.
- **API Compatibility**: Status checks now accept both `"complete"` and `"completed"` phase statuses (Meta docs say `"completed"`, actual API returns `"complete"`).
- **Enhanced Status Sync**: `refresh_existing_facebook_statuses` now uses `publishing_phase.publish_status` for accurate status determination, and adds `"uploaded"` to the set of syncable statuses for timeout recovery.
- **Richer Polling Logs**: Status polling now logs `publish_status` alongside phase statuses for better debugging.

### Added
- **Rate Limit Enforcement (30 Reels / 24h)**: Counts recent uploads from the manifest (`fb_uploaded_at_utc` within the last 24 hours) before starting a batch. If the 30-Reel rolling window limit is reached, the batch is blocked. If only partial quota remains, the batch is automatically trimmed to the remaining slots.
- **Schedule Time Validation**: Validates `scheduled_publish_time` against Meta's platform limits before calling the API:
  - **Minimum 10 minutes**: If the calculated schedule is less than 10 minutes from now, it is automatically bumped to `now + 10 minutes` with a warning.
  - **Maximum 29 days**: If the calculated schedule exceeds 29 days from now, the batch is stopped (no further clips are uploaded).

---

## [v1.10.1] - 2026-07-15

### Fixed
- **Meta Reels API Timing / Sequence Timeout & Polling Logic**: Overhauled the Reels upload and status checking flow:
  - **Differentiated Polling**: Swapped sequence to call `finish_reel` before checking status. `PUBLISHED` reels now poll until `publishing_phase == "complete"`, while `SCHEDULED` reels only poll until `processing_phase == "complete"` (since scheduled reels remain pending-publication until their schedule time).
  - **Comprehensive 3-Phase Status Checks**: `poll_reel_status` now tracks and checks status for `uploading_phase`, `processing_phase`, and `publishing_phase`, raising a detailed exception on any error state.
  - **Status Synchronization**: Added `refresh_existing_facebook_statuses()` to check the Graph API for `pending`, `scheduled_processing`, and `scheduled` Reels on startup and update them. Includes transitioning `scheduled` to `published` once live.
  - **Status Check Timestamp**: Added `fb_status_checked_at_utc` field to preserve the original upload timestamp `fb_uploaded_at_utc` when running status synchronization checks.
  - **Manifest Persistence**: Added automatic fallback to load `updated_manifest_file` (e.g. `render_manifest_fb_uploaded.json`) if it exists, preserving upload states across multiple uploader executions.
  - **Anti-Duplication Skip Check**: Changed candidate selection to skip any item that has an existing `fb_video_id` regardless of status.
  - **Explicit Page ID & Validation Match**: Exchanged implicit `/me/video_reels` endpoints with explicit `/{page_id}/video_reels` and verified that the validated access token matches the configured `META_PAGE_ID`.
  - **Exception Tracking**: Initialized `video_id = None` before the upload session to ensure partially-created Reel session IDs are persisted in the manifest on failure.

---

## [v1.10.0] - 2026-07-14

### Added
- **Facebook Pages Reels Auto-Uploader (`facebook_uploader`)**: New standalone module for uploading Reels to Facebook Pages via the Meta Graph API. Follows the same manifest-based architecture as the YouTube uploader.
  - **4-Step Reel Upload Flow**: Create session → upload binary → poll processing status → finish (publish or schedule).
  - **Smart Scheduling with Cursor**: Reads existing scheduled posts from Facebook (`/{PAGE_ID}/scheduled_posts`), maintains a `last_assigned_time` cursor during the batch, and schedules subsequent clips at configurable intervals (default: 5 hours).
  - **Publish or Schedule**: First clip is published immediately if no existing queue; subsequent clips are scheduled via `video_state=SCHEDULED` with `scheduled_publish_time`.
  - **Fail-Fast Safety**: If any upload step fails or `SCHEDULED` is rejected by the API, the batch stops immediately — no fallback to `PUBLISHED` (prevents accidental mass-publish).
  - **Incremental Save**: Upload results and updated manifest are saved after each clip, so progress is never lost.
- **Facebook Uploader CLI (`run_fb_upload.py`)**: New CLI entry point mirroring `run_upload.py` for YouTube.
  - `--manifest-file`: Input manifest from clipping pipeline (default: `outputs/render_manifest.json`).
  - `--result-file`: Output upload trace JSON (default: `outputs/fb_upload_results.json`).
  - `--interval-hours`: Gap between scheduled videos (default: `5`).
  - `--test-mode`: Upload only the first video for testing.
  - `--tz-name`: Timezone for scheduling (default: `Asia/Makassar`).

### New Modules
- **`facebook_uploader/__init__.py`**: Package init, exports `upload_manifest_to_facebook`.
- **`facebook_uploader/uploader.py`**: Core upload logic — config/auth, scheduling, 4-step Meta Graph API flow, and main pipeline orchestrator.

---

## [v1.9.1] - 2026-07-09

### Added
- **Anti-Sliding Speaker Snap**: Implemented a caching mechanism for the last-known crop coordinates (`cx`, `cy`, `zoom`) per speaker in `--camera-switch` and `--dynamic-split` (`full` layout) modes. When switching back to a known speaker, the camera instantly snaps to their last location instead of awkwardly sliding across the 16:9 frame.
- **Switch Blend Duration (`--switch-blend-duration`)**: Added an option to customize the transition behavior when switching speakers. 
  - `0.0` (default) performs an instant snap (zero sliding).
  - `> 0` (e.g. `0.2`) performs a smooth, quick blend from the last-known position to the current smoothed position over the specified seconds.

---

## [v1.9.0] - 2026-07-09

### Added
- **B-Roll in Split-Screen & Camera-Switch**: B-Roll footage (Pexels) is now composited in `--split-screen` and `--camera-switch` modes, matching the existing behavior of the standard hybrid renderer. Previously, B-Roll data was only utilised in hybrid mode.
- **Voiceover Length Control (`--voiceover-length`)**: New CLI flag to control AI-generated commentary script duration. Options: `short` (~5-15s, 1-2 sentences), `normal` (~20-40s, 3-5 sentences), `long` (~40-60s, 5-7 sentences). Default changed to `short` so voice-over intros are brief by default.
- **Ambient Edge Glow on Voice-Over Intro**: The freeze-frame voice-over intro segment now features a slow-moving, multi-hue gradient glow around all four edges (Gemini-style ambient lighting). Generated via the new `clipping/studio/edge_glow.py` module and composited using FFmpeg `blend=screen`.
- **Full-Clip Edge Glow (`--edge-glow`)**: New CLI flag to apply the ambient edge glow effect across the **entire** output video (hook, voice-over, B-roll, and main clip). Without this flag, glow only appears on the voice-over intro segment. Implemented as a post-processing pass after final concat.

### Changed
- **Relaxed Spectrum Visualizer**: The voice-over intro waveform animation is now calmer — added a `lowpass=f=400` audio filter (removes high-frequency jitter) and reduced the render rate from `30` to `20` fps for smoother, less "noisy" wave movement.

### New Modules
- **`clipping/studio/edge_glow.py`**: Self-contained generator that produces a looping edge-glow overlay video using vectorised NumPy/OpenCV operations and piped FFmpeg encoding.

---

## [v1.8.1] - 2026-06-29

### Fixed
- **AV1 Codec Filter Bug**: Fixed an issue where `yt-dlp` would download AV1 videos (which crash Colab T4 hardware decoding) when `--source-height 1080` or `max` was used. AV1 is now strictly excluded even if packaged inside an `.mp4` container.
- **Voice-Over `use-dlp-subs` Crash**: Fixed a `KeyError: 'text'` crash that prevented voice-over generation when using the `--use-dlp-subs` flag, by safely supporting the YouTube JSON3 segment format.

## [v1.8.0] - 2026-06-29

### Added
- **AI Voice-Over Commentary Pipeline**: Added `--voiceover` flag to transform auto-clips into original commentary/reaction videos to prevent copyright/reused content bans.
  - Generates sharp analysis/opinion scripts (3-5 sentences) using Gemini AI.
  - Synthesizes natural-sounding narration using `edge-tts` (free, no GPU required).
  - Automatically ducks original video audio (to 15%) and overlays the AI narration as the dominant track.
  - Overrides the burned-in video subtitles to display the AI's commentary text instead of the original transcript.
- **Voice-Over Config Options**: Added `--voiceover-voice` (default: `en-US-AvaNeural`), `--voiceover-lang` (default: `en`), `--voiceover-style` (analysis, reaction, lesson, summary), `--voiceover-volume`, and `--original-volume`.

## [v1.7.6] - 2026-06-26

### Added
- **Wiki Documentation**: Created a comprehensive GitHub Wiki with 15 pages covering Getting Started, CLI Reference, Feature Guides, Colab deployment, and a detailed YouTube API Setup Guide.

## [v1.7.5] - 2026-06-26

### Added
- **URL Checker**: Added a new sidebar menu item "URL Checker" under Views. Users can paste a YouTube URL to quickly check if the video is already in the local tracker, view its status, and see which playlists it belongs to, without accidentally adding it to the database.

### Fixed
- **UI & Modal Layout Bug**: Fixed a frontend layout issue where the URL Checker results were overlapping, and fixed a broken "Edit Video Status" modal caused by rogue whitespace in HTML string templates and API fetch URLs.

## [v1.7.4] - 2026-06-23

### Fixed
- **Zombie Process Bug**: Fixed an issue where the background `yt_dlp` fetching threads failed to terminate when shutting down the server with `Ctrl+C`, resulting in zombie processes that caused the browser UI polling to hang indefinitely.
- **Missing Progress Bar**: Fixed a UI bug where the background fetching progress bar failed to render on the Playlist detail view page.

### Changed
- **Stuck Pulls Optimization**: Added a startup optimization to automatically reset any interrupted or stuck "running" background pulls in the database to a "failed" state, preventing perpetual loading states in the frontend after a server crash or abrupt restart.

## [v1.7.3] - 2026-06-24

### Added
- **Reschedule YouTube**: Added a new CLI tool `youtube_uploader/reschedule_youtube.py` to reschedule YouTube videos that are still scheduled or private.
- **Reschedule YouTube**: Updated `youtube_uploader/reschedule_youtube.py` to use the new `YouTubeUploader` class and added proper error handling for API quota and rate limits.
- **Reschedule YouTube**: Updated `youtube_uploader/reschedule_youtube.py` to support rescheduling videos with `part="status"` by including all necessary fields in the update request.

## [v1.7.2] - 2026-06-23

### Added
- **Asynchronous Fetching**: Fetching playlists is now done asynchronously in the background. The user interface remains responsive and displays a real-time progress bar to track the fetching process.
- **Channel Avatars**: YouTube channel profile pictures are automatically fetched in the background and rendered natively in the UI.

## [v1.7.1] - 2026-06-23

### Added
- **Dedicated Navigation**: Added standalone pages for Playlists (`#/playlists`) and Manual Videos (`#/manual`) with static sidebar links for direct access, decluttering the dashboard view.
- **Duplicate Prevention**: Added validation when adding manual videos. If a video is already in the database, a warning popup is shown and no data is modified.

## [v1.7.0] - 2026-06-23

### Added (YouTube Tracker)
- **Bulk Status Updates**: Added "Select All" and checkbox selection for videos in Duplicates, Source Detail, Channel Detail, and Search pages to mark multiple videos as Used, Candidate, Unused, or Skipped at once.
- **Quick Actions**: Added a quick "✓ Used" button on video rows to mark them instantly without opening the edit modal.
- **Improved Dashboard UI**: Split the "Add Playlist" and "Add Manual Video" forms into always-visible side-by-side cards.
- **Large Playlist Support**: Fixed an issue where playlists with >100 videos were being truncated. Added robust 3x retry logic with exponential backoff for fetching metadata.
- **Channel Avatars**: YouTube channel profile pictures now display on the Channels grid and inside the Channel Detail page headers.


---

## [v1.6.4] - 2026-06-22

### Changed
- **Split Mode Subtitles**: Updated subtitle rendering logic to automatically center text vertically when using the `split` ratio. Standard margin and alignment configurations are perfectly preserved and restored for other aspect ratios like `9:16` and `16:9`.

---

## [v1.6.3] - 2026-06-19

### Fixed
- **FFmpeg Crash in BGM Ducking**: Fixed a critical filtergraph crash during the BGM rendering phase (mode `ducking`). Previously, the vocal audio stream was improperly connected to two different filters (`sidechaincompress` and `amix`) simultaneously without using `asplit`, causing immediate FFmpeg failure. Also removed deprecated parameters (`dropout_transition`) from `amix` to ensure compatibility across all newer FFmpeg versions (v6.0+).

---

## [v1.6.2] - 2026-06-19

### Added
- **BGM Mixing Mode (`--bgm-mode`)**: New CLI flag to choose between two BGM mixing strategies:
  - `ducking` *(default)*: Sidechain compress — BGM volume automatically lowers when speech is detected, then returns to normal during silence.
  - `background`: Constant low-volume mix — BGM plays at a steady volume throughout the clip without any dynamic adjustment.
- **Centralized Filter Builder**: Extracted all FFmpeg audio filter logic into `build_bgm_filter()` in `audio_bgm.py`, eliminating duplicated filter strings across `core.py`.

### Changed
- **`audio_bgm.py` Cleanup**: Removed ~20 unused imports (`cv2`, `mediapipe`, `numpy`, `requests`, `PIL`, `yt_dlp`, etc.) that were leftover from the original Pixabay scraping code. The module now only imports `os` and `random`.

---

## [v1.6.1] - 2026-06-19

### Changed
- **Local BGM Asset Pool**: Refactored the Auto-BGM & Ducking feature to read MP3 files from a local directory (`assets/bgm/`) instead of relying on fragile web scraping from Pixabay. This resolves stability issues, rate-limiting, and failed downloads during the rendering pipeline. The system now randomly selects an MP3 based on the AI's requested mood (e.g., `chill`, `epic`, `sad`). It will automatically fallback to rendering without BGM if the local asset pool is empty.

---

## [v1.6.0] - 2026-05-22

### Added
- **Web GUI Studio**: Built a complete, responsive React/Vite dashboard to replace the CLI-only workflow. Features real-time job monitoring, rich configuration forms, visual progress tracking, and an integrated media gallery for downloading clips.
- **FastAPI Backend**: Built a robust, asynchronous REST API (`web/api/app.py`) with an in-memory job queue and persistent JSON storage (`outputs/jobs.json`) to handle concurrent clip generation without blocking.
- **Real-Time Progress Streaming**: Integrated Server-Sent Events (SSE) to stream live pipeline logs and progress percentages directly to the browser dashboard.
- **Docker Deployment**: Fully containerized the application with a multi-stage `Dockerfile` and `docker-compose.yml`, enabling one-click deployment of the entire backend, frontend, and rendering stack in an isolated environment.
- **API Key Management UI**: Added a settings page to configure Gemini, Pexels, HuggingFace, and NVIDIA API keys dynamically without manually editing `.env` files.

---

## [v1.5.4] - 2026-05-22

### Changed
- **Hook V2 Trailing Flash**: Added a flash/glitch transition after the **last** hook item, right before the main clip starts. Previously transitions only appeared between items — now the intro ends with a clean flash that separates the hook from the main content.

---

## [v1.5.3] - 2026-05-21

### Changed
- **Hook V2 Text Overlay Removed**: Removed the `drawtext` text overlay from Hook V2 micro-hook clips. The intro clips now render as clean video-only with face-tracking crop and no burned-in text.

---

## [v1.5.2] - 2026-05-20

### Fixed
- **Hook V2 Independent of `--no-hook`**: Fixed a critical issue where `--no-hook` was also disabling Hook V2. Now `--no-hook` only disables the old V1 teaser hook (3-second glitch intro), while `--hook-v2` works independently regardless of the `--no-hook` flag.
- **Hook V2 Missing from Final Output**: Fixed the final concat step which was discarding the rendered Hook V2 `.ts` file when `--no-hook` was active. The concat logic now has three distinct paths: Hook V2 (direct concat, no v1 glitch needed), Hook V1 (with glitch transition), and no hook.

---

## [v1.5.1] - 2026-05-20

### Fixed
- **Hook V2 Propagation Bug**: Fixed an issue where the multi-hook intro was only being rendered for the first clip (Rank 1). The pipeline now correctly applies the hook to all clips when the `--hook-v2` flag is provided, and auto-generates fallback hooks using timing division if the AI fails to return the `items` array.
- **Hook V2 Transition Rendering**: Fixed a silent FFmpeg failure when concatenating hook clips with transitions. MP4 transition files generated by `v2_helpers` are now correctly converted to `.ts` using `-c copy -bsf:v h264_mp4toannexb` to prevent hardware encoder crashes during stream remuxing.

---

## [v1.5.0] - 2026-05-20

### Added
- **Multi-Hook Intro V2 (`--hook-v2`)**: New dynamic multi-clip intro generator. AI picks 3-4 of the most punchy/controversial micro-moments from the clip, renders them as rapid-fire 0.5-2 second hooks, and stitches them together with customizable flash or glitch transitions. Configurable via `--hook-v2-items`, `--hook-v2-style`, and `--white-flash-duration`.
- **Segment-Based Clip Trimming**: AI now analyzes each clip for boring, silent, or filler sections and returns `keep_segments` — only the best parts are rendered and concatenated. This dramatically improves pacing, especially for long-form clips with dead air.
  - BGM ducking is applied after segment concatenation to ensure seamless audio across cuts.
  - Disable with `--no-segment-trim` to render full start-to-end as before.
  - Use `--silence-trim` to instruct AI to aggressively remove all pauses >0.5s.
- **V2 Transition Helpers**: New `clipping/studio/v2_helpers.py` module that generates white-flash and RGB-glitch transition clips using FFmpeg `lavfi` filters.
- **New CLI Flags**: `--hook-v2`, `--hook-v2-items`, `--hook-v2-style`, `--white-flash-duration`, `--no-segment-trim`, `--silence-trim`.

---

## [v1.4.0] - 2026-05-11

### Added
- ~~**Story Clip Mode (`--story-mode`)**: Removed in a later version.~~
- **New CLI Flags**:

### Changed
- **`--url` is now required**: The `--url` flag is required for all modes.

---

## [v1.3.0] - 2026-05-09

### Added
- **Multi-Platform Source Support**: Refactored the source engine to support multiple video platforms natively via the new `--source` CLI flag. You can now download videos directly from `youtube` (default), `tiktok`, `instagram`, and `gdrive`.
  - When a non-YouTube platform is selected, the download engine uses a simplified `yt-dlp` format selector optimized for their single-quality serving.
  - YouTube subtitle fallback (`--use-dlp-subs`) is automatically skipped for non-YouTube sources — Whisper is always used for transcription.
- **Source Platform Banner**: The startup banner now displays the active source platform for clarity.

### Fixed
- **HEVC PyAV Crash (TikTok)**: Fixed an `IndexError: tuple index out of range` crash during Whisper transcription. `yt-dlp` was occasionally fetching TikTok videos encoded in highly compressed H.265 (`bytevc1`), which caused PyAV's container demuxer to fail in environments like Kaggle and Colab. The non-YouTube download selector has been explicitly tuned (`bestvideo[vcodec^=h264]`) to prefer H.264 codecs, ensuring flawless audio extraction and maximum compatibility.
- **Google Drive Download (429 Rate-Limit)**: Replaced `yt-dlp`'s unreliable Google Drive extractor with a dedicated `gdown`-based downloader. `gdown` handles Google Drive authentication and cookie management far more reliably, resolving `HTTP Error 429: Too Many Requests` failures in Kaggle/Colab environments.
- **Post-Download Verification**: Added file existence checks after every download. If the video file is not found (e.g. due to rate-limiting, invalid URLs, or network issues), the pipeline now raises a clear error immediately instead of proceeding to Whisper transcription on a missing file.
- **Backward Compatibility**: Restored `--tiktok` as a deprecated CLI flag alias that maps directly to `--source tiktok` to prevent existing automated scripts and Colab notebooks from breaking.

---

## [v1.2.3] - 2026-05-08

### Fixed
- **Dynamic Aspect Ratio for Split-Screen & Camera Switch**: Fixed a bug where both Split-Screen (`MODE_SPLIT=True`) and Camera Switch rendering engines would statically force a `9:16` output regardless of the user's `--ratio` configuration. These modes now correctly support dynamic canvas bounds and arithmetic for arbitrary aspect ratios (such as `1:1`, `3:4`, and `4:5`) as intended.

---

## [v1.2.2] - 2026-05-07

### Added
- **Static Center Crop**: Added `--static-crop` flag to disable face tracking for `1:1`, `3:4`, and `4:5` output ratios. When active, the system bypasses AI detection and performs a direct, static center-crop, dramatically speeding up the rendering pipeline for formats that don't strictly require face-tracking.

---

## [v1.2.1] - 2026-05-06

### Added
- **Viral-Bility Scoring**: Added `viral_score` (1-100) to the AI analysis engine. The system now evaluates each clip's viral potential based on hook strength, emotional impact, and retention markers.
- **Viral-First Ranking**: Updated the pipeline to automatically sort generated clips by their `viral_score` in descending order, sequentially re-assigning ranks 1-N based on viral potential.
- **Integrated Account Classification**: Added a specialized classification layer to the metadata prompt. AI now automatically assigns each clip to a target account (Business, Life, Creator, or Muslim) based on its specific "angle" and content niche.
- **Modular Account Config**: Extracted target account definitions into a centralized `TARGET_ACCOUNTS` variable in `engine.py`. This allows for easy customization of account names, bios, and classification rules without modifying the core prompt text.
- **Visual B-Roll Hook Recommendations**: Added `recommended_visual_broll_hook` to AI-generated clip metadata. It provides 2-5 opening visual hook ideas (0-3 seconds) with search keywords and rationale, acting as a creative reference for manual B-roll hunting.
- **Enhanced Metadata Preview**: Expanded the CLI metadata preview to display the new `viral_score`, Target Account destination, and the AI's classification rationale.

---

## [v1.2.0] - 2026-05-01

### Added
- **Multi-Ratio Output Support**: Added three new output aspect ratios — `1:1` (Square), `3:4` (Instagram Portrait), and `4:5` (Facebook/Instagram Feed). All three use the same face-tracking crop behavior as `9:16`, automatically detecting and following faces within the narrower frame.
  - CLI usage: `--ratio 1:1`, `--ratio 3:4`, `--ratio 4:5`
  - Split-screen, camera-switch, B-roll, subtitles, glitch transitions, and dev-mode all fully support the new ratios.

### Fixed
- **16:9 Letterbox (No Stretch)**: When the source video's aspect ratio doesn't match the 16:9 output (e.g., a 9:16 or 1:1 source rendered to 16:9), the system now applies proper **letterboxing** (black bars) to preserve the original proportions instead of stretching the image to fill the frame.

---

## [v1.1.2] - 2026-05-01

### Fixed
- **Glitch Effect NameError**: Fixed a `NameError: name '_get_render_dims' is not defined` in `clipping/studio/effects.py`. Restored the missing import that was lost during the code extraction phase of the studio modularization.

---

## [v1.1.1] - 2026-05-01

### Fixed
- **Studio Orchestrator NameError**: Fixed a `NameError: name '_load_studio_internal_module' is not defined` in `clipping/studio/core.py`. Added the missing internal module loader definition to ensure the main orchestrator can correctly resolve and load specialized sub-modules at runtime.

---

## [v1.1.0] - 2026-05-01

### Changed
- **Core Engine Modularization**: Completed the second phase of the Studio architecture refactoring. The massive 3700-line `clipping/studio/core.py` file has been cleanly split into 11 specialized sub-modules (e.g., `face_detection.py`, `typography.py`, `render_hybrid.py`, `subtitles.py`).
- **Preserved Public API**: `core.py` was converted into a pure orchestrator that dynamically imports these sub-modules. The execution flow, business logic, FFMPEG operations, and public interfaces remain 100% untouched to guarantee perfect backward compatibility.
- **Enhanced Code Documentation**: Added comprehensive docstrings to all major functions across the newly created internal modules, detailing their arguments, return values, and side effects.

---

## [v1.0.7] - 2026-04-28
### Fixed
- **Dynamic Split Dev Visibility**: Fixed the developer UI in `--split-screen` with `--dynamic-split` enabled. Previously, the inactive "ghost" horizontal Split-screen boundary lines were permanently drawn over the feed even when the system dynamically transitioned into a full single-speaker 9:16 layout. The rendering logic now exclusively toggles and draws only the layout boundaries that are currently active, ensuring a perfectly clean display.

---

## [v1.0.6] - 2026-04-28

### Fixed
- **Standard Mode Output Logger Crash**: Fixed a critical bug in standard Hybrid layout where rendering aborted halfway via an `UnboundLocalError`. The progress logger attempted to use the `format_seconds` time helper, which was accidentally isolated only within the `--dev-mode` scope during recent refactoring. The helper has been globally elevated safely.

---

## [v1.0.5] - 2026-04-28

### Fixed
- **UnboundLocalError Crash**: Fixed a crash inside the newly upgraded Hybrid `dev-mode` (`cannot access local variable 'math' where it is not associated with a value`) caused by an improper inline `import` scope. This logic has been rewritten to native python integers.

---

## [v1.0.4] - 2026-04-28

### Added
- **Hybrid Merge Output Dev UI**: The basic Hybrid 9:16 layout now fully supports the sophisticated side-by-side `--dev-mode-with-output-merge` developer user interface. It draws the `DIRECTOR'S CONSOLE (Raw 16:9)` alongside the `FINAL OUTPUT (Crop 9:16)` with the dynamic neon green HUD text (tracking layout status and timestamps), achieving full visual parity with the podcast Split-Screen debugging view!

---

## [v1.0.3] - 2026-04-28

### Fixed
- **Dev-Mode Hybrid Visuals Crash**: Fixed another leftover reference bug (`name 'get_box' is not defined`) in standard 9:16 mode rendering when Developer Visualization mode (`--dev-mode`) is enabled. Added the missing box-retrieval function to the hybrid engine.
- **Dev-Mode Aim Lines Geometry**: Fixed a visual bug in standard Hybrid Dev Mode where the yellow tracking crosshairs ("aim lines") extending from the face bounding box scaled incorrectly, causing them to shoot past the right boundary and invert inwardly on the left boundary. They now perfectly anchor themselves strictly from the face's bounding box edges to the outer edges of the 9:16 focus window.

---

## [v1.0.2] - 2026-04-27

### Fixed
- **Standard Layout Crash**: Fixed a `NameError: name 'default_x' is not defined` crash that affected the basic Hybrid 9:16 layout rendering (`--no-split-screen`). This was an obsolete variable left over from the coordinate mapping refactor. Standard mode rendering is now fully operational again.

---

## [v1.0.1] - 2026-04-27

### Added
- **Standard Layout Parity**: The standard 9:16 render mode (used when Split-Screen is disabled) has been internally updated to use the exact same responsive `camera snap threshold` and `median startup logic` as the advanced Split-Screen tracking engine. This guarantees perfectly centered teleportation across scene-cuts regardless of rendering mode.

---

## [v1.0.0] - 2026-04-27

### Added
- **🎉 MAJOR STABLE RELEASE**: The 1.0.0 release graduates the `opensource-clipping` pipeline into a fully production-ready state! It finalizes all major milestone features including the multi-provider AI backend, High-Resolution renders, and the highly robust Dynamic Split-Screen / Camera-Tracking engines.

---

## [v0.9.18] - 2026-04-27

### Fixed
- **Phantom Interpolation Gap**: Resolved a major camera tracking bug in Visual-Only mode (`--split-trigger face`) where tight-shots (1 face) were randomly assigned to a single logical speaker stream, causing the fallback layout camera to perceive a "tracking gap". It now perfectly replicates single tight-shot coordinates to both logical tracking streams, completely eliminating the "panning early prior to a scene cut" visual glitch in Full Layout mode.

---

## [v0.9.17] - 2026-04-27

### Added
- **Zero-Delay Scene Cut Detection**: Overhauled the `split→full` and `full→split` layout transition logic in Visual-Only mode (`--split-trigger face`). Transitions now instantly trigger on camera cuts (0 seconds delay), eliminating ghosting and layout lag.
- **Dynamic Tracking Deadzone**: Re-engineered the camera deadzone scale to strictly follow the 9:16 vertical crop width, adapting dynamically to the split zoom level. This dramatically increases tracking responsiveness and prevents faces from remaining stuck near the frame edges in both Full and Split modes.

---

## [v0.9.16] - 2026-04-26

### Added
- **Instant Smart Framing**: Refined the initial state for split-screen and camera-switch modes. Camera zoom now snaps to the optimal separation level on the first frame, eliminating the gradual "zoom-in" effect at the start of clips.
- **Aggressive Face Separation**: Increased the auto-zoom safety margin and added a head-width buffer. This ensures neighboring faces are completely cropped out of frame for a professional, distraction-free view.
- **Dynamic Glitch Scaling**: Transition videos (glitch) now dynamically scale to match the specific resolution of each output stream (Standard, Dev Mode, or Merged Dashboard).
- **Solo Vertical Tracking**: Standardized `buat_video_hybrid` to support full center-point tracking and vertical centering, matching the quality of the podcast pipelines.

### Changed
- **Unified Tracking API**: Standardized internal helper functions to return absolute center coordinates. This simplifies and stabilizes coordinate math for subtitle generation and AI visualization.

### Fixed
- **NameError 'ref_crop_w'**: Resolved a critical runtime error in the smoothing logic where a variable reference was missing.

---

## [v0.9.15] - 2026-04-26

### Added
- **Smart Separation Auto-Zoom**: Implemented dynamic zoom for split-screen and camera-switch modes. The system now adjusts individual panel zoom levels based on neighboring face proximity to ensure the main subject remains isolated and centered, even in crowded podcast shots.
- **Dynamic Vertical Tracking**: Added vertical alignment support across all podcast rendering pipelines. The camera now tracks both X and Y coordinates with configurable biasing via `--split-v-align`.
- **Exposed Split Controls**: Added manual controls for split-screen optimization including `--split-zoom`, `--split-v-align`, `--split-auto-zoom`, and `--split-max-zoom`.

### Fixed
- **Standardized Face Tracking Data**: Overhauled the internal tracking dictionary structure to use absolute center coordinates (`cx`, `cy`) and distance metrics (`dist`) consistently. This definitively resolves the `KeyError` bugs encountered during rapid layout transitions.
- **Robust Auto-Zoom Smoothing**: Integrated independent zoom smoothing for each panel, preventing "vignetting" or sudden jumps in framing during chaotic multi-person scenes.

---

## [v0.9.6] - 2026-04-22

### Fixed
- **Instant Split→Full Transition**: Eliminated the visible "ghost frame" where the split-screen layout persisted for a fraction of a second showing only 1 person in a 2-panel view before switching to full 9:16 crop. The `split→full` transition now fires on the same frame the face count drops to 1, bypassing both the majority-vote window and `MIN_HOLD` timer. The reverse direction (`full→split`) remains guarded to prevent flicker.

---

## [v0.9.8] - 2026-04-25

### Added
- **Configurable Source Download Quality**: Added `--source-height` CLI flag to control preferred source resolution at download time (e.g. `1080`, `1440`, `2160`).

### Changed
- **Default Source Strategy**: If `--source-height` is not provided, downloader now prefers the highest available source quality (`max`) to preserve sharpness after 16:9 → 9:16 crop.

---

## [v0.9.13] - 2026-04-26

### Added
- **Multi-Cloud AI Providers**: Integrated NVIDIA NIM API support (DeepSeek-V3/V4, Llama-3, etc) as an alternative to Gemini.
- **Guided JSON Generation**: Implemented strict JSON schema enforcement for NVIDIA models to guarantee 100% output accuracy.
- **AI-Agnostic Metadata Validator**: Added intelligent field aliasing (e.g., mapping 'peringkat' to 'rank') and auto-flattening for cross-model stability.
- **Failover Logic**: Automated failover from NVIDIA to Gemini if the provider is unavailable.

---

## [v0.9.12] - 2026-04-26

### Added
- **Auto-Bitrate Management**: Implemented resolution-aware bitrate selection (4M/8M/12M/20M) to optimize files for TikTok/Reels algorithms.
- **Subtle Sharpening Filter**: Added `--video-sharpen` flag to enhance clarity and texture detail in final renders.
- **NVENC Quality Tuning**: Switched to VBR (Variable Bitrate) mode with peak rate headroom for better motion handling.

---

## [v0.9.11] - 2026-04-26

### Fixed
- **Glitch Transition Resolution Bug**: Fixed an issue where the glitch teaser disappeared when using high-resolution rendering (2K/4K). The glitch video is now dynamically scaled to match the main video's output dimensions before concatenation.

---

## [v0.9.10] - 2026-04-26

### Added
- **Dynamic Render Resolution**: Added `--render-height` flag to allow custom output heights (e.g. `1080`, `1440`, `2160`, or `source`).
- **Smart Result Scaling**: Subtitles, layouts, and tracking windows now scale proportionally when rendering at high resolutions (2K/4K).
- **Download Verification**: Added real-time logging of the actual resolution and codec selected by `yt-dlp` to ensure quality targets are met.

### Fixed
- **AV1 Codec Incompatibility**: Explicitly excluded AV1 codec (`av01`) from download selection to prevent rendering crashes on platforms without hardware AV1 decoding (e.g., Colab T4). Prioritizes VP9 for high-res assets.

---

## [v0.9.9] - 2026-04-25

### Added
- **Video Quality Tuning Flags**: Added `--video-cq`, `--video-crf`, `--video-preset`, and `--video-scale-algo` for sharper output tuning on both normal and `--dynamic-split` rendering paths.

### Changed
- **Encoder Selection Integration**: `detect_video_encoder()` now respects runtime config tuning values while preserving backward-compatible defaults when flags are not provided.
- **Render Scaling Quality**: OpenCV resize operations in Studio rendering now use configurable interpolation (default `lanczos`) to preserve more detail after 16:9 → 9:16 crops.

---

## [v0.9.7] - 2026-04-23

### Changed
- **Studio Modularization (Non-Breaking)**: Refactored the monolithic `clipping/studio.py` into smaller internal modules under `clipping/studio/` (`core.py`, `helpers.py`, `ffmpeg_utils.py`) while keeping `clipping/studio.py` as the thin primary compatibility entry point.
- **Code Organization**: Moved internal rendering, subtitle, asset handling, and FFmpeg helper implementations into cohesive modules without changing CLI parameters, pipeline order, output naming, or public function contracts used by `runner.py`.

### Documentation
- **Docstring Coverage**: Added/expanded docstrings on public and non-trivial internal Studio functions to improve maintainability and onboarding without changing runtime behavior.

---

## [v0.9.5] - 2026-04-21

### Added
- **Manual Custom Hook Override**: Added `--hook-source` flag to use a specific external video file (.mp4) as the teaser hook for all generated clips.
- **Hook Tailoring**: Added `--hook-source-start` to define the exact starting point within the custom hook video.
- **Clean B-Roll Style**: Custom hooks now automatically skip subtitle rendering to preserve the original visual quality (ideal for quotes or cinematic assets).

---

## [v0.9.4] - 2026-04-21

### Added
- **Gemini JSON Caching**: The engine now automatically saves the raw Gemini AI analysis to `gemini_response.json` in the output directory.
- **Reproducibility Flag**: Added `--load-gemini-json` CLI argument to bypass AI generation and load results from a local file, enabling faster reproduction and debugging of specific clip layouts.

---

## [v0.9.3] - 2026-04-20

### Improved
- **Visual Merge Dashboard (Experimental)**: Added white bounding boxes, padded margins, and legend titles to the `--dev-mode-with-output-merge` view. 
- **Resolution Update**: Merged output resolution is now `2648x1220` to accommodate the new visual framing.
- **Note**: This enhanced styling is currently experimental. Users can revert to the standard side-by-side view from v0.9.2 if preferred.

---

## [v0.9.2] - 2026-04-20

### Added
- **Dual-Render Pipeline**: Added `--dev-mode-with-output` to generate both standard video and the dev dashboard simultaneously as two separate files.
- **Merged Dashboard**: Added `--dev-mode-with-output-merge` combining the standard output and the dev dashboard side-by-side into a single ultrawide video feed (2527x1080 resolution).

---

## [v0.9.1] - 2026-04-20

### Improved
- **Director's Console (Clear Window)**: Added a "spotlight" effect in Dev Mode where the active crop area is shown at 100% brightness while the background remains dimmed.
- **Dual Layout HUD**: Both Solo and Split crop boundaries are now visible simultaneously in Dev Mode, with high-contrast highlighting for the active layout.

---

## [v0.9.0] - 2026-04-20

### Added
- **Director's Console (Dev Mode)**: Implemented a professional debugging visualization for the `split-screen` / `dynamic-split` pipeline. Includes real-time HUD showing face counts, scene difference values, and layout switch hold timers.
- **Visual Stability Calibration**: Added yellow face-boxes and white crop outlines in dev-mode for precision tuning.

---

## [v0.8.9] - 2026-04-19

### Fixed
- **Instant Initial Layout**: Fixed a bug where even a solo shot would stay in split-screen for 2 seconds (default `switch-hold-duration`) at the very start of a clip. Now the system can make an instant correct layout decision at `t=0`.

---

## [v0.8.8] - 2026-04-19

### Improved
- **Enhanced Scene-Cut Sensitivity**: Lowered the visual difference threshold from 30 to 18 to better detect camera cuts in videos with dark themes/backgrounds.
- **Aggressive Face Merging**: Increased IoU overlap sensitivity to 0.2 to prevent near-face ghosting in close-up shots.

---

## [v0.8.6] - 2026-04-19

### Fixed
- **Instant Layout Reset on Scene Cuts**: Added a visual scene-cut detector that clears the layout stability history immediately when a camera cut occurs. This eliminates the "lag" where the video stayed in split-screen for ~1s after a cut to a solo shot.

---

## [v0.8.5] - 2026-04-19

### Added
- **Exposed Tracking Tuning Parameters**: Added new CLI flags for manual stability adjustment:
  - `--track-conf`: Confidence threshold for face detection.
  - `--track-smooth-window`: Frame window for majority-vote layout stability (includes time conversion guide in README).

---

## [v0.8.4] - 2026-04-19

### Added
- **Experimental Stability Filter for `--dynamic-split`**: Added three-layer protection against "ghost" split-screen triggers:
  - Higher YOLO confidence threshold (0.55).
  - IoU box merger to prevent duplicate face detections for the same person.
  - Majority-vote layout smoothing (12-frame window) to prevent flickering during dynamic transitions.

---

## [v0.8.3] - 2026-04-19

### Fixed
- **Off-Center Solo Crops**: Fixed the bug where speakers were off-center in full 9:16 solo mode within split-screen.
- **Aligned Tracking Parameters**: Split-screen tracking now uses identical default parameters (Deadzone, Smoothing, Step) as the standard hybrid mode for a consistent "feel".
- **Coordinate Overhaul**: Implemented absolute center-X tracking (`cx`) to support dynamic layout-independent centering.
- **Stability Tuning**: Improved logic to work better with `--face-detector yolo` for profile-heavy podcast scenarios.

---

## [v0.8.2] - 2026-04-19

### Added
- **Visual-Based Split Trigger** (`--split-trigger face`): Alternative way to decide when to split the screen.
  - Switches to Split layout when 2+ faces are detected.
  - Switches to Full layout when 1 face is detected.
  - **No HF_TOKEN required**: Can run without Speaker Diarization.
  - Highly efficient as it uses existing face tracking data.
- **Improved Resiliency**: Diarization helpers are now more robust when no speaker data is available.

---

## [v0.8.1] - 2026-04-19

### Added
- **Dynamic Split-Screen Mode** (`--dynamic-split`): New feature for split-screen layouts that automatically switches between full-screen and split-screen based on speaker activity. 
  - If 1 speaker is active, the system renders a full 9:16 crop on that speaker.
  - If 2+ speakers are active, the system renders the standard top-bottom split.
  - Includes a "hold duration" to prevent flickering during rapid dialogue.
- **Subtitle Tracking for Split-Screen**: Subtitles now correctly follow the speaker's face in both full and split layouts when using `--dynamic-split`.

---

## [v0.8.0] - 2026-04-19

### Fixed
- **Dev-Mode Subtitle Alignment**: Subtitles now dynamically follow the 9:16 tracking window in `--dev-mode`, ensuring they stay centered within the highlighted box rather than the full 16:9 frame.

---

## [v0.7.9] - 2026-04-18

### Added
- **Crosshair Tracking Lines** (`--track-lines`): New visualization feature that draws horizontal and vertical yellow lines extending from the face box to the boundaries of the 9:16 crop window. Automatically enabled in `--dev-mode`.

---

## [v0.7.8] - 2026-04-18

### Fixed
- **Dev-Mode Stability**: Fixed `UnboundLocalError: cannot access local variable 'frame_utama_siap'` that occurred in `--dev-mode` when B-roll transitions were triggered.

---

## [v0.7.7] - 2026-04-18

> ⚠️ **Experimental**: The dev-mode stabilizer visualization is currently experimental.

### Added
- **Developer Visualization Mode** (`--dev-mode`): New flag for 9:16 target ratio that renders a 16:9 context view. It visualizes the "Director's view" of the stabilization process by dimming the background outside the 9:16 crop, drawing boundary lines, and labeling tracking targets. Useful for fine-tuning AI tracking speed and deadzones.

---

## [v0.7.6] - 2026-04-18

### Added
- **Face Detection Visualization**: Introduced the `--box-face-detection` CLI flag. This draws a yellow bounding box around every detected face in the source frame, with smooth linear interpolation between detection intervals. Useful for debugging face tracking accuracy.

---

## [v0.7.5] - 2026-04-18

### Added
- **Configurable Tracking Parameters**: Exposed internal camera tracking constants as CLI flags. If not provided, the system defaults to the optimized values introduced in v0.7.4.
  - `--track-step`: Face detection frequency in seconds.
  - `--track-deadzone`: Camera deadzone ratio.
  - `--track-smooth`: Camera smoothing/catch-up factor.
  - `--track-jitter`: Micro-jitter pixel threshold.
  - `--track-snap`: Jump threshold for hard cuts between speakers.

---

## [v0.7.4] - 2026-04-18

### Improved
- **Optimized Face Tracking & Camera Responsiveness**: Fine-tuned internal camera parameters for tighter and faster centering during face tracking.
  - **Higher Detection Frequency**: Increased face check rate to every 0.25s (previously 0.5s) to reduce camera lag in dynamic scenes.
  - **Tighter Deadzone**: Reduced the safe "no-move" zone to 15% (previously 25%), ensuring the subject stays closer to the center of the frame.
  - **Responsive Catch-up**: Increased smoothing speed to 30%, making the camera follow movement more assertively while maintaining fluid motion.
  - **Micro-jitter Prevention**: Increased the jitter threshold to 5px to ensure a steady shot despite high-frequency AI detection updates.

---

## [v0.7.3] - 2026-04-17

### Added
- **No-Subs Mode** (`--no-subs`): New flag to disable subtitle rendering in the final video output. The transcription process (Whisper) still runs to enable AI analysis and ranking, but the text is not burned into the video. Useful for creators who want clean B-roll or their own manual captioning later.

---

## [v0.7.2] - 2026-04-13

### Improved
- **Multi-Speaker Multi-Scene Podcast Support**: Both `--split-screen` and `--camera-switch` now handle podcast formats with **3+ speakers across multiple scenes** (e.g., 2 speakers in one camera shot + 1 speaker in a separate solo shot). Use `--diarization-speakers 3` to enable.
  - **Split-Screen**: Per-speaker frozen frame cache — each speaker now has their own fallback crop instead of a single shared one. Both panels (top & bottom) can independently fall back to their speaker's last valid frame when the speaker is not visible in the current scene.
  - **Camera-Switch**: Scene-aware simultaneous speech — when 2+ speakers talk simultaneously but are in **different scenes** (one is solo-scene type), the system stays on the current speaker instead of switching to blurred pillarbox. Wide-shot only triggers when all active speakers share the same physical frame.
  - **Hybrid Visual Auto-Detection**: Added the `auto` option (which is now the default) for `--diarization-speakers`. When set to `auto`, the system performs a rapid visual scan of 20 sampled frames to find the maximum number of people physically appearing together. This number is then injected dynamically into Pyannote as a boundary guide, optimizing accuracy and significantly reducing "over-segmentation" issues.
  - **Split-Screen**: Refactored panel rendering into a reusable `_build_panel()` helper; both panels now use identical fallback logic.

### Notes
- Backward compatible with existing 2-speaker podcast workflows — no changes needed for standard usage.
- For 3-speaker podcasts, set `--diarization-speakers 3` to let Pyannote detect all speakers correctly.

---

## [v0.7.1] - 2026-04-08

### Added
- **TikTok Indonesian Metadata Support**: Added new fields `tiktok_title_id` and `tiktok_caption_id` specifically for Indonesian-localized TikTok content.
- **Enhanced Validations**: Added warnings if English fields contain Indonesian text or if Indonesian fields contain non-Indonesian text to ensure strict locale compliance.
- **Enriched Preview**: Updated `print_preview()` to display the new TikTok ID fields in the CLI output.

---

## [v0.7.0] - 2026-04-06

> ⚠️ **Experimental**: The camera-switch feature in this version is experimental and may be rolled back or undergo significant changes in future updates.

### Added
- **Camera-Switch Mode** (`--camera-switch`): New full 9:16 rendering mode for podcast-style videos. Uses Pyannote speaker diarization to detect who is speaking at each moment and automatically switches the crop to focus on the active speaker — similar to a live director cutting between camera angles.
  - **Single speaker active** → full 9:16 crop centred and face-tracked on that speaker
  - **Both speakers simultaneously** → **blurred pillarbox** (original 16:9 frame centred with blurred background filling the 9:16 canvas — no black bars)
  - **No one speaking** → holds on the last active speaker
  - **Minimum hold duration** (`--switch-hold-duration`, default `2.0` s) prevents flickering when speakers alternate rapidly
- **Blurred Pillarbox Helper** (`_make_blurred_pillarbox`): Internal renderer that produces TikTok/Reels-style blurred letterbox/pillarbox by using a scaled + Gaussian-blurred version of the source frame as background, with the original frame composited at the centre.
- **`get_active_speakers()` in `diarization.py`**: New helper that returns *all* speakers active at a given timestamp (vs. the existing `get_active_speaker()` which returns only the first). Enables detection of simultaneous speech for the blurred pillarbox transition.

### Changed
- **Diarization trigger in `runner.py`**: Speaker diarization is now also triggered when `--camera-switch` is active (previously only triggered for `--split-screen`).

### Notes
- `--camera-switch` and `--split-screen` are mutually exclusive; if both flags are passed, `--split-screen` takes precedence.
- Requires `HF_TOKEN` set in `.env` (same as split-screen).

---

## [v0.6.3] - 2026-04-06

### Fixed
- **Pyannote 3.1 Compatibility**: Fixed `'DiarizeOutput' object has no attribute 'itertracks'` by correctly extracting the `Annotation` object from the newer `DiarizeOutput` wrapper in `clipping/diarization.py`.

---

## [v0.6.2] - 2026-04-06

### Fixed
- **Diarization Robustness**: Fixed `'DiarizeOutput' object has no attribute 'itertracks'` by adding logic to handle wrapped annotation objects in newer Pyannote versions and adding debug diagnostic info.

---

## [v0.6.1] - 2026-04-06

### Fixed
- **Pyannote API Compatibility**: Fixed `Pipeline.from_pretrained() got an unexpected keyword argument 'use_auth_token'` error by updating to the newer `token` parameter, with automatic fallback to `use_auth_token` for older versions.

---

## [v0.6.0] - 2026-04-06

> ⚠️ **Experimental**: The split-screen feature in this version is experimental and may be rolled back or undergo significant changes in future updates. Use with discretion.

### Added
- **Podcast Split-Screen Mode**: Introduced `--split-screen` flag that activates automatic **Pyannote speaker diarization** to detect 2 speakers in podcast-style videos. When enabled on `9:16` ratio, the renderer produces a **top-bottom split-screen** layout where each panel independently face-tracks a different speaker. The active speaker's panel is highlighted with a yellow border while the inactive speaker's panel is subtly darkened.
- **Diarization Module**: New `clipping/diarization.py` module powered by `pyannote/speaker-diarization-3.1` with GPU acceleration support, automatic segment merging, and active speaker lookup.
- **CLI Parameters**: Added `--split-screen` (enable split-screen mode) and `--diarization-speakers` (set expected number of speakers, default 2).
- **Graceful Fallback**: If diarization fails (missing `HF_TOKEN`, model error, or only 1 speaker detected), the system automatically falls back to the standard single-panel renderer.

### Dependencies
- Added `pyannote.audio`, `torch`, `torchaudio` to `requirements.txt`.

---

## [v0.5.3] - 2026-04-05

### Fixed / Added
- **Decoupled Subtitle Fetching**: Completely separated the video downloader from the subtitle downloader in `yt-dlp`. Subtitles are now independently grabbed utilizing `skip_download: True`. This ensures that even if YouTube blocks the subtitle request (`HTTP Error 429: Too Many Requests`), the video will still be downloaded without interruption, falling back to Whisper flawlessly.
- **Multilingual Priority Ladder**: Implemented a sequential priority loop that searches for English (`en`) subtitles first, followed by Indonesian (`id`) if unavailable. `runner.py` now supports automatic regional `.json3` mapping via glob regex matching.

---

## [v0.5.2] - 2026-04-05

### Fixed
- **JSON3 Word-Level Slicing**: Upgraded the YouTube `json3` subtitles parsing system to intelligently split broader subtitle sentences into isolated space-separated characters while distributing original timestamps evenly. This ensures kinetic karaoke annotations emphasize authentically, precisely matching `faster-whisper`'s per-word word tracking level.

---

## [v0.5.1] - 2026-04-05

### Fixed
- **JSON3 Text Sanitizer**: Implemented a regex sanitizer for YouTube auto-generated captions (`parse_youtube_json3_subs`) to automatically strip unprintable glyphs, emojis, music notes, and zero-width identifiers (e.g. `\u200b`). This prevents `FFmpeg` from crashing during the subtitle burn-in phase due to unsupported font fallbacks (`failed to find any fallback with glyph`).

---

## [v0.5.0] - 2026-04-05

### Added
- **YouTube DLP Subtitles**: Added the `--use-dlp-subs` flag to prioritize parsing YouTube's built-in manual and auto-generated `json3` subtitles, completely bypassing `faster-whisper` and drastically speeding up the audio-transcription phase of the clipping pipeline.

---

## [v0.4.2] - 2026-04-05

### Added
- **Gemini Fallback Model**: Added robust automatic fallback mechanism to retry with a secondary AI model (`--gemini-fallback-model`) if the main Gemini content engine exhausts its retry limits.

---

## [v0.4.1] - 2026-04-05

### Added
- **YOLOv8 GPU Face Tracking**: Integrated PyTorch-based YOLO tracking (via `ultralytics`) as a high-powered alternative for face cropping (`--face-detector yolo`). Features auto-downloading of models (`8n`, `8s`, `8m`, `8n_v2`, `9c`) from Hugging Face for dynamic GPU execution.

---

## [v0.4.0] - 2026-04-05

### Added
- **Standalone YouTube Auto-Uploader**: Created a dedicated CLI (`run_upload.py`) with a `youtube_uploader` package for automated background uploading and scheduling without interrupting the rendering pipeline.

### Changed
- **Centralized Outputs Directory**: Refactored the engine (`config.py`, `studio.py`, `runner.py`) so all generated media, thumbnails, and manifests are now neatly sandboxed inside an `outputs/` folder.
- **MediaPipe Tracking Upgrade**: Upgraded the smart auto-framing AI from the basic short-range model to the more robust `BlazeFace (Full-Range)` model. This resolves face-loss issues on wide-shot inputs and podcast frames.
- **Typographic Sweet Spots**: Fine-tuned default subtitles margins and CSS scaling (adjustable in `config.py`).

### Removed
- Deprecated and removed the obsolete `v2-youtube-clipping.ipynb` legacy notebook.

---

## [v0.3.0] - 2026-04-04

### Added
- **Modular CLI Architecture**: Completely refactored the project from a monolithic Jupyter Notebook into a clean, CLI-based Python project (`main.py` & `clipping/` package).
- **Dynamic Scaling & Font Pairing (Kinetic Typography)**: Specific core words within the running subtitles now scale dynamically for emphasis (e.g., "I eat *RICE*").
- **Contextual B-roll Injection**: The system now automatically fetches and splices contextual B-roll footage from Pexels based on relevant keywords spoken in the clip.
- **Multi-language Documentation**: Added `README.md` (English) and `README_ID.md` (Indonesian), complete with execution guides for Google Colab.
- **Environment Management**: Introduced `.env` support to securely manage API keys, removing hardcoded/Colab userdata from the core logic.

### Changed
- **Gemini Model**: Configured support for both `gemini-3-flash-preview` and `gemini-2.5-flash` via config parameters.
- **Dependencies**: Streamlined dependency management, supporting both `uv` package manager and standard `requirements.txt` / `pyproject.toml`.

---

## [Planned / Upcoming Features]

- **[Planned] Wefluence Integration**: Building an automated batch clipping system that pulls source videos directly from Google Drive and YouTube, crafting compelling video compilations.
- **[Done → v0.7.0] Auto Camera Switch (Full 9:16)**: Implemented as `--camera-switch` flag with blurred pillarbox for simultaneous speech.
- **[Planned] 16:9 Speaker Switch**: Automatic Active Speaker detection for 16:9 that performs full frame cuts/switches (Speaker A / Speaker B / Wide Shot).
