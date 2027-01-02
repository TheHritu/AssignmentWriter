"""Write assignments in handwriting, either on generated paper or a notebook photo."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple, Union

from PIL import Image

from . import (
    engine_css,
    engine_cursive,
    engine_essay,
    engine_letter,
    engine_neat,
    engine_quill,
    engine_scholar,
    photo_compositor,
)
from ._export import save_images, save_pdf
from ._motion import validate_hand
from ._validation import UnsupportedCharacterWarning, validate_dimensions, validate_seed
from ._version import __version__
from .diagnostics import PreflightReport
from .notebook import NotebookLayout, layout_for
from .pens.profiles import AdditionalPenConfig, profile_path
from .pens.profiles import resolve as resolve_pen

RGB = Tuple[int, int, int]

STYLES: Dict[str, object] = {
    "cursive": engine_cursive,
    "neat": engine_neat,
    "letter": engine_letter,
    "css": engine_css,
    "essay": engine_essay,
    "quill": engine_quill,
    "scholar": engine_scholar,
}

DEFAULT_PAPER = {
    "cursive": "spiral",
    "neat": "register",
    "letter": "stationery",
    "css": "exam",
    "essay": "essay",
    "quill": engine_quill.HandwritingEngine.default_theme,
    "scholar": engine_scholar.HandwritingEngine.default_theme,
}

INKS: Dict[str, RGB] = {
    "navy": (16, 26, 62),
    "blue": (20, 44, 146),
    "black": (20, 20, 24),
    "red": (168, 28, 34),
    "green": (24, 108, 62),
    "purple": (86, 36, 128),
    "brown": (92, 54, 30),
    "teal": (18, 102, 108),
    "orange": (196, 86, 18),
    "magenta": (166, 34, 104),
    "graphite": (48, 52, 58),
}


def available_styles() -> List[str]:
    """Return the built-in handwriting names in display order."""
    return list(STYLES)


def _style_key(style: str) -> str:
    """Return the canonical name for style, raising ValueError for an unknown hand."""
    key = style.strip().lower()
    if key not in STYLES:
        raise ValueError(f"Unknown style {style!r}. Available: {available_styles()}")
    return key


def available_papers(style: Optional[str] = None) -> List[str]:
    """Return the paper names available to a handwriting style.

    Pass a style name to filter the list. With style=None, each paper appears
    once, in the order the engines first offer it.
    """
    if style is not None:
        return list(STYLES[_style_key(style)].THEMES)
    themes = (name for engine in STYLES.values() for name in engine.THEMES)
    return list(dict.fromkeys(themes))


def _resolve_ink(value: Optional[Union[str, RGB]]) -> Optional[RGB]:
    """Return an RGB tuple for a name, hex string or RGB value. None keeps the default ink."""
    if value is None:
        return None
    if isinstance(value, tuple) and len(value) == 3:
        if all(type(n) is int and 0 <= n <= 255 for n in value):
            return value
        raise ValueError("RGB channels must be integers between 0 and 255.")
    if not isinstance(value, str):
        raise ValueError("Choose an ink name, a hex string or an RGB tuple.")
    color = value.strip().lower().removeprefix("#")
    if color in INKS:
        return INKS[color]
    if re.fullmatch(r"[0-9a-f]{6}", color):
        return (int(color[:2], 16), int(color[2:4], 16), int(color[4:], 16))
    raise ValueError(
        f"Unknown ink color: {value!r}. Choose from {list(INKS)} or a 6-digit hex color."
    )


@dataclass
class AssignmentConfigOptions:
    """Settings for one document on generated paper.

    Args:
        text: Non-empty notes. Supply exactly one of text and file.
        file: Path to a UTF-8 document, read when the job runs.
        style: Handwriting name from available_styles().
        paper: Paper theme. Defaults to the selected style's paper.
        ink: Body ink as a colour name, hex string or RGB tuple.
        heading_color: Ink for headings.
        highlight_color: Colour behind highlighted text.
        accent_color: Colour for details such as list markers.
        fmt: Input mode. Use "auto", "plain", "markdown" or "html".
        title: Optional heading above the first line.
        auto_symbols: Convert symbol shortcuts where supported.
        page_numbers: Add page numbers to the output.
        x_height: Lowercase letter height in pixels.
        line_spacing: Distance between baselines in pixels.
        stroke_width: Base pen width in pixels.
        slant_deg: Letter slant in degrees.
        date: Optional date to write on essay paper.
        seed: Non-negative integer that makes variations repeatable.
        speed: Writing pace, from "careful" through "normal" to "rushed".
        pen: Pen model. The default is ballpoint unless the profile specifies a model.
        pen_config: Optional AdditionalPenConfig for a profile, nib, pressure and motion.
        paper_surface: Use "notebook" (default) for ordinary paper, "smooth" for crisp
            edges, "absorbent" for more spread, "toothy" for grain or "photo" to
            sample the page texture. This leaves the page layout unchanged.
        fatigue: Strength of the gradual change in handwriting, from 0 to 1.
        min_spacing: Minimum word spacing in x-heights. Omit both bounds for the usual hand.
        max_spacing: Maximum spacing. A single bound sets a fixed gap.
        randomize_space: Vary the gap between words within the specified range.
        starting_fatigue: Initial fatigue, between zero and max_fatigue.
        fatigue_rate: Multiplier for the change down a page. Zero holds fatigue constant.
        max_fatigue: Non-negative fatigue limit. Defaults to 1 and can be raised.
        continuous_fatigue: Carry the last row's fatigue into the next page.
    """

    text: Optional[str] = None
    file: Optional[Union[str, Path]] = None
    style: str = "cursive"
    paper: Optional[str] = None
    ink: Optional[Union[str, RGB]] = None
    heading_color: Optional[Union[str, RGB]] = None
    highlight_color: Optional[Union[str, RGB]] = None
    accent_color: Optional[Union[str, RGB]] = None
    fmt: str = "auto"
    title: Optional[str] = None
    auto_symbols: bool = True
    page_numbers: bool = False
    x_height: Optional[float] = None
    line_spacing: Optional[float] = None
    stroke_width: Optional[float] = None
    slant_deg: Optional[float] = None
    date: Optional[str] = None
    seed: int = 42
    speed: str = "normal"
    pen: Optional[str] = None
    fatigue: float = 0.35
    min_spacing: Optional[float] = None
    max_spacing: Optional[float] = None
    randomize_space: bool = False
    starting_fatigue: float = 0.0
    fatigue_rate: float = 1.0
    max_fatigue: float = 1.0
    continuous_fatigue: bool = False
    pen_config: Optional[AdditionalPenConfig] = None
    paper_surface: Optional[str] = None

    def __post_init__(self) -> None:
        """Validate the document settings and fill in the default paper for the chosen style."""
        if (self.text is None) == (self.file is None):
            raise ValueError("Provide either `text` or `file` (not both).")
        if self.text is not None and (not isinstance(self.text, str) or not self.text.strip()):
            raise ValueError("Provide some non-empty text.")
        if self.fmt not in ("auto", "plain", "markdown", "html"):
            raise ValueError("Choose auto, plain, markdown or html as the input format.")
        validate_seed(self.seed)
        settings = resolve_pen(
            self.pen, pen_config=self.pen_config, paper_surface=self.paper_surface, seed=self.seed
        )
        self.pen = settings.profile.model
        validate_hand(
            self.pen,
            self.speed,
            self.fatigue,
            min_spacing=self.min_spacing,
            max_spacing=self.max_spacing,
            randomize_space=self.randomize_space,
            starting_fatigue=self.starting_fatigue,
            fatigue_rate=self.fatigue_rate,
            max_fatigue=self.max_fatigue,
            continuous_fatigue=self.continuous_fatigue,
        )
        validate_dimensions(
            x_height=self.x_height, stroke_width=self.stroke_width, line_spacing=self.line_spacing
        )
        if self.slant_deg is not None and (
            type(self.slant_deg) not in (int, float)
            or not math.isfinite(self.slant_deg)
            or abs(self.slant_deg) >= 90
        ):
            raise ValueError("slant_deg must be between -90 and 90 degrees, exclusive.")
        if not isinstance(self.style, str) or (
            self.paper is not None and not isinstance(self.paper, str)
        ):
            raise ValueError("Style and paper names must be strings.")
        if any(v is not None and not isinstance(v, str) for v in (self.title, self.date)):
            raise ValueError("Title and date must be strings.")
        self.style = _style_key(self.style)
        if self.paper is None:
            self.paper = DEFAULT_PAPER[self.style]
        else:
            self.paper = self.paper.strip().lower()

        # Catch invalid colours when the job is configured, even for a lazy render.
        for color in (self.ink, self.heading_color, self.highlight_color, self.accent_color):
            _resolve_ink(color)


class AssignmentResult:
    """Materialized pages that can be indexed and exported more than once."""

    def __init__(self, pages: List[Image.Image], dpi: float = 200.0, *, sources=()) -> None:
        """Keep the rendered pages and their PDF resolution in dpi.

        Paths in sources are protected from accidental replacement during export.
        """
        self._sources = tuple(Path(p).resolve() for p in sources)
        self._pages = pages
        self._dpi = dpi
        self._last_saved: List[Path] = []

    def __bool__(self) -> bool:
        """Return whether the result contains any pages."""
        return len(self._pages) > 0

    def __len__(self) -> int:
        """Return the number of rendered pages."""
        return len(self._pages)

    def __getitem__(self, idx: int) -> Image.Image:
        """Return the Pillow image at zero-based position idx, or a list for a slice."""
        return self._pages[idx]

    def __iter__(self) -> Iterator[Image.Image]:
        """Return an iterator over the rendered images in reading order."""
        return iter(self._pages)

    @property
    def image(self) -> Optional[Image.Image]:
        """Return the first Pillow image, or None for an empty result."""
        return self._pages[0] if self._pages else None

    def save(self, path: Union[str, Path] = "assignment.png", *, overwrite=True) -> List[Path]:
        """Save the pages as images and return their paths in reading order.

        Args:
            path: Filename or directory. A multi-page result gets numbered filenames.
            overwrite: If False, fail before replacing any existing output.
        """
        self._last_saved = save_images(
            self._pages, path, sources=self._sources, overwrite=overwrite
        )
        return self._last_saved

    def save_pdf(
        self, path: Union[str, Path] = "assignment.pdf", *, searchable=False, overwrite=True
    ) -> Optional[Path]:
        """Save all pages in one PDF.

        Args:
            path: Destination PDF filename.
            searchable: Include the source text at each recorded baseline.
            overwrite: If False, refuse to replace an existing file.

        Returns:
            The saved path, or None when the result contains no pages.
        """
        if not self._pages:
            return None
        target = save_pdf(
            self._pages,
            path,
            dpi=self._dpi,
            searchable=searchable,
            sources=self._sources,
            overwrite=overwrite,
        )
        self._last_saved = [target]
        return target

    def __str__(self) -> str:
        """Return the paths from the last export, one per line."""
        return "\n".join(str(p) for p in self._last_saved)


class Assignment:
    """Plan and render a document using a built-in hand and paper theme."""

    def __init__(self, config: AssignmentConfigOptions) -> None:
        """Keep config for later rendering. File inputs are read on demand."""
        self.config = config

    def _get_engine_module(self):
        """Return the rendering module selected by the document's style."""
        return STYLES[self.config.style]

    def _load_text(self) -> str:
        """Return the supplied text or read it from the configured UTF-8 file."""
        if self.config.file is not None:
            source_path = Path(self.config.file)
            if not source_path.is_file():
                raise ValueError(f"Input file not found: {source_path}")
            content = source_path.read_text(encoding="utf-8-sig")
            if not content.strip():
                raise ValueError(f"Input file is empty: {source_path}")
            return content
        assert self.config.text is not None
        return self.config.text

    def create(self) -> AssignmentResult:
        """Render the whole document and return an AssignmentResult.

        Use this when you need page indexing or several exports of the same images.
        """
        inputs = (self.config.file, profile_path(self.config.pen_config))
        sources = [path for path in inputs if path is not None]
        return AssignmentResult(
            list(self.iter_pages()),
            dpi=self._get_engine_module().RenderOptions.pdf_dpi,
            sources=sources,
        )

    def iter_pages(self) -> Iterator[Image.Image]:
        """Return an iterator that renders one Pillow image at a time in page order."""
        engine, text, paper = self._prepare()
        return engine.iter_pages(text, theme=paper, fmt=self.config.fmt, title=self.config.title)

    def preflight(self):
        """Check the layout before rendering any images.

        Returns:
            A pair of lists. The first gives (used rows, capacity) for each page.
            The second contains layout warnings, such as a one-word continuation.
        """
        from ._flow import report
        from ._layout import paper_plan

        engine, text, paper = self._prepare()
        essay = self.config.style == "essay"
        if essay:
            if self.config.fmt == "html":
                raise ValueError("Essay supports plain text and Markdown.")
            engine = engine._page_engine()
        rows, capacity, _ = paper_plan(
            engine,
            text,
            self.config.title,
            paper,
            self.config.fmt,
            essay=essay,
            date=self.config.date if essay else None,
        )
        from .pens.adapters import risk

        pages, issues = report(rows, [capacity])
        return pages, issues + risk(engine)

    def _prepare(self):
        """Return the configured engine, document text and paper name for this render."""
        module = self._get_engine_module()
        text = self._load_text()
        config = self.config
        paper = config.paper
        if config.style == "essay" and paper == "exam":
            paper = "essay"
        if paper not in module.THEMES:
            raise ValueError(
                f"Unknown paper theme {paper!r}. Available: {available_papers(config.style)}"
            )

        # Omitted dimensions inherit the chosen hand's defaults.
        overrides = {}
        for name in ("x_height", "line_spacing", "stroke_width", "slant_deg"):
            value = getattr(config, name)
            if value is not None:
                overrides[name] = value
        if config.date is not None and config.style == "essay":
            overrides["date_str"] = config.date

        options = module.RenderOptions(
            ink_color=_resolve_ink(config.ink),
            heading_color=_resolve_ink(config.heading_color),
            highlight_color=_resolve_ink(config.highlight_color),
            accent_color=_resolve_ink(config.accent_color),
            enable_auto_symbols=config.auto_symbols,
            enable_page_numbers=config.page_numbers,
            seed=config.seed,
            speed=config.speed,
            pen=config.pen,
            fatigue=config.fatigue,
            min_spacing=config.min_spacing,
            max_spacing=config.max_spacing,
            randomize_space=config.randomize_space,
            starting_fatigue=config.starting_fatigue,
            fatigue_rate=config.fatigue_rate,
            max_fatigue=config.max_fatigue,
            continuous_fatigue=config.continuous_fatigue,
            width_is_explicit=config.stroke_width is not None,
            pen_config=config.pen_config,
            paper_surface=config.paper_surface,
            **overrides,
        )
        return module.HandwritingEngine(options), text, paper


