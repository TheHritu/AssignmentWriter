"""Page capacity and alignment reports, independent of the terminal."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PreflightReport:
    """Measured page occupancy, notebook geometry and non-fatal layout issues."""

    pages: list[tuple[int, int]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    sheets: list[dict] = field(default_factory=list)

    def add_sheet(self, sheet) -> None:
        """Append geometry and low-confidence row warnings for a measured notebook sheet."""
        weak = [i for i in range(sheet.start, len(sheet.curves) - 1) if sheet.confidence[i] < 0.54]
        self.sheets.append(
            {
                "capacity": sheet.capacity,
                "row_gap_px": round(float(sheet.gap), 2),
                "safe_width_px": round(float(sheet.width), 2),
                "uncertain_rows": weak,
            }
        )
        if weak:
            rows = ", ".join(map(str, weak))
            self.issues.append(
                f"Sheet {len(self.sheets)} has uncertain rows {rows}. Check the magenta guides."
            )

    def as_dict(self) -> dict:
        """Return JSON-safe measurements without input text, filenames or image data."""
        return {
            "page_count": len(self.pages),
            "pages": [{"used_rows": used, "capacity": cap} for used, cap in self.pages],
            "sheets": self.sheets,
            "issues": self.issues,
        }

    def __str__(self) -> str:
        """Return a readable summary of sheet geometry, page use and warnings."""
        lines = []
        for i, sheet in enumerate(self.sheets, 1):
            lines.append(
                f"Sheet {i} has {sheet['capacity']} usable rows, spacing {sheet['row_gap_px']:.1f} px, "
                f"safe width {sheet['safe_width_px']:.0f} px."
            )
        if self.pages:
            used, capacity = self.pages[-1]
            lines.append(
                f"Planned {len(self.pages)} page(s), last sheet uses {used}/{capacity} rows."
            )
        return "\n".join(lines + self.issues)
