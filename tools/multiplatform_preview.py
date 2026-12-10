#!/usr/bin/env python3
"""Verify this run's legacy build outputs and combine one schema-2 preview (no release)."""
import argparse
import json
import os
from pathlib import Path
import stat
import tempfile
from zipfile import ZipFile

import multiplatform_pack as packer
import plugin


PROVENANCE_LIMIT = 256 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bounded_file(path, limit):
    status = packer.no_links(path)
    require(stat.S_ISREG(status.st_mode) and 0 < status.st_size <= limit,
            f"Expected bounded regular file: {path}")
    return path.read_bytes()


def extract_legacy(package, destination, platform):
    """Extract only the four expected example files, after checking the entire ZIP."""
    spec = plugin.LOCK["platforms"][platform]
    module = packer.TARGET_MODULES[spec["target"]]
    expected = {"plugin.json", module, "LICENSE", "LICENSE-Lib-PluginKit.txt"}
    require(package.stat().st_size <= packer.LIMIT, "Compressed package exceeds 128 MiB")
    with ZipFile(package) as archive:
        entries = archive.infolist()
        require(len(entries) == len(expected) and {entry.filename for entry in entries} == expected,
                "Legacy example ZIP must contain exactly its manifest, module and two notices")
        total = 0
        for entry in entries:
            packer.safe_path(entry.filename)
            kind = stat.S_IFMT(entry.external_attr >> 16)
            require(kind in (0, stat.S_IFREG) and not entry.is_dir() and not entry.flag_bits & 1,
                    "ZIP entries must be regular unencrypted files")
            limit = packer.MANIFEST_LIMIT if entry.filename == "plugin.json" else (
                packer.MODULE_LIMIT if entry.filename == module else packer.LIMIT)
            require(0 < entry.file_size <= limit, "ZIP entry exceeds its size limit or is empty")
            total += entry.file_size
        require(total <= packer.UNPACKED_LIMIT, "Expanded package exceeds 384 MiB")
        destination.mkdir(exist_ok=False)
        for entry in entries:
            # Never extractall: each destination is one previously verified root filename.
            with archive.open(entry) as source, (destination / entry.filename).open("xb") as target:
                remaining = entry.file_size
                while remaining:
                    chunk = source.read(min(128 * 1024, remaining))
                    require(bool(chunk), "Truncated ZIP entry")
                    target.write(chunk)
                    remaining -= len(chunk)
                require(source.read(1) == b"", "ZIP entry exceeds declared size")
    _, manifest, _, _, _ = packer.inspect_package(destination)
    plugin.check_manifest(manifest, spec)
    with (destination / module).open("rb") as stream:
        require(stream.read(4).startswith(b"MZ" if module == "plugin.dll" else b"\x7fELF"),
                "Unexpected native module magic")
    return manifest


