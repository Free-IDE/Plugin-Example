# AI agent guide: FreeIDE Plugin Example

This is the independent `Free-IDE/Plugin-Example` repository. Read [README.md](README.md), [the developer guide](docs/development.md), [CMakeLists.txt](CMakeLists.txt), [plugin.json.in](plugin.json.in), and [side_panel.cpp](side_panel.cpp) before editing behavior.

## Native SDK 0.2.0 migration

- Build from explicitly selected native SDK directories and matching HuxerUI, without host source dependencies. Read the actual SDK headers, CMake helper, ABI stamp and metadata before making API claims.
- Version 0.2.0 uses upstream native `hpk bundle` and `.hpk` output. Never restore Python packers, legacy FPK extraction, compatibility paths or locally implemented packaging formats.
- [sdk-lock.json](sdk-lock.json) and [the released packer fixture](tools/vendor/README.md) are historical SDK 0.1.0 records. Preserve their original lock/blob bytes. They are not active build dependencies. Add future native pins separately only after inspecting actual published artifacts; never invent checksums, URLs, ABI identities or release success.
- The current development SDK may lack metadata. Explicit raw Windows SDK paths use its actual ABI/header/helper; Android requires actual metadata for NDK/platform/STL. Production releases remain paused until reviewed native SDK 0.2.0 release pins and native verification exist.
- The manual preview accepts supplied actual SDK ZIP URLs and SHA-256 values, builds independent modules, transfers generated package directories, and invokes the exact downloaded SDK's `hpk.exe`. It must not publish a release.

## Contracts and lifecycle

- Preserve exact runtime target and C++ ABI, the compile-time ABI assertion, and per-extension manifest/factory order. Never relabel a binary to pass checks.
- Preserve intentional `HPK_EXPORT_PLUGIN(nullptr, nullptr, CounterFactory, CounterFactory)` unless a concrete behavior change needs hooks.
- `Content()` executes on the UI thread. Own state/callbacks/tasks within mount and activation lifetimes; cancel and detach before teardown.
- Read project context during composition; handle no-project/provider-backed projects and absent local directories. Do not call composition hooks from arbitrary callbacks.
- Compile [the recipes](examples/api_recipes.cpp) for documented UI/project/hook APIs. Read current headers before adding capabilities; distinguish SDK facilities from verified host integration.

## Verification and handoff

Run `python3 tools/plugin.py validate` and `python3 -m unittest discover -s tests -v`; use actionlint for workflow changes if available. Build both targets when SDKs/toolchains exist, with fresh output paths, then use native hpk on generated directories. Record exact commands, tool identity and limitations. Host install/activation/unload/restart/update/rejection needs actual GUI tests; say when unavailable.

Do not commit, push, tag, publish or alter release assets without authorization. Keep the production workflow fail-closed while pins are pending. No local migration command should create a release.
