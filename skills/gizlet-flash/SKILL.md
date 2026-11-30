---
name: gizlet-flash
description: Identify a connected microSD (TF) card and help install or update Gizlet OS on it with the official command-line writer. Use for handheld card setup, flashing, or first-boot troubleshooting.
---

# Gizlet Flash

Match the user's language. Work on the host that has the card reader, or guide the user through the same steps on that host. The public Gizlet OS writer runs in Bash on macOS and Linux or in PowerShell on Windows. The command-line flow is independent of the desktop Launcher and requires no GitHub account.

1. **Identify the card read-only.** Use the [card detection guide](references/card-detection.md) to locate the target and gather any board clues. Report the candidate card, board, and evidence. Stop after reporting findings if the user asked only to inspect the card.
2. **Confirm the board and operation.** Use the device model already supplied by the user or ask for the exact model on the handheld if the card evidence is missing, ambiguous, or conflicting. Match the board to the official release manifest. Keep the stock TF1 as a backup and suggest a separate card for a fresh install. Offer an update for an existing Gizlet OS TF1 and reserve the games/data card in TF2 for its existing use.
3. **Hand off to the official writer.** Follow the [write and verify guide](references/write-and-verify.md). Review the exact disk, board, release, and data impact with the user. Let the user complete the official writer's interactive confirmations.
4. **Verify first boot.** After a successful write, guide the user through booting from TF1. Report successful card writing and successful handheld boot as separate results.
