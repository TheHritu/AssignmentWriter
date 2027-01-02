"""Command line for assignmentwriter."""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from dataclasses import replace
from pathlib import Path
from typing import List, Optional

from PIL import Image

from . import (
    INKS,
    AdditionalPenConfig,
    Assignment,
    AssignmentConfigOptions,
    NotebookLayout,
    __version__,
    available_papers,
    available_styles,
    save_images,
    save_pdf,
    write_on_photo,
)
from ._motion import SPEEDS
from ._output import OutputBatch
from ._validation import UnsupportedCharacterWarning
from .diagnostics import PreflightReport
from .pens.profiles import MODELS, QUALITY, SURFACES
from .plugins import check_notebook, iter_notebook_pages, preview_notebook

_INPUT_ERRORS = (OSError, ValueError, RuntimeError, Image.DecompressionBombError)


def _cmd_list(argv) -> int:
    """Parse argv, print the available styles and settings, and return zero on success."""
    parser = argparse.ArgumentParser(
        prog="assignmentwriter list", description="List supported rendering options."
    )
    parser.add_argument("--json", action="store_true", help="write the catalogue as JSON")
    args = parser.parse_args(argv)
    if args.json:
        print(
            json.dumps(
                {
                    "version": __version__,
                    "styles": {name: available_papers(name) for name in available_styles()},
                    "inks": list(INKS),
                    "pens": list(MODELS),
                    "speeds": list(SPEEDS),
                    "commands": ["list", *PLUGINS],
                }
            )
        )
        return 0
    print("Styles:", ", ".join(available_styles()))
    print("Papers:", ", ".join(available_papers()))
    print("Inks:  ", ", ".join(INKS.keys()), "(or any 6-digit hex color)")
    print("Pens:", ", ".join(MODELS))
    print("Speeds:", ", ".join(SPEEDS))
    print("Commands:", ", ".join(["list", *PLUGINS]))
    return 0


def _output_options(parser):
    """Add output protection and searchable PDF flags to parser."""
    parser.add_argument(
        "--no-overwrite",
        dest="overwrite",
        action="store_false",
        help="stop if any output file already exists",
    )


def _hand_options(p):
    """Add the pen, speed and fatigue options to argument parser p."""
    p.add_argument(
        "--speed", choices=SPEEDS, default="normal", help="writing pace (default: normal)"
    )
    p.add_argument("--pen", choices=MODELS, help="pen to simulate (default: ballpoint)")
    p.add_argument("--pen-profile", type=Path, help="saved .awpen profile")
    p.add_argument("--paper-surface", choices=SURFACES)
    p.add_argument("--pen-quality", choices=QUALITY)
    p.add_argument("--nib-angle-deg", type=float)
    p.add_argument("--ink-flow", type=float)
    p.add_argument("--pressure-gain", type=float)
    p.add_argument("--motion-speed", type=float, help="simulated x-heights per second")
    p.add_argument("--pen-seed", type=int)
    p.add_argument(
        "--fatigue", type=float, default=0.35, help="gradual changes down a page, 0 to 1"
    )
    p.add_argument("--min-spacing", type=float, help="minimum word spacing in x-heights")
    p.add_argument("--max-spacing", type=float, help="maximum word spacing in x-heights")
    p.add_argument(
        "--randomize-space",
        action="store_true",
        help="vary gaps between words within the spacing range",
    )
    p.add_argument(
        "--starting-fatigue", type=float, default=0.0, help="initial fatigue, 0 to --max-fatigue"
    )
    p.add_argument(
        "--fatigue-rate", type=float, default=1.0, help="fatigue multiplier (0 for no change)"
    )
    p.add_argument(
        "--max-fatigue", type=float, default=1.0, help="non-negative fatigue limit (default: 1)"
    )
    p.add_argument(
        "--continuous-fatigue",
        action="store_true",
        help="start each new page at the previous page's final fatigue level",
    )


def _photo_parser(command: str, description: str, *, required=True) -> argparse.ArgumentParser:
    """Return a parser for command with the supplied description.

    Set required=False for commands that can also run without a photo.
    """
    parser = argparse.ArgumentParser(prog=f"assignmentwriter {command}", description=description)
    parser.add_argument(
        "--image",
        "-i",
        type=Path,
        action="append",
        required=required,
        help="photo, repeat -i to alternate photos in notebook mode",
    )
    parser.add_argument("--start-row", type=int, help="first row, zero based (default 3)")
    parser.add_argument("--layout", type=Path, help="load a saved notebook layout")
    parser.add_argument(
        "--spread", action="store_true", default=None, help="split a two-page photograph"
    )
    parser.add_argument("--split-at", type=float, help="spine position as a fraction of width")
    parser.add_argument("--no-crop", dest="auto_crop", action="store_false", default=None)
    parser.add_argument(
        "--corners", type=float, nargs=8, metavar="N", help="TL TR BR BL coordinate fractions"
    )
    for flag in ("left", "right", "first-line", "row-gap", "bend"):
        parser.add_argument("--" + flag, type=float, help="fraction of page width or height")
    return parser


