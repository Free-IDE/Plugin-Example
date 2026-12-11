#!/usr/bin/env python3
"""Independent SDK 0.2.0 development builds; packaging is owned by upstream native hpk."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = {"windows-x86_64": ("windows-x86_64-msvc", "Release"),
             "android-arm64": ("android-arm64-v8a", "RelWithDebInfo")}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version():
    match = re.search(r"project\(FreeIDESidePanelPlugin VERSION (\d+\.\d+\.\d+) LANGUAGES CXX\)",
                      (ROOT / "CMakeLists.txt").read_text(encoding="utf-8"))
    require(match is not None, "Expected the example project version")
    return match.group(1)


def manifest_template():
    return json.loads((ROOT / "plugin.json.in").read_text(encoding="utf-8")
                      .replace("@PROJECT_VERSION@", version())
                      .replace("@package_target@", "pending").replace("@cpp_abi@", "pending"))


def validate(tag=None):
    manifest = manifest_template()
    require(set(manifest) == {"schema_version", "id", "version", "target", "execution_modes", "cpp_abi", "extensions"},
            "Unexpected manifest keys")
    require(manifest["schema_version"] == 1 and manifest["execution_modes"] == ["in_process"], "Invalid manifest")
    require(manifest["id"] == "freeide.example.side-panel" and manifest["version"] == version(), "Invalid identity")
    require(len(manifest["extensions"]) == 2, "Expected two factories")
    ids = set()
    for extension in manifest["extensions"]:
        metadata = extension["metadata"]
        require(extension["point"] == "freeide.side-panels", "Invalid extension point")
        require(re.fullmatch(r"[a-z0-9][a-z0-9._-]*", metadata["id"]) and metadata["id"] not in ids,
                "Invalid or duplicate panel id")
        ids.add(metadata["id"])
        require(metadata["side"] in {"left", "right"}, "Invalid panel side")
        require(metadata["title"].strip() and len(metadata["title"].encode()) <= 128 and
                not any(c in metadata["title"] for c in "\r\n"), "Invalid panel title")
    source = (ROOT / "side_panel.cpp").read_text(encoding="utf-8")
    require("HPK_EXPORT_PLUGIN(nullptr, nullptr, CounterFactory, CounterFactory)" in source, "Factory order changed")
    require(tag is None or tag == "v" + version(), "Tag must equal v" + version())
    print(f"Validated native example {version()} (historical SDK lock is not an active dependency)")


def sdk_metadata(sdk, platform):
    target, configuration = PLATFORMS[platform]
    for name in ("PluginKit.cmake", "cpp-abi.txt", "freeide_side_panel.h", "freeide_project.h",
                 "freeide_file_handler.h", "freeide_icon_theme.h", "freeide_contract_identity.h",
                 "huxerui/pluginkit/plugin.h", "LICENSE-Lib-PluginKit.txt"):
        require((sdk / name).is_file(), f"Missing native SDK file: {name}")
    require(not (sdk / "pack_fpk.py").exists(), "Legacy Python-packer SDK is unsupported; select native SDK 0.2.0")
    abi = (sdk / "cpp-abi.txt").read_text(encoding="utf-8")
    require(re.fullmatch(r"[0-9A-Za-z.+:=_-]+", abi), "Invalid SDK ABI stamp")
    metadata_file = sdk / "sdk.json"
    metadata = json.loads(metadata_file.read_text(encoding="utf-8")) if metadata_file.exists() else {
        "freeide_version": "0.2.0-development", "huxerui_version": "0.5.5",
        "target": target, "configuration": configuration, "cpp_abi": abi}
    require(metadata.get("freeide_version") in {"0.2.0", "0.2.0-development"}, "Select SDK 0.2.0")
    require(all(metadata.get(key) == value for key, value in
                {"target": target, "configuration": configuration, "cpp_abi": abi}.items()),
            "SDK metadata differs from selected platform/configuration/ABI")
    if platform == "android-arm64":
        require((sdk / "PluginKitAndroid.cmake").is_file() and
                (sdk / "runtime/arm64-v8a/libhpk_runtime.so").is_file(), "Missing Android SDK runtime/helper")
        require("android" in metadata, "Android development SDK needs sdk.json with its actual NDK/runtime metadata")
    return metadata


def fetch(url, digest, destination):
    """Explicit preview input only; no future release URLs or checksums are guessed."""
    require(url.startswith("https://"), "SDK URL must use HTTPS")
    require(re.fullmatch(r"[0-9a-fA-F]{64}", digest), "Supply the actual SDK ZIP SHA-256")
    require(not destination.exists(), "SDK destination already exists")
    import io
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read(256 * 1024 * 1024 + 1)
    require(len(data) <= 256 * 1024 * 1024 and sha256(data) == digest.lower(), "SDK archive size/checksum mismatch")
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        require(len(entries) <= 8192 and sum(e.file_size for e in entries) <= 768 * 1024 * 1024,
                "SDK archive exceeds extraction limits")
        names = set()
        for entry in entries:
            path = PurePosixPath(entry.filename)
            kind = stat.S_IFMT(entry.external_attr >> 16)
            require(entry.filename and not path.is_absolute() and not any(p in {"..", "."} for p in path.parts)
                    and not any(c in entry.filename for c in "\\:") and
                    kind in (0, stat.S_IFREG, stat.S_IFDIR) and not entry.flag_bits & 1,
                    "Unsafe SDK ZIP entry")
            require(entry.filename.casefold() not in names, "Duplicate SDK ZIP entry")
            names.add(entry.filename.casefold())
        destination.mkdir(parents=True)
        archive.extractall(destination)
    print(destination.resolve())


def run(command):
    print("+", " ".join(str(item) for item in command), flush=True)
    subprocess.run([str(item) for item in command], check=True)


def check_manifest(manifest, metadata):
    expected = manifest_template()
    expected.update(target=metadata["target"], cpp_abi=metadata["cpp_abi"])
    require(manifest == expected, "Generated manifest differs from project and selected SDK")


def bundle(hpk, output, directories):
    require(hpk.is_file(), "Select the upstream native hpk executable for this build machine")
    require(output.suffix == ".hpk", "Native bundles use .hpk")
    require(not output.exists(), "Refusing to replace existing bundle")
    for directory in directories:
        require(directory.is_dir() and (directory / "plugin.json").is_file(), "Use generated package directories")
    # Native hpk currently includes runtime payload only. Distribute legal notices
    # beside the bundle without modifying upstream's archive format.
    notices = {}
    for name in ("LICENSE", "LICENSE-Lib-PluginKit.txt"):
        contents = [(directory / name).read_bytes() for directory in directories]
        require(all(data == contents[0] for data in contents), f"Common notice differs: {name}")
        notices[name] = contents[0]
        existing = output.parent / name
        require(not existing.exists() or existing.read_bytes() == contents[0], f"Existing notice differs: {name}")
    output.parent.mkdir(parents=True, exist_ok=True)
    run([hpk.resolve(), "bundle", *[d.resolve() for d in directories], "--output", output.resolve()])
    for name, data in notices.items():
        (output.parent / name).write_bytes(data)


def build(args):
    validate()
    sdk = args.sdk.resolve()
    metadata = sdk_metadata(sdk, args.platform)
    huxerui = args.huxerui.resolve()
    config_text = (huxerui / "lib/cmake/HuxerUI/HuxerUIConfigVersion.cmake").read_text(encoding="utf-8")
    require(f'set(PACKAGE_VERSION "{metadata["huxerui_version"]}")' in config_text, "HuxerUI version differs from SDK")
    configuration = metadata["configuration"]
    command = ["cmake", "-S", ROOT, "-B", args.build_dir, f"-DFREEIDE_PLUGIN_SDK={sdk}",
               f"-DHUXERUI_HOME={huxerui}", "-DFREEIDE_BUILD_DOC_EXAMPLES=ON"]
    if args.platform == "android-arm64":
        require(args.ndk is not None, "--ndk is required for Android")
        ndk = args.ndk.resolve()
        android = metadata["android"]
        properties = (ndk / "source.properties").read_text(encoding="utf-8")
        require(re.search(r"^Pkg\.Revision\s*=\s*" + re.escape(android["ndk_version"]) + r"\s*$", properties, re.M),
                "NDK differs from SDK")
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
    report = {"schema": 2, "sdk_mode": "explicit-development-path", "sdk": metadata,
              "sdk_files": {name: sha256((sdk / name).read_bytes()) for name in
                            ("cpp-abi.txt", "PluginKit.cmake", "huxerui/pluginkit/plugin.h")},
              "plugin": manifest,
              "source": {"commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                         "dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True))}}
    (args.build_dir / "build-provenance.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not args.package_only:
        hpk = args.hpk or sdk / ("hpk.exe" if os.name == "nt" else "hpk")
        output = args.output / f"side-panel-{version()}-{args.platform}.hpk"
        bundle(hpk, output, [package])
        report.update(artifact=output.name, sha256=sha256(output.read_bytes()), hpk_sha256=sha256(hpk.read_bytes()))
        with output.with_suffix(".hpk.provenance.json").open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
            stream.write("\n")
    print(f"Generated native package directory: {package.resolve()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate")
    check.add_argument("--tag")
    get = commands.add_parser("fetch", help="Explicit checksummed preview SDK ZIP")
    get.add_argument("--url", required=True)
    get.add_argument("--sha256", required=True)
    get.add_argument("destination", type=Path)
    make = commands.add_parser("build")
    make.add_argument("platform", choices=PLATFORMS)
    make.add_argument("--sdk", type=Path, required=True)
    make.add_argument("--huxerui", type=Path, required=True)
    make.add_argument("--ndk", type=Path)
    make.add_argument("--toolchain", type=Path)
    make.add_argument("--hpk", type=Path)
    make.add_argument("--package-only", action="store_true")
    make.add_argument("--build-dir", type=Path, default=ROOT / "build-native")
    make.add_argument("--output", type=Path, default=ROOT / "dist-native")
    combine = commands.add_parser("bundle")
    combine.add_argument("--hpk", type=Path, required=True)
    combine.add_argument("--output", type=Path, required=True)
    combine.add_argument("package_dirs", type=Path, nargs="+")
    commands.add_parser("release-check", help="Paused until real SDK 0.2.0 release pins exist")
    args = parser.parse_args()
    if args.command == "validate":
        validate(args.tag)
    elif args.command == "fetch":
        fetch(args.url, args.sha256, args.destination)
    elif args.command == "build":
        build(args)
    elif args.command == "bundle":
        bundle(args.hpk, args.output, args.package_dirs)
    else:
        parser.exit(1, "Release paused: inspect and pin actual published native SDK 0.2.0 assets before enabling release builds.\n")


if __name__ == "__main__":
    main()
