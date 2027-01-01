# Custom launchers

An app can be a profile's home screen on Gizlet OS, in place of the built-in one: a launcher of its own design that lists the apps, shows the device's status and opens games and system pages. Any app can also ask for part of that, such as a file manager for the TF2 card or a save backup tool. Each ability is a **permission** the app declares and the person turns on, profile by profile; the app asks for it over a socket of its own. The built-in Launcher stays underneath for updates, settings and recovery.

The [launcher sample](../assets/launcher-sample/) is a complete minimal launcher in Rust and raylib. The system side is described in Gizlet OS's [Custom launchers](https://github.com/gizlet/os/blob/main/launcher/README.md#custom-launchers).

## Permissions

Declare what the app uses in `gizlet.toml`, and copy the same list into every package's `manifest.json`:

```toml
kind = "app"
category = "app"
subcategories = ["launcher"]
permissions = ["apps.read", "apps.launch", "status.read", "system.open"]
```

| Permission | Lets the app |
| --- | --- |
| `apps.read` | List the installed apps, with their names, colours, icon files, last play and pending updates; hear how the last app it started ended |
| `apps.launch` | Hand the screen to another installed app, or bring back the one playing in the background |
| `status.read` | Read the battery, network, Bluetooth, volume, brightness, what plays and the Store's downloads, and hear when they change |
| `system.open` | Open a page of the built-in Launcher: its home, Settings or one of its categories, the Store, profiles, power |
| `device.control` | Set the volume, mute and brightness, control what plays and its volume, cancel a download, put the device to sleep |
| `fs.external` | Manage files in the profile home (`/home`), on TF1 (`/media/tf1`, except protected `apps/` and `shared/`), on TF2, and copy from read-only USB drives: list, stat, make folders, copy, move (same- or cross-volume), delete |
| `saves.manage` | Back up any app's saves in the current profile as a zip in `/home`, restore one, clear them |
| `packages.manage` | See storage use, install a `.gzl` from `/home` or the TF2 card, uninstall apps |
| `assets.scan` | Inspect mounted storage volumes and their L1 file index status, refresh a volume's L1 index on demand, and run stateless in-memory rule matching against L1 using a read-only rules file inside the app directory (up to 2 MiB; zero writes to L2/L3) |
| `store.install` | Queue one or more Store packages (and their required runtimes) sequentially via `store_jobs` after a single on-screen confirmation dialog |

Rules:

- Only `kind = "app"` declares them, each once. The Store fails a release whose `manifest.json` lists a different set, and Gizlet OS refuses a package that names an unknown permission or one twice. `scripts/check-project.py` checks both.
- Declare only what the app uses: the person sees the list on its Store page before installing, and turns each on in the app's details.
- Installing grants nothing. Choosing an app as the home launcher turns on what it declares except `fs.external`, `saves.manage`, `packages.manage`, `assets.scan` and `store.install`. A permission a new version adds starts off.
- Kids mode never gives `fs.external`, `saves.manage`, `packages.manage`, `assets.scan` or `store.install`, and keeps media and download controls; its launcher opens only the apps the parent allowed and only `home`, `profiles` and `power`.
- Restoring and clearing saves, installing (`packages.install_local` and `store.install`) and uninstalling wait for the person to confirm on screen, with a key sequence drawn for each request. For `store.install`, both single and batch installs show one confirmation dialog (with the count, total download size and required runtimes) and then queue sequentially in `store_jobs`. A wrong answer locks the app out of them until the next boot.
- Gizlet OS releases from before permissions ignore the field: there the app gets nothing, so say in the README which version it needs.

Give a launcher `subcategories = ["launcher"]` and declare `apps.read` and `apps.launch`. Only an app with at least one of them is offered as a home launcher, and gizlet.io refuses a release with the `launcher` subcategory and neither. The subcategory puts it on the Launchers shelf, beside apps and services rather than under them: the **Launchers** category in Explore and the **Launchers** card in the handheld's Store and My Pocket, not the Native platform. An app that only reads or starts other apps (a game collection, say) leaves the subcategory out.