def _layout(args):
    """Return a NotebookLayout with explicitly supplied args overriding saved settings."""
    base = NotebookLayout.load(args.layout) if args.layout else NotebookLayout()
    return replace(
        base,
        **{
            k: v
            for k, v in vars(args).items()
            if k in NotebookLayout.__dataclass_fields__ and v is not None
        },
    )


def _pen_config(args) -> Optional[AdditionalPenConfig]:
    """Collect the optional pen flags without changing the command-line interface."""
    values = {name: getattr(args, name) for name in AdditionalPenConfig.__dataclass_fields__}
    return AdditionalPenConfig(**values) if any(v is not None for v in values.values()) else None


def _sources(args):
    """Return the input paths in args that must be protected during export."""
    return list(getattr(args, "image", None) or []) + [
        Path(f)
        for f in (
            getattr(args, "file", None),
            getattr(args, "layout", None),
            getattr(args, "pen_profile", None),
        )
        if f is not None
    ]


def _check_destinations(args: argparse.Namespace, paths: List[Path]) -> None:
    """Reject output paths that conflict with inputs or overwrite rules in args."""
    sources = {p.resolve() for p in _sources(args)}
    if any(path.resolve() in sources for path in paths):
        raise ValueError("Choose a different output path to preserve your input files.")


def _export(args, pages, target: Path) -> None:
    """Stream pages to target as a PDF or images, respecting the export settings in args."""
    _check_destinations(args, [target])
    sources = _sources(args)
    if args.searchable and target.suffix.lower() != ".pdf":
        raise ValueError("Choose a PDF output for --searchable.")
    if target.suffix.lower() == ".pdf":
        print(
            save_pdf(
                pages, target, searchable=args.searchable, sources=sources, overwrite=args.overwrite
            )
        )
    else:
        for path in save_images(pages, target, sources=sources, overwrite=args.overwrite):
            print(path)


def _cmd_preview(argv: List[str]) -> int:
    """Parse argv, save the requested alignment guides and return zero on success."""
    parser = _photo_parser("preview", "Mark detected notebook lines and the writing margin.")
    _output_options(parser)
    parser.add_argument("--save", "-o", default="guides.png", help="guide image path")
    parser.add_argument(
        "--save-layout", type=Path, help="save these controls and start row as JSON"
    )
    args = parser.parse_args(argv)
    target = Path(args.save)
    try:
        _check_destinations(args, [target])
        if len(args.image) != 1:
            parser.error("Preview one photo at a time.")
        layout = _layout(args)
        if args.save_layout:
            _check_destinations(args, [args.save_layout])
            if (
                args.save_layout.suffix.lower() != ".json"
                or args.save_layout.resolve() == target.resolve()
            ):
                parser.error("Use a separate .json file for the layout.")
        with OutputBatch(sources=_sources(args), overwrite=args.overwrite) as batch:
            preview_file = batch.stage(target)
            if args.save_layout:
                layout._write(batch.stage(args.save_layout))
            preview_notebook(args.image[0], layout=layout).save(preview_file)
    except _INPUT_ERRORS as exc:
        parser.error(str(exc))
    print(target)
    return 0


def _notebook_options(p):
    """Add notebook handwriting and colour choices to parser p."""
    p.add_argument("--style", "-s", default="cursive", choices=available_styles())
    p.add_argument("--ink", default=None, help="ink name or 6-digit hex")
    p.add_argument("--heading-color", default=None)
    p.add_argument("--stroke-width", type=float, help="pen width in pixels")
    p.add_argument(
        "--x-height-ratio", type=float, help="letter height as a fraction of the ruling gap"
    )
    _hand_options(p)
    p.add_argument("--seed", type=int, default=77)


