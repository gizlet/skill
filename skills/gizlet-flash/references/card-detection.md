# Identify a card and its board

## Find the disk

List disks on the computer with the card reader attached. Record the whole-disk identifier, its size, its reader or connection, and its partitions with their labels.

| Host | Read-only inventory |
| --- | --- |
| macOS | `diskutil list` and `diskutil info /dev/diskN` |
| Linux | `lsblk -o PATH,TYPE,TRAN,RM,SIZE,MODEL,PTUUID,FSTYPE,LABEL,MOUNTPOINT` |
| Windows PowerShell | `Get-Disk` and `Get-Partition -DiskNumber N`; `'{0:x8}' -f (Get-Disk N).Signature` for the disk signature |

Exclude system, boot and internal disks. If the card cannot be told apart, compare inventories before and after the user reconnects it; a USB reader may report its own name instead of the card's. Size, disk order, labels and reader name are clues only. Re-identify the disk after any swap or reconnect.

If the OS offers to initialize or format an unreadable card, dismiss the prompt. Keep the inspection read-only: the volumes the OS mounts are enough.

## A Gizlet OS card

| Partition | Contents |
| --- | --- |
| p1 FAT16 `GIZLETBOOT` | `boot.scr`, `Image`, `features`, `dtbs/boards.json`, `dtbs/selection.txt`, boot logs |
| p2 SquashFS | The read-only system |
| p3 ext4 | `GIZLETVAR`, the system state at `/var/lib/gizlet`; on a legacy 3-partition card, `GIZLETDATA` holding everything |
| p4 exFAT `GIZLETDATA` | `apps/` and `shared/`, at `/media/tf1` on the handheld |

On macOS and Windows a 4-partition card therefore shows two volumes, `GIZLETBOOT` and `GIZLETDATA`, on the same disk. It is one Gizlet OS card, not a separate games card. A legacy 3-partition card, and a freshly written card until its first boot creates p4, show only `GIZLETBOOT`.

What `GIZLETBOOT` tells you:

- `features` lists what the card's system supports, such as `storage-v2` for the 4-partition layout.
- The `Machine model:` line in `gizlet.log` names the handheld the card last booted. The desktop **TF Card** page shows it.
- `dtbs/selection.txt` is the start board: `auto` or a `.dtb` file listed in `dtbs/boards.json`.

The MBR disk signature names the image's SoC family:

| Signature | Image |
| --- | --- |
| `36335030` | `rk3326` |
| `33353636` | `rk3566` |
| `48373030` | `h700` (LPDDR4) |
| `48373033` | `h700-lpddr3` (LPDDR3) |
| `41313333` | `a133` |

## Interpret the evidence

| Evidence | Next step |
| --- | --- |
| Stock boot card | Read `boot.ini` or `extlinux/extlinux.conf` as text and find the device tree it actually loads; compare its model and `compatible` strings with the candidate handheld. The desktop **Diagnostic Logs…** button reads a stock card read-only and shows the same. Treat the result as a candidate, keep this card as the backup, and confirm the model before moving to a spare card. |
| Gizlet OS card | Use the model in `gizlet.log`, the disk signature and the start board as evidence of what is installed. Confirm it is the intended handheld and offer **Update System**. |
| Blank or unreadable card | It carries no board evidence. Ask for the exact model if still unknown. Treat an unreadable card as possibly holding data. |
| Games card or unrelated drive | A disk without `GIZLETBOOT`, such as the handheld's second-slot card. Keep it out of the write flow and ask for the system card. |

Stock boot files may be shared by several models or come from another handheld. When the clues disagree, use the model on the device's label and match it on the [install page](https://gizlet.io/install). Keep the confirmed model when the user swaps to the spare card.
