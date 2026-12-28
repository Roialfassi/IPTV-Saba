# IPTV-Saba — Code Review & Improvement Roadmap

*Reviewed: 2026-07-19 (full source tree: controller, data layer, services, views, models, utils, build/CI config)*

## Overall Verdict

A well-above-average hobby codebase. The streaming M3U parser with incremental decoding and ETag/304 caching (`src/data/data_loader.py`) is genuinely well done, the Windows VLC teardown rules are centralized in `src/utils/vlc_helpers.py`, and the managers (profiles, downloads, schedules) are consistently lock-protected with atomic writes and rollback.

The weak spots are at the edges: the view layer sometimes bypasses the careful core, there's a fair amount of dead code, and a few real bugs.

---

## 1. Bugs to Fix First (small effort, real impact)

> **Status: all items in this section were fixed on 2026-07-19.**

### 1.1 "Exit Easy Mode" quits the entire app
`exit_easy_mode_signal` is never connected in `iptv_app.py` (`open_easy_mode_screen`, `src/iptv_app.py:119`). The login screen is hidden, so closing the Easy Mode window closes the last visible window and Qt quits. For the elderly-user flow this is the worst possible failure — they can't get back without relaunching.

### 1.2 The Stop button violates the app's own Windows crash rule
`stop_channel` calls `self.player.stop()` on the raw VLC player (`src/view/choose_channel_screen.py:931`). Everywhere else the code carefully avoids `stop()` on Windows via `SharedPlayerManager.stop()`, which also keeps the state machine and `playback_stopped` signal in sync.

**Fix (one line):** `self.shared_player.stop()`

### 1.3 QTimers are created on VLC's callback threads
`_on_playing` and `_on_opening` in `shared_player_manager.py` run on libVLC's internal thread, and they call `QTimer.singleShot(...)` and `_start_connection_timer()` directly (`src/services/shared_player_manager.py:244-262, 313-317`). Qt timers created outside a Qt thread can silently never fire or crash — this likely explains any flaky connection-timeout/retry behavior.

**Fix:** have VLC callbacks only emit signals (queued connections are thread-safe) and let main-thread slots manage the timers.

### 1.4 Recording breaks if the path contains spaces
The sout string `f":sout=#duplicate{{dst=file{{dst={filepath}}}}}"` (`src/services/download_record_manager.py:546`) isn't quoted, and `downloads_dir` derives from `os.getcwd()` — a user with a space in their path gets silent recording failures.

**Fix:** use `dst='{filepath}'`. Related: raw TS bytes are written into a `.mp4`-named file; `.ts` would be honest and always playable.

### 1.5 `Controller.add_to_history` crashes on missing channels
It reassigns `channel = self.find_channel_by_name(channel.name)` and then logs `channel.name` in the not-found branch where `channel` is now `None` (`src/controller/controller.py:252-254`) → `AttributeError`.

### 1.6 `.gitignore` contains unresolved merge conflict markers
`<<<<<<< Updated upstream` / `=======` / `>>>>>>> Stashed changes` — those literal lines are being parsed as ignore patterns right now.

### 1.7 `attach_player_to_window` calls a method that doesn't exist
`shared_player.attach_to_frame` vs the actual `_attach_to_frame` (`src/view/choose_channel_screen.py:1358`). The try/except swallows it silently, so it's either dead or broken.

---

## 2. Quick Wins (an hour or less each)

- **Prune `requirements.txt`.** `aiohttp`, `fuzzywuzzy`, `python-Levenshtein`, `rich`, `PyYAML`, `Pygments`, `markdown-it-py` are imported nowhere in `src/`. Directly shrinks the PyInstaller exe and CI build time.
- **Delete dead code:**
  - `src/data/recorder.py` and `src/data/downloader.py` — never imported
  - `Controller.data_loaded` is never emitted → `on_data_loaded` / `populate_group_list` / `groups_dict` in the channel screen are dead
  - `Controller.channels_updated` has no listeners
  - `_get_channel_badge` is unused
  - `src/models/` is an empty stray directory next to `src/model/`
- **Make `ConfigManager` writes atomic.** It's the only store that writes directly instead of `.tmp` + `os.replace()` like ProfileManager/ScheduleManager — a crash mid-write corrupts `config.json` and kills auto-login.
- **Move the HLS variant fetch off the main thread.** `_fetch_quality_variants` does a blocking `requests.get` (up to 10s timeout) right after playback starts — the docstring itself admits this (`src/services/shared_player_manager.py:948`). A one-off `QThread`/worker fixes a real UI freeze.
- **Unify the Profile history logic.** `add_to_history` hard-caps at 10 while `add_history` caps at `max_history_items = 50`, and there are duplicate pairs (`add_favorite`/`add_to_favorites`, `remove_favorite`/`remove_from_favorites`) with only one set actually used. Pick one API, delete the other.
- **Use toasts for stream errors.** The non-modal `Toast` exists, but stream error / timeout / retry-exhausted still pop modal `QMessageBox.warning`s that interrupt channel surfing — the most common failure in IPTV.

