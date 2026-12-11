# FreeIDE Plugin Example

Independent native plugin example for [FreeIDE](https://github.com/Free-IDE/FreeIDE), maintained in [Free-IDE/Plugin-Example](https://github.com/Free-IDE/Plugin-Example). The local checkout may retain the old side-panel directory name.

Version **0.2.0** targets the new native FreeIDE SDK **0.2.0** and upstream FullPluginKit `hpk`. It contributes **Left counter** and **Right counter**, with independent state and **Add one** / **Reset** controls. The counter source and intentional null activation hooks are unchanged.

This is a breaking packaging migration. Native `.hpk` bundles require the corresponding new FreeIDE runtime. SDK 0.1.0, Python packers, legacy FPK extraction, and the former schema-2 preview tooling are outside the active build flow.

## Build independently

Use Python 3.10+, CMake 3.24+, HuxerUI 0.5.5, and an explicitly selected native SDK directory. No host source checkout or host build is required. The SDK 0.2.0 release is not yet publicly pinned here. [sdk-lock.json](sdk-lock.json) and [the historical packer fixture](tools/vendor/README.md) retain their original 0.1.0 bytes for historical verification only.

Windows x64 with Visual Studio 2022, shared HuxerUI, and the SDK's actual native `hpk.exe`:

```powershell
python tools/plugin.py build windows-x86_64 `
  --sdk C:/path/to/FreeIDE-plugin-sdk-0.2.0-windows-x86_64 `
  --huxerui C:/path/to/huxerui-sdk-0.5.5 `
  --build-dir build-native-windows --output dist-native
```

Android arm64 with Ninja, matching Android HuxerUI, and the exact NDK declared by the SDK:

```sh
python3 tools/plugin.py build android-arm64 \
  --sdk /path/to/FreeIDE-plugin-sdk-0.2.0-android-arm64 \
  --huxerui /path/to/huxerui-sdk-0.5.5 \
  --ndk /path/to/ndk/29.0.14206865 \
  --build-dir build-native-android --package-only
```

`--package-only` produces the generated directory and build provenance without executing a packer. To create a bundle, select the **upstream native hpk executable for the build machine**; a cross-build may need `--hpk /path/to/native/hpk`. The generated module retains its SDK target and ABI. The tooling reads SDK metadata and ABI stamps, checks the generated manifest, and compiles the API recipes. Raw Windows development SDK directories without `sdk.json` are accepted explicitly; Android needs actual metadata for its NDK/runtime.

Combine both generated directories directly:

```sh
python3 tools/plugin.py bundle --hpk /path/to/upstream/hpk \
  --output dist-native/side-panel-0.2.0.hpk \
  build-native-windows/packages/freeide-side-panel/Release \
  build-native-android/packages/freeide-side-panel/RelWithDebInfo
```

This invokes `hpk bundle` directly. Use fresh output paths. Keep common metadata, resources and notices identical across builds; never relabel target/ABI values. The native tool owns bundle format and validation. Its current bundle contains runtime payload only, so the wrapper distributes `LICENSE` and `LICENSE-Lib-PluginKit.txt` as legal sidecars beside the `.hpk`; keep all three files together. The manual preview uploads these sidecars and checksums them too.

## Verify and preview

```sh
python3 tools/plugin.py validate
python3 -m unittest discover -s tests -v
```

[The manual native preview workflow](.github/workflows/multiplatform-preview.yml) requires actual Windows/Android SDK ZIP HTTPS URLs and SHA-256 values. It verifies each download, builds independently, transfers generated package directories, and uses the **same downloaded Windows SDK's `hpk.exe`** to create one `.hpk`. It uploads workflow artifacts only. Build provenance is available as separate artifacts. It creates no release.

[The tag workflow](.github/workflows/release.yml) is deliberately paused with a failing release gate until published native SDK 0.2.0 assets have been inspected and pinned. It cannot build from historical SDK pins or upload legacy assets. Do not tag a release yet. Adding real pins and reviewed native release/provenance checks is a separate follow-up after SDK publication; no fabricated checksum or assumed future URL is present.

Install the resulting `.hpk` in a matching new FreeIDE host, approve it, open both counters, check independent state, disable/remove with panels open, restart/update, and reject incompatible/corrupt bundles. A compile or bundle result does not establish runtime behavior. See [the developer guide](docs/development.md) and [agent instructions](AGENTS.md).
