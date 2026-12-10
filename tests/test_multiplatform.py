"""Offline preview tooling checks; fixture modules are deliberately not executable."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import multiplatform_pack as packer
import multiplatform_preview as preview
import plugin


class MultiplatformTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.packages = []
        for platform, spec in plugin.LOCK["platforms"].items():
            root = self.root / platform
            root.mkdir()
            manifest = plugin.manifest_template()
            manifest.update(target=spec["target"], cpp_abi=spec["cpp_abi"])
            (root / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
            module = packer.TARGET_MODULES[spec["target"]]
            (root / module).write_bytes(b"MZfixture" if module == "plugin.dll" else b"\x7fELFfixture")
            for name in ("LICENSE", "LICENSE-Lib-PluginKit.txt"):
                (root / name).write_text("same notice\n", encoding="utf-8")
            self.packages.append(root)

    def test_combine_roundtrip_and_exact_identities(self):
        for root in self.packages:
            (root / "resources/empty").mkdir(parents=True)
            (root / "resources/data.bin").write_bytes(b"shared resource")
        output = self.root / "preview.fpk"
        packer.combine(output, self.packages)
        with ZipFile(output) as archive:
            self.assertIsNone(archive.testzip())
            manifest = json.loads(archive.read("plugin.json"))
            self.assertEqual(manifest["schema_version"], 2)
            self.assertNotIn("target", manifest)
            self.assertNotIn("cpp_abi", manifest)
            artifacts = packer.validate_manifest(manifest)
            self.assertEqual(len(artifacts), 2)
            for artifact, root in zip(artifacts, self.packages):
                original = json.loads((root / "plugin.json").read_text())
                self.assertEqual((artifact["target"], artifact["cpp_abi"]),
                                 (original["target"], original["cpp_abi"]))
                self.assertEqual(archive.read(artifact["module"]),
                                 (root / packer.TARGET_MODULES[artifact["target"]]).read_bytes())
            self.assertEqual(archive.read("resources/data.bin"), b"shared resource")
            self.assertIn("resources/empty/", archive.namelist())
        with self.assertRaises(FileExistsError):
            packer.combine(output, self.packages)
        with self.assertRaises(ValueError):
            packer.combine(self.packages[0] / "nested.fpk", self.packages)

    def test_common_metadata_resources_notices_and_ambiguity_rejected(self):
        root = self.packages[1]
        manifest_path = root / "plugin.json"
        original = json.loads(manifest_path.read_text())
        variants = []
        for field, value in (("id", "other.plugin"), ("version", "9.9.9"),
                             ("extensions", list(reversed(original["extensions"]))),
                             ("settings", [])):
            changed = copy.deepcopy(original)
            changed[field] = value
            variants.append(changed)
        for changed in variants:
            manifest_path.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "Common plugin metadata"):
                packer.combine(self.root / "invalid.fpk", self.packages)
        manifest_path.write_text(json.dumps(original))
        for name in ("LICENSE", "LICENSE-Lib-PluginKit.txt"):
            path = root / name
            path.write_text("different notice")
            with self.assertRaisesRegex(ValueError, "Shared resources or license notices"):
                packer.combine(self.root / "invalid.fpk", self.packages)
            path.write_text("same notice\n")
        (root / "resources").mkdir()
        with self.assertRaisesRegex(ValueError, "Shared resources or license notices"):
            packer.combine(self.root / "invalid.fpk", self.packages)
        with self.assertRaisesRegex(ValueError, "Duplicate artifact"):
            packer.combine(self.root / "invalid.fpk", [self.packages[0], self.packages[0]])
        self.assertFalse((self.root / "invalid.fpk").exists())

    def test_strict_manifest_paths_and_links(self):
        for name in ("../escape", "/absolute", "resources/CON.txt", "resources/a.", "a\\b", "a:b"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                packer.safe_path(name)
        root = self.packages[0]
        (root / "extra.dll").write_bytes(b"extra")
        with self.assertRaises(ValueError):
            packer.inspect_package(root)
        (root / "extra.dll").unlink()
        path = root / "plugin.json"
        path.write_text('{"schema_version":1,"schema_version":2}')
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            packer.inspect_package(root)
        path.write_text('{"schema_version":true}')
        with self.assertRaises(ValueError):
            packer.inspect_package(root)

    @unittest.skipIf(os.name == "nt", "Creating symlinks can require Windows developer privileges")
    def test_symlink_input_rejected(self):
        root = self.packages[0]
        (root / "resources").symlink_to(self.packages[1], target_is_directory=True)
        with self.assertRaises(ValueError):
            packer.inspect_package(root)

    def legacy_inputs(self):
        directory = self.root / "legacy-inputs"
        directory.mkdir()
        for root, (platform, spec) in zip(self.packages, plugin.LOCK["platforms"].items()):
            name = f"side-panel-{plugin.version()}-{platform}.fpk"
            package = directory / name
            released_spec = importlib.util.spec_from_file_location("preview_released_fixture", ROOT / "tools/vendor/pack_fpk.py")
            released = importlib.util.module_from_spec(released_spec)
            released_spec.loader.exec_module(released)
            released.pack(root, package)
            manifest = json.loads((root / "plugin.json").read_text())
            metadata = {"schema": 1, "freeide_version": plugin.LOCK["freeide_version"],
                        "huxerui_version": plugin.LOCK["huxerui_version"],
                        **{key: spec[key] for key in ("target", "configuration", "cpp_abi")}}
            if "android" in spec:
                metadata["android"] = spec["android"]
            provenance = {"schema": 1, "artifact": name, "sha256": plugin.sha256(package.read_bytes()),
                          "plugin": manifest, "source": {"repository": "Free-IDE/Plugin-Example", "commit": "a" * 40,
                                                         "dirty": False, "tag": None},
                          "workflow_run": "123", "sdk": {"repository": plugin.LOCK["repository"],
                          "tag": plugin.LOCK["tag"], "asset": spec["asset"], "sha256": spec["sha256"],
                          "metadata": metadata}}
            (directory / (name + ".provenance.json")).write_text(json.dumps(provenance))
        return directory

    def test_verified_preview_and_provenance(self):
        directory = self.legacy_inputs()
        output = self.root / "dist/preview.fpk"
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "Free-IDE/Plugin-Example", "GITHUB_REF_TYPE": "branch"}):
            preview.preview(directory, output, "a" * 40, "123")
            with self.assertRaises(ValueError):
                preview.preview(directory, output, "a" * 40, "123")
        report = json.loads(output.with_suffix(".fpk.provenance.json").read_text())
        self.assertTrue(report["preview"])
        self.assertEqual(report["sha256"], plugin.sha256(output.read_bytes()))
        self.assertEqual(report["plugin"]["schema_version"], 2)
        self.assertEqual(len(report["inputs"]), 2)
        self.assertEqual(len((output.parent / "SHA256SUMS").read_text().splitlines()), 2)

    def test_preview_rejects_wrong_source_sdk_run_and_digest(self):
        directory = self.legacy_inputs()
        report_path = next(directory.glob("*.provenance.json"))
        original = json.loads(report_path.read_text())
        variants = []
        for field, value in (("sha256", "0" * 64), ("workflow_run", "999")):
            changed = copy.deepcopy(original)
            changed[field] = value
            variants.append(changed)
        for field, value in (("commit", "b" * 40), ("dirty", True)):
            changed = copy.deepcopy(original)
            changed["source"][field] = value
            variants.append(changed)
        changed = copy.deepcopy(original)
        changed["sdk"]["sha256"] = "0" * 64
        variants.append(changed)
        with patch.dict(os.environ, {"GITHUB_REPOSITORY": "Free-IDE/Plugin-Example", "GITHUB_REF_TYPE": "branch"}):
            for changed in variants:
                report_path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    preview.preview(directory, self.root / "invalid.fpk", "a" * 40, "123")
        self.assertFalse((self.root / "invalid.fpk").exists())

    def test_safe_extraction_rejects_traversal_links_duplicate_and_oversize(self):
        platform = "windows-x86_64"
        for index, attack in enumerate(("traversal", "link", "duplicate", "oversize")):
            package = self.root / f"malicious-{index}.fpk"
            with ZipFile(package, "w") as archive:
                manifest = (self.packages[0] / "plugin.json").read_bytes()
                archive.writestr("plugin.json", b" " * (packer.MANIFEST_LIMIT + 1) if attack == "oversize" else manifest)
                archive.writestr("plugin.dll", b"MZfixture")
                archive.writestr("LICENSE", b"notice")
                if attack == "traversal":
                    archive.writestr("../LICENSE-Lib-PluginKit.txt", b"escape")
                elif attack == "link":
                    entry = ZipInfo("LICENSE-Lib-PluginKit.txt")
                    entry.create_system = 3
                    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(entry, b"LICENSE")
                elif attack == "duplicate":
                    archive.writestr("LICENSE-Lib-PluginKit.txt", b"notice")
                    with self.assertWarns(UserWarning):
                        archive.writestr("LICENSE", b"duplicate")
                else:
                    archive.writestr("LICENSE-Lib-PluginKit.txt", b"notice")
            destination = self.root / f"extract-{index}"
            with self.subTest(attack=attack), self.assertRaises(ValueError):
                preview.extract_legacy(package, destination, platform)
            self.assertFalse(destination.exists())
        self.assertFalse((self.root / "escape").exists())


if __name__ == "__main__":
    unittest.main()
