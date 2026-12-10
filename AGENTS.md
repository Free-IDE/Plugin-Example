# AI agent guide: FreeIDE Plugin Example

This repository is the independent `Free-IDE/Plugin-Example` native plugin example. The local directory name may retain the former side-panel name. Read [README.md](README.md), [the developer guide](docs/development.md), [CMakeLists.txt](CMakeLists.txt), [plugin.json.in](plugin.json.in), and [side_panel.cpp](side_panel.cpp) before changing behavior.

## Ground changes in actual interfaces

- Read [sdk-lock.json](sdk-lock.json), then the selected released SDK's `sdk.json`, `cpp-abi.txt`, relevant `freeide_*.h`, `huxerui/pluginkit/plugin.h`, CMake helper, and packer. Inspect HuxerUI 0.5.5 public headers for every new UI API. Do not invent APIs or substitute documentation from a different version.
- The actual extension points are `freeide.side-panels`, `freeide.file-handlers`, and `freeide.icon-themes`. `ProjectContext` is a composition environment value, not an extension point. Do not invent editor mutation, command, debugger, dependency-resolution, worker, or settings UI APIs.
- Runtime `target` and `cpp_abi` must match exactly. Keep the existing compile-time ABI assertion. `host_version`, min/max host fields and plugin dependencies are not supported manifest compatibility mechanisms. PluginKit has broader capabilities than this host exposes.
- The counter intentionally uses `HPK_EXPORT_PLUGIN(nullptr, nullptr, CounterFactory, CounterFactory)`. Do not replace the null hooks without a concrete need. Optional hook signatures are compiled in [the recipes](examples/api_recipes.cpp). Preserve per-extension-point manifest/factory order.
- A panel runs in-process and `Content()` executes on the UI thread. Own all view state, callbacks and tasks through the mount/activation lifetime. Check no-project and provider-backed project cases. Never assume `ProjectContext.local_directory` exists. Do not call composition hooks from arbitrary callbacks.

## Build independently

Only the released FreeIDE SDK and matching HuxerUI are plugin dependencies. Do not clone, add a submodule, build, or link against the FreeIDE host checkout. Never fetch another plugin to satisfy this example. Use [the tooling](tools/plugin.py) to fetch checksum-pinned FreeIDE v0.1.0 SDK ZIPs and verify metadata before building.

The optional schema-2 multi-platform preview uses the separate [preview packer](tools/multiplatform_pack.py) and [manual workflow](.github/workflows/multiplatform-preview.yml). It requires the next reader and is not supported by released v0.1.0. Keep SDK pins, the released packer fixture and production tag semantics unchanged. Combine generated package directories only when common metadata, resources and notices match; never relabel ABI identities. The manual workflow may safely aggregate verified legacy build FPKs with [the bounded extraction tool](tools/multiplatform_preview.py); it must not publish a release.

The current matrix is Windows x64 MSVC-compatible v143, shared CRT/HuxerUI, Release; and Android arm64-v8a, NDK 29.0.14206865, android-23, c++_shared, RelWithDebInfo. Both use HuxerUI 0.5.5. Do not hardcode these ABI values into future SDKs: update the lock only after inspecting a real release. Each build enables compile checks for documented drawing, theme, project-context and hook signatures.

## Verification and handoff

1. Run `python3 tools/plugin.py validate` and `python3 -m unittest discover -s tests -v` offline. Use actionlint for workflow edits when available.
2. Build both platforms when the necessary SDK/toolchains exist; follow [README.md](README.md). Use new output directories because the packer intentionally refuses to replace an FPK. Inspect final manifest, module, notices and provenance. Record exact commands and failures/limits.
3. Test matching-host install, activation, UI behavior, disable/remove with a panel open, cancellation, restart/update and incompatible/corrupt package rejection. If no host GUI is available, explicitly say runtime behavior was not tested.
4. For derivatives change package id, project/version metadata and validation expectations together. Do not rename the existing example's identity unnecessarily.
5. Keep changes reviewable. Do not make remote writes, tags, commits, releases or asset changes without authorization. The tag workflow creates a new draft only after version/source/package checks and never replaces an existing release or asset. Review draft artifacts and host results before publishing.

When documenting a capability, cite the actual header or compiled recipe and distinguish SDK facilities from host integration. Do not report builds, GUI tests, uploads, checksums or release verification as successful unless actually executed. Never weaken ABI checks or change an SDK/runtime identity to make a build pass.