# Photo lettering is sized relative to the measured distance between rules.
_PHOTO_DEFAULTS = {
    "quill": engine_quill.PHOTO_DEFAULTS,
    "scholar": engine_scholar.PHOTO_DEFAULTS,
    "cursive": dict(
        ink_rgb=(16, 26, 62),
        heading_rgb=(16, 26, 62),
        accent_rgb=(16, 26, 62),
        x_height_ratio=0.33,
        stroke_width=2.55,
    ),
    "neat": dict(
        ink_rgb=(20, 44, 146),
        heading_rgb=(18, 18, 22),
        accent_rgb=(18, 18, 22),
        x_height_ratio=0.30,
        stroke_width=2.15,
        slant_deg=8.0,
        word_spacing=1.20,
        letter_spacing=0.02,
    ),
    "letter": dict(
        ink_rgb=(24, 24, 26),
        heading_rgb=(20, 20, 24),
        accent_rgb=(24, 24, 26),
        x_height_ratio=0.28,
        stroke_width=2.45,
        slant_deg=5.5,
        word_spacing=1.12,
        letter_spacing=-0.02,
    ),
    "css": dict(
        ink_rgb=(26, 26, 30),
        heading_rgb=(20, 20, 24),
        accent_rgb=(26, 26, 30),
        x_height_ratio=0.30,
        stroke_width=2.30,
        slant_deg=11.5,
        word_spacing=1.15,
        letter_spacing=0.08,
    ),
}


