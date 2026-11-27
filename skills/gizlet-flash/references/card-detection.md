# Identify a card and its board

## Locate the physical card

List disks on the computer with the card reader attached. Use the whole-disk identifier and record its reported size, connection or location, and visible partitions.

| Host | Read-only inventory |
| --- | --- |
| macOS | `diskutil list` and `diskutil info /dev/diskN` |
| Linux | `lsblk -o PATH,TYPE,TRAN,RM,SIZE,MODEL,FSTYPE,LABEL,MOUNTPOINT` |
| Windows PowerShell | `Get-Disk` and `Get-Partition -DiskNumber N` |

Exclude system, boot, and internal storage disks from eligible targets. If the card cannot be distinguished, compare inventories before and after the user reconnects it. A USB reader may report its own identity. Treat size, disk order, volume labels, and reader identity as clues. After any swap or reconnect, re-identify the target disk before proceeding.

If the OS offers to initialize or format an unreadable card, dismiss the prompt. A normally visible boot volume is enough for a first inspection. Keep any additional inspection read-only.

## Interpret card evidence

| Evidence | Next step |
| --- | --- |
| Stock boot card | Read the available boot configuration as text. Where `boot.ini` names a device tree, use the file it actually loads and compare its model or compatible strings with the board's official documentation. Treat the result as a candidate for the intended handheld. Recommend retaining this card and move to the replacement card only after confirming the candidate or asking the user for the model. |
| Existing Gizlet OS boot card | Use the boot layout and board information as evidence of what was previously installed. Confirm it matches the intended handheld and offer the official data-preserving update. The writer validates layout compatibility. |
| Blank or unreadable card | Ask for the exact model if it is still unknown. A blank or unreadable card supplies no board evidence. Treat an unreadable card as potentially containing data. |
| Games/data card or unrelated drive | Keep it outside the write flow. Ask the user to insert their intended TF1 card. |

A stock card's boot files may be shared by models or variants, or belong to a different handheld. Use the device's model label or equivalent physical evidence when card clues are ambiguous, and check that exact model against the published board list. Once the board is confirmed, retain that choice when the user swaps to the replacement card.
