# Native plugin developer guide

This example prepares version 0.2.0 against FreeIDE's native SDK 0.2.0. Build independently using SDK/HuxerUI artifacts; do not fetch, build or link the host source. The selected SDK's headers, `cpp-abi.txt`, `sdk.json` when present, `PluginKit.cmake`, and upstream native `hpk` are authoritative. Historical [sdk-lock.json](../sdk-lock.json) records SDK 0.1.0 only and is inactive.

## ABI and source contracts

Runtime target and C++ ABI must match exactly. The SDK helper generates the target; [the CMake project](../CMakeLists.txt) reads the SDK ABI stamp and [the counter](../side_panel.cpp) keeps its compile-time ABI assertion. Never weaken this assertion or relabel a binary. Windows uses x64 MSVC-compatible v143, shared CRT/HuxerUI and Release. Android uses arm64-v8a, RelWithDebInfo, and the NDK/platform/STL declared in its actual metadata. Both current development SDKs use HuxerUI 0.5.5; future pins must come from inspected artifacts.

[The manifest template](../plugin.json.in) remains the SDK's per-build schema-1 input. This does not imply legacy FPK support: upstream `hpk bundle` owns conversion of generated package directories into the native `.hpk` distribution format. Do not hand-author an aggregated manifest or repackage old FPKs.

Preserve extension/factory order. `HPK_EXPORT_PLUGIN(nullptr, nullptr, CounterFactory, CounterFactory)` intentionally creates two independent panels with null hooks. SDK `freeide_side_panel.h` defines `SidePanel::Content()` and `SidePanels`; `huxerui/pluginkit/plugin.h` defines export/context APIs. The unchanged counter uses HuxerUI state, scope, column, text and buttons. [Compiled recipes](../examples/api_recipes.cpp) verify optional hooks, painting/theme and project context against the selected SDK.

## Lifecycle and UI

`Content()` executes on the UI thread. Own state, callbacks and tasks for the mount lifetime. Avoid blocking UI work; cancel and detach owned work before unload. Native plugins execute inside the host process with its permissions.

`PluginContext::Info()`, `BundleDirectory()`, `DataDirectory()`, `Settings()` and `Resources()` have activation-bound lifetimes documented in the actual SDK header. During update validation the data directory may be a migration copy. Do not promise settings management, services or other host integration merely because PluginKit provides an API.

`ProjectContext` in SDK `freeide_project.h` is a composition environment value, not an extension point. Read it during composition, handle an empty project id, and check optional `local_directory` before filesystem access. Provider-backed projects may have no local directory. Do not invoke composition hooks from arbitrary callbacks.

The existing recipes use SDK `freeide_project.h`, HuxerUI `paint.h` and `theme.h`. Inspect matching public headers before adding UI or host APIs. New SDK headers include additional host facilities; this example does not exercise or document them as tested integrations. Existing side-panel, file-handler and icon-theme contracts must be read from the selected SDK rather than copied from old release documentation.

## Direct CMake and packaging

[The wrapper](../tools/plugin.py) validates metadata, compiles recipes, and records local build provenance. Core Windows configuration:

```powershell
cmake -S . -B build-native-windows -G "Visual Studio 17 2022" -A x64 `
  -DHUXERUI_HOME=C:/path/to/huxerui-sdk-0.5.5 `
  -DFREEIDE_PLUGIN_SDK=C:/path/to/native-freeide-sdk `
  -DFREEIDE_BUILD_DOC_EXAMPLES=ON
cmake --build build-native-windows --config Release `
  --target freeide-side-panel-package freeide-doc-examples
C:/path/to/native-freeide-sdk/hpk.exe bundle `
  build-native-windows/packages/freeide-side-panel/Release `
  --output dist-native/side-panel-windows.hpk
```

For Android, use Ninja, the SDK's exact NDK toolchain, `ANDROID_ABI`, `ANDROID_PLATFORM`, `ANDROID_STL` and `CMAKE_BUILD_TYPE`. [The README](../README.md) shows the checked wrapper command. Never bundle a private HuxerUI runtime, host binaries or debug symbols. Generated directories contain the per-build manifest, native module, example license and PluginKit notice. Notices are normalized to UTF-8 Unix line endings by CMake so Windows/Android common trees agree.

Use `hpk bundle <generated-dir>... --output <new-file.hpk>` from the upstream SDK for the build machine. A Windows build can be cross-compiled independently and bundled by a Linux-native upstream hpk. Keep the tool's identity recorded; local bundle provenance hashes the actual executable. The SDK's bundled Windows executable is used by CI aggregation, without sourcing packaging code from another checkout. No vendored Python packer participates. Native hpk currently omits root notices from its runtime payload, so the wrapper checks that both generated notices agree and copies them beside the `.hpk` as legal distribution sidecars. CI uploads and checksums these sidecars. Preserve them with the bundle; do not inject custom entries into the native archive.

## Preview CI and release gate

[The reusable build workflow](../.github/workflows/build.yml) accepts explicit Windows/Android SDK ZIP URLs and SHA-256 values from [the manual preview](../.github/workflows/multiplatform-preview.yml). ZIPs must contain the published `FreeIDE-plugin-sdk-0.2.0-<platform>` root. Downloads are checksum-verified and extraction rejects traversal, links, duplicate paths and excessive expanded size. Build jobs upload generated directories and separate local provenance. The aggregate Windows job downloads those directories from the same workflow run, fetches the same checksum-verified Windows SDK, and invokes its actual `hpk.exe bundle`. There is no legacy archive extraction or Python format implementation. Preview workflow inputs establish the artifact identity; they are not reviewed production pins or cryptographic attestations.

[CI](../.github/workflows/ci.yml) performs offline checks on ordinary pushes. The manual native workflow is the build path until public SDK pins exist. [The production tag workflow](../.github/workflows/release.yml) validates the version then fails closed with an explicit release-paused message. It has read-only permissions and no asset upload job.

After SDK 0.2.0 is publicly available: inspect the real ZIPs, metadata, headers, ABI/runtime identities and bundled executable; add a separate reviewed native SDK lock with actual URLs and hashes; then implement native release package/source/provenance verification and restore draft-only publication with exclusive asset handling. Do not mutate the historical 0.1.0 lock or released Python packer bytes. No release sequencing, commit, tag or remote write is part of this migration.

## Verification

Run the README offline checks and both platform builds with fresh directories. Test native bundle rejection for mismatched common metadata, notices and duplicate target/ABI with the actual upstream tool when available. Inspect the final manifest, module bytes, notices and exact tool identity. Record commands and limitations.

Use a matching host to verify install/approval, activation, two independent counters, layout/theme, disable/remove while open, cancellation, restart/update and incompatible/corrupt bundle rejection. Compile and packaging checks cannot establish GUI or unload safety. Debug load failures using actual host errors and native debugger module information; no host rebuild is required. Review logs for private data before sharing.
