---
name: gizlet-flash
description: Identify a connected microSD (TF) card and install, update or troubleshoot Gizlet OS on a handheld's system card with the Gizlet desktop app, or with the Gizlet OS flash script on Linux. Use for handheld card setup, flashing, choosing the start board, or first-boot troubleshooting.
---

# Gizlet Flash

Match the user's language. Gizlet OS ships one card image per SoC family. The [install page](https://gizlet.io/install) is the catalog of supported handhelds: each has a four-step guide that names its image, its start board and known quirks. Write cards with the Gizlet desktop app on macOS or Windows; the [desktop skill](../gizlet-desktop/SKILL.md) installs or opens it. On a Linux host, or when the app refuses an update, use the [flash script](references/write-and-verify.md#flash-script).

1. **Identify the card read-only.** Follow [card detection](references/card-detection.md). Report the candidate disk, what is on it and the board evidence. Stop here if the user only asked to inspect the card.
2. **Confirm the handheld.** Use the model the user named, or ask for the model on the device's label when the card evidence is ambiguous. Find it on the install page for its image and start board. Keep the stock card as a backup and use a spare card for a first install.
3. **Write or update.** Follow [write and verify](references/write-and-verify.md): **Erase and Write** for a new card, **Update System** for an existing Gizlet OS card, and the **Start board** the device's guide names. The user confirms the target and the write in the app.
4. **Verify the first boot.** Report "card written" and "handheld starts the Launcher" as separate results. If it does not start, follow [first-boot troubleshooting](references/write-and-verify.md#first-boot-troubleshooting).
