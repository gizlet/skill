# Polish the Store listing

The listing is the first thing players see, on screens from the handheld's 640×480 to a large desktop window. Make every app's listing complete and good-looking before its first release, and keep it current with each release. The Store reads `gizlet.toml` and its files at the release tag, so listing changes reach the dev channel with the next development release, after the next merge to `main`, and the stable channel with the next stable release.

## Where each field appears

| Field | Shown |
| --- | --- |
| `cover` | The large cards on the Store home page and in the desktop Launchers' Discover, and the top of the gizlet page. Without a cover these places show the icon on a plain `color` background, which looks unfinished on a large screen. |
| `icon` | Small cards, lists, the Library, and the cartridge's label window on web and desktop. An opaque icon gets rounded corners; transparent margins are kept as drawn. |
| `screenshots` | The gizlet page and the desktop Launchers. |
| `[device]` | Prebuilt exact-size handheld PNGs (`[device].icon` 128×128, `[device].cover` 640×360, `[device].screenshots` 640×480) served directly to Gizlet OS with no server-side image resizing. Required 1:1 whenever top-level `icon`, `cover`, or `screenshots` are set. Generate them with [prepare-art.py](../scripts/prepare-art.py). |
| `name`, `description` | Every card and the gizlet page. Cards cut descriptions to one or two lines. |
| `kind`, `category`, `subcategories`, `platform` | The main group, matching subgroups in Explore, and (for any `kind = "app"`, both games and apps) platform filters on the Gizlet OS Launcher's Games and Apps views and Web/desktop Stores (`native`, `port`, `portmaster` [legacy], `nes`, `snes`, `gb`, `gba`, `pce`, `wswan`, `psp`, `dc`, `naomi`, `atomiswave`). |
| `color`, `pattern` | The cartridge shell, the gizlet page's header, and the background behind missing art. See [Store card art](design.md#store-card-art). |
| `about` | The long description on the gizlet page. |
| `controls` | The gizlet page and the handheld Store's detail view. |
| `background` | A **Background audio** badge on the gizlet page, for an app that keeps playing after the player goes home. See [Background audio](background-audio.md). |
| `permissions` | A **Permissions** card on the gizlet page, listing what the app may ask of Gizlet OS once a profile grants it, before anyone installs it. A home screen also takes the `launcher` subcategory; a handheld Store installer takes the `installer` subcategory. See [Custom launchers](custom-launchers.md). |

## Classification

When creating or updating Store metadata, classify the project from its README and its actual gameplay or features. Honor the owner's explicit choices when they are valid for the project. Set `kind = "app"` for a foreground program and use `category = "game"` for games or `category = "app"` for apps and tools. Any foreground program (`kind = "app"`, both `category = "game"` and `category = "app"`) may declare `platform` (`native` default for self-contained apps/games, `port` for ports whose data is supplied separately via `[[assets]]`, legacy `portmaster` for existing `runtime-pm` packages only, `nes`, `snes`, `gb`, `gba`, `pce`, `wswan`, `psp`, `dc`, `naomi`, or `atomiswave`; see [porting guide](porting.md)) and copy it into `manifest.json` under Schema 3 (or Schema 4/5 with `[[assets]]`). For a background program, set `kind = "service"`, omit `category` and `platform`, and give each package a `settings` program, as [Services](development.md#services) describes. For a shared runner or engine layer, set `kind = "runtime"`, omit `category`, `subcategories`, and `platform`, and follow the [shared runtimes guide](runtimes.md); runtimes are always hidden from public Store discovery.

Set `subcategories` to the distinct, relevant IDs from the matching `game`, `app`, or `service` group. Use the exact lowercase IDs and write `subcategories = []` if the main group is the only accurate classification. The [complete subcategory catalog](subcategories.toml) pairs each ID with its Explore label.

For a learning app, use `category = "app"` and include `"learning"` in `subcategories`. When updating an older listing, convert its `learning` category or `education` subcategory to this form.

