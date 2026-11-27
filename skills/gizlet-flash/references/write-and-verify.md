# Write and verify Gizlet OS

## Resolve the release

Use the [latest official release manifest](https://dl.gizlet.io/releases/latest/manifest.json) by default. For an explicitly requested version, use its manifest under `https://dl.gizlet.io/releases/<tag>/`. Record the resolved tag and use the same version directory for the writer, board image, and checksum.

Match the confirmed model to a board listed in `boards`, such as `gameconsole.r36s` for a supported R36S. If there is no match, stop and show the official supported boards. The manifest selects the image by board. The official writer owns board-specific boot configuration. [Gizlet OS releases](https://github.com/gizlet/os#releases)

## Confirm and write

Show the user the whole-disk identifier, size, board, release tag, and operation. A fresh install erases the target card. An update replaces boot and system partitions and preserves the data partition when the official writer accepts its layout. If the writer refuses an update, report the reason and keep the card intact while the user decides how to proceed.

Download the official entry script from the resolved version directory and run it in a visible terminal on the card-reader host when the user wants to proceed. Use the confirmed board ID and leave disk selection and destructive confirmations interactive.

| Host | Run the downloaded entry script |
| --- | --- |
| macOS or Linux | With `jq` available, run `bash ./flash.sh --board BOARD_ID`. |
| Windows | In an elevated PowerShell, run `.\flash.ps1 -Board BOARD_ID`. |

Have the user match the writer's disk to the confirmed target, then answer its prompts. If the disk inventory changes, repeat identification. For a supported update, select the offered update mode. Use the writer's image verification and stop on a checksum error.

## Verify first boot

After the writer reports success, have the user safely eject the card, insert it into TF1 with the handheld powered off, and boot. Check that the Launcher appears, the display is legible, and physical controls respond. After an update, also check that existing apps and saves remain accessible.

If boot fails, record what the user sees and consult the board documentation. On R36S, inspect `uboot.log` and `gizlet.log` on the boot partition if present. [R36S board guide](https://github.com/gizlet/os/blob/main/boards/gameconsole/r36s/README.md)