---

## 3. Medium Wins (a day or two each)

### 3.1 Move runtime data out of `os.getcwd()` ⭐ highest-value single change
Everything (`profiles.json`, config, cache, downloads) lives under `{cwd}/IPTV-Saba` (`src/controller/controller.py:26`). Launch the exe from a shortcut with a different "Start in" directory, or from a different folder, and all profiles "vanish" — and running from `Program Files` will fail on write permissions.

**Fix:** use `%LOCALAPPDATA%\IPTV-Saba` (or `platformdirs`) with a one-time migration of the old folder. It would also stop the app from littering `IPTV-Saba/` folders into the repo (there are copies in root, `src/`, and `src/view/`).

### 3.2 Show channel logos
`tvg_logo` is parsed and cached for every channel and never displayed anywhere. Async loading via `QNetworkAccessManager` with a small disk cache, shown in the channel list and next to "Now Playing", would transform how the app looks for near-zero architectural cost.

### 3.3 Wire up the orphaned preferences
`preferred_audio_language`, `subtitles_enabled`, `preferred_subtitle_language`, `preferred_quality` exist in `ConfigManager` but are read nowhere. Auto-selecting the preferred audio track when `audio_tracks_available` fires, plus a minimal Settings dialog, turns dead config into a feature. For the Easy Mode audience, remembering these matters a lot.

### 3.4 Persist `StreamHealthTracker`
It's in-memory only, so the "this channel is unreliable" knowledge resets every launch. It already has a serializable shape — dump it to JSON alongside the other stores, and Easy Mode could auto-skip known-dead favorites.

### 3.5 Global channel search
The search bar only filters the currently selected group; `Controller.search_channels` (all-groups search) exists and is unused. Searching everything is what users expect, especially with 10k+ channel playlists.

### 3.6 Fix name-collision fragility
`_channel_index` keys by lowercase name only, so two channels named "CNN" in different groups collide and favorites silently rebind to whichever parsed last. Key by `tvg_id` when present, or `(group, name)`.

### 3.7 Real tests + CI gate
Two ad-hoc root scripts exist today; the parser, profile manager, and schedule-conflict logic are all pure-Python and very testable. A pytest suite running in the release workflow before PyInstaller would catch most of the bugs above class-wide. Add `ruff` while you're there — it would have flagged the dead code and the `None.name` bug.

---

## 4. Massive (but viable) Wins

### 4.1 EPG support
The biggest functional gap versus every comparable IPTV app. `tvg_id` is already stored per channel, and M3U headers carry a `url-tvg` XMLTV link.
- **Phase 1:** parse XMLTV in the background; show now/next in the channel list and now-playing bar.
- **Phase 2:** schedule recordings by clicking a programme instead of typing times into `ScheduleRecordingDialog` — the whole scheduling stack already exists and just needs this better front door.

### 4.2 Xtream Codes API support
Most commercial IPTV providers hand out Xtream credentials (server/user/pass), not M3U URLs. The API gives categorized live/VOD/series lists as JSON (no giant M3U download), plus EPG for free. It slots in cleanly as a second loader behind the existing `DataLoader` interface and roughly doubles the audience the app can serve.

### 4.3 Model/view channel list
`MAX_DISPLAY_CHANNELS = 200` hides most of a big group behind "use search to filter". Replacing `QListWidget` with `QListView` + `QAbstractListModel` gives unlimited virtualized lists, cheap logo delegates, and instant filtering — and it's the prerequisite for a VOD poster grid.

### 4.4 Consider libmpv as the embedded player
A large fraction of this codebase's complexity is VLC-on-Windows crash avoidance (the no-`stop()` dance, detach ordering, the entire state machine around window switching). `mpv` with `libmpv`/`python-mpv` embeds via a single window-id property and handles window reparenting without stop/restart (the fullscreen transition currently restarts the stream and loses live position). Big change, but it can be built behind the existing `SharedPlayerManager` API and A/B'd.

### 4.5 Hebrew/RTL localization + Easy Mode polish
Given the name ("Saba") and the elderly-user mode: proper RTL layout, Hebrew strings via Qt's translation system, and Easy Mode resilience (auto-retry/skip on dead streams instead of a silent black screen — it currently has no error handling at all). Probably the highest-impact work for the actual target user.

### 4.6 Auto-update
CI already builds and releases the exe; add a startup check against the GitHub releases API with a "new version available" prompt. Cheap to build, and it's what keeps the fixes above actually reaching the person using the app.

---

## Suggested Order of Attack

| Priority | Items | Effort |
|----------|-------|--------|
| Now | Bug fixes 1.1–1.7 | ~half a day total |
| This week | Quick wins (§2), data dir move (§3.1) | 1–2 days |
| Next | Logos, preferences, health persistence, tests (§3.2–3.7) | ~a week |
| Roadmap | EPG → Xtream → model/view list → localization (§4) | per-feature |