def _cmd_photo(argv: List[str], *, paginate: bool = False) -> int:
    """Render argv as a photo job and return zero. Set paginate to use more sheets."""
    if paginate:
        parser = _photo_parser("notebook", "Flow notes across one or more notebook photos.")
        parser.add_argument(
            "--save", "-o", default="notebook.pdf", help="PDF, image path or folder"
        )
    else:
        parser = _photo_parser("photo", "Write one page on a photo of a ruled notebook.")
        parser.add_argument("--save", "-o", default="photo_handwritten.png", help="output png")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("text", nargs="?", help="text to write")
    group.add_argument("--file", "-f", help="utf-8 text or markdown file")
    _notebook_options(parser)
    _output_options(parser)
    parser.add_argument(
        "--no-enhance", action="store_true", help="skip the small contrast/brightness lift"
    )
    if paginate:
        parser.add_argument(
            "--searchable", action="store_true", help="include searchable text in a PDF"
        )
    args = parser.parse_args(argv)

    target = Path(args.save)
    options = dict(
        style=args.style,
        ink=args.ink,
        heading_color=args.heading_color,
        speed=args.speed,
        pen=args.pen,
        paper_surface=args.paper_surface,
        fatigue=args.fatigue,
        min_spacing=args.min_spacing,
        max_spacing=args.max_spacing,
        randomize_space=args.randomize_space,
        starting_fatigue=args.starting_fatigue,
        fatigue_rate=args.fatigue_rate,
        max_fatigue=args.max_fatigue,
        continuous_fatigue=args.continuous_fatigue,
        enhance=not args.no_enhance,
        stroke_width=args.stroke_width,
        x_height_ratio=args.x_height_ratio,
        seed=args.seed,
    )
    try:
        _check_destinations(args, [target])
        options["layout"] = _layout(args)
        options["pen_config"] = _pen_config(args)
        text = Path(args.file).read_text(encoding="utf-8-sig") if args.file else args.text
        if not paginate:
            if len(args.image) != 1:
                parser.error("For several images use notebook.")
            print(write_on_photo(args.image[0], text, target, overwrite=args.overwrite, **options))
        else:
            pages = iter_notebook_pages(args.image, text, **options)
            _export(args, pages, target)
    except _INPUT_ERRORS as exc:
        parser.error(str(exc))
    return 0


def _cmd_notebook(argv: List[str]) -> int:
    """Run the multi-page notebook command with argv and return its exit status."""
    return _cmd_photo(argv, paginate=True)


def _preflight(args, parser):
    """Return a PreflightReport for args, using parser to report incompatible options."""
    shared = (
        "style",
        "speed",
        "stroke_width",
        "ink",
        "heading_color",
        "pen",
        "fatigue",
        "min_spacing",
        "max_spacing",
        "randomize_space",
        "starting_fatigue",
        "fatigue_rate",
        "max_fatigue",
        "continuous_fatigue",
    )
    settings = {name: getattr(args, name) for name in shared}
    settings.update(pen_config=_pen_config(args), paper_surface=args.paper_surface)
    # Generated paper and photos have different default seeds. Zero is valid for both.
    if args.seed is not None:
        settings["seed"] = args.seed

    paper_options = ("paper", "x_height", "line_spacing", "date", "title", "slant_deg")
    if args.image:
        has_paper_options = any(getattr(args, name) is not None for name in paper_options)
        if has_paper_options or args.fmt != "auto" or args.no_auto_symbols:
            parser.error("Use generated paper options without -i.")
        notes = args.file.read_text("utf-8-sig") if args.file else None
        return check_notebook(
            args.image, notes, layout=_layout(args), x_height_ratio=args.x_height_ratio, **settings
        )

    if not args.file:
        parser.error("Provide notes with -f or a notebook photo with -i.")
    alignment_options = (*NotebookLayout.__dataclass_fields__, "x_height_ratio", "layout")
    if any(getattr(args, name, None) is not None for name in alignment_options):
        parser.error("Use notebook alignment options with -i.")

    settings.update({name: getattr(args, name) for name in paper_options})
    config = AssignmentConfigOptions(
        file=args.file, fmt=args.fmt, auto_symbols=not args.no_auto_symbols, **settings
    )
    return PreflightReport(*Assignment(config).preflight())


