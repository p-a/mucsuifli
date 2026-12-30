# MUCSUIFLI

**Multicolor Sprite Underlay Interlaced Flexible Line Interpretation**

Convert an image to a standalone **296 × 200 interlaced picture for a PAL Commodore 64**. The viewer alternates two fields. Each has its own hires bitmap, FLI screen colours and six expanded multicolour sprites behind the bitmap. The picture stays on screen until reset. Playback is silent and requires no REU or cartridge.

**Copyfault / The Obsessed Maniacs** demonstrated the original MUCSUIFLI in [The Other Lines](https://csdb.dk/release/?id=109144) in 2012. His [production notes](https://csdb.dk/release/?id=109144&show=notes#notes) describe two alternating 272 × 200 fields with five double-width multicolour sprites behind the bitmap and FLI on every raster line.

This viewer widens each field to **296 pixels**. Six double-width multicolour sprites cover the first **288 pixels on all 200 lines**. Each sprite spans 48 pixels and has one individual colour plus two colours shared by all six. Each field has its own sprite palette. The rightmost eight pixels use the hires bitmap alone.

Two other C64 graphics releases helped shape this implementation.

- **Algorithm / Algotech** — [MUCSU-FLI-SUPER](https://csdb.dk/release/?id=266353)
- **Dane / Booze Design** — [XFLI (Digital Magic)](https://csdb.dk/release/?id=12042)

**Flicker warning** — The fields alternate at about 50 Hz, so a pair repeats at about 25 Hz. Loud can flicker strongly. The static previews below show the mean of the fields.

| [Prism](examples/sources/prism.png) | [Iris Dusk](examples/sources/iris-dusk.png) |
| --- | --- |
| [![Prism](examples/previews/prism.png)](examples/prg/prism.prg) | [![Iris Dusk](examples/previews/iris-dusk.png)](examples/prg/iris-dusk.prg) |
| [Swallowtail](examples/sources/swallowtail.png) | [Dichroic](examples/sources/dichroic.png) |
| [![Swallowtail](examples/previews/swallowtail.png)](examples/prg/swallowtail.prg) | [![Dichroic](examples/previews/dichroic.png)](examples/prg/dichroic.prg) |

The names link to the original PNGs. The previews link to runnable Loud PRGs.

## Standalone executable

[Build an archive](#development) on macOS, Linux or Windows and extract it on a machine with the same operating system and CPU architecture. The executable bundles Python, Pillow, both native helpers and the PAL viewer.

Open a terminal in the extracted folder. On macOS or Linux run `./mucsuifli photo.jpg -p loud`. In Windows PowerShell run `.\mucsuifli.exe photo.jpg -p loud`. Replace `photo.jpg` with the path to your image. The C64 program will be in `photo-mucsuifli/loud/picture.prg` beside the photo.

The executable unpacks its runtime to a temporary directory on launch. The Mac builds are ad hoc signed and haven't been notarized. Windows builds are unsigned. Your OS may show a security prompt.

## Install from source

Use Python 3.10 or later in a virtual environment. From the repository root, run `python -m venv .venv`. Activate with `source .venv/bin/activate` in Bash or Zsh, or `.venv\Scripts\Activate.ps1` in PowerShell. Use `python3` or `py` to create the environment if needed.

Install a C++17 compiler first. On macOS use Xcode Command Line Tools, on Linux use GCC or Clang, and on Windows use Visual Studio Build Tools with Desktop development with C++. From the checkout run the following in a terminal with the compiler available.

```sh
python -m pip install .
```

The build backend handles CMake and Ninja when needed. The converter runs from any directory without an assembler.

## Convert

```sh
mucsuifli examples/sources/prism.png --preset loud -o output/prism
mucsuifli examples/sources/dichroic.png -p all -o output/dichroic
mucsuifli photo.jpg
```

The command also works as `python -m mucsuifli`. An output path must be new. It defaults to `<input-stem>-mucsuifli` beside the input. Photos are oriented using EXIF, flattened onto black and centre-cropped to 296 × 200. Supply that exact size to control framing.

| Preset | Use |
| --- | --- |
| `rich` (default) | Balanced shading and brightness contrast |
| `loud` | Widest range of colour pairs, with more visible flicker |
| `quiet` | A tighter limit on brightness differences between fields |
| `all` | Run all three using one initial colour fit |

Open `output/prism/loud/picture.prg` in PAL VICE, or load the PRG on a PAL C64 with `LOAD"*",8,1` from a disk where it is the first file, then `RUN`. The console reports the number of distinct two-field shades and changing pixels.

Each preset folder contains the following files.

| Files | Contents |
| --- | --- |
| `picture.prg` | BASIC stub, backwards unpacker, viewer and image |
| `average.png`, `a.png`, `b.png` | Static RGB preview and the two indexed fields |
| `a.bin`, `b.bin` | 32 KiB VIC memory images used directly by the viewer |
| `a.inks`, `b.inks` | Two shared sprite colours, then six individual sprite colours from left to right |
| `metrics.json` | Shade counts and luma variation for both PAL palettes |

For a 65,552-byte raw asset, concatenate `a.bin`, `b.bin`, `b.inks` and `a.inks` in that order. If you have an older conversion, use its `a.original` and `b.original` in place of the two `.bin` files. The converter no longer remaps the sixth sprite, so it no longer writes separate `.original` files or `adaptation.json`.

Floating-point and image resampling differences can affect the search on different machines.

## Repository layout

| Directory | Contents |
| --- | --- |
| [src/mucsuifli](src/mucsuifli) | Python converter, configuration in `data/` and bundled PAL code in `viewer/` |
| [native](native) | C++ colour fitting and refinement |
| [viewer](viewer) | 6510 assembly sources and the [Dropkick](https://github.com/p-a/dropkick) rebuild script |
| [examples](examples) | Source images, previews and standalone C64 pictures |
| [tests](tests) | Converter and PAL emulator checks |
| [tools](tools) | Standalone executable packaging |

## Development

To build a standalone executable, [install from source](#install-from-source) in a fresh virtual environment with Python 3.12. Then run these commands from the repository root.

```sh
python -m pip install -r tools/standalone-requirements.txt
python tools/standalone.py
```

The archive is written to `dist/standalone/`. Rerun the source install after editing the converter. The bundler reads the installed package. CI extracts each archive and converts Prism with all three presets and an empty `PATH`.

The initial C++ fit chooses foreground, background and sprite inks jointly. A Python pass balances the two fields. A native refinement pass tunes flicker and spatial error. The converter uses the same two fields for the PRG, previews and metrics.

The PAL viewer uses two timed writes to the sprite Y expansion register (`$D017`) to extend the first run of all six sprites. It then retriggers them together. During setup, a separate screen points to transparent sprite data so the upper border stays clear without sacrificing colour on lines 39 and 40. Some scanlines share sprite bytes, which constrains the colours the converter can choose independently.

```sh
python -m unittest discover -s tests -v
python tests/check_vice.py --vice x64sc output/prism/loud
```

The optional second check requires VICE 3.10. It compares 12 consecutive fields to the exported pixel indices, checks the full border and verifies a 19,656-cycle cadence on both PAL models (`c64` and `c64c`). The grey side borders start and end up to nine pixels into the far left overscan, outside the normal VICE viewport. The full-height viewer has been tested in VICE only. Verification on real PAL hardware is still pending.

To refresh the bundled binaries after changing [the 6510 source](viewer), use [Dropkick](https://github.com/p-a/dropkick). Run `python viewer/build.py /path/to/dropkick`, then reinstall. The VICE check uses the address of `picture_complete` in the assembled player.

## License

The converter and C64 viewer code are available under the [MIT License](LICENSE). The example artwork and previews are excluded. Bundled third-party components retain their own licenses. Keep the included notices when redistributing the software.
