# Licences

## MCL itself

The original code, documentation, examples and artwork of MCL are under the **Apache License 2.0**. The full text is in [LICENSE](LICENSE). It covers that original work only, and not the material of third parties.

**MCL Maintainer** is the alias of whoever looks after the project. It is not the name of the holder of the rights.

Most of the code was written with AI coding agents (Claude), under the direction of a person.

The Python part of MCL uses only the standard library of Python. This repository contains no third-party source code.
`mcl_desktop/dev/third_party.txt` holds licence texts of other authors, copied as they are, for the notices of the Windows folder.

## Capabilities that you import

They keep their own licences. MCL stores the licence that the author declares and does not verify it. A record without a declared licence is shown as unknown.

## What the desktop window uses

These components are not in this repository. You get them when you build the window from source.

| Component | Version | Licence | How it is used |
|---|---|---|---|
| [Three.js](https://github.com/mrdoob/three.js) | 0.187.0 | MIT | Draws the 3D library. The build script takes three files from the official package and stops if their digests do not match |
| [Tauri](https://tauri.app) and its Rust packages | Tauri 2.13.1, wry 0.58.3; the rest in `mcl_desktop/host/Cargo.lock` | See below | The window |
| Rust standard library | 1.101.0 | MIT or Apache-2.0 | Compiled into the program |
| WebView2 loader, by Microsoft | Comes inside the package `webview2-com-sys` 0.39.1 | Microsoft's licence for the WebView2 SDK, with the three conditions of a BSD licence | Compiled into the program |
| WebView2 Runtime, by Microsoft | The one in your Windows | Microsoft's terms | A component of the system. MCL does not include it |
| Python | The one you use | PSF License | Runs the bridge between the window and the library |

### Rust packages

For Windows, 153 packages end up in the compiled program and 66 more are only used to build it. By the licence that each one declares, the 153 are:

| Declared licence | Packages |
|---|---|
| MIT or Apache-2.0 (one of them also offers Zlib) | 104 |
| MIT | 20 |
| Unicode-3.0 | 15 |
| Unlicense or MIT | 5 |
| MPL-2.0 | 4 |
| Apache-2.0 | 1 |
| Zlib | 1 |
| Apache-2.0 and MIT, both | 1 |
| MIT or Apache-2.0, and also Unicode-3.0 | 1 |
| CC0-1.0, MIT-0 or Apache-2.0 | 1 |

The four under MPL-2.0 are `cssparser` 0.38.0, `dtoa-short` 0.3.5, `option-ext` 0.2.0 and `selectors` 0.41.0. They are used without changes, and their source is at `https://crates.io/crates/NAME/VERSION`.

`selectors`, `webview2-com`, `webview2-com-sys` and `webview2-com-macros` declare a licence but do not include its text in the package. The one of `selectors` is the MPL-2.0 that the others bring; the other three say MIT, and the text is the one of their repository.

### Fonts

None is included. The window asks Windows for fonts it already has, such as Segoe UI and Sitka.

## Artwork

All the drawings, textures, characters and buildings of the window are made by code in this repository, point by point or box by box, written for MCL with the help of an AI coding agent (Claude). No image, sound, 3D model or font file was downloaded, and no image generator was used. The inventory, piece by piece, is in [mcl_desktop/web/ART.md](mcl_desktop/web/ART.md) (Spanish).

The screenshots in `docs/images` are photographs of the MCL window with invented data. They are the only image files in this repository.

## Trademarks

Names such as Claude Code, Windows, Python and Three.js belong to their owners. MCL is not affiliated with them or endorsed by them.
