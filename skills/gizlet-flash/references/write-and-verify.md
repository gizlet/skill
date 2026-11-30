# Write and verify Gizlet OS

## Resolve the release

Use the [official OS release API](https://gizlet.io/api/v1/os/releases/latest) to get the current release's `tag` and `manifest_url`. For an explicitly requested tag, fetch `manifest.json` from `https://gizlet.io/assets/releases/<tag>/`. Record the resolved tag and use its version directory for the writer, board image, and checksum.

Match the confirmed model to a board listed in `boards`, such as `gameconsole.r36s` for a supported R36S. If there is no match, stop and show the official supported boards. The manifest selects the image by board. The official writer owns board-specific boot configuration. [Gizlet OS releases](https://github.com/gizlet/os#releases)

## Confirm and write

Show the user the whole-disk identifier, size, board, release tag, and operation. A fresh install erases the target card. An update replaces boot and system partitions and preserves the data partition when the official writer accepts its layout. If the writer refuses an update, report the reason and keep the card intact while the user decides how to proceed.

When the user wants to proceed, use a fresh working directory and a visible terminal on the card-reader host. Set `release` to the confirmed version directory URL without a trailing slash and `board` to the confirmed board ID. Use the writer's interactive disk selection and confirmations. Keep overrides such as `GIZLET_IMAGE` and `GIZLET_MODE` unset.

On macOS or Linux, with `jq` available, set the Bash variables `release` and `board`, then run:

```bash
curl -fsS -o flash.sh "$release/flash.sh" &&
  bash ./flash.sh --release "$release" --board "$board"
```

On Windows, set `$release` and `$board` in an elevated PowerShell, then run:

```powershell
& {
    Invoke-WebRequest -UseBasicParsing -Uri "$release/flash.ps1" -OutFile .\flash.ps1 -ErrorAction Stop
    .\flash.ps1 -Release $release -Board $board
}
```

If the agent cannot present a visible terminal the user can operate, give the user the resolved commands to run on that host. Have the user match the writer's disk to the confirmed target, then answer its prompts. If the disk inventory changes, repeat identification. For a data-preserving update, continue only if the writer offers update mode or the confirmed board's official writer documents a compatible update option. Stop on a checksum error.

## Verify first boot

After the writer reports success, have the user safely eject the card, insert it into TF1 with the handheld powered off, and boot. Check that the Launcher appears, the display is legible, and physical controls respond. After an update, also check that existing apps and saves remain accessible.

If boot fails, record what the user sees and consult the board documentation. On R36S, inspect `uboot.log` and `gizlet.log` on the boot partition if present. [R36S board guide](https://github.com/gizlet/os/blob/main/boards/gameconsole/r36s/README.md)