### Store installers

A handheld Store installer scans local storage for user-supplied game data (ports or ROMs) and installs the matching Gizlet Store game shells on Gizlet OS. Give it `kind = "app"`, `category = "app"`, `subcategories = ["installer"]`, and `platform = "native"`, alongside the permissions it uses:

```toml
kind = "app"
category = "app"
subcategories = ["installer"]
platform = "native"
permissions = ["apps.read", "apps.launch", "assets.scan", "store.install"]
```

- **Handheld Store shelf:** `subcategories = ["installer"]` places the app on the handheld Store's dedicated **Installers** shelf (and All), rather than Apps or Native. It is hidden from Web Explore's default listing (direct links and explicit `category=installer` queries still work) and from My Pocket's platform cards, and it ships only a Gizlet OS package (`aarch64-unknown-linux-gnu`; no web package warning from `check-project.py`).
- **Stateless L1 scanning (`assets.scan`):** bundle a read-only rules JSON (for example `rules/asset-rules.json`, schema 1, at most 2 MiB) inside the app directory and pass its relative `rules_path` to `assets.scan`. Gizlet OS evaluates it strictly in memory against the L1 `VolumeFileIndex` and returns redacted relative display paths and volume labels — never host mount prefixes. It performs zero writes to L2 (`asset-rules.json` / `asset-index.json`) or L3 (`asset-bindings.json`), so uninstalling an installer leaves zero system state behind.
- **Confirmed Store installs (`store.install`):** pass one or more Store source keys in `repos` (and optional `channel`) to `store.install`. After one on-screen confirmation dialog, Gizlet OS queues them sequentially in `store_jobs` (pulling any required runtimes automatically; progress and cancellation use `downloads.list` and `downloads.cancel`). When each app finishes installing, Gizlet OS runs a single-app match against L1 into L3 `asset-bindings.json` so the installed game is ready to launch immediately. Direct `kind = "runtime"` installs, invalid repo keys, and kids-mode requests are refused.

## The host proxy

When the app runs with a permission, or as a launcher, `GIZLET_HOST_SOCK` names a Unix socket of its own (only its user can connect). It speaks JSON lines of at most 256 KiB:

```json
{"type":"hello","version":1,"mode":"launcher","kids_mode":false,"capabilities":["apps.read","apps.launch","status.read","system.open"],"profile":{"id":"default","name":"Idy","language":"zh-CN","theme":"dark","swap_ab":false,"clock_24h":true,"battery_percent":true,"ui_sounds":true},"return_context":{"reason":"app_exit","app_id":"io.gizlet.overeaten","duration_secs":1420,"exit_code":0,"backgrounded":false}}
{"id":1,"method":"apps.list","params":{}}
{"id":1,"ok":true,"result":{"apps":[{"id":"io.gizlet.overeaten","kind":"app","name":"Overeaten","localized_name":"吃吃吃","icon_path":"/media/tf1/apps/io.gizlet.overeaten/icon.png","color":"#c8553d","installed_at":1797300000,"last_played_at":1797408720,"has_update":false,"running":false}]}}
{"id":2,"method":"apps.launch","params":{"id":"io.gizlet.overeaten"}}
{"id":2,"ok":true,"result":{"handoff":"exit_to_run"}}
{"type":"event","event":"status.changed","data":{"battery":{"percent":82,"charging":false},"network":{"online":true,"kind":"wifi","signal":71},"audio":{"volume":45,"muted":false,"output":"speaker"},"brightness":60}}
```

`mode` is `launcher`, `preview` (the person is trying it out from the built-in Launcher: it gets only `apps.read` and `status.read`) or `app`. `capabilities` is what it may do now. A refused or failed request has `"ok":false` and an `error` with a `code`: `permission_denied`, `kids_mode_blocked`, `invalid_params`, `not_found`, `user_cancelled`, `busy`, `space_exhausted`, `too_large`, `io_error` or `internal`. `permission_denied` names the `permission` it needs; without one, the app answered a confirmation with a wrong sequence and may not ask for another until the next boot. `user_cancelled` is B or Home on the confirmation. Params are an object; a key a method does not take is refused. In the status, `network.kind` is `wifi`, `ethernet`, `cellular`, `other`, or `usb` when the only internet comes over the cable from a computer, and `usb_sharing` says the computer gives the handheld its internet over that cable (through Gizlet Desktop, or its own DHCP).

