# Native plugin developer guide

This guide describes FreeIDE v0.1.0's actual released SDK. Use [the lock](../sdk-lock.json) and the SDK's `sdk.json`, `cpp-abi.txt`, FreeIDE headers, `huxerui/pluginkit/plugin.h`, `PluginKit.cmake`, and `pack_fpk.py` as the authority. Future SDKs can change these contracts. Build this repository independently; do not fetch or build the host to satisfy plugin dependencies.

## Compatibility

| Released SDK | Exact target | Configuration | Exact C++ ABI |
| --- | --- | --- | --- |
| Windows x64 | `windows-x86_64-msvc` | `Release` | `release-0.5.5:msvc=143:iterators=0:dynamic-crt` |
| Android arm64 | `android-arm64-v8a` | `RelWithDebInfo` | `android-15f57a4f4698df409318d69c-29.0-arm64-v8a-release:libc++=1` |

Both SDKs specify HuxerUI 0.5.5. Android additionally specifies NDK `29.0.14206865`, platform `android-23`, ABI `arm64-v8a`, and STL `c++_shared`. Match all of these. The Android runtime in the released FreeIDE SDK is the link-time shared owner of HuxerUI state; do not rebuild it or put a private copy of HuxerUI into the plugin. Windows requires the shared HuxerUI SDK, compatible MSVC v143 STL ABI, iterator level 0, and dynamic CRT. A Debug plugin cannot be relabeled Release.