For a handheld Store installer, use `kind = "app"`, `category = "app"`, `platform = "native"`, and `subcategories = ["installer"]` (typically paired with `permissions = ["apps.read", "apps.launch", "assets.scan", "store.install"]`). The `installer` subcategory puts the app on the handheld Store's **Installers** shelf and keeps it out of Web Explore's default listing (see [Store installers](custom-launchers.md#store-installers)).

Use `subcategories` for newly authored metadata. When updating a project that uses legacy `tags`, review the old tags alongside the app's current features, select the matching canonical IDs, then remove the deprecated field. For example, use `puzzle` for a puzzle game previously tagged `logic`.

```toml
kind = "app"
category = "game"
subcategories = ["emulator"]
```

## Required for every app

The [project check](../scripts/check-project.py) reports a missing item as an error. A `service` has no screen, so it needs no cover, screenshots, controls, or about pages. A `runtime` is hidden from Store discovery, so it needs no icon, cover, screenshots, controls, or about pages. Never publish copyrighted ROMs, BIOSes, or unlicensed commercial game assets; Gizlet enforces DMCA takedowns and a 3-strike repeat-infringer policy (`https://gizlet.io/dmca`).

| Field | Requirement |
| --- | --- |
| `description` | One or two sentences, at most 500 characters, saying what the app is and why to open it. Lead with the experience, not "This app". Put the essential point in the first sentence, since cards cut the rest. |
| `descriptions` | The same in Simplified Chinese (`zh-CN`), and in other languages the app's UI supports, such as `zh-TW` or `ja`. Add `names` when the name is translated. |
| `icon` | Export a full-bleed square (1:1) PNG, JPEG, or WebP from 256×256 to 1024×1024 (≤ 2 MiB); 512×512 is recommended (the project check warns below 512×512). Leave corner rounding to the Launcher. Keep the subject clear at 64×64. Requires `[device].icon`. |
| `cover` | Key art at 16:9 PNG, JPEG, or WebP (Store accepts 640×360 to 1920×1080, ≤ 4 MiB; export at 1920×1080 recommended and at least 1280×720). Fill the frame edge to edge, keep the subject central since cards round the corners and small screens scale it down, and avoid small text. It must read at 640×360. Neither a screenshot nor the icon on a plain background. Requires `[device].cover`. |
| `screenshots` | Three to eight real 4:3 captures as PNG, JPEG, or WebP (640×480 to 1920×1440, ≤ 4 MiB each; 1024×768 or 1280×960 recommended, smaller captures look blurry on the gizlet page): the core screen first, then distinct key screens. Capture a clean, attractive state of the current version, without debug overlays or placeholder data, in one consistent UI language. Requires `[device].screenshots` with the same count. |
| `[device]` | Prebuilt exact-size handheld PNGs paired 1:1 with `icon`, `cover`, and `screenshots`: `[device].icon` = exact 128×128 PNG (≤ 512 KiB), `[device].cover` = exact 640×360 PNG (≤ 2 MiB), `[device].screenshots` = exact 640×480 PNGs (≤ 2 MiB each). The Store verifies file magic, extension match, dimensions, and byte limits on every release and rejects non-compliant art without server-side resizing. Use distinct basenames under `store/device/` (such as `icon-128.png`, `cover-640x360.png`, `screenshot-1-640x480.png`) so flat file pickers match every slot unambiguously. |
| `color` | The dominant colour of the cover or icon, as `#RRGGBB`, so the cartridge and page match the art. |
| `controls` | Every button the app uses, matching its actual bindings and the README, with `zh-CN` actions. |
| `about` | Markdown pages in English and `zh-CN` covering what to do, the main features, tips, and credits. Leave build instructions to the README. |

## Make the art

Keep each image's source, such as an SVG, a capture script, or a layered file, in `store/` beside the export.

- **Screenshots.** Capture them from the running app at the exact size, for example through a capture mode or script that sets up each scene. Capture at 1024×768, from an R36MAX2 or from a desktop or web build whose window is 1024×768 and whose rendering matches the handheld's.
- **Cover.** Render a key scene at 1920×1080 with the app's own engine and assets, or compose one from the project's art. With the user's agreement, commissioned or generated art also works when the project may redistribute it. Record its source and license in `ASSETS.md`. The cover may carry the app's name in large type, but it needs no other text.
- **Icon.** Draw a simple, bold subject that is recognisable at 64×64. Make it its own composition rather than a shrunken cover.
- **Handheld PNGs (`[device]`).** Once `icon`, `cover`, and `screenshots` are saved and listed in `gizlet.toml`, run [prepare-art.py](../scripts/prepare-art.py) to generate exact-size center-cropped handheld PNGs, write the `[device]` table into `gizlet.toml`, and validate every image against the Store's rules:

```sh
python3 scripts/prepare-art.py PROJECT_DIR
```

```toml
icon = "store/icon.png"
cover = "store/cover.jpg"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[device]
icon = "store/device/icon-128.png"
cover = "store/device/cover-640x360.png"
screenshots = [
  "store/device/screenshot-1-640x480.png",
  "store/device/screenshot-2-640x480.png",
  "store/device/screenshot-3-640x480.png",
]
```

`prepare-art.py` uses Pillow, macOS `sips`, ImageMagick (`magick`/`convert`), or `ffmpeg` (auto-detected). Use `--if-missing` to keep hand-tuned handheld PNGs that already pass validation, or `--check` to validate without writing files.

## Review before committing

Look at every image, not only the check's output. View the icon at 64×64, 128×128 (`[device].icon`), and 512×512, the cover at 640×360 (`[device].cover`) and full size, and every screenshot at both 640×480 (`[device].screenshots`) and full size. Read the description as a card cuts it. Compare the art across sizes for a consistent style and colour. Fix anything blurry, badly cropped, cluttered, outdated, or inconsistent. Report what you reviewed and any art the user still needs to supply.
