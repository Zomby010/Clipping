<br />
<div align="center">
  <a href="https://github.com/NaufalRizqullah/opensource-clipping">
    <img src="assets/images/opensource-clipping-logo-editable.svg" alt="Logo" width="350">
  </a>

  <h3 align="center">OpenSource Clipping</h3>

  <p align="center">
    <strong>Ultimate AI Auto-Clipper & Teaser Generator</strong><br>
    An open-source content factory that transforms long-form videos into cinematic short-form highlights with hook teasers, karaoke subtitles, and auto-thumbnails.
    <br />
    <br />
    <a href="README_ID.md">🇮🇩 Baca dalam Bahasa Indonesia</a>
    &middot;
    <a href="https://github.com/NaufalRizqullah/opensource-clipping/issues/new">Report Bug</a>
    &middot;
    <a href="https://github.com/NaufalRizqullah/opensource-clipping/issues/new">Request Feature</a>
  </p>
</div>

---

🟢 **Actively Maintained**: contributions, bug reports, and feature PRs are welcome.

---

## ✨ Features

| Feature | Description |
|---|---|
| **AI Transcriber** | Word-level transcription using **Faster-Whisper** (large-v3) |
| **AI Content Curator** | **Google Gemini**, **NVIDIA NIM**, or self-hosted **vLLM** analyzes context, selects highlights, and generates metadata |
| **Smart Auto-Framing** | Face-tracking via **[MediaPipe BlazeFace (Short-Range)](https://ai.google.dev/edge/mediapipe/solutions/vision/face_detector)** with Smooth Pan, Deadzone & anti-jitter algorithms |
| **Cinematic Teaser Hook** | 3-second hook with dark overlay, cinematic bars, and **TV Glitch** transition |
| **Karaoke Subtitles** | Word-by-word highlighted `.ASS` subtitles (Alex Hormozi / Veed style) |
| **Kinetic Typography** | AI-driven word emphasis with bounce/stagger animations & dual-font system |
| **B-Roll Integration** | Auto-fetches contextual stock footage from **Pexels** with crossfade & Ken Burns (Supports Hybrid, Split-Screen & Camera-Switch) |
| **Multi-Hook Intro (V2)** | Creates high-retention 3-4 micro-hook intros with flash/glitch transitions |
| **Smart Segment Trimming** | AI dynamically selects the best segments to cut out boring/silent parts |
| **Auto-BGM & Ducking** | Local BGM asset pool (`assets/bgm/`) with 2 modes: *sidechain ducking* (BGM auto-lowers during speech) or *background* (constant low volume). MP3 files auto-loop if shorter than the video |
| **Auto-Thumbnail** | Frame extraction with dark overlay and large title text |
| **Watermark Engine** | Text & image watermarks with adjustable position (9 anchors), padding, opacity, and auto-scaling |
| **Cross-Platform Metadata** | YouTube title/description/tags + TikTok caption — all in English |
| **Auto YouTube Uploader** | Automatically upload highlight clips to YouTube with scheduling support and full metadata (optional) |
| **Auto Facebook Reels Uploader** | Upload Reels to Facebook Pages via Meta Graph API with smart scheduling — first clip publishes immediately, subsequent clips auto-schedule at configurable intervals (optional) |
| **Podcast Split-Screen** | Auto speaker diarization via **Pyannote** with top-bottom split-screen layout for podcasts (9:16). Supports **3+ speakers across multiple scenes** with per-speaker frozen frame fallback |
| **Podcast Camera Switch** | Auto active-speaker detection with scene-aware switching — full 9:16 crop focuses on whoever is talking; blurred pillarbox only when speakers in the same scene talk simultaneously (9:16) |
| **AI Voice-Over** | Converts auto-clips into original commentary/reaction videos using **Gemini** (script generation) and **edge-tts** (free text-to-speech), complete with audio ducking, text override, and ambient edge glow |

## 📋 Prerequisites

**Experimental Kaggle vLLM setup:** the [Gemma 4 Q4 notebook](notebooks/kaggle-vllm-gemma4.ipynb) and [guide](docs/KAGGLE_VLLM.md) prepare an isolated server for a supported single 16 GB GPU. A supplied T4 log confirms one successful short-transcript evaluation after the attention workaround; full video/Studio validation remains pending. P100 is unsupported by this preset. Gemini remains the default provider.

- **Python** 3.10+
- **FFmpeg** installed and available in PATH
- **CUDA GPU** recommended (for Whisper; CPU fallback available)
- **AI provider**: a [Google Gemini API key](https://aistudio.google.com/apikey), NVIDIA NIM key, or a running self-hosted vLLM server ([configuration](docs/providers.md))
- **Pexels API Key** (optional, for B-roll — [get one here](https://www.pexels.com/api/))
- **HuggingFace Token** (optional, for split-screen / camera-switch — [get one here](https://huggingface.co/settings/tokens), requires accepting [Pyannote model agreement](https://huggingface.co/pyannote/speaker-diarization-3.1))

## ☁️ Running on Google Colab (Recommended)

If you don't have a local GPU, the easiest way to run this pipeline is via **Google Colab**.
Open a new Google Colab notebook, set the Runtime to **T4 GPU**, and create the following cells:

**Cell 1: Setup & Clone**
```python
!rm -rf ./* ./.*
!git clone https://github.com/your-username/opensource-clipping.git .
!pip install -r requirements.txt
```

**Cell 2: Setup API Keys**
```python
import os
from pathlib import Path
from google.colab import userdata

# Store your keys in Colab Secrets first!
GOOGLE_API_KEY = userdata.get("GOOGLE_API_KEY")

env_text = f"GOOGLE_API_KEY={GOOGLE_API_KEY}\n"
Path(".env").write_text(env_text, encoding="utf-8")
```

**Cell 3: Execute (Example including Kaggle fallback for float32)**
```python
URL_YOUTUBE = "https://www.youtube.com/watch?v=Dc4_aBFAYWE&pp=0gcJCdkKAYcqIYzv"
JUMLAH_CLIP = 10
RASIO = "9:16"
FONT_STYLE = "DEFAULT"
GEMINI_MODEL = "gemini-3-flash-preview"
# Use 'float32' for Kaggle CPU/T4 limitations, or 'float16' for standard Colab T4 GPUs
WHISPER_COMPUTE_TYPE = "float32"

!python main.py \
  --url "{URL_YOUTUBE}" \
  --clips {JUMLAH_CLIP} \
  --ratio "{RASIO}" \
  --font-style "{FONT_STYLE}" \
  --hook-duration 3 \
  --words-per-sub 5 \
  --gemini-model "{GEMINI_MODEL}" \
  --whisper-compute-type "{WHISPER_COMPUTE_TYPE}" \
  --no-bgm
```

> 💡 **New to this project?** Use the **[Quick Start Notebook](notebooks/Quick_Start.ipynb)** — a beginner-friendly notebook with minimal configuration, step-by-step English instructions, and only 3 settings to change (YouTube URL, total clips, and Whisper model).
>
> We also include `notebooks/Lib_OpenSource_Clipping.ipynb` as a full-featured template.

---

## 🎬 Web Studio (GitHub Pages + Remote GPU)

The **Clipping Studio** is a browser-based dashboard hosted for free on **GitHub Pages** that connects to a Kaggle/Colab notebook as its backend — giving you a full GUI to control the AI clipping pipeline without any local setup.

**🔗 Open Studio:** [naufalrizqullah.github.io/opensource-clipping/studio/](https://naufalrizqullah.github.io/opensource-clipping/studio/)

**Interface language:** Studio opens in **English (EN)** by default. Select **ID · Bahasa Indonesia** from **Language** in the sidebar (open the menu on mobile) to switch instantly. Your choice is remembered across Studio pages and browser reloads, without clearing form inputs. This changes the interface language; generated video content and backend logs keep their original language. See the [Studio translation guide](docs/STUDIO_I18N.md) for contributor details.

**🎥 Video Guide:**

[![Watch the usage guide on YouTube](https://img.youtube.com/vi/L_N8zEJhm6M/maxresdefault.jpg)](https://www.youtube.com/watch?v=L_N8zEJhm6M)

### How It Works

```
┌─────────────────────┐     HTTPS (ngrok)     ┌──────────────────────────┐
│   GitHub Pages      │ ◄──────────────────►   │   Kaggle / Colab         │
│   (Static Frontend) │                        │   (FastAPI + GPU)        │
│                     │   POST /api/jobs       │                          │
│   studio/index.html │ ────────────────────►  │   web/api/app.py         │
│   studio/new-job    │   GET  /api/jobs/:id   │   clipping pipeline      │
│   studio/settings   │ ◄────────────────────  │   Whisper + Gemini       │
└─────────────────────┘                        └──────────────────────────┘
        FREE                                           FREE (GPU)
```

### Quick Start

1. **Start the backend** — Open the latest [`notebooks/kaggle-studio-server.ipynb`](notebooks/kaggle-studio-server.ipynb) in Kaggle (or Colab), enable Internet and a GPU, add your API keys to Secrets, and run the cells in order. **Prepare Python 3.12** supports a Python 3.13 notebook kernel by preparing a separate interpreter; the kernel stays unchanged. The notebook uses temporary storage for installed environments. Select the CPU Torch profile to further reduce Studio's disk usage. Keep `START_LOCAL_VLLM=False` for Gemini/NVIDIA, or enable it to prepare Gemma 4 Q4 in a separate server environment and run its short evaluation. The **Public URL** appears only after the backend passes readiness checks. See the [setup and troubleshooting guide](docs/KAGGLE_STUDIO.md).

2. **Open the Studio** — Visit [the Studio page](https://naufalrizqullah.github.io/opensource-clipping/studio/) in your browser.

3. **Connect** — Click the **Connect** button in the sidebar, paste the tunnel URL, and click **Test & Connect**.

4. **Create a job** — Go to **New Job**, enter a YouTube URL, configure your clip settings, and hit **Start Clipping**. Monitor progress in real-time from the Dashboard.

> **Note:** The tunnel URL changes each time the notebook restarts. The Studio saves your last URL in `localStorage` for convenience, but you'll need to update it after each new session.

---

## 🤖 Claude + Storyline

Claude is the main AI and Gemini is the automatic backup (`--ai-provider claude`, the default).

- **Picking clips:** Claude reads the full transcript **and looks at the video**: up to 12 pictures, each a 3x3 grid of frames from across the video (`--claude-max-sheets`, `--no-claude-frames`). It picks moments where something visibly happens, not only where people talk.
- **Storyline voice-over:** Claude reads **all the captions** of the source video, then writes our own story that the narrator reads over the moving clip:
  - `--story-mode series` (default): one continuing story across every Short from the video (Part 1, Part 2...), with the same characters and a hook at the end of each part.
  - `--story-mode standalone`: a different, complete story for each Short.
  - `--story-mode classic`: the old one-clip commentary.
  - `--story-brief "..."`: your direction (characters, angle, tone). Empty = Claude chooses.
  - `--story-angles "..."`: several angles, one per line (or separated by `|`), up to 8. Each Short is told through its own angle, spread over the Shorts in the order they happen (Short 1 gets angle 1, Short 2 angle 2, and it starts again after the last angle; with more angles than Shorts, the extra angles are added to the Shorts in turn so none is left out). In `series` mode it is still one continuing story, with each part leaning into its angle. In Clipping Studio, use the **Story angles** boxes and **+ Add angle**. The angle each part followed is written next to it in `Voice-overs/Storyline.txt`. Needs AI voice-over on and `--story-mode series` or `standalone`.
  - Each script is sized to fit its clip. The whole story is saved as `Voice-overs/Storyline.txt` in My Clips, and series parts are labelled in Upload details.
- **How Claude is reached** (`--claude-backend auto`): first the **Claude Code** program on this computer (install it and sign in once by running `claude`; it uses your Claude plan, no extra bill), otherwise the Anthropic API with `ANTHROPIC_API_KEY` (billed per use; asks fall back to another model if a safety check declines). If neither works, or Claude fails, Gemini does the job. Model: `--claude-model` (default `claude-opus-5-5`).

## 🖥️ Clipping Studio (desktop app)

One window instead of command-line flags.

```bash
sudo apt install python3-tk ffmpeg          # once, on Ubuntu
curl -fsSL https://deno.land/install.sh | sh   # once: JavaScript runtime yt-dlp uses for YouTube
bash scripts/install_desktop_app.sh         # adds "Clipping Studio" to the app menu and the Desktop
python clipping_studio.py                   # or start it from a terminal
```

- **Make clips**: paste links (one per line), pick the number of clips, clip length (15 to 60 s presets), shape, voice, voice-over style, caption style and reactions, then press **Start**. Progress shows live; **Stop** ends a run. **Do it tonight** puts the run on tonight's job list instead, and **Jobs…** opens the list. Buttons open My Clips, the reaction folders and the music folders.
- **All settings**: every option `main.py` has (100+), in plain-English sections with a search box, the help text and the flag name, and a reset button on each line. New command-line options appear here by themselves.
- **API keys**: Gemini, Pexels, Hugging Face and NVIDIA keys, saved to `.env`.
- **Profiles**: save a whole set of choices under a name (for example one per channel) and switch with one click. Your settings live in `studio_settings.json`.

The app starts with laptop-friendly choices: speech recognition on the CPU (`small`, `int8`), 3 clips, 15 to 60 seconds, voice-over on.

### Links, joining and story times
- A saved download is only reused for the same link and download quality.
- Paste two or more links and tick **Join links into one story** (`--join`) to cut clips from all of them. Write `V2 11:40` in a story angle for 11:40 in the second link; times after it stay in that video until the next `V` mark.
- **Follow my story times** (`--storyline-cuts`) lets one clip jump between moments, in the order your angle tells them. One angle per clip.

## 🏠 Clipping Home (start here)

```bash
python clipping_home.py                  # or the "Clipping" icon on the Desktop (bash scripts/install_desktop_app.sh)
```

- Three big tiles: **Download** (the Downloader), **Make clips** (Clipping Studio) and **Edit and post** (Clip Editor).
- **Waiting for you** counts downloads in the queue (and failed ones), edits you made today and exported videos not posted yet, each with a button to deal with it.
- **Latest downloads** sends a video straight to **Make clips** or **Edit**.
- **Jobs…** opens the job list and Work tonight; **Waiting for you** also shows the jobs waiting and the morning report.
- **Channel colour** (Kids, Sports, GTA 6 or all channels) and **Dark look** change every app. Windows that are open change the next time you open them. The choice is kept in `look_settings.json`.

### Today's plan

**Open the plan** on Home shows the day's posts: Kids, Sports and GTA 6 (and "Other", if you switch it on in **Settings…**), two slots each, at 12:30 and 19:30 Nairobi time by default. Each slot's time can be changed, and the Lagos and Johannesburg times show beside it.

1. **Fill the day** puts unposted Shorts from `Ready to post/upload_manifest.json` into the empty slots, oldest first, never the same source moment twice in a day. Drag a Short onto another slot to swap them, or press **Pick…** to choose one.
2. Each slot shows the cover, title, length, its green, amber or red check (hover for the reason) and where it will go. **Week** shows 7 days at once.
3. **Schedule the day** first shows what would go where and when. Nothing is sent until you press **Yes, schedule**. YouTube gets the video as private with a publish time (kids Shorts are marked made for kids); TikTok, Reels and Facebook go through Postiz. A Short is never sent to YouTube twice. Tick **Private test** to send one only to yourself.

### Earnings, best times and title tests

**Earnings** on Home shows what each channel earned today, this week and this month in KSh, with views and watch time, the best 10 Shorts of the week (by earnings or by views) and which source creators earn most per Short. YouTube's numbers are 2 to 3 days behind. A channel that is not earning yet says "Not earning yet", never KSh 0. The dollar rate is fetched once a day from a free service; if that fails, the rate you type at the bottom of the screen is used, and the screen says which one it used. The numbers are fetched by themselves when Home opens and the last fetch is over 20 hours old, or with **Fetch now**.

1. **Sign in once per channel** (read-only for earnings): `python youtube_uploader/generate_youtube_token.py --channel "GTA 6"`. In the browser pick the Google account that owns that channel and press Allow. Add `--titles` only if the app may swap that channel's titles and covers. The old single token keeps working for uploads.
2. **Best times**: after 4 weeks of posts, Today's plan may suggest moving a slot an hour toward the time your own posts do best in their first 48 hours. Nothing moves until you press **Yes, move it**.
3. **Title and cover tests**: at export Claude writes 3 titles and the 3 best covers are kept; the first of each goes out. After 24 hours and again at 48, a Short below that channel's usual views at the same age (the median of its last 20 Shorts) gets the next title and cover. The first swap on each channel asks you; tick **Swap titles by itself** to let it carry on alone. If YouTube refuses a cover on a Short, only the title is swapped. The Earnings screen sums up what won ("questions beat statements on Sports, 7 tests").

### Trends and Find a line

**Trends** on Home is the morning list. The first time Home opens after 6 AM Nairobi time (or when you press **Get today's list**) it gathers the most popular videos in Kenya, Nigeria and South Africa (overall, Gaming and Sports), new uploads from the sources you follow in the Downloader, and, if `pytrends` works, rising searches (otherwise it says "Rising searches not available today"). Claude picks the top 10 to clip, each with the channel it fits, why, and the moment to look for; without Claude the list is sorted by views per hour. Each row has **Download** (adds it to the Downloader's queue), **Skip**, and "Already used" when the Downloader's history has it. It needs a free `YOUTUBE_API_KEY` in `.env` (Clipping Studio's keys tab has the link); the whole list costs 9 of the 10,000 free units a day.

**Find a line** (box on Home, and the Export tab of the Clip Editor): every transcript the apps make (Whisper words in the editor, `.srt` files in My Clips and exported edits, the Downloader's subtitles) goes into one searchable index. Type `six stars` (or a phrase in quotes, plus an optional creator or channel) and every moment it is said is listed with the video, the time and the words around it. **Open in Clip Editor** starts an edit at that time; in the editor, **Add as a moment** puts it in the open edit. **Rebuild the index** adds everything already on disk.

### Phone

**Phone** on Home starts a small web page on the laptop that your phone can open over your home Wi-Fi. Press **Start**, scan the QR code with the phone's camera, and you get today's plan (3 channels × 2 slots, each with cover, title, time and its green, amber or red check), **Watch** (plays the exported Short, streamed in chunks so it starts fast) and **Jobs** (what the job list is doing). On each Short: **Approve**, **Fix later** (type a note; it shows in the Clip Editor the next time that edit is opened) and **Post** (the same dry run and **Yes, schedule** as on the laptop, with a **Private test** tick). Approving or posting changes the same database the laptop apps read, so Today's plan on the laptop shows it within a few seconds.

- It listens only on the laptop's home Wi-Fi address (never a public one) and every request needs the key in the QR code. **New key** makes a new key and the old QR code stops working. It works only on the same Wi-Fi.
- Away from home: Tailscale (free) can reach the same page from anywhere. Nothing is installed or turned on for that; the Phone window only says so.

## 🌙 Jobs, Work tonight and the watch folder

Long jobs (making clips, exports, downloads) can wait for the night, when the laptop is free and data may be cheaper. Press **Jobs…** on Home, in the Studio (next to Stop) or in the Clip Editor (Export tab).

- **Do it tonight** (Studio) and **Export tonight** (Clip Editor) put the job on the list instead of starting it. **Run now** in the Jobs window starts any job straight away.
- The Jobs window lists every job with how it's going: **Run now**, **Do it tonight**, **Up**, **Down**, **Stop**, **Try again**, **Remove** and **Show log** (each job keeps its own log in `job logs/`).
- **Work tonight**: set the night (23:00 to 07:00 by default, the laptop's clock) and press **Work tonight**. The job worker starts in the background, waits for the night, does tonight's jobs one after another and stops starting new ones when the night ends. You can close the apps; it carries on. **Keep the laptop awake** stops it sleeping while jobs run (`systemd-inhibit`), **Low priority** runs the jobs gently (nice, idle disk) so the laptop stays usable.
- **Watch folder**: tick **Make clips from every video I put in this folder** (default `~/Videos/Clipping Watch`). Each video becomes a Make clips job once it has finished copying, tonight or straight away, with the Studio settings or a saved profile. A video is only taken once.
- **The morning report**: after a night's work, Home and the Jobs window say what happened ("While you slept: 2 clip runs, 1 export done, 1 failed."); **See the report** lists each job, its message and where the video went.

From a terminal, `python -m clipping.jobs.worker` does the jobs on the list now. Jobs live in `clipping.db`, the night's settings in `jobs_settings.json` and the reports in `reports/`, next to it.

## ⬇️ Clipping Downloader (desktop app)

Download videos and **keep** them, from YouTube (videos, Shorts), TikTok, Instagram, Facebook, X, Snapchat Spotlight, Reddit, Twitch, Kick, Vimeo, Dailymotion and any other site yt-dlp knows.

```bash
python clipping_downloader.py            # or the "Clipping Downloader" icon (bash scripts/install_desktop_app.sh)
```

1. Paste a link and press **Look up**. A card shows the cover, title, length, views and the size of each quality. Set your data price (KSh per GB) in **Settings** to see what each download costs.
2. Pick the quality (720p is plenty for Shorts), subtitles and **No watermark**, then **Download**. **Stop** keeps what was downloaded, so the next Download carries on.
3. Files go to `~/Videos/Clipping Downloads/<site>/<creator>/` (change it in Settings). The same video is never downloaded twice without asking.
4. Downloads go into the **Queue** tab: Pause, Carry on, Retry, Stop, reorder, a speed limit and **Only on Wi-Fi**. Closing the Downloader keeps the queue; it carries on next time.
5. Paste a **playlist or channel** link to list its newest videos, filter them (last 7 days, over 1M views, length, title words, newest 10), tick the ones you want and press **Download ticked**. **Save as Source…** keeps the channel and filter in the **Sources** tab, so **Check for new videos** finds only what is new. **Many links…** takes a whole list at once.
6. In the **Downloaded** tab, select a video and press **Make clips** (Clipping Studio, no second download) or **Open in Clip Editor**.

yt-dlp is checked for updates once a day; Settings has **Check now** and **Go back** if a new version is worse.

Instagram and X need you signed in: in Settings, pick the browser where you are logged in (Firefox works best on Ubuntu) and press **Check where I'm logged in**. Your cookies stay on your computer. To see which sites work for you, put one link per line in a file and run `python scripts/check_sites.py links.txt`.

## ✂️ Clip Editor (desktop app)

A simple editor for making your own cuts: pick any moments from full videos, join them in any order, frame them for 9:16 and export one video for YouTube Shorts, TikTok, Instagram Reels and Facebook Reels. It runs on a laptop CPU: you edit on a small preview copy, and the full-size video is only made when you press **Export**.

```bash
sudo apt install python3-tk ffmpeg mpv libmpv2 fonts-noto-color-emoji   # once, on Ubuntu (mpv plays video inside the window; the font draws emoji)
pip install python-mpv                       # once, in the same Python you run the app with
bash scripts/install_desktop_app.sh          # adds "Clip Editor" (and Clipping Studio) to the app menu and Desktop
python clip_editor.py                        # or start it from a terminal
```

### How to try it

1. Open **Clip Editor** and press **Add video…** (left). Pick a downloaded video.
2. Make three moments, either way:
   - type `1:02-1:10, 2:38-2:49, 4:06-4:55` in the box and press **Add** (`1.02` also means 1 min 2 s), or
   - press **Play**, then **I** at the start of a moment and **O** at its end.
3. Reorder with **Up** / **Down**, cut one in two with **Split here**, fine-tune with **Start / End ±0.1**. The total length shows under the list (1:08 for the example) and says if it's too long for a platform.
4. Pick a moment and choose its framing on the right: **Follow the people** (automatic crop), **Crop, I choose the position**, or **Whole picture, blurred behind**. Zoom and speed are there too.
5. Switch **Watch** to **My cut (9:16)** to see the joined video. Play stops at the end of each moment; untick **Stop after each moment** to watch it all through. **Shade button areas** shows where platform buttons cover the picture.
6. Open **Captions** and press **Make captions**. It listens to the speech in your moments only (faster-whisper, small model, on the CPU) and keeps the result, so the second time is instant. Click a line to fix its words, **Split at cursor**, **Join with next**, **Delete**, or move its **Start / End ±0.1 s**. Captions stay with their words when you reorder, split or trim moments. Under **Look** change the size, position, word highlight and ALL CAPITALS; each channel (GTA 6, Sports, Kids, Other) has its own look.
7. Open **Hook and text**. Type a hook line from 1 second up to the whole video (2 seconds by default). Add pop-up text where the preview is playing with **Add pop-up here**, and add emoji from **Add emoji ▾**.
8. **Let Claude help (phase 3).** Open **Story**:
   - Press **Ask Claude to watch**. Claude reads the speech and looks at pictures of the video, then lists what happens and when. Moments it thinks will go viral (score 7 or more) get a ★. Pick a scene and press **Add to cut**, or **Add all ★**. Claude runs through the `claude` program you are signed in to (or `ANTHROPIC_API_KEY`), so it uses your Claude plan. The result is saved per video, so it is never asked twice.
   - Pick a **mode**: **Explain** (a narrator explains what the creator is doing), **React** (our own short reaction lines over the original) or **New story** (a brand-new story over the footage; add characters, each with their own voice). Write an **angle**, one sentence such as "Treat the crash as a heist gone wrong", or press **Suggest 3 angles**. The channel sets the tone (Kids: gentle and simple; Sports: hype commentator; GTA 6: funny storyteller).
   - Press **Write the script**. Claude writes one or more lines per moment, each short enough for its time, with a cue hint for the sound phase. Click a line to edit it, move it **0.5 s**, **Rewrite** it (add a note such as "funnier"), or delete it. A line that runs past its moment turns red. Lines stay with their moments when you reorder, trim or split.
   - **Series memory** (a box at the bottom, saved in `My Edits/series-<channel>.md`) holds the story so far, characters and running jokes; every script uses it. After an export, **Add to series memory** adds a 2-line summary.
9. Open **Voice**. Pick a voice for the channel (free Microsoft voices: Kenyan and Nigerian English, Swahili, plus American and British English) and press **Play sample**. Press **Make voices**: every line is spoken (needs the internet; only changed lines are made again). To use your own voice, pick a line and press **Record with mic** (3-2-1 countdown, then **Stop recording**). **Apply speed** and **Apply pitch** change one without the other. **Voice for the picked line** gives one line a different voice (press **Make voices** again; it replaces a recording on that line). **Voice-over volume** makes all voice lines quieter or louder (above 100 % the other sounds turn down while the voice speaks). If a mic recording is refused as silent, pick the right microphone in the computer's Sound settings. **Play line** plays one line over its footage. A voice longer than its moment turns red: **Speed up this line** or **Shorten with Claude**. The footage never freezes for a voice.
10. **Original sound** is set per moment on the **Framing** tab (a slider). Explain keeps it at full and lowers it under each voice line, React keeps it, New story mutes it. **Keep game sounds, remove talking** (Voice tab) removes the speech but keeps the game sounds. **Replace it completely** silences your videos, leaving the voice-over, music and effects.
11. **Make captions** now asks where the words come from when there is a script (Explain and New story): **the script** (what the narrator says, with the word highlight, timed by the voice) or **what people say**. The **Ask Claude** (top bar) does the next step for you: watch, then angle, then script, then voices.
12. Open **Music and SFX**. Pick a mood and a track from `assets/bgm/`, press **Use this track**, and set its volume, start point, fades and how much it dips under voices. Write where the track is from in **Licence note**; it goes into the YouTube description. Then play your cut to a moment, pick a sound effect (whoosh, boom, ding, pop, riser, record stop, drum hit, error, camera, cash) and press **Add here**. Sound effects follow their moment when you reorder or trim. **Even out the loudness** (on by default) sets every export to about −14 LUFS for YouTube, TikTok and Reels.
13. Open **Reactions**. Pick a mood (or **★ Favourites**) and click a thumbnail; **☆ Favourite** keeps it handy, **Add your own…** adds files to `assets/reactions/<mood>/` (videos, GIFs, pictures). Watch **My cut**, stop where you want it, and choose **In between (adds time)**, **Over my video, full screen** or **Over my video, small box**, then **Add reaction here**. A reaction in between splits the moment and makes the video longer; under **In this edit** you can move it to the player's spot, make it shorter or longer, or delete it. Add an **arrow or circle** to point at something, and **Choose logo…** for the channel logo (remembered per channel, in `assets/logos/`). **Use Claude's cues** adds the reactions and sound effects that Claude's script asks for.
14. Open **Check** and press **Check my edit**. The app looks for anything that could hurt the video, such as no hook in the first 2 s, too long for a platform, loud music, a missing licence note, title or hashtags, missing files, or captions that flash by. **Fix it** sorts out the simple ones. **Ask Claude to check** suggests better caption spelling, a stronger hook, a clearer title and hashtags. Untick the ones you don't want, then press **Apply ticked**. **Suggest a cut** has Claude keep the strongest parts for a 15, 30, 45 or 60 s version. You see it first, press **Apply this cut**, and Undo brings the old cut back. **Save as the channel template** keeps this edit's caption look, hook length, music, logo, hashtags and description footer, and new edits on that channel start from it. Export also runs the checks and asks before exporting with a problem.
15. On **Export**, play to a good frame and press **Use this frame as cover** or **Use my own picture…** (the cover is shown there; ◀ / ▶ move the frame, and you can add cover text). Fill in the YouTube title, description and hashtags.
16. Press **Export**. Everything goes to `Ready to post/<date> - <title>/`: `<title>.mp4` with the captions, hook, pop-ups, reactions, arrows, logo, music and sound effects in it, `cover.jpg`, `captions.srt` (upload it in YouTube Studio > Subtitles) and `YouTube.txt` (title, description, hashtags and tags, same layout as Clipping Studio's Upload details). For Kids edits it reminds you to choose "Yes, it's made for kids". It also writes `TikTok.txt`, `Instagram.txt` and `Facebook.txt`, and adds the video to `Ready to post/upload_manifest.json`.
17. Still on **Export**, under **Other platforms**, pick TikTok, Instagram Reels or Facebook Reels. Their text follows the YouTube text until you change it, with a character counter and the platform's limits. **Write them with Claude** writes all three, and **Follow YouTube** goes back. Next to **Shade button areas** under the player you can pick one app's button areas instead of all of them.
18. **Export several edits…** exports the edits you made today (or any, with **Show all edits**) one after another. A broken edit is skipped and named in the report. **Stop** finishes the video being made, then stops.
19. To post, press **Copy YouTube command** or **Copy Facebook command** under **Upload list** and paste it in a terminal in the Clipping folder. It runs the existing uploaders on `upload_manifest.json`, for example:

    ```bash
    python run_upload.py --manifest-file "Ready to post/upload_manifest.json" --updated-manifest "Ready to post/upload_manifest.json" --result-file "Ready to post/youtube_upload_results.json" --tz-name Africa/Nairobi
    ```

    Both uploaders post the YouTube title and description (they aren't changed by the editor), so the TikTok, Instagram and Facebook text is for posting by hand from the `.txt` files. A row that was already uploaded is never changed; exporting that edit again adds a new row. Nothing is uploaded until you run the command.
20. **My Clips…** (top bar) opens one of Clipping Studio's finished clips as a new edit, with its title, description and hashtags from its Upload details file and the whole tall picture shown. You can also start the app with `python clip_editor.py --clip "My Clips/<run>/Videos/1 - <title>.mp4"`. The clip already has captions in the picture, so no captions are added.

21. **Drag on the timeline.** Drag a moment's left or right edge to trim it, or drag its middle to move it to another place in the cut (a blue line shows where it lands). Edges snap to the playhead and to the other moments' edges; hold **Shift** while dragging to stop snapping, or untick **Snap**. **Ctrl + mouse wheel** (or **−** / **+**, and **Fit**) zooms the timeline; the wheel or the bar under it scrolls when zoomed in. **Esc** cancels a drag. Every drag is one Undo step. The **Move up / Move down** and **±0.1** buttons still work.
22. **Faster previews.** Each moment is made once into a small file in `<edit>/Preview/pieces/` and reused, so after a change only that moment is made again and the rest is joined in an instant. Changing only text (captions, hook, pop-ups) makes no moment again. The export still renders everything in one pass from your original videos.
23. **Place on video** (under the player) pauses and shows the frame at the playhead with a box around the hook, pop-ups, arrows, circles, corner reactions and the logo. Drag a box to move it, drag its corner square to make it bigger or smaller, and right-click it to put it back in its usual spot. Press **Done placing** (or **Esc**) to go back to the video. Things you never dragged keep their usual spot, so older edits look the same. Pop-up text now stays with its moment like captions do.
24. **Drag a reaction in.** On **Reactions**, drag a thumbnail onto the timeline and let go where you want it. It goes in the way the tab is set (in between, full screen or small box), exactly like **Add reaction here**.

25. **Freeze frame** (Framing tab): watch My cut, stop where the picture should hold, pick the seconds (0.3 to 5) and press **Freeze here**. The moment splits and the frame holds in between; the moment's own sound pauses while music and voices carry on. Change **Seconds** with the freeze picked, or drag its edge on the timeline, to make it longer or shorter. Deleting it joins the moment up again.
26. **Transition from the moment before** (Framing tab): pick the second moment (or a later one) and choose **Cut**, **Fade through black**, **Dissolve**, **Slide** or **Zoom**, lasting 0.2 to 1 s. **Use for all joins** sets every join at once. A transition overlaps the two moments, so the video gets shorter by its length; the total under the cut list says "Transitions take off 1.5 s", and the timeline shades the overlap in blue. Captions, voices, effects and reactions move with their moments.
27. **Colour and filters** (Framing tab): pick a **Look** (Vivid, Warm, Cool, Black and white, Faded, Punchy) or set **Brightness**, **Contrast**, **Saturation** and **Warmth** yourself for the picked moment. **For all moments** copies it to every moment (and new ones), **As filmed** takes it off.

28. **Clean up sound** (Music and SFX tab): **Noise reduction** (Off, Light, Medium, Strong) takes steady hiss, hum and wind out of the picked moment's sound, or **For all moments**. **Mic recordings** does the same for the lines you recorded yourself (your file is kept as it was). It uses ffmpeg's own noise filter; nothing is downloaded.
29. **Remove silences** (Music and SFX tab): **Find silences** lists the quiet parts of your moments (quieter than −35 dB for 0.6 s or more, keeping 0.12 s either side so words aren't clipped) and shades them red on the timeline. Every part is ticked; click one to untick it. It warns when a caption or voice line sits in a part it would cut. **Cut the ticked ones** cuts them in one Undo step.
30. **Voice effect** (Voice tab): **Deep**, **High**, **Robot**, **Echo** or **Radio**, for every line or just the picked one.
31. **Beats** (Music and SFX tab): with a track picked, **Find beats** marks its beats as green ticks on the Music lane (it takes under a second; best on songs with a clear drum). Dragging on the timeline snaps to them too. **Snap cuts to beats** moves each cut that is within 0.3 s of a beat onto it, in one Undo step.
32. **Save sound only…** (Export tab) saves the sound of the finished video, the same mix as **Export**, as MP3 or WAV.

33. **Motion** (Framing tab, picked moment): **Speed ramp to** makes the speed change smoothly from **Speed** at the start to the speed you pick at the end. **Play it backwards** reverses a moment of up to 15 s. **Flip** mirrors it left-right or upside down, and **Turn** rotates a sideways video 90°, 180° or 270°. **Steady a shaky moment** works out how to steady it once, in the background, and keeps the result in `<edit>/Stabilise/`.
34. **Keyframes** (Framing tab): set **Zoom** and the position (and the moment's **Original sound** level), stop the player and press **Add keyframe here**. Do it again further on, and the zoom, position and volume change smoothly in between (straight lines). Keyframes show as purple diamonds on the timeline. **Fade a pop-up, arrow, circle or the logo** adds opacity points the same way (0 % is invisible).
35. **Visual effects** (Reactions tab): **Shake**, **Glitch**, **Blur**, **Flash** or **Zoom punch** at the player's spot, with a length and a strength. They stay with their moment and show on the Reactions lane.

36. **Shape** (Export tab): 9:16 tall (as before), 1:1 square, 4:5 or 16:9 wide. My cut, framing, captions, the cover and the export all follow it. **Export in several shapes…** makes one video per ticked shape in one go (each gets the shape in its name). Tip: for a tall clip in 16:9, pick **Whole picture, blurred behind** on Framing.
37. **Stickers** (Hook and text tab): labels (SUBSCRIBE, LIKE, LOL, WOW, OMG, NEW, WAIT FOR IT, PART 2), speech bubbles and badges made by `scripts/make_stickers.py` (free to use), plus **Add your own…** (PNG, GIF, WebP). Pick one, stop My cut and press **Add here**; move and resize it with **Place on video**. Stickers stay with their moment.
38. **Green screen and background** (Reactions tab): for a reaction laid over your video, **Green screen** takes out one colour (pick it and the strength), and **Remove the background** finds the person with Google's free MediaPipe selfie model. The first time it asks to download the model (250 KB, kept in `assets/models/`, not in git). Each reaction is worked out once and kept in `<edit>/Cutouts/`. Edges are softer and rougher than with a green screen.
39. **Translate** (Captions tab): pick a language and press **Translate**. Claude translates the captions (the caption words are sent to it, like Ask Claude); your original words are kept. **Show** picks the original, the translation, or both (the translation smaller, under the original). If you change a caption afterwards, its translation is marked out of date. Export also writes `captions.<language>.srt`.
40. **Template gallery…** (Check tab): **Save this edit as a template…** keeps its look under a name, with a small picture: caption look, hook style, colour, transitions, music, logo, loudness, shape, voice effect and noise reduction. Press **Apply** on one to use it on the edit you're working on (one Undo step), or **Delete**. Channel templates still work as before.
41. **Frame strip** (under the player; tick **Frames** to show it, it starts hidden on a 768-high laptop screen so the player keeps its room): small pictures of the video on screen, **Every 5 s**, **Every second**, **Every ½ s** or **Every frame**. Click one to go there; the mouse wheel moves along. **Left** and **Right** (or **,** and **.**) step one frame, **Shift+Left** and **Shift+Right** one second (before this, plain Left and Right moved a second). **Mark start (I)** and **Mark end (O)** land on whole frames, shown as IN and OUT on the strip.
42. **Cover** (beside the strip): **Use this frame as the cover** while watching My cut, or **Find the 3 best cover frames**: sharp, with a face, with something happening, never dark or blank, at least a second and a half apart. They show as yellow 1, 2, 3 on the strip and as buttons; press one to use it.
43. **Stills…**: save this frame, every N seconds of the selected moment, or the best covers, full size as PNG or JPG, into the edit's `Stills/` folder (or one you choose). The names say where each came from: `<video> 0m41.13s f1234.png`.
44. **Split screen** (Framing tab): the gameplay on top and the streamer's face below, both from the same video. **Set the boxes…** shows a still of the moment: drag the orange box round the gameplay and the blue box round the face (drag the corner square to resize). **Find the face** looks for the face by itself. Tick **Use these boxes for every video by …** and the next moment from that creator gets them straight away. **Gameplay part of the height** and **Face on top** change the split.
45. **Picture in picture** (Framing tab): the gameplay fills the video and the face sits small in a corner with a thin white edge, kept clear of the platform's buttons. Pick the **Corner** and the **Face size**.
46. **Title bar and border** (Framing tab, for the whole edit): a band in the channel's colours with **The hook**, a **Part number** or **My own words**, at the top or bottom, and an optional **Channel border**. Kids is orange and yellow, Sports dark green with a yellow line, GTA 6 black and purple. When the hook is in the bar it isn't shown again on its own. Works with 9:16, 1:1, 4:5 and 16:9.
47. **Brand kit…** (beside the channel at the top): one look per channel, kept for every app. Caption font and colours, title bar and border colours, the channel's logo, a short **intro** and **outro** video (up to 6 s each, put first and last in every edit and kept there when you add moments), the voice and voice effect, the layout new moments start with (split screen, picture in picture...) and the Studio's caption style. **Take from this edit** copies the look of the edit you have open. **Save** keeps it (logo and stings are copied into `brand/<channel>/`, so moving the originals doesn't break it); every new edit of that channel then starts in it. **Save and use on this edit** also puts it on the open edit (one Undo step). **Starting look** forgets the kit. In the Studio, pick the channel in **Brand kit** at the top of Make clips: it fills the voice, caption style and logo watermark.
48. **Export tonight** (Export tab): saves the edit and puts its export on tonight's job list instead of exporting now. **Jobs…** opens the list (see *Jobs, Work tonight and the watch folder*).
49. **Ready to post?** (top of the Check tab): one green, amber or red panel with three checks. **Hook**: press **Score the hook** and Claude looks at the first 3 seconds (pictures, hook, captions, first voice line) and scores it 1 to 10 with one fix; every score is kept, so once real "stayed to watch" numbers come in Claude sees how its guesses did. **Own work**: a 0 to 100 meter from the time under your voice-over, how much of the original sound plays on its own, the longest stretch of untouched source, music heard in the source sound, and your own captions and layout, with what to change. **Repeats**: warns when a moment (the same video and time, or a look-alike picture) was already exported on any channel. **Check it** runs the quick checks; **Export** and **Export tonight** run them too and ask before exporting anything red.
50. **Local languages** (Voice tab, **Language**): English, **Swahili**, **Sheng**, **Nigerian Pidgin** or **Zulu**. Claude writes the script in it (press **Write again** after changing it) and a voice that speaks it is picked: the Kenyan and Tanzanian Swahili voices for Swahili and Sheng, the Nigerian voices for Pidgin, Thando and Themba for Zulu. **Translate** (Captions) also does Sheng and Pidgin. In the **Brand kit…** each channel keeps what it **Speaks** and its **Captions in** language: new edits of the channel start in them, and the translate box starts on the captions language. The Studio's brand kit picker sets the voice-over language too (`--voiceover-lang sw|sheng|pcm|zu`), and the Studio's storyline and voice-over are then written in it.
51. **Series and pinned comment** (Upload tab): give the edit a **series name** and a **part** (the next number is filled in for you) and press **Use**. The part goes into the title bar's Part number, the title ("... (Part 3)") and an **ending line** at the end of the description ("Part 4 tomorrow", written with Claude or by you). Today's plan keeps the parts in order on the following days and warns when one would post before the part before it. **Pinned comment**: Claude drafts a question that gets replies; **Copy** it, then paste and pin it in YouTube Studio (YouTube's API can't pin a comment). Today's plan has the same draft under **Comment…**, with a link to the video in YouTube Studio.

Every change saves itself to `My Edits/<date> - <name>/project.json` and can be undone (**Ctrl+Z**, redo **Ctrl+Y**). Reopen an edit with **Open…**. The starter sound effects in `assets/sfx/` were made for this project by `scripts/make_sfx.py` and are free to use; add your own with **Add your own…**. The caption fonts (Montserrat, Anton, Fredoka) download into `custom_fonts/` the first time; without them a plain font is used. Without the emoji font, text still shows but emoji are left out and the app says so. Without mpv the editor still works but shows still pictures; **Open in video player** plays the video in another window.

### Claude, ClipsAI and Postiz

Claude Code can run the clipping jobs for you. Do the setup once, in the Clipping folder:

```bash
bash scripts/connect_claude.sh                 # Claude's tools (and Postiz's, when POSTIZ_API_KEY is in .env)
pip install -r requirements-clipsai.txt        # optional, large: ClipsAI
```

Then start `claude` in the Clipping folder and ask in plain words, for example "find 30 to 60 s clips in ~/Videos/podcast.mp4 and make an edit of the best three", "frame my latest edit on whoever is talking", "watch my latest edit and add reactions where they fit", "export today's edits" or "schedule the upload list on TikTok and Reels, one every 12 hours from 6 pm tomorrow". The tools are in `clipping/claude_tools.py` (served by `clipping_mcp.py`, listed in `.mcp.json`), and `.claude/settings.json` lets Claude use them without asking each time. Posting is always a dry run first: Claude shows what goes where and when, and posts after you say so.

- **Reactions picked by Claude.** Ask "watch my latest edit and add reactions where they fit". Claude watches the cut (numbered frames from the preview, with the speech and script times), looks at every clip in `assets/reactions/<mood>/`, and adds the ones that fit as a cut-away or a corner box, telling you which and why. If the edit is open in the Clip Editor, click its window and it shows the new version (Undo takes it back).
- **ClipsAI** ([ClipsAI/clipsai](https://github.com/ClipsAI/clipsai), MIT) finds clips from what people say and follows whoever is talking. It suits talk videos (podcasts, pundits, interviews); for GTA gameplay, Clipping Studio finds better moments. In the Clip Editor: **Find clips…** under your videos, and **Follow the speaker (ClipsAI)** on the Framing tab (needs `HF_TOKEN` in .env and the pyannote/speaker-diarization-3.1 terms accepted on huggingface.co). From a terminal: `python -m clipping.integrations.clipsai_tool find video.mp4 --min 15 --max 60`.
- **Postiz** ([gitroomhq/postiz-app](https://github.com/gitroomhq/postiz-app)) posts and schedules on TikTok, Instagram Reels, YouTube and Facebook. Use Postiz cloud, or run your own Postiz server for free (Docker, with your own TikTok/Meta/YouTube developer apps; their approval can take weeks). Put `POSTIZ_API_KEY` (Postiz > Settings > Developers > Public API) in `.env`, plus `POSTIZ_URL` for your own server. In the Clip Editor: **Send to Postiz…** under Upload list (tick the accounts, **Check**, then **Post**). From a terminal: `python -m clipping.integrations.postiz channels` and `python -m clipping.integrations.postiz send --channels tiktok,instagram --start "2026-11-25 18:00" --every 12` (add `--post` to really post). Each video is uploaded once and never sent to the same account twice. If you post YouTube through Postiz, don't also run `run_upload.py` on the same videos.

## 🚀 Local Quick Start

```bash
# 1. Clone the repo
git clone https://github.com/your-username/opensource-clipping.git
cd opensource-clipping

# 2. Install dependencies (pick one)
pip install -r requirements.txt          # pip / Colab
# uv sync                               # or use uv (reads pyproject.toml)

# 3. Set up API keys
cp .env.sample .env
# Edit .env and add your GOOGLE_API_KEY

# 4. Run (Must include --url)
python main.py --url "https://youtube.com/watch?v=VIDEO_ID"
# 5. Examples of Execution

# Standard run (Default options with 5 clips)
python main.py --url "https://youtube.com/watch?v=VIDEO_ID" --clips 5 --ratio 16:9

# Using YouTube Cookies (To avoid 403 Forbidden / bot detection errors)
python main.py --url "https://youtube.com/watch?v=VIDEO_ID" --yt-cookies chrome
# or using an exported cookies.txt file
python main.py --url "https://youtube.com/watch?v=VIDEO_ID" --yt-cookies youtube_cookies.txt

# Batch Processing (Multi-URL) & Cleanup Source
# Process multiple videos sequentially and auto-delete original videos after rendering
python main.py --url "https://youtube.com/watch?v=ID1" "https://youtube.com/watch?v=ID2" --clips 3 --ratio 9:16 --cleanup-source

# Prefer highest available source quality (default behavior)
python main.py --url "https://youtube.com/watch?v=VIDEO_ID" --source-height max

# Cap source download to 1440p (2K)
python main.py --url "https://youtube.com/watch?v=VIDEO_ID" --source-height 1440

# Sharper output tuning (works for normal and dynamic-split modes)
python main.py --url "https://youtube.com/watch?v=VIDEO_ID" \
  --source-height 2160 \
  --video-cq 19 \
  --video-crf 17 \
  --video-preset slow \
  --video-scale-algo lanczos

# Advanced run (Using YOLOv8 GPU Face Tracking & Custom Fonts)
python main.py --url "https://youtube.com/watch?v=VIDEO_ID" \
  --clips 7 \
  --face-detector yolo \
  --yolo-size 8m \
  --font-style STORYTELLER

# Podcast Split-Screen (2 speakers, 9:16)
python main.py --url "https://youtube.com/watch?v=PODCAST_ID" \
  --clips 3 \
  --ratio "9:16" \
  --split-screen

# Podcast Camera Switch (auto-switches to active speaker, blurred pillarbox on overlap)
python main.py --url "https://youtube.com/watch?v=PODCAST_ID" \
  --clips 3 \
  --ratio "9:16" \
  --camera-switch \
  --switch-hold-duration 2.0 \
  --switch-blend-duration 0.0

# Multi-Speaker Podcast (3 speakers across 2 scenes)
python main.py --url "https://youtube.com/watch?v=PODCAST_ID" \
  --clips 3 \
  --ratio "9:16" \
  --camera-switch \
  --diarization-speakers 3

# Manual Custom Hook (using external .mp4 clip)
python main.py --url "VIDEO_URL" --hook-source "DRIVE_URL_OR_PATH" --hook-source-start 5.0 --hook-duration 4

# Ultra-HD 2K Rendering (Fetch 1440p and render at native 1440p vertical resolution with sharpening)
python main.py --url "VIDEO_URL" --source-height 1440 --render-height source --video-sharpen

# Use NVIDIA NIM (DeepSeek-V3) instead of Gemini
python main.py --url "VIDEO_URL" --ai-provider nvidia --nvidia-model "deepseek-ai/deepseek-v4-pro"

# Self-hosted vLLM (start the server first; single-GPU Kaggle uses CPU Whisper)
python main.py --url "VIDEO_URL" --ai-provider vllm --clips 1 --whisper-device cpu --whisper-compute-type int8

# Square output for Instagram Feed (1:1)
python main.py --url "VIDEO_URL" --ratio "1:1" --clips 5

# Instagram/Facebook portrait (4:5)
python main.py --url "VIDEO_URL" --ratio "4:5" --clips 5

# Classic portrait (3:4)
python main.py --url "VIDEO_URL" --ratio "3:4" --clips 5

# TikTok source
python main.py --url "https://www.tiktok.com/@username/video/1234567890" --source tiktok --clips 3

# Instagram source
python main.py --url "https://www.instagram.com/reel/123456789/" --source instagram --clips 3

# Google Drive source
python main.py --url "https://drive.google.com/file/d/1234567890/view" --source gdrive --clips 3
```

## ⚙️ CLI Options

```
python main.py --help
```

| Argument | Default | Description |
|---|---|---|
| `--url`, `-u` | — | Video URL to process (Required) |
| `--yt-cookies` | `None` | Cookies from browser (e.g. `chrome`) or path to `cookies.txt` to avoid yt-dlp blocks |
| `--source` | `youtube` | Video source platform. Choices: `youtube`, `tiktok`, `instagram`, `gdrive`. |
| `--clips`, `-n` | `7` | Number of highlight clips to generate |
| `--ratio`, `-r` | `9:16` | Output aspect ratio (`9:16`, `16:9`, `1:1`, `3:4`, `4:5`) |
| `--source-height` | `max` | Preferred source download max height (`max`, `1080`, `1440`, `2160`, etc.) |
| `--ai-provider` | `gemini` | AI provider for analysis (`gemini`, `nvidia`, or `vllm`). See [provider settings](docs/providers.md). |
| `--nvidia-model` | `deepseek...` | Model name for NVIDIA NIM API (e.g. `deepseek-ai/deepseek-v3`). |
| `--render-height` | `1080` | Target render output height (`1080`, `1440`, `2160`, `source`) |
| `--video-bitrate` | `auto` | Target video bitrate (e.g. 8M, 12M, auto). 'auto' scales based on resolution. |
| `--video-sharpen` | — | Apply a subtle sharpening filter for clearer output. |
| `--video-cq` | `23` | NVENC CQ quality target (lower is sharper). [Range: 15-20 (Ultra Sharp), 21-25 (Standard), 26-50 (Blurry)] |
| `--video-crf` | `20` | libx264 CRF quality target (lower is sharper). [Range: 15-20 (Ultra Sharp), 21-25 (Standard), 26-50 (Blurry)] |
| `--video-preset` | `auto` | Encoder preset override (NVENC: `p1`-`p7`, x264: `ultrafast`-`veryslow`). Use `auto` for default. |
| `--video-scale-algo` | `lanczos` | Resize algorithm for render (`lanczos`: sharp, `bicubic`: balanced, `area`/`bilinear`: fast/blurry) |
| `--words-per-sub` | `5` | Max words per karaoke subtitle group |
| `--hook-duration` | `3` | Hook teaser duration (seconds) |
| `--font-style` | `HORMOZI` | Font preset (`DEFAULT`, `STORYTELLER`, `HORMOZI`, `CINEMATIC`) |
| `--no-broll` | — | Disable B-roll footage |
| `--no-hook` | — | Disable hook glitch teaser |
| `--hook-source` | `None` | Google Drive URL or local path for a single custom hook video (.mp4) |
| `--hook-source-start` | `0.0` | Start time in seconds for the custom hook video |
| `--no-bgm` | — | Disable background music |
| `--bgm-mode` | `ducking` | BGM mixing mode: `ducking` (sidechain compress — BGM auto-lowers during speech) or `background` (constant low volume mix) |
| `--edge-glow` | `False` | Apply ambient edge glow to the entire output video (hook, clip, broll, voiceover). By default, glow only appears on voice-over intros. |
| `--edge-glow-mode` | `smooth` | Edge glow rendering strategy: `default` (original 10s loop, may stutter at loop points), `smooth` (10s loop with auto-adjusted speed for seamless loop), `full` (renders full duration, heavier but zero stutter). |
| `--watermark` | `False` | Enable watermark overlay on rendered clips |
| `--text` | `None` | Watermark text to overlay (e.g. 'Channel Name') |
| `--image` | `None` | Path to watermark image (PNG with alpha recommended, also supports JPG, JPEG, WEBP) |
| `--opacity` | `70` | Watermark opacity in percent (1-100) |
| `--position` | `center-right`| Watermark position (9 anchors: `top-left`, `center-right`, etc.) |
| `--padding` | `0` | Watermark padding from the nearest edge in pixels |
| `--watermark-font-size` | `0` | Watermark font size in pixels (0 = auto ~3% frame height) |
| `--watermark-scale` | `15` | Watermark image height as % of frame height (1-100) |
| `--no-subs` | — | Disable all subtitle rendering |
| `--no-karaoke` | — | Use clean text instead of karaoke highlight |
| `--advanced-text` | `False` | Enable kinetic typography (word scaling & animation) |
| `--advanced-text-hook` | `False` | Enable kinetic typography specifically on the hook teaser |
| `--use-dlp-subs` | — | Use YouTube's built-in subtitles to speed up process (skips Whisper if found) |
| `--face-detector` | `mediapipe` | AI model for face tracking (`mediapipe` or `yolo`) |
| `--box-face-detection` | `False` | Draw yellow bounding boxes for tracking debug |
| `--dev-mode` | `False` | **[Experimental]** Enable 16:9 context visualization for 9:16 tracking/stabilization process |
| `--dev-mode-with-output` | `False` | **[Experimental]** Generates both the final production video and the dev dashboard video simultaneously. |
| `--dev-mode-with-output-merge` | `False` | **[Experimental]** Generates a merged ultrawide side-by-side video of the final output and the dev dashboard with boxed framing (v0.9.3). |
| `--track-lines` | `False` | Draw crosshair tracking lines extending from the face box to the boundaries |
| `--static-crop` | `False` | Disable face tracking and use static center crop for `1:1`, `3:4`, and `4:5` formats |
| `--yolo-size` | `8m` | YOLO face track model (`8n`, `8s`, `8m`, `8n_v2`, `9c`) |
| `--whisper-model` | `large-v3` | Whisper model size ([see here](https://github.com/SYSTRAN/faster-whisper?tab=readme-ov-file#whisper) for options) |
| `--whisper-device` | `cuda` | Whisper device (`cuda`, `cpu`, `auto`) |
| `--whisper-compute-type` | `float16` | Compute type for Whisper (`float32`, `float16`, `int8`, etc.) |
| `--gemini-model` | `gemini-3-flash-preview` | Gemini model name |
| `--gemini-fallback-model` | `gemini-2.5-flash` | Gemini fallback model name if main model fails |
| `--load-gemini-json` | `False` | Load the saved `gemini_response.json` from the output directory to bypass the Gemini API call |
| `--split-screen` | `False` | Enable split-screen mode for podcasts (9:16 only, requires `HF_TOKEN`). Supports 3+ speakers across multiple scenes |
| `--dynamic-split` | `False` | Automatically switch between full-screen and split-screen based on activity (requires `--split-screen`) |
| `--split-trigger` | `diarization` | Trigger for splitting: `diarization` (audio-based) or `face` (visual count) |
| `--diarization-speakers` | `auto` | Number of speakers for diarization (set to `3` for exact 3 speakers, or `auto` for visual AI auto-detection) |
| `--camera-switch` | `False` | Enable camera-switch mode for podcasts — full 9:16 crop switches to the active speaker; blurred pillarbox on simultaneous speech (9:16 only, requires `HF_TOKEN`) |
| `--switch-hold-duration` | `2.0` | Min seconds to hold on current speaker before switching (camera-switch only) |
| `--switch-blend-duration` | `0.0` | Transition duration when switching speakers (0 = instant snap, 0.2 = smooth blend) |
| `--split-zoom` | `1.0` | Manual zoom factor for split-screen panels (e.g. 1.2, 1.5) |
| `--split-v-align` | `0.5` | Vertical alignment for split-screen panels (0.0=top, 0.5=center, 1.0=bottom) |
| `--split-auto-zoom` | `False` | **[New]** Automatically zoom into each panel to separate speakers for a clean frameless look |
| `--split-max-zoom` | `2.5` | Maximum zoom limit allowed for auto-zoom (default: 2.5) |
| `--track-step` | `None` | Face detection frequency in seconds (default: `0.25`) |
| `--track-deadzone` | `None` | Camera deadzone ratio where subject stays centered (default: `0.15`) |
| `--track-smooth` | `None` | Camera catch-up speed factor (default: `0.30`) |
| `--track-jitter` | `None` | Pixel threshold to ignore micro-shakes (default: `5`) |
| `--track-snap` | `None` | Jump threshold to trigger hard cut between speakers (default: `0.25`) |
| `--track-conf` | `0.55` | **[Experimental]** Face detection confidence threshold (raise to prevent ghosts) |
| `--track-smooth-window` | `12` | **[Experimental]** Frame window for layout stability (12 frames ≈ 0.5s) |
| `--scene-cut-threshold` | `18` | **[Experimental]** Sensitivity for camera-cut detection (instantly resets history) |
| `--track-iou-threshold` | `0.2` | **[Experimental]** Overlap threshold for merging duplicate detections |

## 📐 Aspect Ratios

OpenSource Clipping supports **5 output aspect ratios**. All vertical/square ratios include **face-tracking** by default to keep the subject centered.

| Ratio | Output | Face Tracking | Best For |
|---|---|---|---|
| `9:16` | 1080×1920 | ✅ Yes | TikTok, Reels, YouTube Shorts |
| `16:9` | 1920×1080 | ❌ No (letterbox if source differs) | YouTube, Landscape content |
| `1:1` | 1080×1080 | ✅ Yes (can disable via `--static-crop`) | Instagram Feed, Twitter/X |
| `3:4` | 1080×1440 | ✅ Yes (can disable via `--static-crop`) | Instagram Portrait, Pinterest |
| `4:5` | 1080×1350 | ✅ Yes (can disable via `--static-crop`) | Instagram/Facebook Feed |

> [!NOTE]
> When using `16:9` output with a non-16:9 source (e.g., vertical video), the system applies **letterboxing** (black bars) to preserve the original proportions instead of stretching.

## 🎙️ Podcast Modes

When processing podcast videos, you can choose between several intelligent rendering modes. These modes support **3+ speakers across multiple scenes**.

### 1. **`--split-screen` (Split Layout)**
Divides the screen into panels to show multiple speakers simultaneously.
*   **Default:** Permanent **Top-Bottom** layout (supports 3+ speakers via panel-swapping).
*   **`--dynamic-split`:** Automatically switches between **Full 9:16** (when 1 person is talking/visible) and **Split** (when 2+ are active).
*   **Trigger Modes (`--split-trigger`):**
    *   **`diarization` (Default):** Uses audio to know who is talking. Requires `HF_TOKEN`. Dimming effect on inactive speaker.
    *   **`face`:** Uses visual face count. **No token required**. No dimming effect.
*   **Optimization Features:**
    *   **Smart Separation Zoom (`--split-auto-zoom`):** Dynamically adjusts the zoom level of each panel to keep the framing tight on the speaker while excluding other detected faces. Ensures no "overlap" even when subjects are sitting close together.
    *   **Vertical Tracking:** Automatically follows face height, keeping the subject centered vertically (adjustable via `--split-v-align`).
*   **Best for:** Educational podcasts or when reaction shots are important.

### 2. **`--camera-switch` (Cinematic Switching)**
Mimics professional editing by focusing only on the active speaker in full screen.
*   **View:** **Full 9:16** that cuts between speakers.
*   **Scene-Aware:** Automatically uses **Blurred Pillarbox** if two people in the same wide-shot are talking; otherwise stays in clean full-crop.
*   **Best for:** Storytelling, interviews, or high-energy clips.

---

### **Comparison Table**

| Feature | `--split-screen` | `--camera-switch` |
| :--- | :--- | :--- |
| **Visual Layout** | Split (Top-Bottom) | Full Screen (Switching) |
| **Dynamic Mode** | ✅ `--dynamic-split` (Auto-toggle) | ✅ Always Dynamic |
| **Trigger Source** | Audio or Visual (`--split-trigger`) | Audio Only (Diarization) |
| **Reaction Shots** | ✅ Both speakers visible | ❌ Only 1 speaker visible |
| **Requirement** | Optional `HF_TOKEN` (Visual mode needs no token) | `HF_TOKEN` (Required) |

> [!TIP]
> Use `--split-screen --dynamic-split --split-trigger face` for the fastest rendering without needing any special API tokens or Diarization models.

---

## 🚀 Quick Start Examples

```bash
# 1. Standard AI Clipping (7 clips, 9:16)
python main.py --url "VIDEO_URL"

# 2. Dynamic Split-Screen (Visual-based, NO TOKEN REQUIRED)
python main.py --url "VIDEO_URL" --split-screen --dynamic-split --split-trigger face

# 3. Dynamic Split-Screen (Audio-based, Highlight active speaker, needs HF_TOKEN)
python main.py --url "VIDEO_URL" --split-screen --dynamic-split --split-trigger diarization

# 4. Cinematic Camera Switch (Needs HF_TOKEN)
python main.py --url "VIDEO_URL" --camera-switch

# 5. Smart Separation Split-Screen (Auto-Zoom & Vertical Track)
python main.py --url "VIDEO_URL" --split-screen --dynamic-split --split-trigger face --split-auto-zoom --split-v-align 0.4

# 6. Square output (1:1) with Split-Screen
python main.py --url "VIDEO_URL" --ratio "1:1" --split-screen --dynamic-split --split-trigger face

# 7. Hook V2 + Segment Trimming (default)
python main.py --url "VIDEO_URL" --hook-v2

# 8. Hook V2 + Aggressive Silence Trimming
python main.py --url "VIDEO_URL" --hook-v2 --silence-trim

# 9. Hook V2 without Segment Trimming (full render)
python main.py --url "VIDEO_URL" --hook-v2 --no-segment-trim

# 10. Hook V2 Custom: 4 micro-hooks with glitch style
python main.py --url "VIDEO_URL" --hook-v2 --hook-v2-items 4 --hook-v2-style "glitch_fast"
```

> [!IMPORTANT]
> Audio-based features (diarization) require a **HuggingFace Token** (`HF_TOKEN`) in your `.env` file and acceptance of the Pyannote model agreement on HuggingFace.

## 🗣️ AI Voice-Over Commentary

Prevent YouTube copyright/reused content strikes by turning raw clips into **original commentary/reaction videos** automatically.

When you pass the `--voiceover` flag, the pipeline will:
1. Generate a sharp, opinionated analysis script using **Gemini AI** based on the clip's specific transcript.
2. Synthesize the script into natural-sounding speech using **edge-tts** (free, no GPU required).
3. **Play the voice-over while the clip keeps moving** (default `--voiceover-mode overlay`): the narrator starts `--voiceover-offset` seconds (default 0.5) into the main clip, and the original audio fades down to 30% while the narrator talks, then back up.
4. **Override** the burned-in karaoke subtitles while the narrator talks so they show the narrator's words; the creator's words show the rest of the time.
5. **Optional intro mode** (`--voiceover-mode intro`): the older behaviour, a dimmed freeze frame with an audio spectrum visualizer and edge glow that plays the voice-over before the clip starts.

**Example Usage:**
```bash
# Basic voice-over (Uses default en-US-AvaNeural and English language)
python main.py --url "VIDEO_URL" --voiceover

# Voice-over in Indonesian with reaction style
python main.py --url "VIDEO_URL" --voiceover --voiceover-lang id --voiceover-voice id-ID-ArdiNeural --voiceover-style reaction
```

**Config Options:**
- `--voiceover-voice`: Choose the TTS voice (e.g. `en-US-AvaNeural`, `id-ID-GadisNeural`).
- `--voiceover-lang`: Script language (`en` or `id`).
- `--voiceover-style`: `analysis` (default), `reaction`, `lesson`, or `summary`.
- `--voiceover-length`: Length of the script (`short` [default: 5-15s], `normal` [20-40s], `long` [40-60s]).
- `--voiceover-volume`: Volume of narrator (default 1.0).
- `--original-volume`: Volume of the video's own audio while the narrator talks (default 0.3).
- `--voiceover-mode`: `overlay` (default, the clip keeps playing under the voice) or `intro` (freeze-frame card before the clip).
- `--voiceover-offset`: Seconds into the main clip before the narrator starts (default 0.5). A clip plan can set its own `voiceover_offset`.
- `--edge-glow`: Apply the ambient edge glow effect to the **entire** video, instead of just the voice-over intro.
- `--edge-glow-mode`: Edge glow strategy (`default`, `smooth` [default], or `full`). `smooth` mathematically adjusts speed to remove stuttering in loops.

## 😂 Reaction Clips

Cut a short pre-saved reaction (a laugh, a gasp, a "let's go!") into a funny or shocking moment. The clip pauses, the reaction plays for about a second with its own sound, then the clip carries on from exactly where it stopped.

1. Put short clips in `assets/reactions/<mood>/`, for example `assets/reactions/laugh/laugh1.mp4`. Starter folders: `laugh`, `shock`, `hype`, `sad`, `cringe`. Any new folder name becomes a mood.
2. Run as usual. The AI sees which moods have clips and marks the best moments (`reaction_inserts` in the clip plan).
3. Reactions never land while the narrator talks, in the first or last 1.5 seconds, or closer than 4 seconds to each other. Captions in the `.srt` move along with them.

Options: `--max-reactions` (default 2 per Short), `--reaction-seconds` (default 1.2, longer files are cut), `--reaction-volume` (default 1.0), `--reactions-dir`, `--no-reactions`.

Use clips you made yourself or ones that are free to reuse.

## 🎵 BGM (Background Music) Settings

- `--no-bgm` : Disable the BGM feature entirely.
- `--bgm-mode ducking` *(default)* : **Sidechain Ducking** mode — BGM volume automatically lowers when the speaker is talking, then rises during pauses. Provides a professional effect like premium podcasts/YouTube videos.
- `--bgm-mode background` : **Constant Background** mode — BGM plays at a stable, low volume throughout the video without dynamic adjustments. Best for content with few pauses.

> 📁 **BGM Setup:**
> Place your royalty-free `.mp3` files into the `assets/bgm/<mood>/` folder (e.g., `assets/bgm/chill/`, `assets/bgm/epic/`, `assets/bgm/sad/`, `assets/bgm/upbeat/`, `assets/bgm/suspense/`). The script will **randomly** select a song from the mood folder requested by the AI. If the folder is empty, BGM will be skipped automatically.
>
> BGM files shorter than the video will be **auto-looped** (`-stream_loop -1`).
>
> See `assets/bgm/README.md` for recommended sources to download free BGM.

## 🎬 Understanding Hook V2 & Segment Trimming

### Final Video Structure

```
[Hook V2 Intro] → [MAIN CLIP] → done
   ↑                    ↑
   Rapid micro-hooks    This part is affected by Segment Trimming
   (0.5-2s × 3-4)
```

**Hook V2** and **Segment Trimming** are two independent features that operate on different parts of the video.

### Hook V2 (Multi-Hook Intro)

Hook V2 creates a **rapid-fire intro** at the beginning of the video — 3-4 short clips (0.5-2 seconds) taken from the most punchy/controversial moments within the clip. Each piece is separated by a white flash or glitch transition. The goal: **stop the viewer from scrolling** within the first 3-5 seconds.

```
Example Hook V2:
  [Clip 1: "NOBODY DARES" (1s)] → ⚡flash → [Clip 2: "THEY'RE ALL WRONG" (0.8s)] → ⚡flash → [Clip 3: "HERE'S THE TRUTH" (1.2s)] → [MAIN CLIP]
```

### Segment Trimming

Segment Trimming only applies to the **main clip** (after the hook). AI analyzes the main clip and **removes** boring sections — they're not sped up, they're **cut out entirely**, and the good parts are stitched together seamlessly.

```
Example:
  Main clip: second 30 - 90 (60 seconds total)
  
  AI finds:
    ✅ Second 30-55 : strong content, engaging
    ❌ Second 55-58 : speaker pauses/filler (removed)
    ✅ Second 58-90 : strong punchline

  Result: segment 1 + segment 2 joined directly
  Final duration: 57 seconds (3 seconds of filler removed)
```

### Flag Comparison

| Flag | Behavior | Affected Part |
|---|---|---|
| *(default, no flag)* | AI smart-trims boring/filler sections | Main clip only |
| `--silence-trim` | AI trims more aggressively — pauses >0.5s removed | Main clip only |
| `--no-segment-trim` | No trimming, full start-to-end render | Main clip only |

> [!NOTE]
> - **Hook V2 is not affected** by any of the above flags. Hook V2 always picks its rapid-fire clips as chosen by AI.
> - **`--no-hook` only disables Hook V1** (the 3-second glitch teaser). Hook V2 (`--hook-v2`) works independently even when `--no-hook` is active.
> - Segment Trimming and Silence Trimming **work without Hook V2** — just omit the `--hook-v2` flag.
> - If AI determines the entire clip is already tight and engaging, `keep_segments` will contain a single segment spanning the full duration (same effect as `--no-segment-trim`).

---

## 🐍 Recommended Configurations (Notebook/Colab)

These are verified configurations for optimal results in different scenarios.

### 1. Standard Mode (Standard Clipping)
Best for general videos where you want the best accuracy and focus.
```python
# Constants for Standard Clipping
URL_YOUTUBE = "https://www.youtube.com/watch?v=UXhdIF8kvCI"
JUMLAH_CLIP = 7
RASIO = "9:16"
FONT_STYLE = "DEFAULT"
GEMINI_MODEL = "gemini-2.0-flash"

!python main.py \
  --url "{URL_YOUTUBE}" \
  --clips {JUMLAH_CLIP} \
  --ratio "{RASIO}" \
  --font-style "{FONT_STYLE}" \
  --hook-duration 3 \
  --words-per-sub 5 \
  --face-detector yolo \
  --gemini-model "{GEMINI_MODEL}" \
  --no-bgm \
  --no-subs \
  --no-broll \
  --use-dlp-subs
```

### 2. Split-Screen Mode (Podcasts)
Optimized for podcasts with 2+ speakers using stable YOLO detection.
```python
# Constants for Split-Screen
URL_YOUTUBE = "https://www.youtube.com/watch?v=UXhdIF8kvCI"
JUMLAH_CLIP = 3
RASIO = "9:16"
FONT_STYLE = "DEFAULT"
GEMINI_MODEL = "gemini-2.0-flash"

!python main.py \
  --url "{URL_YOUTUBE}" \
  --clips {JUMLAH_CLIP} \
  --ratio "{RASIO}" \
  --font-style "{FONT_STYLE}" \
  --hook-duration 3 \
  --words-per-sub 5 \
  --gemini-model "{GEMINI_MODEL}" \
  --no-bgm \
  --no-subs \
  --no-broll \
  --split-screen \
  --dynamic-split \
  --split-trigger face \
  --face-detector yolo \
  --use-dlp-subs
```

## 📂 Project Structure

```text
opensource-clipping/
├── main.py                  # CLI entry point
├── run_upload.py            # YouTube auto-uploader CLI
├── run_fb_upload.py         # Facebook Pages Reels uploader CLI
├── pyproject.toml           # Dependencies & metadata
├── .env.sample              # API key template
├── .gitignore
├── README.md                # English docs
├── README_ID.md             # Indonesian docs
├── clipping/
│   ├── config.py            # Master configuration & argparse
│   ├── engine.py            # Download → Transcribe → Gemini AI
│   ├── diarization.py       # Pyannote speaker diarization
│   ├── metadata.py          # QA metadata normalization
│   ├── runner.py            # Pipeline orchestrator
│   └── studio/              # Video render engine modules
├── facebook_uploader/       # Facebook Pages Reels upload & scheduling
├── web/                     # Web API and React Dashboard
├── youtube_tracker/         # YouTube Tracker Web App
└── youtube_uploader/        # YouTube upload & scheduling logic
```

## 📊 Results

| 1 video 9:16 | 1 video split from youtube shorts link |
|:---:|:---:|
| <a href="https://www.youtube.com/shorts/hTtU4iI-aKA"><img src="https://img.youtube.com/vi/hTtU4iI-aKA/0.jpg" width="250"></a><br><br>[**Watch Example**](https://www.youtube.com/shorts/hTtU4iI-aKA)<br>*(Standard 9:16 Auto-Framing)* | <a href="https://www.youtube.com/shorts/RnoJqC8Yur4"><img src="https://img.youtube.com/vi/RnoJqC8Yur4/0.jpg" width="250"></a><br><br>[**Watch Example**](https://www.youtube.com/shorts/RnoJqC8Yur4)<br>*(Split-Screen Podcast Mode)* |

## 🔄 Pipeline Flow

```mermaid
graph LR
    A[Video URL] --> B[Download Video]
    B --> C[Whisper Transcription]
    C --> D[Gemini AI Analysis]
    D --> E[Metadata QA]
    E --> F[Render Loop]
    F --> G[Face-Track Crop]
    F --> H[B-Roll + BGM]
    F --> I[ASS Subtitles]
    F --> J[Hook + Glitch]
    G & H & I & J --> K[Final MP4 + Thumbnail]
```

## 📤 Output

After each run the finished files are sorted into one folder per run under `My Clips/` (next to `main.py`). Every clip has the same number and name in each sub-folder:

```
My Clips/
  2026-11-21 13-05 - Heist goes wrong on the bridge/
    Videos/          1 - Heist goes wrong on the bridge.mp4
    Thumbnails/      1 - Heist goes wrong on the bridge.jpg
    Captions/        1 - Heist goes wrong on the bridge.srt
    Voice-overs/     1 - Heist goes wrong on the bridge.mp3
                     1 - Heist goes wrong on the bridge (script).txt
    Upload details/  1 - Heist goes wrong on the bridge.txt
    About this folder.txt
```

- **Captions** are also burned into the video; the `.srt` copy can be uploaded in YouTube Studio (Subtitles > Upload file) or edited in any text editor.
- **Upload details** hold the title, description, hashtags and tags, ready to copy.
- `outputs/` keeps the working files (downloaded source video, AI answers, `render_manifest.json`). The manifest points at the files in `My Clips/`, so the YouTube and Facebook uploaders keep working.
- Use `--no-library` to leave everything in `outputs/` as before, or `--library-dir PATH` to put `My Clips` somewhere else.

## 🎵 Font Styles

| Style | Main Font | Emphasis Font | Best For |
|---|---|---|---|
| `HORMOZI` | Montserrat | Anton | Business / motivational |
| `STORYTELLER` | Inter | Lora | Narrative / storytelling |
| `CINEMATIC` | Roboto | Bebas Neue | Film / dramatic |
| `DEFAULT` | Montserrat Black | Montserrat Medium | General purpose |

## 📺 Auto-Upload to YouTube

The project now includes a standalone YouTube auto-uploader with scheduling support!

1. Place your configured `youtube_token.json` file inside the `.credentials/` directory.
2. After the rendering process finishes, the script will automatically read from the generated `outputs/` directory (e.g., `outputs/render_manifest.json` and the final videos). Simply run the uploader:
   ```bash
   # Basic run (uses default 8-hour interval and auto timezone)
   python run_upload.py

   # Or run with custom arguments (example):
   python run_upload.py --interval-hours 12 --tz-name "Asia/Jakarta"
   ```
3. To run a test with only the first video, use `python run_upload.py --test-mode`. Run `python run_upload.py --help` to see all scheduling and timezone options.

## 📘 Auto-Upload to Facebook Pages (Reels)

The project also includes a standalone Facebook Pages Reels uploader with native scheduling support via the Meta Graph API!

**Prerequisites:**
- A Facebook Page Access Token (long-lived) with `pages_manage_posts` and `pages_read_engagement` permissions.
- Set `META_PAGE_ID`, `META_PAGE_ACCESS_TOKEN`, and `META_GRAPH_VERSION` in your `.env` file.

**How it works:**
1. Validates your Page Access Token against the Graph API.
2. Reads existing scheduled posts to determine the next available time slot.
3. Uploads each clip as a Reel: create session → upload binary → poll processing → publish/schedule.
4. First clip publishes immediately if no queue exists; subsequent clips are scheduled at 5-hour intervals (configurable).
5. If any step fails, the batch **stops immediately** (no fallback to instant publish).

```bash
# Basic run (reads .env for META_PAGE_ID & META_PAGE_ACCESS_TOKEN)
python run_fb_upload.py

# Test mode — only upload the first clip
python run_fb_upload.py --test-mode

# Custom interval (3 hours between videos)
python run_fb_upload.py --interval-hours 3

# See all options
python run_fb_upload.py --help
```

| Argument | Default | Description |
|---|---|---|
| `--manifest-file` | `outputs/render_manifest.json` | Input manifest from clipping pipeline |
| `--result-file` | `outputs/fb_upload_results.json` | Output JSON trace file |
| `--updated-manifest` | `outputs/render_manifest_fb_uploaded.json` | Updated manifest with upload status |
| `--tz-name` | `Asia/Makassar` | Timezone for scheduling (IANA format) |
| `--interval-hours` | `5` | Gap between scheduled uploads (hours) |
| `--test-mode` | `false` | Upload only the first video |

## 🧹 Disk Cleanup

Since the pipeline downloads full source videos and creates intermediate files (wav, chunks, transcripts), the `outputs/` and `uploads/` directories can grow very large over time. 

We provide a simple bash script to safely clean up all temporary files while preserving your final generated clips and job history (`jobs.json`):

```bash
bash cleanup.sh
```

## ❤️ Support & Contributing

Feel free for contributing, support, fork, likes, etc. Any feedback is greatly appreciated to keep this open-source project growing!

- **Saweria:** [https://saweria.co/NaufalRizqullah17](https://saweria.co/NaufalRizqullah17)
- **Ko-fi:** [https://ko-fi.com/naufalrizqullah](https://ko-fi.com/naufalrizqullah)

## 📄 License

Open source. Feel free to use, modify, and distribute.
