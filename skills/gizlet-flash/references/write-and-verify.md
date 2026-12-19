# Write and verify a Gizlet OS card

## Desktop app

1. Open Gizlet on the computer with the reader and go to **TF Card / TF 卡**. Select the card. The page downloads the newest Gizlet OS image itself; Updates need not be visited. Match the name, reader and capacity shown to the physical card, and recheck after any reconnect. Keep the stock card and any games card out of the write.
2. Choose the operation:
   - **Erase and Write… / 清空并写入…** for a new or spare card. It erases the whole card. Choose the handheld's image as its install guide says. For H700 handhelds start with `h700`, and use `h700-lpddr3` if a 2025 or 2026 unit does not start. **Also write favorite apps** puts the profile's downloaded favorites on the card. The card gets the 4-partition layout described in [card detection](card-detection.md#a-gizlet-os-card).
   - **Update System… / 更新系统…** for an existing Gizlet OS card. It replaces the boot and system partitions, keeps apps, profiles, saves, Wi-Fi networks and settings, and leaves the same release's Runtime and Launcher update on the card for the handheld to install at its next start. A legacy 3-partition card stays 3-partition; to convert it without losing data, use **Settings → Storage → Upgrade TF1 Partition Format** on the handheld.
3. Set the [start board](#start-board) when the handheld's guide names one.
4. The user checks the operation and target in the app's confirmation and answers any administrator or UAC prompt. Wait until writing and verification finish, then eject the card.
5. With the handheld off, insert the card in its system slot (TF1; single-slot handhelds such as the TRIMUI Brick Pro use their only slot) and power it on. Confirm the Launcher opens and the controls respond. After an update, check existing apps and saves.

If **Update System** refuses, nothing was written:

| Reason given | Next step |
| --- | --- |
| `setup.ini` or `authorized_keys` on the boot partition | Update with the [flash script](#flash-script), which keeps them |
| 4-partition card and an image without `storage-v2` | Use the newest image |
| Card layout or model does not match the image | Use **Erase and Write** on a spare card and keep the original |

## Start board

**Start board / 启动主板** on the TF Card page (also offered when writing or updating) writes `GIZLETBOOT/dtbs/selection.txt`: `auto`, or a `.dtb` file listed in `dtbs/boards.json`. U-Boot reads it at every boot. Change it on an existing card at any time, with no rewrite and no administrator password. **Auto** is offered only for RK3326 boards that U-Boot detects; other handhelds need their exact model selected. An update of the same SoC keeps the card's start board. Without the app, edit `dtbs/selection.txt` on `GIZLETBOOT` directly.

## Flash script

Use the Gizlet OS script on Linux, or for cards the app refuses to update because of `setup.ini` or `authorized_keys`.

1. Get the image. `https://gizlet.io/api/v1/os/releases/latest` returns the release's `manifest_url`. In that manifest, `boards.<vendor>.<soc>.image` gives the image's `path`, relative to the manifest's folder, and its `sha256`. Download it and check the checksum.
2. Get [`flash.sh`](https://github.com/gizlet/os/blob/main/devops/scripts/flash.sh) for macOS and Linux, or [`flash.ps1`](https://github.com/gizlet/os/blob/main/devops/scripts/flash.ps1) for an elevated PowerShell on Windows.
3. With the user's confirmation of the whole-disk target, run one of:

   ```sh
   bash flash.sh --image gizlet-os-<soc>.img.gz --disk /dev/sdX --update   # or --erase
   ```

   ```powershell
   .\flash.ps1 -Image .\gizlet-os-<soc>.img.gz -DiskNumber N -Mode update   # or -Mode erase
   ```

   The script asks for administrator rights. An update checks the layout first and keeps the data partitions, `authorized_keys`, `setup.ini`, `dtbs/selection.txt` and custom DTBs in `dtbs/`. Set the start board afterwards by editing `dtbs/selection.txt`.

## First-boot troubleshooting

Record what the screen shows. Put the card back in the computer, select it on the TF Card page and open **Diagnostic Logs… / 诊断日志…** (no administrator password). It reads `gizlet.log`, `gizlet-late.log` and `gizlet-shutdown.log` (every SoC) and `uboot.log` (RK3326 only) from `GIZLETBOOT`, says how far the boot got, and can export a redacted `.zip`. Without the app, read the same files from `GIZLETBOOT`.

| Symptom | Next step |
| --- | --- |
| Custom clocks (`freq.txt`) reported, freezes or no start | **Restore Default Clocks / 恢复默认频率** in Diagnostic Logs |
| H700 handheld from 2025 or 2026 does not start, no `gizlet.log` | Write the `h700-lpddr3` image |
| Starts but the screen stays dark | Change the start board to the panel variant the device's guide names |
| Wrong buttons, sticks or sound | Select the exact model as start board |

Board details for each SoC family: [RK3326](https://github.com/gizlet/os/blob/main/soc/rockchip/rk3326/README.md), [RK3566](https://github.com/gizlet/os/blob/main/soc/rockchip/rk3566/README.md), [H700](https://github.com/gizlet/os/blob/main/soc/allwinner/h700/README.md), [A133](https://github.com/gizlet/os/blob/main/soc/allwinner/a133/README.md).