def _cmd_doctor(argv):
    """Check argv and return one for strict-mode warnings, otherwise zero."""
    parser = _photo_parser(
        "doctor", "Check page breaks and notebook alignment without exporting.", required=False
    )
    _notebook_options(parser)
    parser.set_defaults(seed=None)
    parser.add_argument("-f", "--file", type=Path, help="notes to measure")
    parser.add_argument("--slant-deg", type=float, help="generated handwriting slant in degrees")
    parser.add_argument("-p", "--paper", help="generated paper theme")
    parser.add_argument("--x-height", type=float, help="generated letter height")
    parser.add_argument("--line-spacing", type=float, help="generated row spacing")
    parser.add_argument("--title", help="title for generated paper")
    parser.add_argument("--date", help="essay date")
    parser.add_argument(
        "--format", dest="fmt", default="auto", choices=("auto", "plain", "markdown", "html")
    )
    parser.add_argument("--no-auto-symbols", action="store_true")
    parser.add_argument("--json", action="store_true", help="write a machine-readable page report")
    parser.add_argument(
        "--strict", action="store_true", help="return status 1 if the report contains issues"
    )
    args = parser.parse_args(argv)
    try:
        with warnings.catch_warnings(record=True) as emitted:
            warnings.simplefilter("always", UnsupportedCharacterWarning)
            result = _preflight(args, parser)
        result.issues.extend(str(item.message) for item in emitted)
        print(json.dumps(result.as_dict()) if args.json else result)
        return int(args.strict and bool(result.issues))
    except _INPUT_ERRORS as exc:
        parser.error(str(exc))


PLUGINS = {
    "preview": _cmd_preview,
    "notebook": _cmd_notebook,
    "photo": _cmd_photo,
    "doctor": _cmd_doctor,
}


def main(argv: Optional[List[str]] = None) -> int:
    """Run AssignmentWriter and return the selected command's exit status.

    Pass argv without the program name, or omit it to use the process arguments.
    Invalid command-line options raise SystemExit through argparse.
    """
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "pens":
        from .pens.command import main as pens_command

        return pens_command(args_list[1:])
    if args_list and args_list[0] == "list":
        return _cmd_list(args_list[1:])
    if args_list and args_list[0] in PLUGINS:
        return PLUGINS[args_list[0]](args_list[1:])

    parser = argparse.ArgumentParser(
        prog="assignmentwriter",
        description="Write text onto ruled paper, or onto a notebook photo.",
        epilog="Commands: pens (compare and tune), list, doctor (check fit), photo (one page), preview (alignment), notebook (all pages). "
        "Run assignmentwriter COMMAND --help for details.",
    )
    _output_options(parser)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("text", nargs="?", help="text to write")
    inputs.add_argument("--file", "-f", help="utf-8 text, markdown, or html file")
    parser.add_argument(
        "--style",
        "-s",
        default="cursive",
        choices=available_styles(),
        help="Handwriting style (default: cursive)",
    )
    parser.add_argument("--paper", "-p", default=None, help="paper name for the chosen style")
    parser.add_argument("--ink", default=None, help="ink name or hex, e.g. blue, navy, #142c92")
    parser.add_argument("--heading-color", default=None)
    parser.add_argument("--highlight-color", default=None)
    parser.add_argument("--accent-color", default=None)
    parser.add_argument(
        "--format", dest="fmt", default="auto", choices=["auto", "plain", "markdown", "html"]
    )
    parser.add_argument("--title", default=None)
    parser.add_argument("--date", default=None, help="top-right date for essay style")
    parser.add_argument("--save", "-o", default="assignment.png", help="png or pdf path")
    parser.add_argument(
        "--searchable", action="store_true", help="include searchable text in a PDF"
    )
    parser.add_argument("--pdf", action="store_true", help="save every page in one pdf")
    parser.add_argument("--page-numbers", action="store_true")
    parser.add_argument("--no-auto-symbols", action="store_true")
    parser.add_argument("--x-height", type=float, help="letter height in pixels")
    parser.add_argument("--line-spacing", type=float, help="row spacing in pixels")
    parser.add_argument("--stroke-width", type=float, help="pen width in pixels")
    parser.add_argument("--slant-deg", type=float, help="handwriting slant in degrees")
    _hand_options(parser)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(args_list)

    if not args.text and not args.file:
        parser.print_help()
        return 1

    try:
        options = {
            k: v for k, v in vars(args).items() if k not in AdditionalPenConfig.__dataclass_fields__
        }
        options["pen_config"] = _pen_config(args)
        target = Path(options.pop("save"))
        force_pdf = options.pop("pdf")
        options.pop("searchable")
        options.pop("overwrite")
        if force_pdf and target.suffix.lower() != ".pdf":
            target = target.with_suffix(".pdf")
        options["auto_symbols"] = not options.pop("no_auto_symbols")
        assignment = Assignment(AssignmentConfigOptions(**options))
        _export(args, assignment.iter_pages(), target)
    except _INPUT_ERRORS as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
