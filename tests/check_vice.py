"""Check an installed converter's PRG on both PAL VIC-II models in VICE 3.10."""

import argparse
import itertools
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops


def verify(vice, folder, model):
    with TemporaryDirectory() as work:
        root = Path(work)
        # Both IRQs use the same return. Skip the line-zero IRQ each time.
        commands = ["break exec $979c"]
        for i in range(12):
            commands.extend(["g", "g", f'screenshot "frame{i}.bmp" 0'])
        (root / "check.mon").write_text("\n".join(commands + ["quit", ""]))
        with (root / "log").open("w") as log:
            result = subprocess.run(
                [
                    vice,
                    "-default",
                    "+saveres",
                    "-console",
                    "-warp",
                    "+sound",
                    "-model",
                    model,
                    "-VICIIborders",
                    "1",
                    "-initbreak",
                    "reset",
                    "-moncommands",
                    "check.mon",
                    "-monlog",
                    "-monlogname",
                    "trace",
                    "-limitcycles",
                    "24000000",
                    "-autostartprgmode",
                    "1",
                    "-autostart",
                    str(folder.resolve() / "picture.prg"),
                ],
                cwd=work,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=60,
                check=False,
            )
        trace = (root / "trace").read_text(errors="replace")
        if result.returncode or not (root / "frame11.bmp").exists():
            raise RuntimeError(
                trace[-500:] + (root / "log").read_text(errors="replace")[-600:]
            )
        cycles = [int(x) for x in re.findall(r"(?im)^\.C:979c .*? (\d+)\s*$", trace)][
            1::2
        ]
        assert len(cycles) == 12 and all(
            b - a == 312 * 63 for a, b in itertools.pairwise(cycles)
        ), cycles
        # Full PAL viewport. The border writes straddle the left overscan.
        expected = Image.new("P", (408, 293), 0)
        expected.paste(15, (0, 40, 408, 240))
        expected.paste(0, (0, 40, 8 if model == "c64c" else 9, 41))
        expected.paste(15, (0, 240, 9, 241))
        for i in range(12):
            with (
                Image.open(root / f"frame{i}.bmp") as screen,
                Image.open(folder / ("ab"[i % 2] + ".png")) as field,
            ):
                expected.paste(field, (72, 40, 368, 240))
                if screen.tobytes() != expected.tobytes():
                    raise AssertionError(
                        (
                            model,
                            folder,
                            i,
                            ImageChops.difference(screen, expected).getbbox(),
                        )
                    )
        print(model, folder, "12 alternating fields and PAL cadence verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vice", default="x64sc")
    parser.add_argument("folders", nargs="+", type=Path)
    args = parser.parse_args()
    for folder in args.folders:
        for model in ("c64", "c64c"):
            verify(args.vice, folder, model)
