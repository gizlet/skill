# Device content and background downloads

## Choose the data root

Read `GIZLET_APP_DIR` for packaged assets. Use `GIZLET_SAVE_DIR` for progress, settings, credentials, generated worksheets and private media. Keep the existing save format and IDs when upgrading.

The handheld and desktop launchers create `GIZLET_SHARED_DIR` for the application. It is the same directory for every profile running this app on the device. Use it for public books, lesson audio, shared indexes and disposable caches. Anyone using the app can see and change these files. Keep custom or private catalogues separate. All three environment variable names remain unchanged across 3-partition and 4-partition TF1 cards; never hard-code `/data` or `/media/tf1`. Fall back to the save directory when `GIZLET_SHARED_DIR` is missing or empty.

On Gizlet OS storage-v2 (4-partition TF1 cards), the three directories resolve as follows:

| Variable | Gizlet OS path | Filesystem and isolation |
| --- | --- | --- |
| `GIZLET_APP_DIR` | `/media/tf1/apps/<id>/` (`/var/lib/gizlet/device/packages/apps/<id>/` on legacy 3-partition cards) | Read-only package view (exFAT `GIZLETDATA` partition; native ELFs run from a read-only `payload.sqfs` view). |
| `GIZLET_SHARED_DIR` | `/media/tf1/shared/<id>/` (`/var/lib/gizlet/device/shared/<id>/` on legacy 3-partition cards) | exFAT user-visible `GIZLETDATA` partition. `/media/*` stays read-only globally while the Launcher bind-mounts only the owning app's `/media/tf1/shared/<id>/` read-write inside that app's mount namespace. Do not rely on POSIX symlinks, executable bits, or POSIX permissions here. |
| `GIZLET_SAVE_DIR` | `/var/lib/gizlet/profiles/<profile>/apps/<id>/` | ext4 system state partition (`GIZLETVAR`), private `0700` per-app UID sandbox with journaling for saves, credentials, and SQLite databases. `/data` remains a compatibility symlink to `/var/lib/gizlet`. |

Shared content survives profile removal and package updates; on uninstall the user can choose whether to keep or remove it, and can also clear it explicitly in Storage. Rebuild indexes and tolerate missing content after cleanup. A runner receives the application's directory, so expose it inside the runtime only if needed.

## Migrate once

Only move public resources whose origin is known. On Gizlet OS the current profile is a bind mount. Use `gizlet shared migrate library --json` with a relative directory in the calling app's save area. The broker selects the current physical profile and moves the folder into the app's shared directory (across partitions on 4-partition TF1 cards). An `import` value of `null` means there is no outstanding merge. Otherwise the value is a relative path below `GIZLET_SHARED_DIR` containing the old data. Merge missing verified items, leave newer shared editions intact, and preserve unresolved conflicts. Call again after interruption. On desktop, perform the same migration locally. Keep originals until a successful move or a fully verified copy.

## Submit from a worker thread

Run `gizlet download capabilities --json` in a launched app. Protocol version `1` supports background downloads. Keep an in-process downloader when unavailable, including on macOS and Windows. Directory choice is independent of download capability. Never probe by looking for the socket since the service starts on demand.

Send one UTF-8 JSON object (up to 8 MiB) on stdin to `gizlet download submit - --json`, close stdin and read `job_id` from stdout. For example, replace the sample URL, size and hash with values from a trusted catalogue.

```json
{
  "kind": "file",
  "scope": "shared",
  "dest": "library/cover.jpg",
  "dedup_key": "cover:edition-7",
  "label": "Beginner reader",
  "url": "https://example.org/cover.jpg",
  "size": 148220,
  "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
}
```

The broker supplies the caller ID. The optional `app_id` must match. Paths use relative forward-slash components without `..`, empty components, links or drive prefixes. The default `shared` scope deduplicates active jobs by app and key. `save` also binds the submitting profile. Include the edition in a key if content changes. `priority: "high"` moves a short job ahead of normal waiting jobs. One transfer runs at a time.

| Kind | Additional fields and commit unit |
| --- | --- |
| `file` | Required HTTPS `url`, byte `size` and hexadecimal `sha256`. The file replaces `dest` after verification. |
| `bundle` | `files` contains sources with a relative `name` each. Set `replace_dir` to `true`. Optional `stamp` has `name` and string `content`. The complete verified directory replaces `dest`. |
| `archive` | Set `format` to `tar.gz`. Supply a `pack` source and `items` with `dir`, `files` and optional `stamp`. Each directory is committed under `dest` as its files verify. Provide individual URLs for repairs. Omit `pack` for file-only delivery. |

## Track and cancel

`gizlet download watch --json` emits one snapshot per line on changes. Run a single reader off the UI thread, consume an in-memory snapshot in the frame loop and reconnect after interruption. Use `gizlet download list --json` on startup or for a one-time refresh. A snapshot includes `revision`, nullable `active`, `waiting`, `recent_failures` and a bounded `history`. Track job `id`, `dedup_key`, `state`, `done_bytes`, `total_bytes`, `settled_items` and `total_items`. Treat unknown totals as indeterminate. Refresh the library after each settled item. History rolls over, so reconcile with files and edition stamps on disk.

Use `gizlet download status ID --json` and `gizlet download cancel ID`. Apps only see their own shared and current-profile jobs. Cancellation discards incomplete staging and preserves committed items. Handle `no_space(missing_bytes)` and network errors. If submission is interrupted, reconcile by key before retrying. Leaving the app releases its UI and keeps the worker running. The FN menu can show progress and cancel. Low battery protection takes precedence over keeping the screen off for downloads.