| Method | Permission | Params |
| --- | --- | --- |
| `hello` | — | |
| `apps.list`, `apps.get` | `apps.read` | `include_services`, `include_self`; `id` |
| `apps.launch`, `apps.resume` | `apps.launch` | `id`, `args` (up to 64 strings), optional `return` (default `true`: push the caller onto the return stack; `Mode::App` may pass `false` to replace its layer without pushing); `id` of the app playing in the background |
| `status.get`, `downloads.list` | `status.read` | |
| `system.open` | `system.open` | `target`: `home`, `services`, `service_detail/ID`, `app_detail/ID`, `now_playing`, `profiles`, `power`, `store`, `store/search`, `store/updates`, `store/detail/KEY`, `settings`, `settings/CATEGORY`; optional `return` (same as `apps.launch`; `home` always clears the stack) |
| `device.set_volume`, `device.set_muted`, `device.set_brightness` | `device.control` | `percent` (brightness 5–100); `muted` |
| `media.command`, `media.set_volume` | `device.control` | `id`, `command` (`play`, `pause`, `next`, `previous`, `stop`, `seek` or `skipto` with `arg`); `id`, `percent` |
| `downloads.cancel`, `power.sleep` | `device.control` | `id` of the gizlet |
| `fs.external.volumes`, `.ls`, `.stat`, `.mkdir`, `.copy`, `.move`, `.rm` | `fs.external` | `volumes` returns space info and `read_only`; `.ls`/`.stat`/`.mkdir`/`.rm` take `volume` and relative `path` (`recursive` for `.rm`); `.copy`/`.move` take `volume` (source), optional `to_volume` (destination, defaults to `volume`; CLI `--to-volume VOLUME`), `from`, `to`, `overwrite` (supports cross-volume copy/move across `home`/`tf1`/`tf2` and copying out of read-only USB drives) |
| `saves.list`, `.export`, `.import`, `.clear` | `saves.manage` | `app_id`; `dest_in_home`, `src_in_home` (a zip under `/home`) |
| `packages.storage`, `.install_local`, `.uninstall` | `packages.manage` | `source` (`home`, or `external` with `volume`) and `path`; `id` |
| `assets.volumes`, `assets.refresh_index`, `assets.scan` | `assets.scan` | `assets.volumes`: `{}`; `assets.refresh_index`: `volume`, `mode` (`"fast"` \| `"deep"`); `assets.scan`: `rules_path` (relative path inside app dir; rejects absolute paths, `..`, escaping symlinks, and files > 2 MiB), optional `volume` (omit to scan all indexed volumes), `mode` (`"fast"` \| `"deep"`). Stateless L1 match in memory; zero writes to L2/L3 |
| `store.install` | `store.install` | `repos` (Store source keys such as `gizlet.io/owner/slug` or `github.com/owner/repo`), optional `channel` (`"stable"` \| `"dev"`). One confirmation dialog, queued sequentially in `store_jobs`; kids-mode blocked |

Events: `status.changed`, `downloads.changed` and `now_playing.changed` with `status.read`; and `session.handoff`, with the `next` program and `grace_ms`, when the screen is about to go to another program.

Programs that do not speak the socket can run `gizlet host COMMAND --json`, with the same permissions: `gizlet host` alone lists the commands. It exits with status 77 when refused.

## Handing the screen over

A launcher never runs a game itself. Gizlet OS runs one program at a time with the whole device, so a game gets all the memory, the display and the sound card:

