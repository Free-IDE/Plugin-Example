"""Offline checks: no host checkout, downloaded SDK, compiler, or network needed."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = load("plugin_tools", ROOT / "tools/plugin.py")
packer = load("released_packer", ROOT / "tools/vendor/pack_fpk.py")


class ToolingTests(unittest.TestCase):
    def test_project_metadata_and_version_gate(self):
        plugin.validate("v" + plugin.version())
        with self.assertRaises(ValueError):
            plugin.validate("v999.0.0")

    def test_pinned_packer(self):
        self.assertEqual(hashlib.sha256((ROOT / "tools/vendor/pack_fpk.py").read_bytes()).hexdigest(),
                         "e96b958aa909ac61c8fc988e321a5b8454d7f7229f9a3ac1bf5b42a9e6a7fd6a")

    def test_pack_roundtrip_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "package"
            root.mkdir()
            (root / "plugin.json").write_text(json.dumps(plugin.manifest_template()), encoding="utf-8")
            (root / "plugin.so").write_bytes(b"fixture module; not executable")
            (root / "LICENSE").write_text("fixture notice", encoding="utf-8")
            output = root.parent / "fixture.fpk"
            packer.pack(root, output)
            with ZipFile(output) as archive:
                self.assertEqual(set(archive.namelist()), {"plugin.json", "plugin.so", "LICENSE"})
                self.assertEqual(json.loads(archive.read("plugin.json")), plugin.manifest_template())
            with self.assertRaises(FileExistsError):
                packer.pack(root, output)
            with self.assertRaises(ValueError):
                packer.pack(root, root / "nested.fpk")
            (root / "unexpected.txt").write_text("reject", encoding="utf-8")
            with self.assertRaises(ValueError):
                packer.pack(root, root.parent / "bad.fpk")

    def test_packer_rejects_ambiguous_module_and_invalid_json(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "package"
            root.mkdir()
            (root / "plugin.json").write_text("[]", encoding="utf-8")
            (root / "plugin.so").write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                packer.pack(root, root.parent / "invalid.fpk")
            (root / "plugin.json").write_text("{}", encoding="utf-8")
            (root / "plugin.dll").write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                packer.pack(root, root.parent / "ambiguous.fpk")

    def test_release_gate_and_checksum_generation(self):
        import os
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            commit = "a" * 40
            for platform, spec in plugin.LOCK["platforms"].items():
                metadata = {"schema": 1, "freeide_version": plugin.LOCK["freeide_version"],
                            "huxerui_version": plugin.LOCK["huxerui_version"],
                            **{key: spec[key] for key in ("target", "configuration", "cpp_abi")}}
                if "android" in spec:
                    metadata["android"] = spec["android"]
                manifest = plugin.manifest_template()
                manifest.update(target=metadata["target"], cpp_abi=metadata["cpp_abi"])
                name = f"side-panel-{plugin.version()}-{platform}.fpk"
                with ZipFile(directory / name, "w") as archive:
                    archive.writestr("plugin.json", json.dumps(manifest))
                    archive.writestr("plugin.so" if platform == "android-arm64" else "plugin.dll",
                                     b"\x7fELFfixture" if platform == "android-arm64" else b"MZfixture")
                    archive.writestr("LICENSE", "fixture")
                    archive.writestr("LICENSE-Lib-PluginKit.txt", "fixture")
                provenance = {"artifact": name, "sha256": plugin.sha256((directory / name).read_bytes()),
                              "source": {"repository": os.environ.get("GITHUB_REPOSITORY", "Free-IDE/Plugin-Example"),
                                         "commit": commit, "dirty": False, "tag": "v" + plugin.version()},
                              "sdk": {"repository": plugin.LOCK["repository"], "tag": plugin.LOCK["tag"],
                                      "asset": spec["asset"], "sha256": spec["sha256"], "metadata": metadata},
                              "plugin": manifest}
                (directory / (name + ".provenance.json")).write_text(json.dumps(provenance), encoding="utf-8")
            with self.assertRaises(AssertionError):
                plugin.release_check(directory, "v" + plugin.version(), "b" * 40)
            self.assertFalse((directory / "SHA256SUMS").exists())
            plugin.release_check(directory, "v" + plugin.version(), commit)
            self.assertEqual(len((directory / "SHA256SUMS").read_text().splitlines()), 4)

    def test_packaged_abi_and_factory_metadata_are_exact(self):
        metadata = {"target": "windows-x86_64-msvc", "cpp_abi": "exact-abi"}
        manifest = plugin.manifest_template()
        manifest.update(metadata)
        plugin.check_manifest(manifest, metadata)
        manifest["cpp_abi"] += "-wrong"
        with self.assertRaises(ValueError):
            plugin.check_manifest(manifest, metadata)


if __name__ == "__main__":
    unittest.main()
