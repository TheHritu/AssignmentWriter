"""Optional notebook tools using the same layout and detection as photo mode."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator, List, Optional, Union

import numpy as np
from PIL import Image, ImageDraw

from . import RGB, AssignmentResult, PreflightReport, _photo_pages, photo_compositor
from ._spaces import PageAnalysis as PageAnalysis
from ._spaces import inspect_page as inspect_page
from .notebook import NotebookLayout, layout_for, prepare, sources
from .pens.profiles import AdditionalPenConfig, profile_path


def preview_notebook(
    photo_path: Union[str, Path],
    *,
    start_row: Optional[int] = None,
    layout: Optional[Union[str, Path, NotebookLayout]] = None,
) -> Image.Image:
    """Return a Pillow image of the guides used to write on a notebook.

    Args:
        photo_path: Path to the original notebook photograph.
        start_row: First writable row, counted from zero.
        layout: NotebookLayout or JSON path. A spread shows both halves together.
    """
    layout = layout_for(layout, start_row)
    pages = []
    for source in sources(photo_path, layout):
        sheet = prepare(*source, layout)
        preview = Image.fromarray(sheet.pixels)
        draw = ImageDraw.Draw(preview)
        weight = max(2, round(preview.width / 500))
        # Keep the margin guides in the ruled area, behind the starting dot.
        for boundary in (sheet.left, sheet.end):
            line = [
                (boundary(i), float(photo_compositor._eval_poly(c, boundary(i))))
                for i, c in enumerate(sheet.curves)
            ]
            draw.line(line, fill="#ed7217", width=weight)
        for index, curve in enumerate(sheet.curves[:-1]):
            xs = np.linspace(sheet.left(index), sheet.end(index), 100)
            ys = photo_compositor._eval_poly(curve, xs)
            points = list(zip(xs.tolist(), ys.tolist()))
            color = "#858b95" if index < sheet.start else "#1765df"
            if index == sheet.start:
                color = "#009d55"
                radius = weight * 4
                x, y = points[0]
                draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)
            if sheet.confidence[index] < 0.54:
                color = "#c23791"
                x, y = points[-1]
                draw.rectangle(
                    (x - 3 * weight, y - 3 * weight, x + 3 * weight, y + 3 * weight), fill=color
                )
            draw.line(points, fill=color, width=weight * (2 if index == sheet.start else 1))
        pages.append(preview)
    if len(pages) == 1:
        return pages[0]
    combined = Image.new(
        "RGB", (sum(im.width for im in pages), max(im.height for im in pages)), "white"
    )
    x = 0
    for im in pages:
        combined.paste(im, (x, 0))
        x += im.width
    return combined


def check_notebook(
    photo_path: Union[str, Path, List[Union[str, Path]]],
    text: Optional[str] = None,
    **options,
) -> PreflightReport:
    """Measure the notebook and check page breaks without drawing any ink.

    Args:
        photo_path: One photo path or a sequence of paths.
        text: Optional notes to lay out. Omit to check only the page geometry.
        **options: The same options as iter_notebook_pages(), including pen_config
            and paper_surface ("notebook" by default, "smooth", "absorbent",
            "toothy" or "photo").

    Returns:
        A PreflightReport with row counts, sheet measurements and warnings.
        Reported row indices start at zero.
    """
    result = PreflightReport()
    # Exhaust the lazy planner. The preflight path allocates no output images.
    for _ in _photo_pages(photo_path, text, preflight=result, **options):
        raise RuntimeError("Preflight unexpectedly produced a page.")
    return result


def iter_notebook_pages(
    photo_path: Union[str, Path, List[Union[str, Path]]],
    text: str,
    *,
    style: str = "cursive",
    ink: Optional[Union[str, RGB]] = None,
    heading_color: Optional[Union[str, RGB]] = None,
    accent_color: Optional[Union[str, RGB]] = None,
    x_height_ratio: Optional[float] = None,
    stroke_width: Optional[float] = None,
    start_row: Optional[int] = None,
    enhance: bool = True,
    seed: int = 77,
    speed: str = "normal",
    pen: Optional[str] = None,
    fatigue: float = 0.35,
    min_spacing: Optional[float] = None,
    max_spacing: Optional[float] = None,
    randomize_space: bool = False,
    starting_fatigue: float = 0.0,
    fatigue_rate: float = 1.0,
    max_fatigue: float = 1.0,
    continuous_fatigue: bool = False,
    layout: Optional[Union[str, Path, NotebookLayout]] = None,
    pen_config: Optional[AdditionalPenConfig] = None,
    paper_surface: Optional[str] = None,
) -> Iterator[Image.Image]:
    """Render notebook pages as they are needed.

    Args:
        photo_path: A ruled photo path or a sequence of paths to cycle through.
        text: Notes to lay out across the available rows.
        style: Handwriting style, for example "neat".
        ink: Body colour as a name, hex string or RGB tuple.
        heading_color: Override the style's heading ink.
        accent_color: Override the colour of list markers and quote details.
        x_height_ratio: Lowercase letter height as a fraction of the row gap.
        stroke_width: Base stroke thickness in pixels.
        start_row: Zero-based first row, overriding the layout when supplied.
        enhance: Adjust contrast and lighting before adding ink.
        seed: Non-negative integer for repeatable handwriting.
        speed: Writing pace ("careful", "normal" or "rushed").
        pen: Pen model. The default is ballpoint unless the profile specifies a model.
        pen_config: Optional AdditionalPenConfig for a profile, nib, pressure and motion.
        paper_surface: Use "notebook" (default) for ordinary paper, "smooth" for crisp
            edges, "absorbent" for more spread, "toothy" for grain or "photo" to
            sample the page texture. This leaves the page layout unchanged.
        fatigue: Amount of gradual variation down the page, from 0 to 1.
        min_spacing: Minimum word spacing in x-heights. Omit both bounds for the usual hand.
        max_spacing: Maximum spacing. A single bound sets a fixed gap.
        randomize_space: Vary the gap between words within the specified range.
        starting_fatigue: Initial fatigue, between zero and max_fatigue.
        fatigue_rate: Multiplier for the change down a page. Zero holds fatigue constant.
        max_fatigue: Non-negative fatigue limit. Defaults to 1 and can be raised.
        continuous_fatigue: Carry the last row's fatigue into the next page.
        layout: A NotebookLayout or a saved layout path. Omit for automatic guides.

    Returns:
        An iterator over Pillow images in reading order. The first image is
        rendered when you start iterating.
    """
    return _photo_pages(
        photo_path,
        text,
        style=style,
        ink=ink,
        heading_color=heading_color,
        accent_color=accent_color,
        x_height_ratio=x_height_ratio,
        stroke_width=stroke_width,
        start_row=start_row,
        enhance=enhance,
        seed=seed,
        speed=speed,
        pen=pen,
        fatigue=fatigue,
        min_spacing=min_spacing,
        max_spacing=max_spacing,
        randomize_space=randomize_space,
        starting_fatigue=starting_fatigue,
        fatigue_rate=fatigue_rate,
        max_fatigue=max_fatigue,
        continuous_fatigue=continuous_fatigue,
        pen_config=pen_config,
        paper_surface=paper_surface,
        layout=layout,
    )


def render_notebook(
    photo_path: Union[str, Path, List[Union[str, Path]]],
    text: str,
    *,
    style: str = "cursive",
    ink: Optional[Union[str, RGB]] = None,
    heading_color: Optional[Union[str, RGB]] = None,
    accent_color: Optional[Union[str, RGB]] = None,
    x_height_ratio: Optional[float] = None,
    stroke_width: Optional[float] = None,
    start_row: Optional[int] = None,
    enhance: bool = True,
    seed: int = 77,
    speed: str = "normal",
    pen: Optional[str] = None,
    fatigue: float = 0.35,
    min_spacing: Optional[float] = None,
    max_spacing: Optional[float] = None,
    randomize_space: bool = False,
    starting_fatigue: float = 0.0,
    fatigue_rate: float = 1.0,
    max_fatigue: float = 1.0,
    continuous_fatigue: bool = False,
    layout: Optional[Union[str, Path, NotebookLayout]] = None,
    pen_config: Optional[AdditionalPenConfig] = None,
    paper_surface: Optional[str] = None,
) -> AssignmentResult:
    """Write notes on one or more blank notebook photos.

    Args:
        photo_path: A ruled photo path or a sequence of paths to cycle through.
        text: Notes to lay out across the available rows.
        style: Handwriting style, for example "neat".
        ink: Body colour as a name, hex string or RGB tuple.
        heading_color: Override the style's heading ink.
        accent_color: Override the colour of list markers and quote details.
        x_height_ratio: Lowercase letter height as a fraction of the row gap.
        stroke_width: Base stroke thickness in pixels.
        start_row: Zero-based first row, overriding the layout when supplied.
        enhance: Adjust contrast and lighting before adding ink.
        seed: Non-negative integer for repeatable handwriting.
        speed: Writing pace ("careful", "normal" or "rushed").
        pen: Pen model. The default is ballpoint unless the profile specifies a model.
        pen_config: Optional AdditionalPenConfig for a profile, nib, pressure and motion.
        paper_surface: Use "notebook" (default) for ordinary paper, "smooth" for crisp
            edges, "absorbent" for more spread, "toothy" for grain or "photo" to
            sample the page texture. This leaves the page layout unchanged.
        fatigue: Amount of gradual variation down the page, from 0 to 1.
        min_spacing: Minimum word spacing in x-heights. Omit both bounds for the usual hand.
        max_spacing: Maximum spacing. A single bound sets a fixed gap.
        randomize_space: Vary the gap between words within the specified range.
        starting_fatigue: Initial fatigue, between zero and max_fatigue.
        fatigue_rate: Multiplier for the change down a page. Zero holds fatigue constant.
        max_fatigue: Non-negative fatigue limit. Defaults to 1 and can be raised.
        continuous_fatigue: Carry the last row's fatigue into the next page.
        layout: A NotebookLayout or a saved layout path. Omit for automatic guides.

    Returns:
        An AssignmentResult containing all pages, ready to index or export.
        For a long document, iter_notebook_pages() keeps fewer images in memory.
    """
    pages = iter_notebook_pages(
        photo_path,
        text,
        style=style,
        ink=ink,
        heading_color=heading_color,
        accent_color=accent_color,
        x_height_ratio=x_height_ratio,
        stroke_width=stroke_width,
        start_row=start_row,
        enhance=enhance,
        seed=seed,
        speed=speed,
        pen=pen,
        fatigue=fatigue,
        min_spacing=min_spacing,
        max_spacing=max_spacing,
        randomize_space=randomize_space,
        starting_fatigue=starting_fatigue,
        fatigue_rate=fatigue_rate,
        max_fatigue=max_fatigue,
        continuous_fatigue=continuous_fatigue,
        pen_config=pen_config,
        paper_surface=paper_surface,
        layout=layout,
    )
    inputs = [photo_path] if isinstance(photo_path, (str, Path)) else list(photo_path)
    if isinstance(layout, (str, Path)):
        inputs.append(layout)
    profile = profile_path(pen_config)
    if profile is not None:
        inputs.append(profile)
    return AssignmentResult(list(pages), sources=inputs)
