"""List, compare and calibrate the pens available to AssignmentWriter."""

import argparse
import json
from pathlib import Path

from .bench import PHRASE, save_gallery
from .profiles import (
    MODELS,
    QUALITY,
    SHAPES,
    SURFACES,
    AdditionalPenConfig,
    preset,
    resolve,
)


def _comparison_options(command, styles):
    """Keep the comparison card's drawing options together."""
    command.add_argument("--style", choices=styles, default="quill")
    command.add_argument("--seed", type=int, default=42)
    command.add_argument("--text", default=PHRASE)
    command.add_argument("--same-geometry", action="store_true", help=argparse.SUPPRESS)
    command.add_argument("--compact", action="store_true", help="save only six labelled lines")
    command.add_argument(
        "--monochrome", action="store_true", help="match reference width and pressure bias"
    )
    command.add_argument("--paper-surface", choices=SURFACES, default="notebook")
    command.add_argument("--pen-quality", choices=QUALITY, default="balanced")


def _parser():
    """Build the argument parser for the pens subcommands."""
    from .. import available_styles

    parser = argparse.ArgumentParser(prog="assignmentwriter pens")
    commands = parser.add_subparsers(dest="cmd", required=True)
    actions = {
        "list": (_list_pens, "Show the installed pens and nib shapes"),
        "inspect": (_inspect, "Validate a .awpen profile and show its effective settings"),
        "compare": (_compare, "Draw one handwriting sample with all six pens"),
        "swatch": (_swatch, "Print a blank calibration sheet as a PDF or PNG"),
        "calibrate": (_calibrate, "Fit a profile to a completed calibration sheet"),
    }
    for name, (handler, description) in actions.items():
        command = commands.add_parser(name, help=description, description=description)
        command.set_defaults(handler=handler)
        if name in ("list", "inspect"):
            command.add_argument("--json", action="store_true")
        if name == "inspect":
            command.add_argument("profile", type=Path)
        if name == "compare":
            _comparison_options(command, available_styles())
        if name == "calibrate":
            command.add_argument("scan", type=Path)
            command.add_argument("--corners", type=float, nargs=8, required=True)
            command.add_argument("--scale-mm", type=float, required=True)
            command.add_argument("--pen", choices=MODELS, default="fountain")
            command.add_argument("--band", type=int, default=24)
        if name in ("compare", "swatch", "calibrate"):
            command.add_argument("--save", type=Path, required=name != "calibrate")
            command.add_argument("--no-overwrite", action="store_true")
    return parser


def _list_pens(args):
    """Print the installed pens as a table or as JSON."""
    result = [dict(**preset(k).data(), shapes=SHAPES[k]) for k in MODELS]
    if not args.json:
        for pen in result:
            print(f"{pen['model']:12} {pen['name']:20} {', '.join(pen['shapes'])}")
        return
    print(json.dumps(result, indent=2))


def _inspect(args):
    """Load a profile and show where its settings came from."""
    settings = resolve(pen_config=AdditionalPenConfig(pen_profile=args.profile))
    print(
        json.dumps(
            dict(
                profile=settings.profile.data(),
                origins=dict(settings.origins),
                scale=settings.scale,
                shapes=SHAPES[settings.profile.model],
            ),
            indent=2,
        )
    )


def _compare(args):
    """Draw the selected comparison card and print its path."""
    save_gallery(
        args.save,
        not args.no_overwrite,
        compact=args.compact,
        style=args.style,
        seed=args.seed,
        mono=args.monochrome,
        quality=args.pen_quality,
        phrase=args.text,
        surface=args.paper_surface,
    )
    print(args.save)


def _swatch(args):
    """Save the blank calibration sheet in a printable format."""
    from .._output import OutputBatch
    from .calibration import template

    if args.save.suffix.lower() not in (".png", ".pdf"):
        raise ValueError("Use a PNG or PDF for the swatch")
    with OutputBatch(overwrite=not args.no_overwrite) as batch:
        template().save(batch.stage(args.save), dpi=(200, 200))


def _calibrate(args):
    """Fit a pen to the scan and optionally save the resulting profile."""
    from PIL import Image, ImageOps

    from .._output import OutputBatch
    from .calibration import fit

    with Image.open(args.scan) as im:
        profile, report, _ = fit(
            ImageOps.exif_transpose(im), args.corners, args.scale_mm, preset(args.pen), args.band
        )
    print(json.dumps(report, indent=2))
    if args.save:
        if args.save.suffix.lower() != ".awpen":
            raise ValueError("Save the fitted profile as a .awpen file")
        with OutputBatch(overwrite=not args.no_overwrite, sources=[args.scan]) as batch:
            profile.save(batch.stage(args.save))


def main(argv=None):
    """Run a pens subcommand with the supplied arguments and return its exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.cmd == "compare" and args.seed < 0:
            raise ValueError("seed must be a non-negative integer")
        args.handler(args)
    except (ValueError, OSError, RuntimeError, OverflowError) as exc:
        parser.error(str(exc))
    return 0
