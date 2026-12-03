# Write and verify a Gizlet OS card

1. Open Gizlet on the computer with the reader. In Updates, download the system image for the confirmed handheld. Open Flash and select the downloaded image. Stop if the intended model is missing or image verification fails.
2. Match the card name, reader and capacity in Flash to the physical card. Recheck the target if it was reconnected. Keep the original TF1 as a backup and leave TF2 out of the write flow.
3. For a fresh install, explain that writing the full image erases everything on the selected card. For an existing Gizlet OS card, select the update that keeps data. If the app refuses the layout, stop and report the reason. Have the user check the operation and personally confirm the target in the app.
4. Wait for the app to finish writing and verifying. Eject the card, insert it in TF1 with the handheld powered off, then power it on. Confirm the Launcher opens and the controls respond. After an update, check existing apps and saves.

If the R36S fails to start, record what appears on screen and inspect `uboot.log` and `gizlet.log` on the boot partition if present. [R36S board guide](https://github.com/gizlet/os/blob/main/boards/gameconsole/r36s/README.md)
