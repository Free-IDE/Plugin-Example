# Historical released packer fixture

[pack_fpk.py](pack_fpk.py) is the unmodified Windows FreeIDE v0.1.0 SDK packer, identical in that release's Android ZIP. SHA-256: `e96b958aa909ac61c8fc988e321a5b8454d7f7229f9a3ac1bf5b42a9e6a7fd6a`.

Source: https://github.com/Free-IDE/FreeIDE/releases/tag/v0.1.0. [The upstream MIT license](LICENSE-FreeIDE.txt) is retained beside it. Only an offline historical byte-identity assertion references this blob. Native 0.2.0 builds and workflows never import or execute it; they use upstream native hpk from the selected SDK. Preserve this historical blob and the 0.1.0 SDK lock unchanged.
