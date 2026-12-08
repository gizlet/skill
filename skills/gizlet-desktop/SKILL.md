---
name: gizlet-desktop
description: Install or open the official Gizlet Launcher on macOS or Windows. Use when the user asks to download or install the Gizlet desktop app or check whether it is installed.
---

# Gizlet Desktop

Match the user's language. Identify the OS and native CPU architecture on the intended desktop, which may differ from the agent host. When you lack access to that desktop, guide the user through the matching option on the [official install page](https://gizlet.io/install).

Check for an existing installation before downloading. On macOS, look for `Gizlet.app` in `/Applications` or `~/Applications` and confirm its bundle ID is `io.gizlet.macos`. On Windows, check the Start menu or `%LOCALAPPDATA%\Programs\Gizlet Launcher\Gizlet.Launcher.exe`. If installed, report the location and open it if requested. For an existing installation that needs an update, use the Launcher's Updates page.

| Desktop | Official download |
| --- | --- |
| macOS 14 or later, Apple silicon | [Apple silicon DMG](https://gizlet.io/assets/macos/download/arm64) |
| macOS 14 or later, Intel | [Intel DMG](https://gizlet.io/assets/macos/download/x86_64) |
| Windows 11 x64 | [Windows x64 installer](https://gizlet.io/assets/windows/latest/x64) |

Check the [official install page](https://gizlet.io/install) for platforms or architectures outside the table. On macOS, use `sysctl -n hw.optional.arm64` to recognize Apple silicon even from a translated shell.

**macOS.** Download the DMG from the matching official link. Open the DMG and place `Gizlet.app` in Applications. If installing through the terminal, mount the DMG, assess the app with `spctl --assess --type execute --verbose` and check its Developer ID team is `D82Y886BX5` before copying it to a writable Applications folder. Preserve Gatekeeper checks and let the user handle any system prompts. Eject the DMG when done. [Official macOS release process](https://github.com/gizlet/macos#releases-and-updates)

**Windows.** Download the x64 installer and run it interactively in the user's session. Before launching it from the agent, verify its SHA-256 and size against `installers.x64` in the [official signed update feed](https://gizlet.io/assets/windows/update.json). Verify the exact UTF-8 `manifest` string with the feed's detached `signature`, the [official Windows update key](https://github.com/gizlet/windows/blob/main/devops/update-key.pub), and the SSH signature namespace `gizlet-windows-update`. Match the installer filename to the signed entry. If verification is unavailable, point the user to the official install page for manual installation. Preserve SmartScreen and let the user handle installer prompts. [Official Windows release process](https://github.com/gizlet/windows#releasing)

After installation, check that the app is present and can open. If the user must finish a prompt on their desktop, report the current step and verify the installation when they return.

Users who prefer buttons can upload and manage the builds of their hosted gizlets on the Launcher's Publish page (发布).
