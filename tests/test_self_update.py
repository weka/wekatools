import hashlib
import http.client
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from wekatools import cli, self_update

NEW_BINARY = b"#!/bin/sh\necho new\n"


def _release(binary: bytes = NEW_BINARY, digest: str | None = None) -> dict[str, Any]:
    digest = digest or "sha256:" + hashlib.sha256(binary).hexdigest()
    base = "https://example.test/v9.0.0"
    return {
        "tag_name": "v9.0.0",
        "assets": [
            {"name": "wekatools-linux-x86_64", "browser_download_url": f"{base}/bin-x86", "digest": digest},
            {"name": "wekatools-linux-aarch64", "browser_download_url": f"{base}/bin-arm", "digest": digest},
            {"name": "wekatools-9.0.0-py3-none-any.whl", "browser_download_url": f"{base}/wheel", "digest": digest},
        ],
    }


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """What the fake GitHub serves: the latest release, and the bytes behind each download URL."""
    files = {"https://example.test/v9.0.0/bin-x86": NEW_BINARY, "https://example.test/v9.0.0/bin-arm": b"arm"}
    state: dict[str, Any] = {"release": _release(), "files": files}

    def fetch(url: str, accept: str) -> bytes:
        if url == self_update.LATEST_RELEASE_URL:
            return json.dumps(state["release"]).encode()
        return state["files"][url]

    monkeypatch.setattr(self_update, "_fetch", fetch)
    monkeypatch.setattr(self_update, "__version__", "1.0.0")
    monkeypatch.setattr(self_update.sys, "platform", "linux")
    monkeypatch.setattr(self_update.platform, "machine", lambda: "x86_64")
    return state


@pytest.fixture
def scie(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    binary = tmp_path / "wekatools-linux-x86_64"
    binary.write_bytes(b"old")
    binary.chmod(0o755)
    monkeypatch.setenv("SCIE", str(binary))
    return binary


def test_listed_in_help() -> None:
    assert "self-update" in CliRunner().invoke(cli.cli, ["--help"]).output


def test_replaces_the_binary_with_the_verified_release(served: dict[str, Any], scie: Path) -> None:
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 0, result.output
    assert "1.0.0 -> 9.0.0" in result.output
    assert scie.read_bytes() == NEW_BINARY
    assert scie.stat().st_mode & 0o777 == 0o755
    assert [p.name for p in scie.parent.iterdir()] == [scie.name]


def test_keeps_the_binary_permissions(served: dict[str, Any], scie: Path) -> None:
    scie.chmod(0o744)
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 0, result.output
    assert scie.stat().st_mode & 0o7777 == 0o744


@pytest.fixture
def other_group(scie: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[int, int]:
    """Makes the binary look owned by another group, as only root could really chown it."""
    real_stat = os.stat

    def stat(path: Any, *args: Any, **kwargs: Any) -> Any:
        st = real_stat(path, *args, **kwargs)
        if Path(path) == scie:
            return os.stat_result((st.st_mode, *st[1:4], st.st_uid, st.st_gid + 1, *st[6:]))
        return st

    monkeypatch.setattr(self_update.os, "stat", stat)
    return real_stat(scie).st_uid, real_stat(scie).st_gid + 1


def test_keeps_the_binary_owner_and_group(
    served: dict[str, Any], scie: Path, other_group: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    chowned: list[tuple[int, int]] = []
    monkeypatch.setattr(self_update.os, "chown", lambda path, uid, gid: chowned.append((uid, gid)))
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 0, result.output
    assert chowned == [other_group]


def test_ownership_it_cannot_keep_leaves_the_binary_alone(
    served: dict[str, Any], scie: Path, other_group: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    def chown(path: Any, uid: int, gid: int) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(self_update.os, "chown", chown)
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 1
    assert f"cannot replace {scie.resolve()}" in result.output and "nothing was changed" in result.output
    assert scie.read_bytes() == b"old"
    assert [p.name for p in scie.parent.iterdir()] == [scie.name]


def test_cut_off_download_is_a_clean_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class Response:
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *exc: object) -> None:
            pass

        def read(self) -> bytes:
            raise http.client.IncompleteRead(b"partial", 100)

    monkeypatch.setattr(self_update.urllib.request, "urlopen", lambda request, timeout: Response())
    monkeypatch.setattr(self_update, "__version__", "1.0.0")
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 1
    assert "cannot reach GitHub for the latest release: IncompleteRead" in result.output


@pytest.mark.parametrize("machine", ["aarch64", "arm64"])
def test_arm_downloads_the_aarch64_binary(
    served: dict[str, Any], scie: Path, monkeypatch: pytest.MonkeyPatch, machine: str
) -> None:
    served["release"] = _release(binary=b"arm")
    monkeypatch.setattr(self_update.platform, "machine", lambda: machine)
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 0, result.output
    assert scie.read_bytes() == b"arm"


def test_digest_mismatch_leaves_the_binary_alone(served: dict[str, Any], scie: Path) -> None:
    served["release"] = _release(digest="sha256:" + "0" * 64)
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 1
    assert "does not match its sha256 digest" in result.output
    assert scie.read_bytes() == b"old"


def test_up_to_date_changes_nothing(served: dict[str, Any], scie: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(self_update, "__version__", "9.0.1.dev2+gabc")
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 0
    assert "up to date" in result.output
    assert scie.read_bytes() == b"old"


def test_check_only_reports(served: dict[str, Any], scie: Path) -> None:
    result = CliRunner().invoke(cli.cli, ["self-update", "--check"])
    assert result.exit_code == 0
    assert "9.0.0 is available" in result.output
    assert scie.read_bytes() == b"old"


def test_unreleased_architecture_is_an_error(
    served: dict[str, Any], scie: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(self_update.platform, "machine", lambda: "riscv64")
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 1
    assert "no wekatools binary is released for linux riscv64" in result.output
    assert scie.read_bytes() == b"old"


def test_pip_install_upgrades_with_the_release_wheel(served: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SCIE", raising=False)
    calls: list[list[str]] = []

    def run(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(self_update.subprocess, "run", run)
    result = CliRunner().invoke(cli.cli, ["self-update"])
    assert result.exit_code == 0, result.output
    assert calls == [[self_update.sys.executable, "-m", "pip", "install", "https://example.test/v9.0.0/wheel"]]
