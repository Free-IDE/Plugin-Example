"""Offline metadata and SDK boundary tests; native hpk is tested with real build outputs."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("plugin_tools", ROOT / "tools/plugin.py")
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


class ToolingTests(unittest.TestCase):
    def test_project_metadata_and_version_gate(self):
        plugin.validate("v" + plugin.version())
        with self.assertRaises(ValueError):
            plugin.validate("v999.0.0")

    def test_historical_packer_is_unchanged(self):
        self.assertEqual(hashlib.sha256((ROOT / "tools/vendor/pack_fpk.py").read_bytes()).hexdigest(),
                         "e96b958aa909ac61c8fc988e321a5b8454d7f7229f9a3ac1bf5b42a9e6a7fd6a")

    def test_packaged_abi_and_factory_metadata_are_exact(self):
        metadata = {"target": "windows-x86_64-msvc", "cpp_abi": "exact-abi"}
        manifest = plugin.manifest_template()
        manifest.update(metadata)
        plugin.check_manifest(manifest, metadata)
        manifest["cpp_abi"] += "-wrong"
        with self.assertRaises(ValueError):
            plugin.check_manifest(manifest, metadata)

    def test_native_bundle_uses_upstream_tool_and_generated_directories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            hpk = root / "hpk"
            hpk.write_bytes(b"fixture executable")
            package = root / "package"
            package.mkdir()
            (package / "plugin.json").write_text("{}")
            for name in ("LICENSE", "LICENSE-Lib-PluginKit.txt"):
                (package / name).write_text("same legal notice")
            output = root / "bundle.hpk"
            with patch.object(plugin, "run") as run:
                plugin.bundle(hpk, output, [package])
                run.assert_called_once_with([hpk, "bundle", package, "--output", output])
            with self.assertRaises(ValueError):
                plugin.bundle(hpk, root / "legacy.fpk", [package])
            output.touch()
            with self.assertRaises(ValueError):
                plugin.bundle(hpk, output, [package])
            other = root / "other"
            other.mkdir()
            (other / "plugin.json").write_text("{}")
            (other / "LICENSE").write_text("different legal notice")
            (other / "LICENSE-Lib-PluginKit.txt").write_text("same legal notice")
            with patch.object(plugin, "run") as run, self.assertRaises(ValueError):
                plugin.bundle(hpk, root / "different.hpk", [package, other])
            run.assert_not_called()

    def test_sdk_metadata_rejects_legacy_version_and_abi_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            sdk = Path(temporary)
            for name in ("PluginKit.cmake", "freeide_side_panel.h", "freeide_project.h",
                         "freeide_file_handler.h", "freeide_icon_theme.h", "freeide_contract_identity.h",
                         "huxerui/pluginkit/plugin.h", "LICENSE-Lib-PluginKit.txt"):
                path = sdk / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            (sdk / "cpp-abi.txt").write_text("exact-abi")
            metadata = plugin.sdk_metadata(sdk, "windows-x86_64")
            metadata["freeide_version"] = "0.1.0"
            (sdk / "sdk.json").write_text(json.dumps(metadata))
            with self.assertRaises(ValueError):
                plugin.sdk_metadata(sdk, "windows-x86_64")
            metadata.update(freeide_version="0.2.0", cpp_abi="different")
            (sdk / "sdk.json").write_text(json.dumps(metadata))
            with self.assertRaises(ValueError):
                plugin.sdk_metadata(sdk, "windows-x86_64")


if __name__ == "__main__":
    unittest.main()
