#!/usr/bin/env python3
"""Publish a Gizlet built on this computer to gizlet.io as a hosted gizlet.

Usage: gizlet-publish.py [--project DIR] COMMAND [ARGS]

Commands:
  login               Authorize this computer in the browser and store a publish-only token.
  create SLUG         Create gizlet.io/<your handle>/SLUG from gizlet.toml and write `hosted` into it.
  upload [--dist DIR] Upload the newest .gzl of every [[packages]] entry as a dev build and wait for its checks.
  stable [--build N]  Publish a kept dev build, the latest by default, as the stable release.
  version X.Y.Z       Raise the next version.
  status              Show the hosted gizlet's versions and builds, or list your hosted gizlets.
  logout              Forget the stored token.

The project is the current directory unless --project names another. Every
command that learns the server's next version writes it into gizlet.toml.

GIZLET_API_KEY, a gzk_ key with the publish scope, overrides the stored token.
GIZLET_SITE, such as https://gizlet.cc, overrides the site. Otherwise the script
uses the site it remembered, gizlet.io when it answers, or the mirror that the
sites.gizlet.io TXT record lists for the user's region.

See references/release-local.md. Needs Python 3.11 or newer; standard library only.
"""

import argparse
import hashlib
import http.client
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("gizlet-publish.py needs Python 3.11 or newer for tomllib.")

import tomllib

DEFAULT_SITE = "https://gizlet.io"
CLIENT_ID = "gizlet-publish"
USER_AGENT = "gizlet-publish.py/1"
TXT_HOST = "sites.gizlet.io"
DOH_RESOLVERS = (
    "https://doh.pub/dns-query?name=sites.gizlet.io&type=TXT",
    "https://cloudflare-dns.com/dns-query?name=sites.gizlet.io&type=TXT",
)
REGION_LOOKUPS = ("https://api.myip.la/en?json", "https://myip.ipip.net/json")
PROBE_TIMEOUT = 5
LOOKUP_TIMEOUT = 3
API_TIMEOUT = 60
PART_TIMEOUT = 900
PART_ATTEMPTS = 5
RETRYABLE = {408, 425, 429, 500, 502, 503, 504}
WAIT_SECONDS = 600
POLL_SECONDS = 3

KEY = re.compile(r"gizlet\.io/([a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?)/([a-z0-9._-]{1,100})")
SLUG = re.compile(r"[A-Za-z0-9._-]{1,100}")
PLAIN_VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
DEV_VERSION = re.compile(r"([0-9]+\.[0-9]+\.[0-9]+)-dev\.[0-9]+")
TABLE_HEADER = re.compile(r"[ \t]*\[\[?[ \t]*[A-Za-z0-9_\"'. \t-]+\]\]?[ \t]*(?:#[^\r\n]*)?\r?\n?")
VERSION_LINE = re.compile(r"([ \t]*version[ \t]*=[ \t]*)([\"'])([^\"'\r\n]*)\2")
DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")

# What to do about each error code of the publish API, in one line.
HINTS = {
    # Signing in (the device flow)
    "access_denied": "The authorization was declined in the browser; run login again and click Allow.",
    "expired_token": "The code expired before it was approved; run login again and approve it within the time shown.",
    "unauthorized": "The credential was rejected (expired or revoked); run login again, or check GIZLET_API_KEY.",
    # Creating a hosted gizlet
    "bad_slug": "Choose a slug of 1 to 100 letters, digits, '.', '-' or '_' (not '.' or '..'), then run create again.",
    "bad_id": "gizlet.toml's id must be a lowercase reverse-DNS id such as io.gizlet.rocket-snail; fix it, then run again.",
    "bad_version": "Use a plain version X.Y.Z, such as 0.2.0.",
    "unverified": "The account needs a verified email or a linked GitHub, X or Discord sign-in; have the user add one at gizlet.io, then run create again.",
    "exists": "This account already has a hosted gizlet with that slug; choose another slug, or put its key in gizlet.toml as hosted if it is this project.",
    "id_taken": "Another gizlet already uses gizlet.toml's id; choose a new id before the first release, then run create again.",
    "too_many_gizlets": "The account already has 20 hosted gizlets, the limit; the user can delete one in the publish console.",
    # Opening a build
    "bad_toml": "Fix gizlet.toml as the message says (run check-project.py), then upload again.",
    "id_mismatch": "gizlet.toml's id is not this hosted gizlet's id; restore the id it was created with, or create a new hosted gizlet.",
    "hosted_mismatch": "gizlet.toml's hosted is not this gizlet's key; correct it to the key shown by status.",
    "missing_package": "A [[packages]] entry has no package; build every declared package with ./scripts/dev.sh package, then upload again.",
    "extra_package": "A package matches no [[packages]] entry; declare it in gizlet.toml or leave it out, then upload again.",
    "missing_file": "A Store file that gizlet.toml names was not sent; add the file or fix its path, then upload again.",
    "extra_file": "A Store file was sent that gizlet.toml does not name; run upload again.",
    "bad_file": "A file's size or sha256 cannot be right; rebuild the packages, then upload again.",
    "too_many_builds": "This gizlet has opened 50 builds today, the limit; upload again tomorrow.",
    "scope": "This credential cannot do that: run login again, or give GIZLET_API_KEY a key with the publish scope.",
    "not_owner": "Only the account that created this hosted gizlet can publish it; run logout, then login as that account.",
    "not_bound": "Only GitHub Actions of the repository bound in the publish console can upload this way; bind it there, or upload from this computer.",
    # Uploading and submitting
    "bad_part": "A part did not arrive whole; run upload again.",
    "unknown_blob": "No open build needs that file any more; run upload again.",
    "incomplete": "Some files did not finish uploading; run upload again.",
    "build_expired": "The build was not submitted within 24 hours; run upload again for a new build.",
    "blob_mismatch": "An uploaded file did not match its sha256; run upload again.",
    # Stable releases and versions
    "not_promotable": "That build cannot become stable: pick a kept, ready dev build of the next version (see status), or upload a new one.",
    "stable_in_progress": "A stable release is still being checked; wait for it (status), then run again.",
    "version_not_higher": "The version must be higher than the next version that status shows.",
    # Publish console only
    "browser_required": "Only the user can do this, in the publish console at gizlet.io/publish or the Launcher's Publish page.",
    "github_not_linked": "The user links a GitHub sign-in to the account at gizlet.io before binding a repository.",
    "forbidden": "The user's GitHub account needs admin or maintain permission on the repository.",
    "app_not_installed": "The user installs the Gizlet GitHub App on the private repository, then binds it again.",
    "repo_taken": "That repository is bound to another gizlet or is already published from GitHub; choose another one.",
    "not_found": "No such hosted gizlet for this account; check hosted in gizlet.toml, or run status to list yours.",
}