def preview(directory, output, commit, run_id):
    directory = packer.checked_root(directory)
    output = Path(output).absolute()
    require(output.suffix == ".fpk", "Preview output must end in .fpk")
    report_path = output.with_suffix(output.suffix + ".provenance.json")
    sums_path = output.parent / "SHA256SUMS"
    for path in (output, report_path, sums_path):
        require(not path.exists() and not path.is_symlink(), f"Refusing existing output: {path}")
    plugin.validate()
    names = {f"side-panel-{plugin.version()}-{platform}.fpk" for platform in plugin.LOCK["platforms"]}
    expected = names | {name + ".provenance.json" for name in names}
    require({path.name for path in directory.iterdir()} == expected,
            "Preview input must contain exactly both legacy FPKs and their provenance")
    repository = os.environ.get("GITHUB_REPOSITORY", "Free-IDE/Plugin-Example")
    tag = os.environ.get("GITHUB_REF_NAME") if os.environ.get("GITHUB_REF_TYPE") == "tag" else None
    source = {"repository": repository, "commit": commit, "dirty": False, "tag": tag}
    inputs = []
    with tempfile.TemporaryDirectory(prefix="freeide-preview-") as temporary:
        roots = []
        for platform, spec in plugin.LOCK["platforms"].items():
            name = f"side-panel-{plugin.version()}-{platform}.fpk"
            package = directory / name
            digest = plugin.sha256(bounded_file(package, packer.LIMIT))
            provenance_bytes = bounded_file(directory / (name + ".provenance.json"), PROVENANCE_LIMIT)
            provenance = json.loads(provenance_bytes, object_pairs_hook=packer.unique_object)
            require(provenance.get("schema") == 1 and provenance.get("artifact") == name and
                    provenance.get("sha256") == digest, "Input provenance/package digest mismatch")
            require(provenance.get("source") == source, "Input source identity differs from this checkout")
            require(provenance.get("workflow_run") == run_id, "Input came from a different workflow run")
            metadata = {"schema": 1, "freeide_version": plugin.LOCK["freeide_version"],
                        "huxerui_version": plugin.LOCK["huxerui_version"],
                        **{key: spec[key] for key in ("target", "configuration", "cpp_abi")}}
            if "android" in spec:
                metadata["android"] = spec["android"]
            require(provenance.get("sdk") == {"repository": plugin.LOCK["repository"], "tag": plugin.LOCK["tag"],
                                               "asset": spec["asset"], "sha256": spec["sha256"], "metadata": metadata},
                    "Input SDK identity differs from the released SDK lock")
            root = Path(temporary) / platform
            manifest = extract_legacy(package, root, platform)
            require(provenance.get("plugin") == manifest, "Input provenance/manifest mismatch")
            roots.append(root)
            inputs.append({"artifact": name, "sha256": digest,
                           "provenance_sha256": plugin.sha256(provenance_bytes), "provenance": provenance})
        output.parent.mkdir(parents=True, exist_ok=True)
        packer.combine(output, roots)
        with ZipFile(output) as archive:
            require(archive.testzip() is None, "Preview ZIP integrity check failed")
            manifest = json.loads(archive.read("plugin.json"), object_pairs_hook=packer.unique_object)
            artifacts = packer.validate_manifest(manifest)
            require(manifest["schema_version"] == 2 and len(artifacts) == len(roots), "Expected schema-2 preview")
            common = plugin.manifest_template()
            for key in ("schema_version", "target", "cpp_abi"):
                common.pop(key)
            require({key: value for key, value in manifest.items() if key not in {"schema_version", "artifacts"}} == common,
                    "Preview common manifest metadata changed")
            for artifact, root, item in zip(artifacts, roots, inputs):
                original = item["provenance"]["plugin"]
                require((artifact["target"], artifact["cpp_abi"]) == (original["target"], original["cpp_abi"]),
                        "Preview artifact identity changed")
                module = packer.TARGET_MODULES[artifact["target"]]
                require(archive.read(artifact["module"]) == (root / module).read_bytes(), "Preview module changed")
            for notice in ("LICENSE", "LICENSE-Lib-PluginKit.txt"):
                require(archive.read(notice) == (roots[0] / notice).read_bytes(), "Preview notice changed")
    report = {"schema": 1, "preview": True, "requires": "next FreeIDE schema-2 reader; incompatible with v0.1.0",
              "artifact": output.name, "sha256": plugin.sha256(output.read_bytes()), "plugin": manifest,
              "source": source, "workflow_run": run_id,
              "combiner_sha256": plugin.sha256(Path(packer.__file__).read_bytes()), "inputs": inputs}
    with report_path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    with sums_path.open("x", encoding="utf-8") as stream:
        for path in sorted((output, report_path)):
            stream.write(f"{plugin.sha256(path.read_bytes())}  {path.name}\n")
    print(f"Verified preview only: {output}; requires the next schema-2 reader")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    preview(args.directory, args.output, args.commit, args.run_id)


if __name__ == "__main__":
    main()
