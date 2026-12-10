#!/usr/bin/env python3
"""Independent example tooling. Requires Python 3.10+, CMake, and the two SDKs only."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "sdk-lock.json").read_text(encoding="utf-8"))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def version():
    match = re.search(r"project\(FreeIDESidePanelPlugin VERSION (\d+\.\d+\.\d+) LANGUAGES CXX\)",
                      (ROOT / "CMakeLists.txt").read_text(encoding="utf-8"))
    if not match:
        raise ValueError("Expected the example project version in CMakeLists.txt")
    return match.group(1)


def manifest_template():
    text = (ROOT / "plugin.json.in").read_text(encoding="utf-8")
    return json.loads(text.replace("@PROJECT_VERSION@", version())
                     .replace("@package_target@", "pending").replace("@cpp_abi@", "pending"))


def validate(tag=None):
    manifest = manifest_template()
    assert set(manifest) == {"schema_version", "id", "version", "target", "execution_modes", "cpp_abi", "extensions"}
    assert manifest["schema_version"] == 1 and manifest["execution_modes"] == ["in_process"]
    assert manifest["id"] == "freeide.example.side-panel"
    assert manifest["version"] == version()
    assert len(manifest["extensions"]) == 2
    ids = set()
    for extension in manifest["extensions"]:
        assert extension["point"] == "freeide.side-panels"
        metadata = extension["metadata"]
        assert re.fullmatch(r"[a-z0-9][a-z0-9._-]*", metadata["id"])
        assert metadata["id"] not in ids
        ids.add(metadata["id"])
        assert metadata["side"] in {"left", "right"}
        assert metadata["title"].strip() and len(metadata["title"].encode()) <= 128
        assert not any(char in metadata["title"] for char in "\r\n")
    source = (ROOT / "side_panel.cpp").read_text(encoding="utf-8")
    assert "HPK_EXPORT_PLUGIN(nullptr, nullptr, CounterFactory, CounterFactory)" in source
    assert LOCK["schema"] == 1 and LOCK["repository"] == "Free-IDE/FreeIDE"
    assert LOCK["tag"] == "v" + LOCK["freeide_version"]
    for platform, spec in LOCK["platforms"].items():
        assert spec["asset"] == f"FreeIDE-plugin-sdk-{LOCK['freeide_version']}-{platform}.zip"
        assert re.fullmatch(r"[0-9a-f]{64}", spec["sha256"])
    if tag is not None and tag != "v" + version():
        raise ValueError(f"Tag {tag!r} must equal v{version()}")
    print(f"Validated example {version()} and SDK lock")


def sdk_metadata(sdk, platform):
    spec = LOCK["platforms"][platform]
    metadata = json.loads((sdk / "sdk.json").read_text(encoding="utf-8"))
    expected = {"schema": 1, "freeide_version": LOCK["freeide_version"],
                "huxerui_version": LOCK["huxerui_version"]}
    expected.update({key: spec[key] for key in ("target", "configuration", "cpp_abi")})
    if "android" in spec:
        expected["android"] = spec["android"]
    if metadata != expected:
        raise ValueError(f"SDK metadata differs from sdk-lock.json: {metadata}")
    if (sdk / "cpp-abi.txt").read_text(encoding="utf-8") != metadata["cpp_abi"]:
        raise ValueError("cpp-abi.txt differs from sdk.json")
    for name in ("PluginKit.cmake", "pack_fpk.py", "freeide_side_panel.h", "freeide_project.h",
                 "freeide_file_handler.h", "freeide_icon_theme.h", "huxerui/pluginkit/plugin.h",
                 "LICENSE-Lib-PluginKit.txt"):
        if not (sdk / name).is_file():
            raise ValueError(f"Missing SDK file: {name}")
    if platform == "android-arm64" and not (sdk / "runtime/arm64-v8a/libhpk_runtime.so").is_file():
        raise ValueError("Missing host Android shared runtime")
    return metadata


def fetch(platform, destination):
    spec = LOCK["platforms"][platform]
    url = f"https://github.com/{LOCK['repository']}/releases/download/{LOCK['tag']}/{spec['asset']}"
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    if sha256(data) != spec["sha256"]:
        raise ValueError("Released SDK checksum mismatch")
    destination.mkdir(parents=True, exist_ok=False)
    prefix = spec["asset"][:-4] + "/"
    # Only extract paths inside the named SDK; reject traversal and symlinks.
    with ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            path = PurePosixPath(entry.filename)
            if not entry.filename.startswith(prefix) or path.is_absolute() or ".." in path.parts or "\\" in entry.filename:
                raise ValueError("Unsafe SDK ZIP path")
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("SDK ZIP contains a symbolic link")
        archive.extractall(destination)
    sdk = destination / prefix.rstrip("/")
    sdk_metadata(sdk, platform)
    print(sdk.resolve())
    return sdk


def run(command):
    print("+", " ".join(str(item) for item in command), flush=True)
    subprocess.run([str(item) for item in command], check=True)


def build(args):
    validate(os.environ.get("GITHUB_REF_NAME") if os.environ.get("GITHUB_REF_TYPE") == "tag" else None)
    sdk = args.sdk.resolve()
    metadata = sdk_metadata(sdk, args.platform)
    huxerui = args.huxerui.resolve()
    config_text = (huxerui / "lib/cmake/HuxerUI/HuxerUIConfigVersion.cmake").read_text(encoding="utf-8")
    if f'set(PACKAGE_VERSION "{metadata["huxerui_version"]}")' not in config_text:
        raise ValueError("HuxerUI version differs from released SDK")
    configuration = metadata["configuration"]
    command = ["cmake", "-S", ROOT, "-B", args.build_dir, f"-DFREEIDE_PLUGIN_SDK={sdk}",
               f"-DHUXERUI_HOME={huxerui}", "-DFREEIDE_BUILD_DOC_EXAMPLES=ON"]
    if args.platform == "android-arm64":
        if not args.ndk:
            raise ValueError("--ndk is required for Android")
        ndk = args.ndk.resolve()
        android = metadata["android"]
        properties = (ndk / "source.properties").read_text(encoding="utf-8")
        if not re.search(r"^Pkg\.Revision\s*=\s*" + re.escape(android["ndk_version"]) + r"\s*$", properties, re.M):
            raise ValueError("NDK differs from released SDK")
        command += ["-G", "Ninja", f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake",
                    f"-DANDROID_ABI={android['abi']}", f"-DANDROID_PLATFORM={android['platform']}",
                    f"-DANDROID_STL={android['stl']}", f"-DCMAKE_BUILD_TYPE={configuration}"]
    elif args.toolchain:
        command += ["-G", "Ninja", f"-DCMAKE_TOOLCHAIN_FILE={args.toolchain.resolve()}", f"-DCMAKE_BUILD_TYPE={configuration}"]
    else:
        command += ["-G", "Visual Studio 17 2022", "-A", "x64"]
    run(command)
    run(["cmake", "--build", args.build_dir, "--config", configuration,
         "--target", "freeide-side-panel-package", "freeide-doc-examples"])
    package = args.build_dir / "packages/freeide-side-panel" / configuration
    manifest = json.loads((package / "plugin.json").read_text(encoding="utf-8"))
    check_manifest(manifest, metadata)
    args.output.mkdir(parents=True, exist_ok=True)
    name = f"side-panel-{version()}-{args.platform}.fpk"
    output = args.output / name
    run([sys.executable, sdk / "pack_fpk.py", package, output])
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=ROOT, text=True))
    cache = (args.build_dir / "CMakeCache.txt").read_text(encoding="utf-8")
    compiler = re.search(r"^CMAKE_CXX_COMPILER:(?:FILEPATH|STRING)=(.+)$", cache, re.M)
    compiler_files = list((args.build_dir / "CMakeFiles").glob("*/CMakeCXXCompiler.cmake"))
    compiler_info = compiler_files[0].read_text(encoding="utf-8") if len(compiler_files) == 1 else ""
    compiler_values = dict(re.findall(r'set\(CMAKE_CXX_COMPILER_(ID|VERSION) "([^"]+)"\)', compiler_info))
    compiler_id = {"path": compiler.group(1) if compiler else "unknown", **compiler_values}
    provenance = {"schema": 1, "artifact": name, "sha256": sha256(output.read_bytes()), "plugin": manifest,
                  "source": {"repository": os.environ.get("GITHUB_REPOSITORY", "Free-IDE/Plugin-Example"),
                             "commit": commit, "dirty": dirty, "tag": os.environ.get("GITHUB_REF_NAME") if os.environ.get("GITHUB_REF_TYPE") == "tag" else None},
                  "sdk": {"repository": LOCK["repository"], "tag": LOCK["tag"],
                          "asset": LOCK["platforms"][args.platform]["asset"],
                          "sha256": LOCK["platforms"][args.platform]["sha256"], "metadata": metadata},
                  "tools": {"cmake": subprocess.check_output(["cmake", "--version"], text=True).splitlines()[0],
                            "compiler": compiler_id, "python": sys.version.split()[0]},
                  "workflow_run": os.environ.get("GITHUB_RUN_ID")}
    with (args.output / (name + ".provenance.json")).open("x", encoding="utf-8") as stream:
        json.dump(provenance, stream, indent=2)
        stream.write("\n")


def check_manifest(manifest, metadata):
    expected = manifest_template()
    expected.update(target=metadata["target"], cpp_abi=metadata["cpp_abi"])
    if manifest != expected:
        raise ValueError("Packaged manifest differs from project and selected SDK")


def release_check(directory, tag, commit):
    validate(tag)
    expected_names = set()
    for platform, spec in LOCK["platforms"].items():
        name = f"side-panel-{version()}-{platform}.fpk"
        provenance_name = name + ".provenance.json"
        expected_names.update((name, provenance_name))
        data = (directory / name).read_bytes()
        provenance = json.loads((directory / provenance_name).read_text(encoding="utf-8"))
        assert provenance["artifact"] == name and provenance["sha256"] == sha256(data)
        assert provenance["source"] == {"repository": os.environ.get("GITHUB_REPOSITORY", "Free-IDE/Plugin-Example"),
                                         "commit": commit, "dirty": False, "tag": tag}
        assert provenance["sdk"]["repository"] == LOCK["repository"] and provenance["sdk"]["tag"] == LOCK["tag"]
        assert provenance["sdk"]["asset"] == spec["asset"] and provenance["sdk"]["sha256"] == spec["sha256"]
        metadata = {"schema": 1, "freeide_version": LOCK["freeide_version"], "huxerui_version": LOCK["huxerui_version"],
                    **{key: spec[key] for key in ("target", "configuration", "cpp_abi")}}
        if "android" in spec:
            metadata["android"] = spec["android"]
        assert provenance["sdk"]["metadata"] == metadata
        with ZipFile(io.BytesIO(data)) as archive:
            assert archive.testzip() is None
            manifest = json.loads(archive.read("plugin.json"))
            check_manifest(manifest, metadata)
            assert manifest == provenance["plugin"]
            module = "plugin.so" if platform == "android-arm64" else "plugin.dll"
            assert set(archive.namelist()) == {"plugin.json", module, "LICENSE", "LICENSE-Lib-PluginKit.txt"}
            module_bytes = archive.read(module)
            assert module_bytes.startswith(b"\x7fELF" if platform == "android-arm64" else b"MZ")
    if {path.name for path in directory.iterdir()} != expected_names:
        raise ValueError("Release directory must contain exactly two packages and their provenance files")
    sums = "".join(f"{sha256((directory / name).read_bytes())}  {name}\n" for name in sorted(expected_names))
    with (directory / "SHA256SUMS").open("x", encoding="utf-8") as stream:
        stream.write(sums)
    print("Verified release packages, source identity, SDK identity, and checksums")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate")
    check.add_argument("--tag")
    get = commands.add_parser("fetch")
    get.add_argument("platform", choices=LOCK["platforms"])
    get.add_argument("destination", type=Path)
    make = commands.add_parser("build")
    make.add_argument("platform", choices=LOCK["platforms"])
    make.add_argument("--sdk", type=Path, required=True)
    make.add_argument("--huxerui", type=Path, required=True)
    make.add_argument("--ndk", type=Path)
    make.add_argument("--toolchain", type=Path)
    make.add_argument("--build-dir", type=Path, default=ROOT / "build")
    make.add_argument("--output", type=Path, default=ROOT / "dist")
    combine = commands.add_parser("combine", help="Preview only: schema-2 FPK for the next FreeIDE reader")
    combine.add_argument("output", type=Path)
    combine.add_argument("package_dirs", type=Path, nargs="+")
    release = commands.add_parser("release-check")
    release.add_argument("directory", type=Path)
    release.add_argument("--tag", required=True)
    release.add_argument("--commit", required=True)
    args = parser.parse_args()
    if args.command == "validate":
        validate(args.tag)
    elif args.command == "fetch":
        fetch(args.platform, args.destination)
    elif args.command == "build":
        build(args)
    elif args.command == "combine":
        from multiplatform_pack import combine
        combine(args.output, args.package_dirs)
        print("Preview schema-2 bundle; requires the next FreeIDE reader, not released v0.1.0")
    else:
        release_check(args.directory, args.tag, args.commit)


if __name__ == "__main__":
    main()
