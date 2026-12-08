# FreeIDE side panel example

This standalone native plugin contributes **Left counter** and **Right counter** to the FreeIDE workbench. Each mount owns an independent counter. Use **Add one** and **Reset** to exercise native HuxerUI controls. The package declares two factories at the same extension point and demonstrates the default glyph on the right panel.

Use the FreeIDE plugin SDK ZIP for the host version and platform you are targeting. Extract it and set `FREEIDE_PLUGIN_SDK` to the directory containing `cpp-abi.txt`, `PluginKit.cmake`, and `pack_fpk.py`. The Android SDK ZIP also contains the shared runtime needed at link time. Use `sdk.json` to check the HuxerUI version, build configuration, and Android NDK version.

If you build [FreeIDE](https://github.com/Free-IDE/FreeIDE) from source, build its `FreeIDE-plugin-sdk` target to generate the same SDK files. Download the 0.1.0 example packages from [this repository’s Releases](https://github.com/Free-IDE/plugin-side-panel/releases/tag/v0.1.0).

## Windows x64

Run from this repository root. Use CMake 3.24 or newer and the same MSVC-ABI toolchain, shared HuxerUI SDK, and configuration as the host.

```powershell
$sdk = 'C:/path/to/extracted-freeide-plugin-sdk'
cmake -S . -B build/windows-side-panel `
  -G "Visual Studio 17 2022" -A x64 `
  -DHUXERUI_HOME=C:/path/to/huxerui-sdk `
  -DFREEIDE_PLUGIN_SDK="$sdk"
cmake --build build/windows-side-panel --config Release --target freeide-side-panel-package
python "$sdk/pack_fpk.py" build/windows-side-panel/packages/freeide-side-panel/Release side-panel-windows.fpk
```

## Android

Use the host's NDK, Android platform level, ABI, HuxerUI SDK, and CMake configuration. Android plugins require `ANDROID_STL=c++_shared`. This example targets arm64 with API 23 and the host's `RelWithDebInfo` configuration.

```sh
sdk=/path/to/extracted-freeide-plugin-sdk
cmake -S . -B build/android-side-panel -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=/path/to/ndk/build/cmake/android.toolchain.cmake \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-23 -DANDROID_STL=c++_shared \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo \
  -DHUXERUI_HOME=/path/to/huxerui-sdk \
  -DFREEIDE_PLUGIN_SDK="$sdk"
cmake --build build/android-side-panel --target freeide-side-panel-package
python3 "$sdk/pack_fpk.py" build/android-side-panel/packages/freeide-side-panel/RelWithDebInfo side-panel-android.fpk
```

To target `x86_64`, use that ABI and the corresponding host SDK output.

## Install and try it

Open **File actions → Plugins → Install plugin…**, choose the `.fpk` for your platform, and approve it. Open both counters and increment each independently. Disable or remove the package with a panel open to exercise detachment.

## Author a panel

Implement `freeide::plugins::SidePanel` from `freeide_side_panel.h` in the extracted FreeIDE plugin SDK. Its `Content()` method returns a HuxerUI view on the UI thread. Put panel state in the instance or view. The host retains the extension handle for the lifetime of the mounted view and its callbacks.

In [plugin.json.in](plugin.json.in), declare one `freeide.side-panels` entry per `BindExtension` call and keep those entries in binding order. Each entry needs a package-local `id`, a nonempty single-line `title` of at most 128 UTF-8 bytes, and a `side` of `left` or `right`. Panel IDs and optional `icon` names start with a lowercase ASCII letter or digit and use lowercase ASCII letters, digits, periods, underscores, or hyphens. The `icon` value is a host glyph hint. Omission and unrecognized hints use a default glyph.