def write_on_photo(
    photo_path: Union[str, Path],
    text: str,
    out_path: Union[str, Path] = "photo_handwritten.png",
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
    overwrite: bool = True,
) -> Path:
    """Write a single notebook page and return the saved image path.

    Args:
        photo_path: Path to one photograph of ruled paper.
        text: Notes to lay out across the available rows.
        out_path: Destination image filename.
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
        overwrite: If False, refuse to replace an existing output.

    Raises:
        ValueError: The output would replace an input or the layout is invalid.

    If text overflows, only the first page is saved and a warning is issued.
    Use render_notebook() for every page.
    """
    if any(
        Path(p).resolve() == Path(out_path).resolve()
        for p in (photo_path, layout, profile_path(pen_config))
        if isinstance(p, (str, Path))
    ):
        raise ValueError("Choose a different output path to preserve your input files.")
    pages = _photo_pages(
        photo_path,
        text,
        single_page=True,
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
    return photo_compositor._save_first_page(pages, str(out_path), overwrite=overwrite)


def _photo_pages(
    photo_path: Union[str, Path, List[Union[str, Path]]],
    text: Optional[str],
    *,
    single_page: bool = False,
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
    preflight: Optional[PreflightReport] = None,
) -> Iterator[Image.Image]:
    """Build a photo renderer for photo_path and text, or plan its rows.

    The style, ink, heading_color and accent_color select the hand and colours.
    x_height_ratio and stroke_width set the pen scale. start_row overrides
    layout, and enhance adjusts the background. seed, speed, pen, pen_config
    and fatigue control the strokes. paper_surface accepts "notebook" (default),
    "smooth", "absorbent", "toothy" and "photo".
    single_page warns on overflow. Pass a preflight report
    to collect measurements through an empty iterator instead of yielding images.
    """
    validate_seed(seed)
    geometry_only = preflight is not None and text is None
    if not geometry_only and (not isinstance(text, str) or not text.strip()):
        raise ValueError("Provide some text to write on the notebook.")
    layout = layout_for(layout, start_row)
    settings = resolve_pen(pen, pen_config=pen_config, paper_surface=paper_surface, seed=seed)
    pen = settings.profile.model
    if pen_config is not None and pen_config.pen_profile is not None:
        # Keep one profile for the entire render, even if the file changes between pages.
        pen_config = replace(pen_config, pen_profile=settings.profile)
    validate_hand(
        pen,
        speed,
        fatigue,
        min_spacing=min_spacing,
        max_spacing=max_spacing,
        randomize_space=randomize_space,
        starting_fatigue=starting_fatigue,
        fatigue_rate=fatigue_rate,
        max_fatigue=max_fatigue,
        continuous_fatigue=continuous_fatigue,
    )
    validate_dimensions(x_height_ratio=x_height_ratio, stroke_width=stroke_width)
    if not isinstance(style, str):
        raise ValueError("Style must be a string.")
    key = _style_key(style)
    common = dict(
        single_page=single_page,
        layout=layout,
        start_row=start_row,
        enhance=enhance,
        seed=seed,
        pen=pen,
        speed=speed,
        fatigue=fatigue,
        min_spacing=min_spacing,
        max_spacing=max_spacing,
        randomize_space=randomize_space,
        starting_fatigue=starting_fatigue,
        fatigue_rate=fatigue_rate,
        max_fatigue=max_fatigue,
        continuous_fatigue=continuous_fatigue,
        preflight=preflight,
        width_is_explicit=stroke_width is not None,
        pen_config=pen_config,
        paper_surface=paper_surface,
    )

    # Essay headings inherit the body ink and the essay renderer handles spacing.
    if key == "essay":
        body = _resolve_ink(ink) or (48, 52, 58)
        return photo_compositor.iter_essay_pages(
            photo_path,
            text,
            ink_rgb=body,
            heading_rgb=_resolve_ink(heading_color) or body,
            x_height_ratio=0.28 if x_height_ratio is None else x_height_ratio,
            stroke_width=2.05 if stroke_width is None else stroke_width,
            **common,
        )

    options = _PHOTO_DEFAULTS.get(key, _PHOTO_DEFAULTS["cursive"]).copy()
    for name, color in (
        ("ink_rgb", ink),
        ("heading_rgb", heading_color),
        ("accent_rgb", accent_color),
    ):
        options[name] = _resolve_ink(color) or options[name]
    if x_height_ratio is not None:
        options["x_height_ratio"] = x_height_ratio
    if stroke_width is not None:
        options["stroke_width"] = stroke_width
    return photo_compositor.iter_engine_pages(STYLES[key], photo_path, text, **common, **options)


__all__ = [
    "__version__",
    "AdditionalPenConfig",
    "NotebookLayout",
    "PreflightReport",
    "Assignment",
    "AssignmentConfigOptions",
    "AssignmentResult",
    "available_styles",
    "available_papers",
    "INKS",
    "STYLES",
    "DEFAULT_PAPER",
    "write_on_photo",
    "save_pdf",
    "save_images",
    "UnsupportedCharacterWarning",
]