class Failure(Exception):
    """Reported as one line, then the script exits 1."""


class Unreachable(Failure):
    """No answer from the server."""


class ApiError(Failure):
    def __init__(self, status, code, message, body):
        self.status, self.code, self.message, self.body = status, code, message, body
        super().__init__(describe(code, message, status))

    def field(self, name):
        error = self.body.get("error")
        if isinstance(error, dict) and name in error:
            return error[name]
        return self.body.get(name)


def describe(code, message, status=None):
    hint = HINTS.get(code) if code else None
    if hint is None and status == 401:
        hint = HINTS["unauthorized"]
    label = code or (f"HTTP {status}" if status else "error")
    text = f"{label}: {hint}" if hint else f"{label}: {message or 'no details'}; run status, or report this error."
    if hint and message:
        text += f" (server: {message})"
    return text


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


# Settings in publish.json: the token, the chosen site, and a pending login.

def config_path():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "Gizlet" / "publish.json"
    return Path.home() / ".config" / "gizlet" / "publish.json"


def load_config():
    path = config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        warn(f"ignoring {path}: {error}")
        return {}
    return data if isinstance(data, dict) else {}


def save_config(config):
    path = config_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(config, file, indent=2)
        file.write("\n")
    if os.name != "nt":
        os.chmod(temporary, 0o600)
    os.replace(temporary, path)


