"""Run native searches in isolated workspaces, sharing the initial fit across presets."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from .balance import balance
from .common import resource, tool
from .convert import save
from .layout import H, W, blank
from .prepare import prepare
from .program import make_prg

PRESETS = resource("presets.json")
FIT_KEYS = [
    "luminance",
    "chroma",
    "max_luma_delta",
    "max_rgb_distance",
    "dither",
    "temporal",
    "spatial",
    "passes",
]
INK_KEYS = ["sprite_inks", "mix_penalty", "blue_penalty", "density"]
REFINE_KEYS = [
    "spatial",
    "luma",
    "chroma",
    "density",
    "max_luma_delta",
    "mix_penalty",
    "temporal",
    "colour_weight",
    "passes",
    "high_contrast",
    "blue",
    "shadow",
    "masking",
    "repetition",
]


def search(work, name, args):
    # Only ASCII basenames pass through the native C runtime on Windows.
    with (work / "input.txt").open("rb") as stream:
        subprocess.run(
            [tool(name), *map(str, args)], cwd=work, stdin=stream, check=True
        )
    raw = (work / "pair.bin").read_bytes()
    if len(raw) != 65552:
        raise ValueError(f"{name} produced a truncated field pair")
    fields, inks = [], []
    m = blank()
    for pos in (0, 32776):
        inks.append(raw[pos : pos + 8])
        pixels = raw[pos + 8 : pos + 32776]
        assert all(not a or b in (0, a) for a, b in zip(m, pixels))
        fields.append(bytearray(a | b for a, b in zip(m, pixels)))
    return fields, inks


def generate(source, output, names):
    with Image.open(source) as image:
        rgb = ImageOps.exif_transpose(image).convert("RGBA")
        bg = Image.new("RGB", rgb.size)
        bg.paste(rgb, mask=rgb.getchannel("A"))
        picture = ImageOps.fit(bg, (W, H), Image.Resampling.LANCZOS)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        prepare(work, picture)
        fit = resource("nocturne.json")
        fields, inks = search(
            work,
            "fit",
            [*[fit[k] for k in FIT_KEYS], "pair.bin", *[fit[k] for k in INK_KEYS]],
        )
        balance(fields, inks)
        (work / "base.bin").write_bytes(b"".join(i + m for i, m in zip(inks, fields)))
        for name in names:
            preset = PRESETS[name]
            args = [
                "base.bin",
                "pair.bin",
                *[preset[k] for k in REFINE_KEYS],
                preset.get("horizontal", 0),
            ]
            fields, inks = search(work, "refine", args)
            folder = output / name
            folder.mkdir(parents=True, exist_ok=True)
            metrics = save(folder, fields, inks)
            (folder / "picture.prg").write_bytes(make_prg(fields, inks))
            print(
                f"{name}: {metrics['shades']} shades, {metrics['changed']} changing pixels",
                flush=True,
            )
