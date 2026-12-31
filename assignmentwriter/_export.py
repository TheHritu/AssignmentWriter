"""Write page iterators without retaining full-resolution pages in memory."""

from __future__ import annotations

import math
from io import BytesIO
from itertools import chain
from pathlib import Path
from typing import BinaryIO, Iterable, List, Union

from PIL import Image

from ._output import OutputBatch


def _search_layer(lines, height, dpi, number, obj):
    """Return PDF font resources and invisible text positioned at the recorded lines.

    Use height and dpi to convert image coordinates to points. Write font data
    through obj starting at the supplied object number. Empty lines need no font.
    """
    if lines is None:
        raise ValueError("Searchable PDF needs pages rendered from text by AssignmentWriter.")
    if not lines:
        return "", ""  # A page containing just a horizontal rule.
    # Keep ASCII intact and map additional characters with a per-page Unicode CMap.
    extra = sorted({c for *_, line in lines for c in line if not 32 <= ord(c) <= 126})
    alphabet = [chr(i) for i in range(32, 127)] + extra
    if len(alphabet) > 224:
        raise ValueError("Too many distinct symbols on one searchable page.")
    codes = {c: i + 32 for i, c in enumerate(alphabet)}
    cmap = [
        "/CIDInit /ProcSet findresource begin",
        "12 dict begin",
        "begincmap",
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
        "/CMapName /AssignmentWriter def",
        "/CMapType 2 def",
        "1 begincodespacerange",
        "<00> <FF>",
        "endcodespacerange",
    ]
    for i in range(0, len(alphabet), 96):
        group = alphabet[i : i + 96]
        cmap.append(f"{len(group)} beginbfchar")
        cmap.extend(f"<{codes[c]:02X}> <{c.encode('utf-16-be').hex().upper()}>" for c in group)
        cmap.append("endbfchar")
    cmap += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    obj(number, "", ("\n".join(cmap) + "\n").encode("ascii"))
    obj(
        number + 1,
        f"/Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding "
        f"/ToUnicode {number} 0 R",
    )
    ops = []
    unit = 72 / dpi
    for x, y, width, size, line in lines:
        if not line:
            continue
        font_size = max(1.0, size * unit * 1.75)
        scale = 100 * width * unit / (0.6 * font_size * len(line))
        encoded = bytes(codes[c] for c in line).hex()
        ops.append(
            f"BT /F0 {font_size:.3f} Tf 3 Tr {scale:.3f} Tz "
            f"1 0 0 1 {x*unit:.3f} {(height-y)*unit:.3f} Tm <{encoded}> Tj ET\n"
        )
    return f"/Font << /F0 {number+1} 0 R >>", "".join(ops)


