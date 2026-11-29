"""The pinned official sing-box and xray binaries: download once, check the
checksum, keep them under .cache/tools/. They are used only to compile .srs
files and to verify the products."""

from __future__ import annotations

import hashlib
import http.client
import io
import os
import platform
import posixpath
import re
import subprocess
import tarfile
import tomllib
import urllib.request
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from rr.fetch import Opener


class ToolError(Exception):
    """An official binary could not be obtained or did not do its job."""


@dataclass(frozen=True)
class ToolPaths:
    sing_box: Path
    xray: Path
    versions: Mapping[str, str]


_TOOLS = ("sing-box", "xray")
_KEYS = ("version", "url", "sha256", "member")
_VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]*")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_TIMEOUT = 300


def _extract(archive: bytes, url: str, member: str) -> bytes:
    try:
        if url.endswith((".tar.gz", ".tgz")):
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
                info = tar.getmember(member)
                if not info.isreg():
                    raise ToolError(f"{member!r} in {url} is not a regular file")
                return tar.extractfile(info).read()
        if url.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
                return bundle.read(member)
    except KeyError:
        raise ToolError(f"{member!r} not found in {url}") from None
    except (tarfile.TarError, zipfile.BadZipFile, EOFError) as exc:
        raise ToolError(f"cannot unpack {url}: {exc}") from None
    raise ToolError(f"unsupported archive type: {url}")


def _install(name: str, spec: Mapping[str, str], executable: Path, opener: Opener) -> None:
    request = urllib.request.Request(spec["url"], headers={"User-Agent": "routing-rules"})
    try:
        with opener(request, timeout=_TIMEOUT) as response:
            archive = response.read()
    except (OSError, http.client.HTTPException) as exc:
        raise ToolError(f"{name}: cannot download {spec['url']}: {exc}") from None
    actual = hashlib.sha256(archive).hexdigest()
    if actual != spec["sha256"]:
        # Nothing is written: a binary that is not the pinned one must never be run.
        raise ToolError(f"{name}: sha256 mismatch for {spec['url']}: "
                        f"expected {spec['sha256']}, got {actual}")
    data = _extract(archive, spec["url"], spec["member"])
    executable.parent.mkdir(parents=True, exist_ok=True)
    partial = executable.with_name(executable.name + ".part")
    partial.write_bytes(data)
    partial.chmod(0o755)
    os.replace(partial, executable)


def ensure_tools(repo_root: Path, *, opener: Opener = urllib.request.urlopen) -> ToolPaths:
    """Return the paths of the pinned binaries, downloading the ones not cached yet."""
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "AMD64"):
        raise ToolError("the pinned official binaries are linux x86-64 only; this machine is "
                        f"{platform.system()} {platform.machine()}")
    with (repo_root / "tools.toml").open("rb") as handle:
        config = tomllib.load(handle)
    paths, versions = {}, {}
    for name in _TOOLS:
        spec = config.get(name)
        if not isinstance(spec, dict) or any(not isinstance(spec.get(key), str) for key in _KEYS):
            raise ToolError(f"tools.toml: [{name}] needs the string keys {', '.join(_KEYS)}")
        if not _VERSION.fullmatch(spec["version"]):
            raise ToolError(f"tools.toml: [{name}] version {spec['version']!r} is not a plain version")
        if not _SHA256.fullmatch(spec["sha256"]):
            raise ToolError(f"tools.toml: [{name}] sha256 must be 64 lower-case hex digits")
        # The checksum is part of the directory name: a cached binary is only
        # ever reused for the exact archive that tools.toml pins.
        executable = (repo_root / ".cache" / "tools" / f"{name}-{spec['version']}-{spec['sha256'][:12]}"
                      / posixpath.basename(spec["member"]))
        if not executable.is_file():
            _install(name, spec, executable, opener)
        paths[name], versions[name] = executable, spec["version"]
    return ToolPaths(sing_box=paths["sing-box"], xray=paths["xray"], versions=versions)


def compile_srs(sing_box: Path, json_path: Path, srs_path: Path) -> None:
    """Compile one sing-box rule set source file to .srs with the official binary."""
    command = [str(sing_box), "rule-set", "compile", "--output", str(srs_path), str(json_path)]
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolError(f"sing-box rule-set compile {json_path}: {exc}") from None
    if result.returncode != 0:
        raise ToolError(f"sing-box rule-set compile {json_path} failed: {result.stderr.strip()}")
