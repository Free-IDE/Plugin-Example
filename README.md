# FreeIDE Plugin Example

An independent native plugin example for [FreeIDE](https://github.com/Free-IDE/FreeIDE). The repository is [Free-IDE/Plugin-Example](https://github.com/Free-IDE/Plugin-Example); an existing local checkout may still be named `FreeIDE-Plugin-SidePanel`.

The plugin contributes **Left counter** and **Right counter** to the workbench. Each mount owns its own counter. **Add one** and **Reset** demonstrate HuxerUI controls, reactive state, two factories at one extension point, and a default glyph on the right panel. The existing example intentionally exports null activation/deactivation hooks.

Start with [the developer guide](docs/development.md) for compatibility, lifecycle, UI/custom drawing, project context, file handlers, icon themes, debugging, packaging, and release boundaries. AI coding agents should read [AGENTS.md](AGENTS.md) first. [Compiled API recipes](examples/api_recipes.cpp) supplement the runnable [counter](side_panel.cpp).

## Build independently

Use Python 3.10+, CMake 3.24+, the released FreeIDE plugin SDK ZIP, and HuxerUI 0.5.5. No FreeIDE source checkout, host build, marketplace service, or other plugin is needed. [sdk-lock.json](sdk-lock.json) pins the actual v0.1.0 ZIPs and their SHA-256 digests. The tooling checks the archive, `sdk.json`, ABI stamp, HuxerUI version, NDK, and final manifest.

Run from this repository root. The SDK destination must not exist; package outputs are exclusive and will not replace existing FPKs.

Windows x64, with Visual Studio 2022/MSVC v143 and shared HuxerUI SDK:

```powershell
python tools/plugin.py fetch windows-x86_64 .sdk
python tools/plugin.py build windows-x86_64 `
  --sdk .sdk/FreeIDE-plugin-sdk-0.1.0-windows-x86_64 `
  --huxerui C:/path/to/huxerui-sdk-0.5.5 `
  --build-dir build-windows --output dist
```

Android arm64, with Ninja, HuxerUI 0.5.5 SDK including Android files, and NDK 29.0.14206865:

```sh
python3 tools/plugin.py fetch android-arm64 .sdk
python3 tools/plugin.py build android-arm64 \
  --sdk .sdk/FreeIDE-plugin-sdk-0.1.0-android-arm64 \
  --huxerui /path/to/huxerui-sdk-0.5.5 \
  --ndk /path/to/android-sdk/ndk/29.0.14206865 \
  --build-dir build-android --output dist
```

Use separate fetch destinations when fetching both platforms. Android builds use `arm64-v8a`, `android-23`, `c++_shared`, and `RelWithDebInfo`; Windows uses `Release`. The output is a platform-specific `.fpk` and a `.provenance.json` recording source commit, dirty state, SDK checksum and metadata, tools, and package SHA-256. The scripts never build the host. Direct CMake instructions and packaging details are in [the guide](docs/development.md).

## Optional multi-platform preview

A separate **unreleased preview** path combines the two generated package directories into one schema-2 `.fpk`. It requires the next FreeIDE reader; **FreeIDE v0.1.0 cannot install this bundle**. The released SDK builds and ABI checks above remain the source of each native module. No SDK upgrade or new ABI is implied.

```sh
python3 tools/plugin.py combine dist/side-panel-multiplatform-preview.fpk \
  build-windows/packages/freeide-side-panel/Release \
  build-android/packages/freeide-side-panel/RelWithDebInfo
```

Create the output parent directory first. Both package directories must have identical common plugin metadata, resources and license notices. The preview has one common manifest and an `artifacts` array with exact `target`, `cpp_abi` and `module` for each build; the next reader selects the unique matching artifact automatically. See [preview packaging](docs/development.md#multi-platform-preview-next-reader-only) for the format, constraints and offline checks.

The manual [Multi-platform FPK preview workflow](.github/workflows/multiplatform-preview.yml) reuses the existing Windows/Android builds, verifies their same-run provenance, safely extracts their bounded FPKs, and uploads one combined preview FPK with provenance and checksums as a workflow artifact. It creates no GitHub Release. The tag workflow continues to create a draft containing two legacy platform-specific packages for released clients.

## Install and verify

In the matching FreeIDE host, open **File actions → Plugins → Install plugin…**, choose the `.fpk`, and approve it. Native plugins execute inside the host process with its permissions. Open both counters and increment each independently. Disable or remove the package with a panel open to exercise detachment. Test restart/update and incompatible-package rejection before distributing a plugin.

## CI and releases

```sh
python3 tools/plugin.py validate
python3 -m unittest discover -s tests -v
```

These offline checks validate example metadata and exercise a byte-pinned copy of the released packer, including rejection cases. CI separately builds Windows x64 and Android arm64 using released SDK ZIPs; it never checks out FreeIDE. Both builds also compile the documentation recipes.

The tag workflow validates `v<project version>`, builds both packages, checks package contents and provenance against the tag commit, and creates **a new draft release** with uploaded-byte verification and `SHA256SUMS`. It refuses any existing release, including drafts, and never overwrites assets. See [release instructions](docs/development.md#releasing) before making a tag. A workflow build does not prove GUI behavior; complete host tests and review the draft before publishing. No release is created by editing or running the offline checks locally.
