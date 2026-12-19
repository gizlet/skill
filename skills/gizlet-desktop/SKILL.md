---
name: gizlet-desktop
description: Install or open the official Gizlet Launcher on macOS or Windows. Use when the user asks to download or install the Gizlet desktop app or check whether it is installed.
---

# Gizlet Desktop

Match the user's language. Identify the OS and native CPU architecture on the intended desktop, which may differ from the agent host. When you lack access to that desktop, guide the user through the matching option on the [official install page](https://gizlet.io/install).

Check for an existing installation before downloading. On macOS, look for `Gizlet.app` in `/Applications` or `~/Applications` and confirm its bundle ID is `io.gizlet.macos`. On Windows, check the Start menu or `%LOCALAPPDATA%\Programs\Gizlet Launcher\Gizlet.Launcher.exe`. If installed, report the location and open it if requested. To update an existing installation, use the Launcher's Updates page.

| Desktop | Official download |
| --- | --- |
| macOS 14 or later, Apple silicon | [Apple silicon DMG](https://gizlet.io/assets/macos/download/arm64) |
| macOS 14 or later, Intel | [Intel DMG](https://gizlet.io/assets/macos/download/x86_64) |
| Windows 10 version 1809 or later, x64 | [Windows x64 installer](https://gizlet.io/assets/windows/latest/x64) |

Check the install page for platforms or architectures outside the table. On macOS, use `sysctl -n hw.optional.arm64` to recognize Apple silicon even from a translated shell.

**macOS.** Download the DMG from the matching link, open it and place `Gizlet.app` in Applications. When installing from the terminal, you may first check the DMG's SHA-256 and size against `dmgs.<arch>` in the [signed update feed](https://gizlet.io/assets/macos/latest.json): verify the exact UTF-8 `manifest` string with its `signature`, the [official allowed signers](https://github.com/gizlet/macos/blob/main/devops/allowed_signers) and namespace `gizlet-macos-update`. Mount the DMG, assess the app with `spctl --assess --type execute --verbose`, and check its Developer ID team is `D82Y886BX5` before copying it to a writable Applications folder. Eject the DMG when done. Preserve Gatekeeper checks and let the user answer system prompts: the first start asks for Local Network access to find handhelds, and hosting a Virtual LAN needs approval in System Settings → General → Login Items. [Official macOS release process](https://github.com/gizlet/macos#releases-and-updates)

**Windows.** Before launching the x64 installer from the agent, verify its SHA-256 and size against `installers.x64` in the [signed update feed](https://gizlet.io/assets/windows/update.json): verify the exact UTF-8 `manifest` string with its `signature`, the [official Windows update key](https://github.com/gizlet/windows/blob/main/devops/update-key.pub) and namespace `gizlet-windows-update`, and match the installer filename to the signed entry. If verification is unavailable, point the user to the install page instead. Run the installer interactively in the user's session; it installs for the current user without administrator rights. Preserve SmartScreen and let the user answer its prompts. UAC appears later only for writing or opening a TF card and for Virtual LAN. [Official Windows release process](https://github.com/gizlet/windows#releasing)

After installation, check that the app is present and opens. If the user must finish a prompt on their desktop, report the current step and verify the installation when they return.

To write a handheld's TF card, use the app's **TF Card / TF 卡** page with the [flash skill](../gizlet-flash/SKILL.md). To upload and manage builds of hosted or GitHub gizlets without the command line, use **Developer → My Gizlets / 开发者 → 我的 Gizlets**.
