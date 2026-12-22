"""Finds the Luau type checker (luau-lsp), and downloads a pinned, hash-checked copy the first time it is needed."""

import glob
import hashlib
import io
import os
import platform
import shutil
import sys
import tempfile
import threading
import urllib.request
import zipfile

from core import DATA, config, log

VERSION = "1.71.0"
SITE = "https://github.com/JohnnyMorganz/luau-lsp/releases/download/" + VERSION + "/"
TYPES = (
    "https://raw.githubusercontent.com/JohnnyMorganz/luau-lsp/" + VERSION + "/scripts/globalTypes.None.d.luau",
    "cbc2c2694857635f518d4e187e4345d5832c65a9a4bfc9e91c8d67b28e556984",
)
BUILDS = {
    "win64": "161e790671463b39b2f5060df1846c2e7cb1caa62bb579d0e49c695045cf1693",
    "macos": "612629aebc90b80d5925409d42958bacbca4921879ed01474308af1324dea726",
    "linux-x86_64": "8da6ed202c577bca5907ba40d43eb8f50c8807f427a866622c8831fdc11418c2",
    "linux-arm64": "840f1a91119fccf677bedebc695bc7ec74cb72be130cab890d7dcc733517036b",
}
lock = threading.Lock()
failure = None


def build():
    """The release file for this computer."""
    if sys.platform == "win32":
        return "win64"
    if sys.platform == "darwin":
        return "macos"
    return "linux-arm64" if platform.machine().lower() in ("aarch64", "arm64") else "linux-x86_64"


def find():
    """(program, Roblox definitions) when both are on this PC, else None."""
    settings = config()
    program, types = settings.get("luau_lsp"), settings.get("luau_types")
    if program and types:
        return (program, types) if os.path.isfile(program) and os.path.isfile(types) else None
    for folder in sorted(glob.glob(os.path.join(DATA, "tools", "luau-lsp*")), reverse=True):
        program = os.path.join(folder, "luau-lsp.exe" if sys.platform == "win32" else "luau-lsp")
        types = os.path.join(folder, "globalTypes.None.d.luau")
        if os.path.isfile(program) and os.path.isfile(types):
            return program, types
    return None


def download(url, digest):
    """The file's bytes, refused unless they match the pinned SHA-256."""
    request = urllib.request.Request(url, headers={"User-Agent": "studio-lite"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        data = answer.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("wrong file hash for " + url.rsplit("/", 1)[-1] + ", not installed")
    return data


def install():
    """Downloads the checker into ~/.studio-lite/tools; nothing is left behind when a step fails."""
    name = build()
    package = download(SITE + f"luau-lsp-{name}.zip", BUILDS[name])
    types = download(*TYPES)
    tools = os.path.join(DATA, "tools")
    os.makedirs(tools, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="install-", dir=tools)
    try:
        program = "luau-lsp.exe" if name == "win64" else "luau-lsp"
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            member = next(m for m in archive.namelist() if os.path.basename(m) == program)
            with open(os.path.join(folder, program), "wb") as handle:
                handle.write(archive.read(member))
        os.chmod(os.path.join(folder, program), 0o755)
        with open(os.path.join(folder, "globalTypes.None.d.luau"), "wb") as handle:
            handle.write(types)
        os.replace(folder, os.path.join(tools, "luau-lsp-" + VERSION))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def ready():
    """((program, definitions) or None, note for the user). Tries one download per session; "typecheck": false turns it off."""
    global failure
    if not config().get("typecheck", True):
        return None, ""
    with lock:
        tools = find()
        if tools or failure:
            return tools, ""
        try:
            install()
            log("installed luau-lsp " + VERSION)
            return find(), f"\n[installed type checker luau-lsp {VERSION}]"
        except Exception as error:
            failure = str(error)
            return None, f"\n[type checker not installed: {failure[:160]}; edits are checked without types]"