# HTTP

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(method, url, *, body=None, data=None, headers=None, timeout=API_TIMEOUT, gizlet=True):
    """Returns (status, raw body). Raises ApiError for an HTTP error, Unreachable without an answer."""
    sent = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if gizlet:
        sent["X-Gizlet-Client"] = "script"
    sent.update(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        sent["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=sent)
    try:
        with OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        try:
            raw = error.read()
        except (OSError, http.client.HTTPException):
            raw = b""
        raise api_error(error.code, raw) from None
    except urllib.error.URLError as error:
        raise Unreachable(str(error.reason)) from None
    except (OSError, http.client.HTTPException) as error:
        raise Unreachable(str(error) or type(error).__name__) from None


def parse_json(raw):
    try:
        return json.loads(raw) if raw else None
    except (ValueError, UnicodeDecodeError):
        return None


def api_error(status, raw):
    body = parse_json(raw)
    code, message = None, ""
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            code, message = error.get("code"), error.get("message") or ""
        elif isinstance(error, str):
            code, message = error, body.get("error_description") or ""
    elif raw:
        message = raw[:200].decode("utf-8", "replace").strip()
    return ApiError(status, code, message, body if isinstance(body, dict) else {})


# Choosing the site: GIZLET_SITE, the remembered site, gizlet.io, or a mirror.

def normalize_site(value, allow_http):
    value = value.strip().rstrip("/")
    if not value:
        return None
    if "://" not in value:
        value = "https://" + value
    parts = urllib.parse.urlsplit(value)
    schemes = ("http", "https") if allow_http else ("https",)
    try:
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in schemes or not parts.hostname or parts.path or parts.query or parts.fragment:
        return None
    if parts.username or parts.password:
        return None
    host = parts.hostname.lower()
    host = f"[{host}]" if ":" in host else host
    return f"{parts.scheme.lower()}://{host}" + (f":{port}" if port else "")


def reachable(site):
    try:
        fetch("GET", site + "/api/v1", timeout=PROBE_TIMEOUT)
    except ApiError as error:
        return error.status < 500
    except Unreachable:
        return False
    return True


def txt_text(record):
    """Joins the quoted strings of a TXT record in presentation format."""
    if not record.startswith('"'):
        return record
    text, rest = "", record
    while rest.startswith('"'):
        close = rest.find('"', 1)
        if close < 0:
            return None
        text += rest[1:close]
        rest = rest[close + 1:].lstrip()
    return text if not rest else None


def valid_domain(domain):
    labels = domain.split(".")
    return (len(domain) <= 253 and len(labels) > 1 and all(DOMAIN_LABEL.fullmatch(label) for label in labels)
            and re.search(r"[a-z]", labels[-1]) is not None)


def parse_mirrors(text):
    """`code: domain` pairs separated by commas, semicolons or newlines, as the Launchers read them.

    Maps each lowercase two-letter region to its mirror domain; an empty domain means gizlet.io.
    """
    table = {}
    for entry in re.split(r"[,;\r\n]", text):
        entry = entry.strip()
        if not entry:
            continue
        code, colon, domain = entry.partition(":")
        code, domain = code.strip().lower(), domain.strip().lower()
        if not colon or not re.fullmatch(r"[a-z]{2}", code) or code in table:
            return None
        if domain and not valid_domain(domain):
            return None
        table[code] = domain
    return table


def parse_doh(raw):
    """The mirror table from a DNS-over-HTTPS JSON answer for the sites.gizlet.io TXT record."""
    response = parse_json(raw)
    if not isinstance(response, dict) or response.get("Status") != 0 or response.get("TC"):
        return None
    answers = [answer for answer in response.get("Answer") or []
               if isinstance(answer, dict) and answer.get("type") == 16
               and str(answer.get("name", "")).rstrip(".").lower() == TXT_HOST]
    if len(answers) != 1:
        return None
    text = txt_text(str(answers[0].get("data", "")))
    return parse_mirrors(text) if text is not None else None


def mirror_table():
    for url in DOH_RESOLVERS:
        try:
            _, raw = fetch("GET", url, headers={"Accept": "application/dns-json"}, timeout=LOOKUP_TIMEOUT, gizlet=False)
        except Failure:
            continue
        table = parse_doh(raw)
        if table is not None:
            return table
    return None


def parse_region(raw):
    """The lowercase two-letter region from an api.myip.la or myip.ipip.net answer."""
    data = parse_json(raw)
    if not isinstance(data, dict):
        return None
    location = data.get("location")
    if isinstance(location, dict):
        code = str(location.get("country_code") or "").lower()
        return code if re.fullmatch(r"[a-z]{2}", code) else None
    payload = data.get("data")
    if data.get("ret") == "ok" and isinstance(payload, dict) and isinstance(payload.get("location"), list):
        names = [str(name).strip() for name in payload["location"]] + ["", ""]
        if names[0] in ("中国", "China"):
            for name, code in (("香港", "hk"), ("澳门", "mo"), ("台湾", "tw")):
                if name in names[1]:
                    return code
            return "cn"
    return None


def detect_region():
    for url in REGION_LOOKUPS:
        try:
            _, raw = fetch("GET", url, timeout=LOOKUP_TIMEOUT, gizlet=False)
        except Failure:
            continue
        region = parse_region(raw)
        if region:
            return region
    return None


def discover_site():
    if reachable(DEFAULT_SITE):
        return DEFAULT_SITE
    print(f"{DEFAULT_SITE} did not answer within {PROBE_TIMEOUT} s; looking up its mirrors.", file=sys.stderr)
    table = mirror_table()
    if table is None:
        raise Failure(f"Cannot reach {DEFAULT_SITE} or read its mirror list ({TXT_HOST} over DNS-over-HTTPS); "
                      "check the connection, or set GIZLET_SITE to a Gizlet site such as https://gizlet.cc.")
    region = detect_region()
    candidates = [table[region]] if region and table.get(region) else []
    candidates += sorted({host for host in table.values() if host and host != "gizlet.io"} - set(candidates))
    for host in candidates:
        if reachable(f"https://{host}"):
            return f"https://{host}"
    listed = ", ".join(candidates) or "none listed"
    raise Failure(f"Cannot reach {DEFAULT_SITE} or its mirrors ({listed}); check the connection, or set GIZLET_SITE.")


def resolve_site(config):
    override = os.environ.get("GIZLET_SITE", "").strip()
    if override:
        site = normalize_site(override, allow_http=True)
        if not site:
            raise Failure(f"GIZLET_SITE={override!r} is not a site origin such as https://gizlet.cc.")
        return site, "env"
    remembered = normalize_site(str(config.get("site") or ""), allow_http=False)
    if remembered:
        return remembered, "remembered"
    return discover_site(), "discovered"


# gizlet.toml

def top_level(lines):
    """Returns (index of the first table header, indices of lines that start outside strings and arrays)."""
    quote, depth, starts = None, 0, set()
    for index, line in enumerate(lines):
        if quote is None and depth == 0:
            if TABLE_HEADER.fullmatch(line):
                return index, starts
            starts.add(index)
        quote, depth = scan(line, quote, depth)
    return len(lines), starts


def scan(line, quote, depth):
    """Follows strings, comments and brackets through one line of TOML."""
    i = 0
    while i < len(line):
        if quote:
            if quote in ('"', '"""') and line[i] == "\\":
                i += 2
            elif line.startswith(quote, i):
                i += len(quote)
                quote = None
            else:
                i += 1
            continue
        if line[i] == "#":
            break
        opener = next((mark for mark in ('"""', "'''", '"', "'") if line.startswith(mark, i)), None)
        if opener:
            quote = opener
            i += len(opener)
            continue
        if line[i] in "[{":
            depth += 1
        elif line[i] in "]}":
            depth -= 1
        i += 1
    if quote in ('"', "'"):
        quote = None
    return quote, depth


class Project:
    def __init__(self, root):
        self.root = root.resolve()
        self.path = self.root / "gizlet.toml"
        if not self.path.is_file():
            raise Failure(f"No gizlet.toml in {self.root}; run from the project directory or pass --project DIR.")
        try:
            self.text = self.path.read_bytes().decode("utf-8")
            self.spec = tomllib.loads(self.text)
        except UnicodeDecodeError:
            raise Failure("gizlet.toml is not UTF-8; save it as UTF-8, then run again.") from None
        except tomllib.TOMLDecodeError as error:
            raise Failure(f"gizlet.toml does not parse: {error}; fix it, then run again.") from None

    def key(self):
        """The hosted key with its owner and slug, or a Failure that says what to do."""
        hosted = self.spec.get("hosted")
        if hosted is None:
            raise Failure("gizlet.toml has no hosted key; run create SLUG first (the route is chosen as references/release.md describes).")
        match = KEY.fullmatch(hosted) if isinstance(hosted, str) else None
        if not match or match.group(2) in (".", ".."):
            raise Failure(f"hosted = {hosted!r} in gizlet.toml is not gizlet.io/<owner>/<slug> in lower case; fix it (status lists your hosted gizlets).")
        return hosted, match.group(1), match.group(2)

    def write(self, text, expected):
        try:
            parsed = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            parsed = None
        if parsed != expected:
            return False
        self.path.write_bytes(text.encode("utf-8"))
        self.text, self.spec = text, parsed
        return True

    def set_hosted(self, key):
        if self.spec.get("hosted") == key:
            return
        lines = self.text.splitlines(keepends=True)
        end, starts = top_level(lines)
        newline = "\r\n" if "\r\n" in self.text else "\n"
        versions = [i for i in sorted(starts) if i < end and VERSION_LINE.match(lines[i])]
        at = versions[0] + 1 if versions else end
        if at > 0 and not lines[at - 1].endswith("\n"):
            lines[at - 1] += newline
        lines.insert(at, f'hosted = "{key}"{newline}')
        if not self.write("".join(lines), {**self.spec, "hosted": key}):
            raise Failure(f'Could not add hosted to gizlet.toml; add the line hosted = "{key}" before its first table by hand.')

    def sync_version(self, version):
        """Writes the server's next version into gizlet.toml's version."""
        if not isinstance(version, str) or not PLAIN_VERSION.fullmatch(version) or self.spec.get("version") == version:
            return
        old = self.spec.get("version")
        lines = self.text.splitlines(keepends=True)
        end, starts = top_level(lines)
        for i in sorted(starts):
            match = VERSION_LINE.match(lines[i]) if i < end else None
            if match:
                quote = match.group(2)
                lines[i] = f"{match.group(1)}{quote}{version}{quote}{lines[i][match.end():]}"
                break
        if self.write("".join(lines), {**self.spec, "version": version}):
            print(f"gizlet.toml: version {old} -> {version}, the server's next version.")
        else:
            warn(f'set version = "{version}" in gizlet.toml by hand; it is the server\'s next version.')


def canonical(path):
    return isinstance(path, str) and not path.startswith("/") and "\\" not in path and all(
        part not in ("", ".", "..") for part in path.split("/"))


def sha256_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def human(size):
    if size < 1024:
        return f"{size} B"
    if size < 1048576:
        return f"{size / 1024:.0f} KiB"
    return f"{size / 1048576:.1f} MiB"


# The session: settings, site, credential and API calls.

class Session:
    def __init__(self, args):
        self.args = args
        self.config = load_config()
        self._site = None
        self.site_source = None
        self.rediscovered = False

    @property
    def site(self):
        if self._site is None:
            self._site, self.site_source = resolve_site(self.config)
            if self.site_source == "discovered":
                self.config["site"] = self._site
                save_config(self.config)
                print(f"Using {self._site}; it is remembered in {config_path()}.", file=sys.stderr)
        return self._site

    def token(self):
        key = os.environ.get("GIZLET_API_KEY", "").strip()
        if key:
            return key
        token = self.config.get("token")
        if not isinstance(token, str) or not token:
            raise Failure("Not signed in; run login and have the user click Allow in the browser, or set GIZLET_API_KEY to a key with the publish scope.")
        return token

    def project(self, required=True):
        root = Path(self.args.project)
        if not required and not (root / "gizlet.toml").is_file():
            return None
        return Project(root)

    def call(self, method, path, *, body=None, data=None, auth=True, timeout=API_TIMEOUT, content_type=None):
        headers = {"Authorization": f"Bearer {self.token()}"} if auth else {}
        if content_type:
            headers["Content-Type"] = content_type
        site = self.site
        try:
            return fetch(method, site + path, body=body, data=data, headers=headers, timeout=timeout)
        except Unreachable as error:
            if self.site_source != "remembered" or self.rediscovered:
                raise Unreachable(f"Cannot reach {site} ({error}); check the connection, or set GIZLET_SITE to another Gizlet site such as https://gizlet.cc.") from None
        # The remembered site stopped answering: choose again once.
        self.rediscovered = True
        self.config.pop("site", None)
        self._site = None
        if self.site == site:
            raise Unreachable(f"Cannot reach {site}; check the connection, or set GIZLET_SITE to another Gizlet site.")
        print(f"{site} did not answer; switched to {self.site}.", file=sys.stderr)
        return self.call(method, path, body=body, data=data, auth=auth, timeout=timeout, content_type=content_type)

    def json(self, method, path, body=None, auth=True):
        _, raw = self.call(method, path, body=body, auth=auth)
        answer = parse_json(raw)
        if answer is None:
            answer = {}
        if not isinstance(answer, dict):
            raise Failure(f"{self.site} answered {method} {path} with something other than a JSON object; run again later.")
        return answer

    def link(self, path):
        return f"{self.site}/{path}"


def hosted_path(owner, slug):
    return f"/api/v1/gizlets/gizlet.io/{owner}/{slug}"


# login

def open_browser(url):
    try:
        return webbrowser.open(url)
    except webbrowser.Error:
        return False


def cmd_login(session, args):
    if os.environ.get("GIZLET_API_KEY"):
        print("Note: GIZLET_API_KEY is set, so other commands use it instead of the token from this login.")
    site = session.site
    pending = session.config.get("pending")
    now = time.time()
    if (isinstance(pending, dict) and pending.get("site") == site and pending.get("client") == CLIENT_ID
            and float(pending.get("expires_at") or 0) > now + 15):
        print("Resuming the authorization started earlier.")
        opened = False
    else:
        answer = session.json("POST", "/api/v1/auth/device/code", {"client_id": CLIENT_ID}, auth=False)
        if not answer.get("device_code") or not answer.get("user_code"):
            raise Failure(f"{site} did not start a device authorization; run login again later.")
        uri = answer.get("verification_uri") or f"{site}/device"
        pending = {
            "site": site,
            "client": CLIENT_ID,
            "device_code": answer["device_code"],
            "user_code": answer["user_code"],
            "verification_uri": uri,
            "verification_uri_complete": answer.get("verification_uri_complete") or uri,
            "interval": int(answer.get("interval") or 5),
            "expires_at": now + int(answer.get("expires_in") or 900),
        }
        session.config["pending"] = pending
        save_config(session.config)
        opened = open_browser(pending["verification_uri_complete"])
    minutes = max(1, round((pending["expires_at"] - now) / 60))
    print(f"Authorize at {pending['verification_uri_complete']}")
    print(f"Code: {pending['user_code']} (check that the page shows the same code, then click Allow; it expires in about {minutes} min)")
    print("Opened it in the default browser." if opened else f"If the page did not open, go to {pending['verification_uri']} and enter the code.")
    print("Waiting for approval...")
    interval = max(1, int(pending["interval"]))
    while time.time() < pending["expires_at"]:
        time.sleep(interval)
        body = {"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "device_code": pending["device_code"], "client_id": CLIENT_ID}
        try:
            answer = session.json("POST", "/api/v1/auth/device/token", body, auth=False)
            error = answer.get("error") if not answer.get("access_token") else None
            code = error.get("code") if isinstance(error, dict) else error
        except ApiError as failure:
            code, answer = failure.code, None
            if code not in ("authorization_pending", "slow_down", "access_denied", "expired_token"):
                raise
        except Unreachable:
            continue
        if code == "authorization_pending":
            continue
        if code == "slow_down":
            interval += 5
            continue
        if code or not answer or not answer.get("access_token"):
            session.config.pop("pending", None)
            save_config(session.config)
            raise Failure(describe(code, "") if code else f"{site} approved no token; run login again.")
        session.config["token"] = answer["access_token"]
        session.config.pop("pending", None)
        if session.site_source != "env":
            session.config["site"] = site
        save_config(session.config)
        print(f"Signed in on {site}. The publish-only token is stored in {config_path()}.")
        return 0
    session.config.pop("pending", None)
    save_config(session.config)
    raise Failure(describe("expired_token", ""))


def cmd_logout(session, args):
    had = bool(session.config.pop("token", None)) | bool(session.config.pop("pending", None))
    save_config(session.config)
    print("Signed out; the token is forgotten." if had else "Not signed in.")
    print("The user can also revoke this computer in the account's device list at gizlet.io.")
    if os.environ.get("GIZLET_API_KEY"):
        print("GIZLET_API_KEY is still set in the environment, so commands keep using it.")
    return 0


# create

def adopt(session, project, key_of):
    """Links gizlet.toml to the caller's hosted gizlet with the same id, if there is one."""
    listing = session.json("GET", "/api/v1/hosted")
    for gizlet in listing.get("gizlets") or []:
        if isinstance(gizlet, dict) and gizlet.get("id") == project.spec.get("id") and KEY.fullmatch(str(gizlet.get("repo"))):
            project.set_hosted(gizlet["repo"])
            print(f"{gizlet['repo']} already exists for {project.spec.get('id')} ({key_of}); gizlet.toml now has hosted = \"{gizlet['repo']}\".")
            project.sync_version(gizlet.get("version"))
            return True
    return False


def cmd_create(session, args):
    project = session.project()
    slug = args.slug
    hosted = project.spec.get("hosted")
    if hosted is not None:
        raise Failure(f"gizlet.toml already has hosted = {hosted!r}; this project is created. Use upload, or status to see it.")
    if not SLUG.fullmatch(slug) or slug in (".", ".."):
        raise Failure(describe("bad_slug", f"{slug!r} is not a valid slug"))
    body = {"slug": slug.lower(), "id": project.spec.get("id"), "name": project.spec.get("name")}
    version = project.spec.get("version")
    if isinstance(version, str) and PLAIN_VERSION.fullmatch(version):
        body["version"] = version
    else:
        print(f"gizlet.toml's version {version!r} is not X.Y.Z, so the hosted gizlet starts at 0.1.0.")
    session.token()
    try:
        state = session.json("POST", "/api/v1/hosted", body)
    except ApiError as error:
        if error.code in ("exists", "id_taken") and adopt(session, project, error.code):
            return 0
        raise
    key = state.get("repo")
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise Failure(f"{session.site} created the gizlet but answered no key; run status to find it and add hosted to gizlet.toml.")
    project.set_hosted(key)
    print(f"Created {key}. gizlet.toml now has hosted = \"{key}\"; commit it.")
    project.sync_version(state.get("version"))
    if state.get("share_url"):
        print(f"Share page: {state['share_url']}")
    print("Next: build every package, then run upload.")
    return 0


# upload

def store_file(root, relative):
    if not canonical(relative):
        raise Failure(f"gizlet.toml names {relative!r}, which is not a path inside the project; fix it.")
    path = root / relative
    if not path.is_file():
        raise Failure(f"gizlet.toml names {relative}, which is not a file in {root}; add it or fix the path.")
    return {"path": path, "name": relative, "relative": relative, "size": path.stat().st_size, "sha256": sha256_of(path)}


def read_manifest(path):
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read("manifest.json"))


def choose_packages(project, dist, declared):
    if not dist.is_dir():
        raise Failure(f"{dist} does not exist; build the packages with ./scripts/dev.sh package, or pass --dist DIR.")
    newest = {}
    for path in sorted(dist.glob("*.gzl")):
        try:
            manifest = read_manifest(path)
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
            warn(f"skipping {path.name}: no readable manifest.json ({error}).")
            continue
        if not isinstance(manifest, dict):
            warn(f"skipping {path.name}: manifest.json is not an object.")
            continue
        if manifest.get("id") != project.spec.get("id"):
            warn(f"skipping {path.name}: it is a package of {manifest.get('id')}, not {project.spec.get('id')}.")
            continue
        pair = (manifest.get("target"), manifest.get("tier"))
        modified = path.stat().st_mtime
        if pair not in newest or modified > newest[pair][0]:
            newest[pair] = (modified, path)
    wanted = [(package.get("target"), package.get("tier")) for package in declared if isinstance(package, dict)]
    missing = [f"{target} {tier}" for target, tier in wanted if (target, tier) not in newest]
    if missing:
        raise Failure(f"{dist} has no .gzl for {', '.join(missing)}; build them with ./scripts/dev.sh package, then upload again.")
    for target, tier in sorted(newest.keys() - set(wanted), key=str):
        warn(f"ignoring {newest[(target, tier)][1].name}: gizlet.toml declares no {target} {tier} package.")
    chosen = []
    for target, tier in wanted:
        path = newest[(target, tier)][1]
        print(f"Package {target} {tier}: {path.name}")
        chosen.append({"path": path, "name": path.name, "target": target, "tier": tier,
                       "size": path.stat().st_size, "sha256": sha256_of(path)})
    return chosen


def put_part(session, path, data, label):
    for attempt in range(1, PART_ATTEMPTS + 1):
        try:
            session.call("PUT", path, data=data, content_type="application/octet-stream", timeout=PART_TIMEOUT)
            return
        except ApiError as error:
            if error.status not in RETRYABLE or attempt == PART_ATTEMPTS:
                raise
            reason = f"HTTP {error.status}"
        except Unreachable as error:
            if attempt == PART_ATTEMPTS:
                raise
            reason = str(error)
        delay = 2 * attempt
        print(f"  {label} failed ({reason}); retrying in {delay} s.", file=sys.stderr)
        time.sleep(delay)


def send(session, base, missing, blobs, part_size):
    for item in missing:
        sha = item.get("sha256") if isinstance(item, dict) else item
        blob = blobs.get(sha)
        if blob is None:
            raise Failure(f"{session.site} asked for {sha}, which is not part of this upload; run upload again.")
        size = blob["size"]
        parts = int(item.get("parts") or 0) if isinstance(item, dict) else 0
        parts = parts or max(1, math.ceil(size / part_size))
        print(f"Uploading {blob['name']} ({human(size)}, {parts} part{'s' if parts != 1 else ''}).")
        for part in range(1, parts + 1):
            offset = (part - 1) * part_size
            length = max(0, min(part_size, size - offset))
            with blob["path"].open("rb") as file:
                file.seek(offset)
                data = file.read(length)
            if len(data) != length:
                raise Failure(f"{blob['name']} changed while uploading; run upload again.")
            put_part(session, f"{base}/blobs/{sha}/{part}", data, f"{blob['name']} part {part}/{parts}")


def submit(session, base, build, blobs, part_size):
    for attempt in (1, 2):
        try:
            return session.json("POST", f"{base}/builds/{build}/submit", {})
        except ApiError as error:
            if error.code != "incomplete" or attempt == 2:
                raise
            left = error.field("missing") or []
            print(f"{session.site} is still missing {len(left)} file(s); sending them again.", file=sys.stderr)
            send(session, base, left, blobs, part_size)
    raise AssertionError("unreachable")


def find_build(state, tag):
    for build in state.get("builds") or []:
        if isinstance(build, dict) and build.get("tag") == tag:
            return build
    return None


def wait_for(session, base, tag):
    """Polls the builds until tag is ready or failed, for at most WAIT_SECONDS."""
    deadline = time.monotonic() + WAIT_SECONDS
    shown = None
    while True:
        state = session.json("GET", f"{base}/builds")
        build = find_build(state, tag)
        status = build.get("status") if build else "not listed yet"
        if status != shown:
            print(f"{tag}: {status}")
            shown = status
        if status in ("ready", "failed") or time.monotonic() >= deadline:
            return state, build
        time.sleep(POLL_SECONDS)


def build_error(error):
    if isinstance(error, dict):
        code, message = error.get("code"), error.get("message") or ""
        return describe(code, message) if code else message or json.dumps(error)
    return str(error) if error else "no reason given; run status."


def require_ready(build, tag):
    status = build.get("status") if build else None
    if status == "ready":
        return
    if status == "failed":
        raise Failure(f"{tag} failed its checks: {build_error(build.get('error'))}")
    raise Failure(f"{tag} is still {status or 'not listed'} after {WAIT_SECONDS // 60} minutes; run status later to see the result.")


def print_links(session, state):
    if state.get("share_url"):
        print(f"Share page: {state['share_url']}")
    if state.get("short_link"):
        print(f"Short link: {session.link(state['short_link'])}")


def cmd_upload(session, args):
    project = session.project()
    key, owner, slug = project.key()
    base = hosted_path(owner, slug)
    session.token()
    inspected = session.json("POST", "/api/v1/hosted/inspect", {"gizlet_toml": project.text}, auth=False)
    files = [store_file(project.root, path) for path in inspected.get("files") or []]
    dist = Path(args.dist) if args.dist else project.root / "dist"
    packages = choose_packages(project, dist.resolve(), inspected.get("packages") or [])
    request = {
        "gizlet_toml": project.text,
        "files": [{"path": item["relative"], "size": item["size"], "sha256": item["sha256"]} for item in files],
        "packages": [{"target": item["target"], "tier": item["tier"], "size": item["size"], "sha256": item["sha256"]} for item in packages],
    }
    opened = session.json("POST", f"{base}/builds", request)
    build, tag, part_size = opened.get("build"), opened.get("tag"), int(opened.get("part_size") or 0)
    if not build or not tag or part_size <= 0:
        raise Failure(f"{session.site} opened no usable build; run upload again later.")
    print(f"Opened build #{build} ({tag}) of {key}.")
    base_version = DEV_VERSION.fullmatch(str(opened.get("version") or ""))
    if base_version:
        project.sync_version(base_version.group(1))
    blobs = {item["sha256"]: item for item in files + packages}
    missing = opened.get("missing") or []
    if missing:
        send(session, base, missing, blobs, part_size)
    else:
        print(f"{session.site} already has every file of this build.")
    submitted = submit(session, base, build, blobs, part_size)
    if submitted.get("status_url"):
        print(f"Checking: {submitted['status_url']}")
    state, entry = wait_for(session, base, tag)
    require_ready(entry, tag)
    platforms = ", ".join(entry.get("platforms") or [])
    print(f"Build #{build} ({tag}) is ready on the dev channel" + (f": {platforms}." if platforms else "."))
    print_links(session, {**submitted, **state})
    project.sync_version(state.get("version"))
    return 0


# stable, version, status

def hosted_state(session):
    project = session.project()
    key, owner, slug = project.key()
    session.token()
    return project, key, hosted_path(owner, slug)


def cmd_stable(session, args):
    project, key, base = hosted_state(session)
    state = session.json("GET", f"{base}/builds")
    project.sync_version(state.get("version"))
    number = args.build
    if number is None:
        latest = next((build for build in state.get("builds") or [] if isinstance(build, dict) and build.get("role") == "latest"), None)
        if latest is None:
            raise Failure("There is no ready dev build to publish yet; run upload first.")
        number = latest.get("build")
    answer = session.json("POST", f"{base}/stable", {"build": number})
    tag = answer.get("tag")
    if not tag:
        raise Failure(f"{session.site} accepted the stable release but answered no tag; run status.")
    print(f"Publishing {answer.get('from') or f'build #{number}'} as {tag}.")
    state, entry = wait_for(session, base, tag)
    require_ready(entry, tag)
    print(f"{tag} is ready on the stable channel.")
    print_links(session, state)
    next_version = answer.get("next_version") or state.get("version")
    project.sync_version(next_version)
    if next_version:
        print(f"Next version: {next_version}.")
    return 0


def cmd_version(session, args):
    if not PLAIN_VERSION.fullmatch(args.version):
        raise Failure(f"{args.version} is not a plain version X.Y.Z, such as 0.3.0.")
    project, key, base = hosted_state(session)
    answer = session.json("PUT", f"{base}/version", {"version": args.version})
    version = answer.get("version") or args.version
    project.sync_version(version)
    after = f"; the next upload is v{version}-dev.{answer['next_build']}" if answer.get("next_build") else ""
    print(f"Next version of {key}: {version}{after}.")
    return 0


def show_state(session, state):
    print(f"{state.get('repo')}  {state.get('name') or ''} ({state.get('id')})")
    print_links(session, state)
    visibility = state.get("visibility")
    if visibility:
        reason = state.get("visibility_reason")
        print(f"Visibility: {visibility}" + (f" ({reason})" if reason else ""))
    print(f"Next version: {state.get('version')}, next build #{state.get('next_build')}")
    print(f"Stable: {state.get('stable') or '-'}   Dev: {state.get('dev') or '-'}")
    github = state.get("github")
    if isinstance(github, dict) and github.get("repo"):
        print(f"GitHub: {github['repo']} (its pushes to the default branch upload dev builds)")
    else:
        print("GitHub: not bound (the user can bind a repository in the publish console)")
    builds = [build for build in state.get("builds") or [] if isinstance(build, dict)]
    if not builds:
        print("Builds: none yet; run upload.")
        return
    print("Builds:")
    for build in builds:
        source = build.get("source") if isinstance(build.get("source"), dict) else {}
        commit = str(source.get("commit") or "")[:7]
        origin = " ".join(filter(None, (source.get("kind"), commit)))
        flags = "promotable" if build.get("promotable") else ""
        line = f"  #{build.get('build')}  {build.get('tag')}  {build.get('status')}  {build.get('role')}  {flags}  {origin}  {build.get('created_at') or ''}"
        print(re.sub(r" {3,}", "  ", line).rstrip())
        if build.get("status") == "failed":
            print(f"      {build_error(build.get('error'))}")


def cmd_status(session, args):
    project = session.project(required=False)
    credential = "GIZLET_API_KEY" if os.environ.get("GIZLET_API_KEY") else f"token in {config_path()}"
    session.token()
    print(f"Site: {session.site} ({session.site_source})   Credential: {credential}")
    if project and project.spec.get("hosted") is not None:
        key, owner, slug = project.key()
        state = session.json("GET", f"{hosted_path(owner, slug)}/builds")
        show_state(session, state)
        project.sync_version(state.get("version"))
        return 0
    if project:
        print("gizlet.toml has no hosted key, so this project is not a hosted gizlet yet (create SLUG makes it one).")
    gizlets = [gizlet for gizlet in session.json("GET", "/api/v1/hosted").get("gizlets") or [] if isinstance(gizlet, dict)]
    if not gizlets:
        print("This account has no hosted gizlets yet.")
    for gizlet in gizlets:
        print(f"{gizlet.get('repo')}  {gizlet.get('name') or ''}  id {gizlet.get('id')}  next {gizlet.get('version')}"
              f"  stable {gizlet.get('stable') or '-'}  dev {gizlet.get('dev') or '-'}  {gizlet.get('share_url') or ''}".rstrip())
    return 0


COMMANDS = {
    "login": cmd_login,
    "create": cmd_create,
    "upload": cmd_upload,
    "stable": cmd_stable,
    "version": cmd_version,
    "status": cmd_status,
    "logout": cmd_logout,
}


def parser():
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--project", default=argparse.SUPPRESS, help="the project directory, with gizlet.toml (default: the current directory)")
    main = argparse.ArgumentParser(prog="gizlet-publish.py", description=__doc__.split("\n\n")[0],
                                   epilog="See references/release-local.md.")
    main.add_argument("--project", default=".", help="the project directory, with gizlet.toml (default: the current directory)")
    commands = main.add_subparsers(dest="command", required=True, metavar="COMMAND")
    commands.add_parser("login", parents=[shared], help="authorize this computer in the browser")
    create = commands.add_parser("create", parents=[shared], help="create the hosted gizlet and write hosted into gizlet.toml")
    create.add_argument("slug", metavar="SLUG", help="its name under your handle: letters, digits, '.', '-', '_'")
    upload = commands.add_parser("upload", parents=[shared], help="upload a dev build and wait for its checks")
    upload.add_argument("--dist", metavar="DIR", help="where the .gzl packages are (default: dist in the project)")
    stable = commands.add_parser("stable", parents=[shared], help="publish a kept dev build as the stable release")
    stable.add_argument("--build", type=int, metavar="N", help="the build number (default: the latest dev build)")
    version = commands.add_parser("version", parents=[shared], help="raise the next version")
    version.add_argument("version", metavar="X.Y.Z")
    commands.add_parser("status", parents=[shared], help="show versions and builds, or list your hosted gizlets")
    commands.add_parser("logout", parents=[shared], help="forget the stored token")
    return main


def main(argv=None):
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass
    args = parser().parse_args(argv)
    session = Session(args)
    try:
        return COMMANDS[args.command](session, args) or 0
    except Failure as failure:
        print(f"gizlet-publish: {failure}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("gizlet-publish: interrupted; run the command again (login resumes its code while it is valid).", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