The released host checks target, C++ ABI, contracts, and shared runtime identity. A schema-1 `.fpk` for one platform cannot serve another. The optional [schema-2 preview](#multi-platform-preview-next-reader-only) packages multiple exact target/ABI builds for a future reader; released v0.1.0 does not support that format. SDK metadata records a FreeIDE version, but the runtime manifest has no supported `host_version`, min/max host-version fields, dependency installation/resolution, or plugin-to-plugin dependency mechanism. Distribution listings can record tested versions; that is not runtime enforcement. Do not invent fields to imply otherwise. General PluginKit worker/service capabilities do not mean FreeIDE registers them: the three current extension points run `in_process`.

## Manifest and factory order

[plugin.json.in](../plugin.json.in) declares schema 1, package `id`, project `version`, CMake-generated `target`/`cpp_abi`, `execution_modes`, and `extensions`. [CMakeLists.txt](../CMakeLists.txt) uses the SDK's `hpk_add_plugin`; its helper produces the platform target and ABI. [side_panel.cpp](../side_panel.cpp) has a compile-time assertion that the compiler's ABI equals the SDK stamp. Preserve this assertion.

Each `BindExtension<Interface, Implementation>(extension_point)` supplies a factory. The manifest entries for an extension point must stay in that point's factory binding order. The counter exports the same factory twice, so two entries create two independent instances. When adapting this example, choose your own globally distinct package id and package-local panel ids, and update validation expectations in [the tool](../tools/plugin.py).

Side-panel metadata requires a unique package-local `id`, nonempty single-line `title` (at most 128 UTF-8 bytes), and `side` (`left` or `right`). Id and optional icon hint use lowercase ASCII letters/digits plus `.`, `_`, `-`, starting with a letter/digit. Current host glyph hints include `outline`, `search`, `folder`, and `code`; missing/unknown hints fall back to a default. An icon hint is not an arbitrary image path.

## Lifecycle and ownership

`HPK_EXPORT_PLUGIN(nullptr, nullptr, CounterFactory, CounterFactory)` is intentional. Counters need no activation-time service or stored data, so [the example](../side_panel.cpp) retains null hooks.

The underlying PluginKit binding supports optional `void OnActivate(const PluginContext&)` and `void OnDeactivate(const PluginContext&)`. A compatible implementation constructor may receive `const PluginContext&`. Activation context lasts through instance destruction and deactivation. [The compile-only recipes](../examples/api_recipes.cpp) verify the hook signatures without changing the exported example.

`PluginContext::Info()` provides approved identity; `BundleDirectory()` is a read-only installed package snapshot; `DataDirectory()` is the writable plugin data directory. During upgrade validation the data directory can be a copy for migration, so avoid assuming an activation hook is the final commit of an update. `Settings()` is an immutable snapshot for this activation; saved changes apply on the next activation. The base SDK supports settings schemas, but this FreeIDE version has no verified plugin settings-management UI. `Resources()` accesses packaged HuxerUI resources and throws `NotFound` if the package has none. Do not retain references past the activation.

`SidePanel::Content()` runs on the UI thread when mounted. Keep per-mount state in the instance or view, and return quickly. FreeIDE retains the extension handle until its view and callbacks detach; disabling/unloading waits for mounted handles to release. Do not keep a view, captured instance pointer, callback, timer, or detached job alive beyond that mount. Cancel owned work, disconnect callbacks, and release resources before teardown completes. Do not mutate UI state from arbitrary worker threads.

PluginKit's `RunInvocationWorker` and invocation stop-token APIs require a managed invocation; a synchronous panel composition or arbitrary callback is not automatically an asynchronous managed invocation. Do not wrap panel work in these APIs without checking the invocation contract. Prefer HuxerUI's documented owned task/scope patterns after reading the installed SDK, and test cancellation on project switch, disable, and shutdown.

Native extensions share the host process and its operating-system permissions. The install approval is not a sandbox. A crash or blocking operation in a plugin can affect the whole application.

## UI, layout, drawing, and project context

The counter uses real HuxerUI `Scope`, `State`, `Column`, `Text::Format`, `Button::OnClick`, `Padding`, `Spacing`, and `CrossAlign` APIs. Capture a `State` handle by value so controls and composition share the intended state; the two counter instances keep independent handles.

For custom painting, use HuxerUI `Canvas(CanvasPainter)` and `PaintContext`. There is no separate FreeIDE drawing API. [PaintedSwatch](../examples/api_recipes.cpp) reads `UseTheme().colors.primary` during composition, captures the color, and draws a rectangle using the actual `Size` in local DIPs. It constrains height with `Frame` and marks this decorative canvas hidden to semantics. Keep controls/text accessible; do not replace interactive controls with inaccessible painted pixels. The recipes compile on both supported targets when `FREEIDE_BUILD_DOC_EXAMPLES=ON` (enabled by CI tooling).

`freeide::plugins::ProjectContext` is a HuxerUI environment value, **not an extension point or global project service**. Inside composition (`Scope`), read `UseEnvironment<freeide::plugins::ProjectContext>()`. An empty `id` means no open project. It exposes `id`, display `name`, `shared_ptr<const huxerui::FileReference> reference`, and optional `local_directory`. A provider-backed project may have no local filesystem directory. Check the optional before using native filesystem operations; use the provider reference where appropriate. Read fresh environment values during composition and tie asynchronous state to project identity. [ProjectBadge](../examples/api_recipes.cpp) demonstrates the no-project case without assuming a local path. Composition hooks cannot be called later from arbitrary event/background callbacks.

## Other extension boundaries

Only these extension points are registered by this host:

| Point / header | Interface | Current boundary |
| --- | --- | --- |
| `freeide.side-panels` / `freeide_side_panel.h` | `SidePanel::Content() -> huxerui::View` | Workbench side panels, UI-thread composition |
| `freeide.file-handlers` / `freeide_file_handler.h` | `FileHandler::OpenText(const std::string& name, const std::string& bytes) -> std::optional<std::string>` | Read-only plain UTF-8 text preview; `nullopt` declines, empty string succeeds |
| `freeide.icon-themes` / `freeide_icon_theme.h` | `IconTheme::Resolve(const IconRequest&) -> std::optional<huxerui::ImageAsset>` | Optional file/folder icon replacement |

File-handler metadata uses `suffixes` containing 1–64 dot-prefixed suffixes. Matching ignores case and prefers the longest suffix. Optional icon hints are `text`, `code`, `image`, `archive`, or `data`. The current host limits handler input to 8 MiB. The handler does not get an editor write API; **Save a copy** of a converted preview does not rewrite the original special format. Handle untrusted/malformed bytes and decline unsupported content.

`IconRequest` has `name`, `relative_path`, `language`, and boolean `folder`, `expanded`, `root`, `light`. Return `nullopt` when not supplying an icon. The current host uses its first icon-theme extension; do not promise a theme selection UI. `metadata.name` in other examples is not a verified host selection/display API. If images come from packaged resources, keep their resolver/activation lifetime valid. Use `hpk_add_plugin(... RESOURCE_ROOT ... RESOURCE_NAMESPACE ...)` only after following the installed helper's actual resource packaging contract.

## Direct CMake and packaging

The [README](../README.md) wrapper adds metadata/version checks, documentation compilation, and provenance. Equivalent core configuration on Windows:

```powershell
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 `
  -DHUXERUI_HOME=C:/path/to/huxerui-sdk-0.5.5 `
  -DFREEIDE_PLUGIN_SDK=C:/path/to/extracted-freeide-sdk
cmake --build build --config Release --target freeide-side-panel-package
python C:/path/to/extracted-freeide-sdk/pack_fpk.py `
  build/packages/freeide-side-panel/Release side-panel-windows.fpk
```

Android core configuration:

```sh
cmake -S . -B build -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=/path/to/ndk/build/cmake/android.toolchain.cmake \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-23 \
  -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=RelWithDebInfo \
  -DHUXERUI_HOME=/path/to/huxerui-sdk-0.5.5 \
  -DFREEIDE_PLUGIN_SDK=/path/to/extracted-freeide-sdk
cmake --build build --target freeide-side-panel-package
python3 /path/to/extracted-freeide-sdk/pack_fpk.py \
  build/packages/freeide-side-panel/RelWithDebInfo side-panel-android.fpk
```

The generated directory has root `plugin.json`, exactly one native `plugin.dll`/`plugin.so`, example license, and PluginKit notice; resources are optional in general. Pack the generated directory, not an arbitrary build directory. Do not put SDK runtimes, host binaries, debug symbols, or extra libraries into this example's FPK. The SDK packer requires `.fpk` output outside the input directory, refuses existing output, rejects unexpected entries/symlinks, and enforces size/count limits. Its JSON-object check alone is not full host manifest validation: the wrapper verifies exact metadata and actual host installation remains necessary. Keep optional symbols as separate debug artifacts.

## Multi-platform preview (next reader only)

This is an opt-in packaging preview for the next FreeIDE reader, **not a feature of the released v0.1.0 SDK or host**. Continue building each platform with the checksum-pinned SDK and original schema-1 manifest. Keep the exact target/ABI checks and the compile-time assertion. [The preview packer](../tools/multiplatform_pack.py) is a separately reviewed snapshot of the unreleased FreeIDE packer, distributed here under the [upstream MIT license](../tools/vendor/LICENSE-FreeIDE.txt); builds do not import a host checkout. [The released packer fixture](../tools/vendor/pack_fpk.py) and its byte pin remain unchanged.

After both builds, create a fresh output parent and combine their **generated package directories**:

```sh
python3 tools/plugin.py combine dist/side-panel-multiplatform-preview.fpk \
  build-windows/packages/freeide-side-panel/Release \
  build-android/packages/freeide-side-panel/RelWithDebInfo
```

The output contains one root `plugin.json` with `schema_version: 2`, common `id`, `version`, `execution_modes`, `extensions` and optional `settings`. Root `target`/`cpp_abi` are replaced by an `artifacts` array. Each entry contains exactly `target`, `cpp_abi` and a relative `module` path under `modules/`; each native binary retains its build's exact identity and bytes. Artifact order follows input order. The next reader selects the unique artifact matching its exact target and C++ ABI, and rejects missing or ambiguous matches. Never relabel one build to satisfy another host.

Combining requires equal common JSON metadata (including extension/factory order and settings), byte-identical resource trees and license notices, and matching directory spelling/types including empty resource directories. Platform-only notices or resources must be reconciled into the same complete shared tree before combining; do not drop notices to make equality pass. The example's own license and PluginKit notices must match on Windows and Android. Duplicate target/ABI pairs, unsafe/aliased paths, symlinks/junctions, unexpected entries, missing or empty modules, oversized manifests and archives are rejected. Output must be a new `.fpk` outside every input directory. Limits are 64 KiB manifest, 64 MiB per native module, 128 MiB archive/individual other file, 384 MiB expanded total and 8192 entries. Combining does not prove the binaries load or that extensions are safe.

[The manual preview workflow](../.github/workflows/multiplatform-preview.yml) is triggered only with `workflow_dispatch`. It calls the unchanged [independent build workflow](../.github/workflows/build.yml) for both released SDK variants. Its [aggregation tool](../tools/multiplatform_preview.py) requires exactly the two legacy FPK/provenance pairs, checks package digests, clean source commit, repository, same workflow run, locked SDK metadata and exact manifest, and extracts only the four expected regular root files to temporary directories after checking ZIP paths, duplicates, encryption, types and size limits. It never uses unrestricted `extractall`. The combiner then enforces common notices; the output is checked again for schema, module identity/bytes and notices.

The final `plugin-multiplatform-preview-next-reader-only` workflow artifact contains **one combined FPK**, its preview provenance, and `SHA256SUMS`; intermediate per-platform workflow artifacts remain available for diagnosis. Provenance records both original build reports and hashes, the combined manifest/hash, and combiner hash. It is build metadata, not a cryptographic attestation. There are no write permissions, tags or GitHub Releases in this manual workflow. It does not change the production tag workflow, which still makes a new draft with two schema-1 packages. Do not publish the preview as a replacement for historical v0.1.0 assets. Test install/selection/activation/update/rejection with the actual next reader before future distribution.

[Offline preview tests](../tests/test_multiplatform.py) cover roundtrip artifacts/resources, equality and ambiguity rejection, output exclusivity, unsafe paths/links/JSON, same-run/source/SDK provenance gates and bounded extraction attacks. Fixture modules are not executable; these tests do not establish runtime compatibility.

## Debug and verify

First compare the host/SDK configuration, `sdk.json`, `cpp-abi.txt`, compiler/runtime flags, and generated manifest. If the compile-time ABI assertion fails, fix the toolchain/SDK/configuration rather than weakening it. For load failures, check the host's plugin-management error and capture the exact package SHA-256 and metadata. Do not claim a stable plugin logging API, log path, hot reload, or debugger endpoint that the host has not published.

For Windows, start the matching installed FreeIDE under Visual Studio or attach its native debugger with local plugin symbols available; use the actual module-load/symbol information. On Android, use a debuggable matching host and native-debugger tooling when available; a production APK may restrict attachment. `adb logcat` can help diagnose native loader/crash messages, but output may include private paths/data: review before sharing. Runtime debugging is separate from an independent build and never requires rebuilding FreeIDE in this repository.

Before distribution, record actual results for: install and approval; activation; left/right independent state; theme/layout resizing; project absent/switch/provider cases if used; disable and remove with panels open; cancellation and resource cleanup; restart and update; wrong-platform/ABI rejection; corrupt/truncated archive rejection. Native GUI behavior and unload safety cannot be established by a successful cross-build alone.

## Releasing

Develop and publish plugin binaries in your own repository. No FreeIDE source change is required; marketplace/catalog registration is a separate metadata review. Rename package identity before distributing a derivative.

1. Update the CMake project version and relevant metadata/tests/docs. For SDK upgrades, download actual released ZIPs, inspect their metadata and interfaces, and deliberately update [sdk-lock.json](../sdk-lock.json); never guess a future ABI. The example release version and FreeIDE SDK version are independent.
2. Run offline validation and both builds. Test in compatible hosts and record limits. Commit/review the intended source, then create a new `v<project version>` tag only when authorized. The tag must match the project exactly; use a new version if a release already exists.
3. [The tag workflow](../.github/workflows/release.yml) builds from the plugin checkout and released SDKs only. It verifies both FPKs, exact manifest, SDK lock, source tag/commit/clean state, native module magic, notices, and package SHA. Provenance is build metadata, not a cryptographic attestation.
4. The write-enabled final job refuses an existing published release **or draft**, creates a new draft, uploads without replacement, reads back every uploaded asset, and checks the final draft asset set. An API/upload failure stops and leaves the new draft for inspection; it does not delete or repair existing releases. A failed partial draft must be reviewed manually before any retry with a new tag/version.
5. Review the new draft's two FPKs, two provenance files and `SHA256SUMS`, complete host testing, and publish manually when ready. CI never automatically publishes the draft. No local development command creates tags or publishes releases.

[The offline tests](../tests/test_tooling.py) cover project/version gates, ABI/manifest equality, released packer identity and roundtrip, exclusive output, invalid JSON, extra files and ambiguous modules. They do not emulate host runtime validation. Actual CI uses each downloaded SDK's packer; [the vendored fixture](../tools/vendor/README.md) exists solely to keep offline packer checks reproducible.
