"""`wekatools self-update`: replace this wekatools with the latest release."""

import hashlib
import http.client
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

import click

from wekatools import __version__

LATEST_RELEASE_URL = "https://api.github.com/repos/weka/wekatools/releases/latest"

# platform.machine() spellings of each architecture a binary is released for.
_ARCH = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}


def _release_tuple(version: str) -> tuple[int, ...]:
    # Leading X.Y.Z only: a dev build (1.2.4.dev3+g...) counts as the release it leads to.
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version)
    return tuple(int(part) for part in match.groups()) if match else (0, 0, 0)


def _fetch(url: str, accept: str) -> bytes:
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "wekatools"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except http.client.HTTPException as e:
        # A cut-off response (IncompleteRead) is not an OSError; callers handle only that.
        raise OSError(f"{type(e).__name__}: {e}") from e


def _latest_release() -> dict[str, Any]:
    return json.loads(_fetch(LATEST_RELEASE_URL, "application/vnd.github+json"))


def _asset(release: dict[str, Any], name: str) -> dict[str, Any]:
    for asset in release.get("assets", []):
        if asset["name"] == name:
            return asset
    raise click.ClickException(f"release {release['tag_name']} has no {name}")


def _download_verified(asset: dict[str, Any]) -> bytes:
    data = _fetch(asset["browser_download_url"], "application/octet-stream")
    expected = asset.get("digest") or ""
    if not expected.startswith("sha256:"):
        raise click.ClickException(f"{asset['name']} has no sha256 digest to verify it against")
    if hashlib.sha256(data).hexdigest() != expected.removeprefix("sha256:"):
        raise click.ClickException(f"{asset['name']} does not match its sha256 digest; nothing was changed")
    return data


def _binary_name() -> str:
    arch = _ARCH.get(platform.machine().lower())
    if sys.platform != "linux" or arch is None:
        raise click.ClickException(f"no wekatools binary is released for {sys.platform} {platform.machine()}")
    return f"wekatools-linux-{arch}"


def _replace_binary(target: Path, data: bytes) -> None:
    # Written beside the target and renamed over it: the rename is atomic, and the running
    # executable keeps its old inode until it exits.
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        # Same owner and group too, or a binary run through its group (root:operators 0750,
        # updated with sudo) stops running for that group. chown before chmod, as it can clear
        # setuid bits.
        st = target.stat()
        if (os.stat(tmp).st_uid, os.stat(tmp).st_gid) != (st.st_uid, st.st_gid):
            os.chown(tmp, st.st_uid, st.st_gid)
        os.chmod(tmp, st.st_mode & 0o7777)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


@click.command(name="self-update")
@click.option("--check", is_flag=True, help="Only report whether a newer release exists.")
def self_update(check: bool) -> None:
    """Update wekatools, with every tool it carries, to the latest release."""
    try:
        release = _latest_release()
    except OSError as e:
        raise click.ClickException(f"cannot reach GitHub for the latest release: {e}") from e
    latest = release["tag_name"].removeprefix("v")
    if _release_tuple(latest) <= _release_tuple(__version__):
        click.echo(f"wekatools {__version__} is up to date (latest release: {latest})")
        return
    if check:
        click.echo(f"wekatools {latest} is available (this is {__version__})")
        return

    # The scie launcher exports SCIE, its own path, to the Python it runs.
    scie = os.environ.get("SCIE")
    if scie:
        target = Path(scie).resolve()
        if not os.access(target.parent, os.W_OK):
            raise click.ClickException(f"cannot write to {target.parent}; rerun with permission to replace {target}")
        asset = _asset(release, _binary_name())
        click.echo(f"Downloading wekatools {latest}...")
        try:
            data = _download_verified(asset)
        except OSError as e:
            raise click.ClickException(f"download failed: {e}; nothing was changed") from e
        try:
            _replace_binary(target, data)
        except OSError as e:
            raise click.ClickException(f"cannot replace {target}: {e}; nothing was changed") from e
    else:
        wheel = _asset(release, f"wekatools-{latest}-py3-none-any.whl")
        pip = [sys.executable, "-m", "pip", "install", wheel["browser_download_url"]]
        if subprocess.run(pip).returncode:
            raise click.ClickException("pip install failed")
    click.echo(f"Updated wekatools {__version__} -> {latest}")
