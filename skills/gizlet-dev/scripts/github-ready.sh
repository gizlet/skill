#!/usr/bin/env bash
set -euo pipefail

mode=${1:---check}
if [[ $# -gt 1 ]] || [[ $mode != --check && $mode != --install && $mode != --login ]]; then
    printf '%s\n' 'Usage: github-ready.sh [--check|--install|--login]' >&2
    exit 2
fi

if ! command -v gh >/dev/null 2>&1; then
    if [[ $mode != --install ]]; then
        printf '%s\n' 'GitHub CLI is missing. Run this script with --install or see https://github.com/cli/cli#installation.' >&2
        exit 10
    fi
    case "$(uname -s)" in
        Darwin)
            if ! command -v brew >/dev/null 2>&1; then
                printf '%s\n' 'Install GitHub CLI from https://github.com/cli/cli#installation or install Homebrew first.' >&2
                exit 10
            fi
            brew install gh
            ;;
        Linux)
            package_admin=()
            if [[ $EUID -ne 0 ]]; then
                package_admin=(sudo)
            fi
            if command -v apt-get >/dev/null 2>&1; then
                "${package_admin[@]}" apt-get update
                "${package_admin[@]}" apt-get install gh
            elif command -v dnf >/dev/null 2>&1; then
                "${package_admin[@]}" dnf install gh
            elif command -v pacman >/dev/null 2>&1; then
                "${package_admin[@]}" pacman -S github-cli
            else
                printf '%s\n' 'Install GitHub CLI from https://github.com/cli/cli#installation.' >&2
                exit 10
            fi
            ;;
        MINGW*|MSYS*|CYGWIN*)
            winget install --id GitHub.cli --exact
            ;;
        *)
            printf '%s\n' 'Install GitHub CLI from https://github.com/cli/cli#installation.' >&2
            exit 10
            ;;
    esac
    hash -r
    if ! command -v gh >/dev/null 2>&1; then
        printf '%s\n' 'Open a new terminal to refresh PATH and rerun this check.' >&2
        exit 10
    fi
fi

if ! gh auth status --hostname github.com --active >/dev/null 2>&1 &&
    ! gh api --hostname github.com user --jq .login >/dev/null 2>&1; then
    if [[ $mode == --login ]]; then
        gh auth login --hostname github.com --git-protocol https --web --scopes workflow
    else
        printf '%s\n' 'Sign up at https://github.com/signup if needed. Run this script with --login in an interactive terminal.' >&2
        exit 11
    fi
fi

account=$(gh api --hostname github.com user --jq .login)
scopes=$(gh api --hostname github.com --include user 2>/dev/null |
    tr -d '\r' | awk '/^$/ { exit } tolower($0) ~ /^x-oauth-scopes:/ { sub(/^[^:]*: */, ""); print; exit }')
if [[ -n $scopes && ",${scopes// /}," != *,workflow,* ]]; then
    if [[ $mode == --login ]]; then
        gh auth refresh --hostname github.com --scopes workflow
    else
        printf 'GitHub CLI is signed in as %s, but its token lacks the workflow scope that pushing .github/workflows/ needs. Run this script with --login in an interactive terminal to add it.\n' "$account" >&2
        exit 12
    fi
fi
printf 'GitHub CLI is ready for %s.\n' "$account"
