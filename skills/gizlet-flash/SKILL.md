---
name: gizlet-flash
description: Identify a connected microSD (TF) card and guide the user through installing or updating Gizlet OS with the Gizlet desktop app. Use for handheld card setup, flashing, or first-boot troubleshooting.
---

# Gizlet Flash

Match the user's language. For a write or update, use the Gizlet desktop app on the Mac or Windows PC connected to the card reader. Help install or open it using the [desktop installation skill](../gizlet-desktop/SKILL.md). If the reader is connected to a Linux host, offer read-only identification there and guide the user through writing on a supported desktop.

1. **Identify the card read-only.** Use the [card detection guide](references/card-detection.md) to locate the target and gather any board clues. Report the candidate card, board, and evidence. Stop after reporting findings if the user asked only to inspect the card.
2. **Confirm the board and operation.** Use the device model already supplied by the user or ask for the model on the handheld if the card evidence is ambiguous. Match it to a supported image in the app. Keep the stock TF1 as a backup and suggest a spare card for a fresh install. Offer a data-preserving update for a compatible Gizlet OS TF1.
3. **Open Flash in the desktop app.** Check the image, target card and operation together. Have the user confirm the write in the app. Follow the [write and verify guide](references/write-and-verify.md).
4. **Verify first boot.** After a successful write, guide the user through booting from TF1. Report successful card writing and successful handheld boot as separate results.