def _write_pdf(pages: Iterable[Image.Image], sink: BinaryIO, dpi: float, searchable=False) -> None:
    """Write pages to the binary sink at the requested dpi, adding text if searchable.

    The catalogue and page tree use IDs 1 and 2. Each page adds a JPEG, a
    drawing command and a page dictionary. PDF allows the page tree to follow
    its children, so the page count need not be known in advance.
    """
    offsets = [0, 0, 0]
    sink.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

    def emit(text: str) -> None:
        """Write the PDF syntax in text to the current byte stream."""
        sink.write(text.encode("ascii"))

    def obj(number: int, fields: str, data: bytes = b"") -> None:
        """Record the offset of object number and write its fields and optional stream data."""
        if number == len(offsets):
            offsets.append(sink.tell())
        else:
            offsets[number] = sink.tell()
        emit(f"{number} 0 obj\n<< {fields}")
        if data:
            emit(f" /Length {len(data)} >>\nstream\n")
            sink.write(data)
            emit("\nendstream\n")
        else:
            emit(" >>\n")
        emit("endobj\n")

    obj(1, "/Type /Catalog /Pages 2 0 R")
    refs = []
    for page in pages:
        width, height = page.size
        resources = layer = ""
        if searchable:
            resources, layer = _search_layer(
                page.info.get("assignmentwriter_lines"), height, dpi, len(offsets), obj
            )
        n = len(offsets)
        refs.append(n + 2)
        w, h = f"{width * 72 / dpi:.6f}", f"{height * 72 / dpi:.6f}"
        with BytesIO() as encoded:
            rgb = page if page.mode == "RGB" else page.convert("RGB")
            rgb.save(encoded, "JPEG", quality=92, subsampling=0)
            obj(
                n,
                f"/Type /XObject /Subtype /Image /Width {width} /Height {height} "
                "/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode",
                encoded.getvalue(),
            )
            del rgb, page
        obj(n + 1, "", f"q {w} 0 0 {h} 0 0 cm /Im Do Q\n{layer}".encode("ascii"))
        obj(
            n + 2,
            f"/Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] "
            f"/Resources << {resources} /XObject << /Im {n} 0 R >> >> /Contents {n + 1} 0 R",
        )

    if not refs:
        raise ValueError("Cannot export an empty document.")
    children = " ".join(f"{ref} 0 R" for ref in refs)
    obj(2, f"/Type /Pages /Count {len(refs)} /Kids [{children}]")
    start = sink.tell()
    if start >= 10**10:
        raise ValueError("PDF is too large. Export the document in parts.")
    emit(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        emit(f"{offset:010d} 00000 n \n")
    emit(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n")


def save_pdf(
    pages: Iterable[Image.Image],
    path: Union[str, Path] = "assignment.pdf",
    *,
    dpi: float = 200.0,
    searchable: bool = False,
    overwrite: bool = True,
    sources: Iterable[Path] = (),
) -> Path:
    """Stream a sequence of pages to a PDF, replacing the destination only on success.

    Args:
        pages: Iterable of Pillow images, in reading order.
        path: Output filename.
        dpi: Pixels per inch used to calculate the printed page size.
        searchable: Add an invisible text layer from the renderer's line records.
        overwrite: If False, reject an existing destination.
        sources: Input paths that must remain untouched.

    Returns:
        The path to the completed PDF.
    """
    if not math.isfinite(dpi) or dpi <= 0:
        raise ValueError("dpi must be positive and finite.")
    target = Path(path)
    with OutputBatch(sources=sources, overwrite=overwrite) as batch:
        with batch.stage(target).open("wb") as sink:
            _write_pdf(pages, sink, dpi, searchable)
    return target


def image_path(target: Path, index: int, multiple: bool) -> Path:
    """Return page index's path under target, numbering files when multiple is true."""
    if not target.suffix or target.is_dir():
        return target / f"page_{index:02d}.png"
    if not multiple:
        return target
    return target.with_name(f"{target.stem}_{index}{target.suffix}")


def save_images(
    pages: Iterable[Image.Image],
    path: Union[str, Path],
    *,
    sources: Iterable[Path] = (),
    overwrite: bool = True,
) -> List[Path]:
    """Encode the pages as individual images before publishing the set.

    Args:
        pages: Iterable of Pillow images in page order.
        path: Image filename or directory. An extensionless path names a directory.
        sources: Input paths protected from replacement.
        overwrite: If False, refuse to replace existing images.

    Returns:
        A list of saved paths, empty if the iterable yielded no images.
    """
    return _save_images(pages, Path(path), sources=sources, overwrite=overwrite)


def _save_images(pages, target, *, sources=(), overwrite=True, legacy_names=False):
    """Return paths for pages saved to target, respecting sources and overwrite.

    The legacy_names switch keeps the original engine's _pageN suffix.
    """
    if target.suffix.lower() == ".pdf" and not target.is_dir():
        raise ValueError("Use save_pdf() for a multi-page PDF.")
    saved = []
    stream = iter(pages)
    first = next(stream, None)
    if first is None:
        return []
    second = next(stream, None)
    multiple = second is not None
    images = chain((first, second) if multiple else (first,), stream)
    del first, second
    with OutputBatch(sources=sources, overwrite=overwrite) as batch:
        for index, image in enumerate(images, 1):
            if multiple and legacy_names:
                dest = target.with_name(f"{target.stem}_page{index}{target.suffix}")
            else:
                dest = image_path(target, index, multiple)
            image.save(batch.stage(dest))
            saved.append(dest)
            del image
    return saved