1. Ask for it: `apps.launch`, `apps.resume` or `system.open`. The answer says `exit_to_run`, `exit_to_resume` or `exit_to_system`.
2. Save what matters and quit at once. Close the window, which releases the display.
3. When the game ends or goes to the background, Gizlet OS starts the caller again, and `hello` carries `return_context` (for launchers and for `Mode::App` callers granted `apps.read` or `apps.launch`): put the focus back on its `app_id`.

Ordinary apps (`mode: "app"`, such as file managers, game lobbies or installers) can use the same handoff methods: by default (`"return": true`), Gizlet OS pushes the calling app (with its launch arguments) onto the session return stack so quitting the child app returns to the caller. Pass `"return": false` (or `gizlet host launch ID --no-return`) to replace the current app layer without pushing it; launchers cannot pass `"return": false` and use `system.open("home")` to leave home. While an ordinary app is on the return stack, the FN menu's **Quit** exits only the top layer (returning to the caller) and **Return to Home** clears every app layer back to the profile's home screen. Cycles collapse automatically, the app stack is capped at 8 frames (never evicting a custom launcher), rapid bounce loops (`≤ 2 s` for 6 consecutive hops) auto-unwind home, and holding SELECT for a second unwinds straight to home.

A page opened with `system.open` gives the screen back once the person leaves it, and at once when it has nothing to show: `app_detail` of an app no longer installed, `now_playing` while nothing plays.

When someone else asks for an app while the launcher is on screen (`gizlet start`, Remote Connection, the FN menu's **Open**), the launcher hears `session.handoff` and is ended `grace_ms` (1.5 s) later if it has not quit.

Quitting the launcher from the FN menu, `system.open("home")`, or exiting with status 0 on its own leaves the system home on screen until the person goes back from its dock. A launcher that exits with a non-zero status is started again a second later, for as long as it fails: nothing is counted. The way out is the person's: holding SELECT for a second as the launcher is about to start (as the handheld starts, after it failed, or back from an app it opened) keeps the system home instead. So exit with a non-zero status only on a real failure.

Updates happen in the built-in Launcher, never in place: the package manager does not replace a package while it runs. To offer the launcher's own update, `system.open("store/updates")`.

## Sound and the Store

- **Music on the home screen.** Connect to `/run/gizlet/app.sock`, as every app may, and lower or stop the launcher's music while the system UI says `other-audio on`: something the person sent to the background is playing. rayui apps have `rayui::media::other_audio_playing()`. See [background audio](background-audio.md).
- **Browsing the Store** needs no permission. `gizlet network site` prints the origin the device uses (gizlet.io, or the official mirror its region picked); its public API lists and searches gizlets as in the [Store API](https://github.com/gizlet/gizlet#api). Install with `system.open("store/detail/KEY")`, `gizlet store install LINK`, or (for apps granted `store.install`, such as Store installers) `store.install`, each of which asks the person on screen first.

## Testing

On a computer, `gizlet host mock --socket PATH` serves the protocol with made-up apps, status and downloads, and prints what each request would do on a handheld. Build `gizlet` from [gizlet/os](https://github.com/gizlet/os) (`cargo build --release --bin gizlet-cli` in `launcher/`), then run the app with `GIZLET_HOST_SOCK=PATH`:

| Option | Serves |
| --- | --- |
| `--mode launcher\|preview\|app` | How the app runs (default `launcher`) |
| `--grant all\|LIST` | What the profile granted, such as `apps.read,apps.launch` (default `all`) |
| `--kids` | Kids mode |
| `--decline` | A person who cancels every confirmation |
| `--lock-out` | An app that answered a confirmation wrongly: every one is refused with `permission_denied` |
| `--apps FILE` | Your own list of apps, as `apps.list` returns them |
| `--volume DIR`, `--home DIR` | A folder standing in for the TF2 card, and for `/home` |

On the handheld, set it as the home launcher from its details and check, as the sample's README lists: it starts at boot with nothing flashing first, a game gets the whole screen and comes back to the launcher with the focus on it, FN → Quit leaves the system home, background music comes back to it, a crash restarts it a second later, and holding SELECT as it starts keeps the system home.
