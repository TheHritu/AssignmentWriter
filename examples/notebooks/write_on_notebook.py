"""Save this file beside spiral.jpg, then run it with AssignmentWriter installed."""

from pathlib import Path

from assignmentwriter.plugins import preview_notebook, render_notebook

PHOTO = Path(__file__).with_name("spiral.jpg")
NOTES = """# Plant growth
We planted three seeds.
Two sprouted on Friday.

By Monday the tallest shoot had grown from 2 cm to 5 cm.

## Next step
Measure both shoots again on Wednesday."""


def write(photo, notes, destination):
    """Write notes on photo and return the number of finished pages.

    The destination directory receives the guide preview, page images and a
    searchable PDF. The original notebook photo stays untouched.
    """
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    preview_notebook(photo, start_row=1).save(destination / "guides.png")
    pages = render_notebook(
        photo, notes, style="neat", ink="blue", heading_color="red", start_row=1
    )
    pages.save(destination / "notes.png")
    pages.save_pdf(destination / "notes.pdf", searchable=True)
    return len(pages)


if __name__ == "__main__":
    output = PHOTO.parent / "written"
    count = write(PHOTO, NOTES, output)
    print(f"Saved {count} page(s), guides and PDF in {output}")
