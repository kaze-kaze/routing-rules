"""The whole build: snapshots in, a directory of products out. Offline and deterministic."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path

from rr.adapters import mihomo, mihomo_split, singbox, surge, surge_split, xray
from rr.catalog import (build_catalog, build_manifest, provenance_path, render_overview, render_sources_md,
                        render_taxonomy)
from rr.custom import load_custom
from rr.draft import load_graphs, upstream_folders
from rr.index import render_index
from rr.layers import Built, build_layers
from rr.rawlayer import BuildError, build_raw_layer
from rr.recipes import load_recipes
from rr.sources import load_lock, load_sources
from rr.standard import dump_standard

ADAPTERS = (surge, mihomo, singbox, xray)  # fixed order
MARKER = ".rr-dist"  # empty file that marks a directory as owned by the build
COMPLETE = ".rr-complete"  # written last: the build finished; says "binaries" or "text-only"
BINARY_SUFFIXES = (".srs", ".dat")  # published on the release-bin branch; everything else is text


def _claim_out_dir(out_dir: Path) -> None:
    """Empty out_dir for a new build, but never a directory the build did not create."""
    if out_dir.exists():
        if not out_dir.is_dir():
            raise BuildError(f"output path {out_dir} is not a directory")
        if any(out_dir.iterdir()) and not (out_dir / MARKER).is_file():
            raise BuildError(f"refusing to overwrite {out_dir}: it is not empty and has no {MARKER} file")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    (out_dir / MARKER).write_bytes(b"")


def _write(out_dir: Path, rel: str, data: bytes) -> None:
    path = out_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _binary_checksums(out_dir: Path) -> bytes:
    """One '<sha256>  <path>' line per binary file, sorted by path.

    This file is text and is published with the text files, so a change in
    the binaries alone still shows up as a change of the release branch.
    """
    paths = sorted((Path(dirpath) / filename).relative_to(out_dir).as_posix()
                   for dirpath, _dirnames, filenames in os.walk(out_dir)
                   for filename in filenames if filename.endswith(BINARY_SUFFIXES))
    return "".join(f"{hashlib.sha256((out_dir / rel).read_bytes()).hexdigest()}  {rel}\n"
                   for rel in paths).encode()


def _provenance(built: Built) -> bytes:
    """One 'TYPE<TAB>value<TAB>origin[,origin...]' line per rule, in the order of the standard file.

    The first two columns joined by a comma are the line of the standard
    file: the value of a no-resolve rule ends in ',no-resolve' here too.
    """
    lines = []
    for rule in built.ruleset.rules:
        if "\t" in rule.value:
            raise BuildError(f"{built.ruleset.name}: {rule.kind.value},{rule.value!r} has a tab in it, "
                             "so it cannot be written to a provenance file")
        lines.append(f"{str(rule).replace(',', chr(9), 1)}\t{','.join(built.origins[rule])}\n")
    return "".join(lines).encode()


def _json(obj: object) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()


def build(repo_root: Path, out_dir: Path, *, main_commit: str | None = None,
          compile_srs: Callable[[Path, Path], None] | None = None,
          tool_versions: Mapping[str, str] | None = None) -> dict:
    """Build everything into out_dir and return the catalog.

    compile_srs(json_path, srs_path), when given, is called once per sing-box
    source file in rule set name order. Former addresses reuse that result.
    """
    _claim_out_dir(out_dir)
    sources = load_sources(repo_root / "sources.toml")
    lock = load_lock(repo_root / "sources.lock.json")
    unlocked = [source.id for source in sources if source.id not in lock]
    if unlocked:
        raise BuildError(f"no lock entry for: {', '.join(unlocked)}; run `python3 -m rr fetch` first")
    raw = build_raw_layer(sources, repo_root / "upstream")
    licenses = {source.id: source.license for source in sources}
    recipes = load_recipes(repo_root / "rules")
    layers = build_layers(raw, recipes, load_custom(repo_root / "custom"), licenses)
    # The three layers are the same kind of thing from here on.
    rulesets = sorted((*raw.rulesets, *(built.ruleset for built in layers.built)), key=lambda rs: rs.name)

    for rs in rulesets:
        _write(out_dir, f"standard/{rs.name}.list", dump_standard(rs, license=rs.license_in(licenses)).encode())
    for built in layers.built:
        _write(out_dir, provenance_path(built.ruleset.name), _provenance(built))
    outputs = {}
    for adapter in ADAPTERS:  # adapters see rule sets only, never upstream/, rules/ or custom/
        outputs[adapter.NAME] = adapter.emit_all(rulesets, licenses)
    outputs.update(surge_split.emit_all(rulesets, licenses))  # a domain set and a rule set
    outputs.update(mihomo_split.emit_all(rulesets, licenses))  # one output per behavior
    for output in outputs.values():
        for rel, data in output.files.items():
            _write(out_dir, rel, data)
    if compile_srs is not None:
        refs = outputs[singbox.NAME].refs
        former = {item.ruleset.name: item.alias_of for item in layers.built if item.alias_of}
        for rs in rulesets:
            if rs.name in refs and rs.name not in former:
                compile_srs(out_dir / refs[rs.name]["path"], out_dir / refs[rs.name]["binary"])
        for old, current in former.items():
            if old in refs:
                shutil.copyfile(out_dir / refs[current]["binary"], out_dir / refs[old]["binary"])

    catalog = build_catalog(raw, layers, recipes, outputs, licenses)
    claims = upstream_folders(recipes, load_graphs(sources, repo_root / "upstream"))
    catalog["report"]["upstream_folders"] = {name: list(folders) for name, folders in claims.items()}
    manifest = build_manifest(sources, lock, catalog, main_commit=main_commit,
                              tool_versions=tool_versions or {})
    _write(out_dir, "catalog.json", _json(catalog))
    _write(out_dir, "manifest.json", _json(manifest))
    _write(out_dir, "SOURCES.md", render_sources_md(sources, lock).encode())
    _write(out_dir, "overview.md", render_overview(catalog, sources).encode())
    _write(out_dir, "taxonomy.md", render_taxonomy(recipes, layers, raw).encode())
    for rel, text in render_index(catalog, manifest).items():  # README.md and index/: every rule set, with links
        _write(out_dir, rel, text.encode())
    _write(out_dir, "binaries.sha256", _binary_checksums(out_dir))
    # Last of all: a directory without this file is a build that did not finish.
    _write(out_dir, COMPLETE, b"binaries\n" if compile_srs is not None else b"text-only\n")
    return catalog
