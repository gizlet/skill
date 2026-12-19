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
| `fs.external` | Manage files on the TF2 card and USB drives: list, stat, make folders, copy, move, delete |
| `saves.manage` | Back up any app's saves in the current profile as a zip in `/home`, restore one, clear them |
| `packages.manage` | See storage use, install a `.gzl` from `/home` or the TF2 card, uninstall apps |

Rules:

- Only `kind = "app"` declares them, each once. The Store fails a release whose `manifest.json` lists a different set, and Gizlet OS refuses a package that names an unknown permission or one twice. `scripts/check-project.py` checks both.
- Declare only what the app uses: the person sees the list on its Store page before installing, and turns each on in the app's details.
- Installing grants nothing. Choosing an app as the home launcher turns on what it declares except `fs.external`, `saves.manage` and `packages.manage`. A permission a new version adds starts off.
- Kids mode never gives `fs.external`, `saves.manage` or `packages.manage`, and keeps media and download controls; its launcher opens only the apps the parent allowed and only `home`, `profiles` and `power`.
- Restoring and clearing saves, installing and uninstalling wait for the person to confirm on screen, with a key sequence drawn for each request. A wrong answer locks the app out of them until the next boot.
- Gizlet OS releases from before permissions ignore the field: there the app gets nothing, so say in the README which version it needs.

Give a launcher `subcategories = ["launcher"]` and declare `apps.read` and `apps.launch`. Only an app with at least one of them is offered as a home launcher, and gizlet.io refuses a release with the `launcher` subcategory and neither. The subcategory puts it on the Launchers shelf, beside apps and services rather than under them: the **Launchers** category in Explore and the **Launchers** card in the handheld's Store and My Pocket, not the Native platform. An app that only reads or starts other apps (a game collection, say) leaves the subcategory out.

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
| `apps.launch`, `apps.resume` | `apps.launch` | `id`, `args` (up to 64 strings); `id` of the app playing in the background |
| `status.get`, `downloads.list` | `status.read` | |
| `system.open` | `system.open` | `target`: `home`, `services`, `service_detail/ID`, `app_detail/ID`, `now_playing`, `profiles`, `power`, `store`, `store/search`, `store/updates`, `store/detail/KEY`, `settings`, `settings/CATEGORY` |
| `device.set_volume`, `device.set_muted`, `device.set_brightness` | `device.control` | `percent` (brightness 5–100); `muted` |
| `media.command`, `media.set_volume` | `device.control` | `id`, `command` (`play`, `pause`, `next`, `previous`, `stop`, `seek` or `skipto` with `arg`); `id`, `percent` |
| `downloads.cancel`, `power.sleep` | `device.control` | `id` of the gizlet |
| `fs.external.volumes`, `.ls`, `.stat`, `.mkdir`, `.copy`, `.move`, `.rm` | `fs.external` | `volume` (such as `tf2`) and paths relative to it; `overwrite`, `recursive` |
| `saves.list`, `.export`, `.import`, `.clear` | `saves.manage` | `app_id`; `dest_in_home`, `src_in_home` (a zip under `/home`) |
| `packages.storage`, `.install_local`, `.uninstall` | `packages.manage` | `source` (`home`, or `external` with `volume`) and `path`; `id` |

Events: `status.changed`, `downloads.changed` and `now_playing.changed` with `status.read`; and `session.handoff`, with the `next` program and `grace_ms`, when the screen is about to go to another program.

Programs that do not speak the socket can run `gizlet host COMMAND --json`, with the same permissions: `gizlet host` alone lists the commands. It exits with status 77 when refused.

## Handing the screen over

A launcher never runs a game itself. Gizlet OS runs one program at a time with the whole device, so a game gets all the memory, the display and the sound card:

1. Ask for it: `apps.launch`, `apps.resume` or `system.open`. The answer says `exit_to_run`, `exit_to_resume` or `exit_to_system`.
2. Save what matters and quit at once. Close the window, which releases the display.
3. When the game ends or goes to the background, Gizlet OS starts the launcher again, and `hello` carries `return_context`: put the focus back on its `app_id`.

A page opened with `system.open` gives the screen back once the person leaves it, and at once when it has nothing to show: `app_detail` of an app no longer installed, `now_playing` while nothing plays.

When someone else asks for an app while the launcher is on screen (`gizlet start`, Remote Connection, the FN menu's **Open**), the launcher hears `session.handoff` and is ended `grace_ms` (1.5 s) later if it has not quit.

Quitting the launcher from the FN menu, `system.open("home")`, or exiting with status 0 on its own leaves the system home on screen until the person goes back from its dock. A launcher that exits with a non-zero status is started again a second later, for as long as it fails: nothing is counted. The way out is the person's: holding SELECT for a second as the launcher is about to start (as the handheld starts, after it failed, or back from an app it opened) keeps the system home instead. So exit with a non-zero status only on a real failure.

Updates happen in the built-in Launcher, never in place: the package manager does not replace a package while it runs. To offer the launcher's own update, `system.open("store/updates")`.

## Sound and the Store

- **Music on the home screen.** Connect to `/run/gizlet/app.sock`, as every app may, and lower or stop the launcher's music while the system UI says `other-audio on`: something the person sent to the background is playing. rayui apps have `rayui::media::other_audio_playing()`. See [background audio](background-audio.md).
- **Browsing the Store** needs no permission. `gizlet network site` prints the origin the device uses (gizlet.io, or the official mirror its region picked); its public API lists and searches gizlets as in the [Store API](https://github.com/gizlet/gizlet#api). Install with `system.open("store/detail/KEY")`, or `gizlet store install LINK`, which asks the person on screen first.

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
