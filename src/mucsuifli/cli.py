"""Command line entry point."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .generate import PRESETS, generate


def main():
    parser = argparse.ArgumentParser(
        description="Convert an image to a 296 × 200 interlaced PAL C64 picture. Playback flickers, especially in Loud mode."
    )
    parser.add_argument("image", type=Path)
    parser.add_argument("-p", "--preset", choices=[*PRESETS, "all"], default="rich")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="new output directory (default: <image>-mucsuifli)",
    )
    args = parser.parse_args()
    output = args.output or args.image.with_name(args.image.stem + "-mucsuifli")
    if output.exists():
        parser.error(f"{output} already exists. Choose a new output directory.")
    names = list(PRESETS) if args.preset == "all" else [args.preset]
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as temp:
            stage = Path(temp) / "results"
            generate(args.image, stage, names)
            stage.rename(output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Conversion failed: {error}\n")
    print(f"Saved to {output}")
    print("PAL playback flickers. Use average.png for a static preview.")
