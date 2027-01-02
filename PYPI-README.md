# AssignmentWriter

AssignmentWriter 3.5.0 turns Markdown into handwritten notes on your own notebook or generated paper. Continue existing notes, fill worksheet blanks and draw tables, force diagrams and chemical structures. Choose one of seven built-in styles and export images or a searchable PDF. Rendering runs locally with Pillow and NumPy.

[Notebook guide](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/guide.md#write-on-your-own-notebook) · [Formatting](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md) · [Style settings](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/guide.md#style-gallery) · [Examples](https://github.com/TheHritu/AssignmentWriter/tree/main/examples)

**New in v3.5** — Choose `pen="fountain"` for the page or add `[pen=marker]**Important**[/pen]` to your Markdown. All seven handwriting styles support [pen simulation](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/guide.md#advanced-pen-simulation). Use `AdditionalPenConfig` to adjust the nib, pressure and ink flow. Set colours with `ink`, `heading_color` or inline formatting.

[Compare all six pens](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/advanced-pens.png) · [Six notebook pages (PDF)](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/assets/advanced-pens.pdf) · [Mix pens with formatting](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md#inline-pens) · [Python examples](https://github.com/TheHritu/AssignmentWriter/blob/main/examples/advanced_pens.py)

**Fatigue controls** — Raise the [fatigue limit](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/guide.md#word-spacing-and-fatigue) with `max_fatigue=10` and carry fatigue across pages with `continuous_fatigue=True`. Compare [page 1](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/max-fatigue.png) and [page 2](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/continuous-fatigue.pdf) from the same notebook.

**New in v3.1** — Adjust [word spacing and fatigue](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/guide.md#word-spacing-and-fatigue) or [resize individual words and phrases](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md#text-size) on generated paper and blank ruled photos.

## Notebook photos

Start with a blank page or continue one you’ve already used. For a blank notebook, `render_notebook()` follows the curves of the printed lines and repeats the background when a page fills up. For a partly written page or worksheet, `inspect_page()` lets you preview the available space first.

| 1 · Blank notebook | 2 · Detected lines | 3 · Finished notes |
| :---: | :---: | :---: |
| [![Blank white spiral notebook](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/examples/notebooks/spiral.jpg)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/examples/notebooks/spiral.jpg) | [![Green starting row, blue ruling and orange margins](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/notebook-guides.webp)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/guides.png) | [![Plant growth notes aligned to the photographed lines](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/notebook-notes.webp)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/notes.png) |

[Sample photo](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/examples/notebooks/spiral.jpg) · [Python script](https://github.com/TheHritu/AssignmentWriter/blob/main/examples/notebooks/write_on_notebook.py) · [Full-size result](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/notes.png) · [Searchable PDF](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/notes.pdf)

## Python API

### Write on your own notebook

**1. Photograph a blank ruled page.** Hold the camera above the page in even light. Include both margins and keep the lines visible from left to right. Save the photo as `spiral.jpg` beside your script, or change `photo` below to your JPG or PNG path. You can also use the [sample photo](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/examples/notebooks/spiral.jpg).

**2. Install or upgrade** with Python 3.9 or newer.

```bash
pip install assignmentwriter -U
```

**3. Replace the sample text and run the script** from the folder containing your photo. The renderer detects the ruling automatically. Here, `start_row=1` skips one detected line at the top.

```python
from assignmentwriter.plugins import preview_notebook, render_notebook

photo = "spiral.jpg"
notes = """# Plant growth
We planted three seeds.
Two sprouted on Friday.

By Monday the tallest shoot had grown from 2 cm to 5 cm.

## Next step
Measure both shoots again on Wednesday."""

preview_notebook(photo, start_row=1).save("guides.png")
pages = render_notebook(
    photo, notes, style="neat", ink="blue", heading_color="red", start_row=1
)
pages.save("notes.png")
pages.save_pdf("notes.pdf", searchable=True)
```

**4. Check the result.** Open `notes.png` or `notes.pdf`. For longer notes, the images are numbered `notes_1.png`, `notes_2.png` and so on. The PDF includes every page. The downloadable script puts these files in a `written` folder beside the photo.

The optional `guides.png` preview shows where the writing will land. **Green** marks the first writing line, **blue** the remaining lines, **orange** the margins and **magenta** any uncertain rows. Always write on the original photo. Set `start_row=0` in both calls to begin on the first detected line, or increase it to leave space for a heading.

### Continue a partly written page

Try this with the `notes.png` made above. The preview shows where the next sentence can go. Green spans are available for new writing. Grey spans are earlier gaps.

```python
from assignmentwriter.plugins import inspect_page

page = inspect_page("notes.png")
page.preview(protection=True).save("space.png")
print(page.kind, page.next_row, page.confidence)
for warning in page.warnings:
    print(warning)

# Review space.png before writing.
page.write("Both shoots grew again.", style="neat").save("continued.png")
```

The pink overlay shows protected areas, including faint pencil marks. Check that it covers the notes you want to keep. If part of a drawing is missing, use `exclude` to reserve it. The detector checks the four page edges, red margins on either side, header boxes and square grids.

Writing starts after the last detected text row. Pass `start_row=0` to fill earlier gaps. Text can fit on either side of a drawing. A table or diagram needs a clear patch of consecutive rows. If the content cannot fit, `write()` raises `ValueError`. See [formatting on partly written pages](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md#choose-an-input-format).

### Fill a worksheet

Save a photo of your worksheet as `worksheet.jpg`. This example fills the first and third blanks. Adjust the numbers to match your preview.

```python
from assignmentwriter.plugins import inspect_page

sheet = inspect_page("worksheet.jpg")
sheet.preview(worksheet=True).save("fields.png")
print(sheet.field_confidence, sheet.warnings)

# Fill just the first and third numbered spaces.
sheet.fill({1: "Four", 3: "$x^2$"}).save("answers.png")
```

The preview numbers answer boxes, empty table cells and solid, dotted or dashed lines from 1. Review amber fields before filling them. Pass a dictionary to fill selected spaces, or a list with one entry per field and `None` for each blank you want to skip. See [worksheet answer formats](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md#choose-an-input-format).

Scores range from 0 to 1 and describe how clearly the detector can see the page features. Always check the preview for missed writing or blanks. [Set your own corners, protected areas and answer boxes](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/guide.md#partly-written-pages-and-worksheets).

### More notebook photos

#### Quill and Scholar

Choose `style="quill"` for slanted, connected writing or `style="scholar"` for upright letters with wider spaces. Both use the same [formatting](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md) on notebook photos and generated paper.

| Quill | Scholar |
| :---: | :---: |
| [![Quill handwriting at careful speed](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/q-notebook.jpg)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/q-notebook.jpg) | [![Scholar handwriting at careful speed](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/s-notebook.jpg)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/s-notebook.jpg) |

#### More styles and settings

Open a finished page to inspect the handwriting. Each example includes the blank photo and its alignment preview.

| Red margin · `css` | Curved page · `letter` | Wire binding · `cursive` |
| :---: | :---: | :---: |
| [![Pencil shadow measurements on a page with a red margin](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/notebook-red-margin.webp)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/red-margin.png) | [![Microscope notes on curved ruling near the fold](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/notebook-fold.webp)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/fold.png) | [![A short river poem beside a wide wire binding](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/notebook-wire.webp)](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/wire.png) |
| [Photo](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/examples/notebooks/red-margin.jpg) · [Guides](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/red-margin-guides.png) | [Photo](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/examples/notebooks/fold.jpg) · [Guides](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/fold-guides.png) | [Photo](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/examples/notebooks/wire.jpg) · [Guides](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/results/notebooks/wire-guides.png) |

The curved page has a custom right margin, and the wire-bound page keeps the full frame with a wider left margin. [See the exact settings and troubleshooting tips](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/guide.md#write-on-your-own-notebook).

## Generate paper from scratch

This example draws a physics question in blue ink, adds a red heading and highlights the time. It creates a PNG and a searchable PDF from the same page.

```python
from assignmentwriter import Assignment, AssignmentConfigOptions

config = AssignmentConfigOptions(
    text=r"""# A falling ball
Drop a ball from rest. How far does it fall in ==two seconds==?
Ignore air resistance and take $g=10\,m/s^2$.
$$ s=\frac{gt^2}{2}=20\,m $$""",
    style="neat",
    ink="blue",
    heading_color="red",
)

pages = Assignment(config).create()
pages.save("falling-ball.png")
pages.save_pdf("falling-ball.pdf", searchable=True)
```

[![A handwritten free-fall calculation from the Python example](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/quick-start.webp)](https://github.com/TheHritu/AssignmentWriter/blob/main/results/falling-ball.pdf)

## Tables and diagrams

[![Handwritten work and energy calculations, a force diagram, a comparison table and a mind map beside a chemistry lesson with a reaction and a flowchart](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/academic.webp)](https://github.com/TheHritu/AssignmentWriter/blob/main/examples/academic.md)

Render the [lab notebook](https://github.com/TheHritu/AssignmentWriter/blob/main/examples/academic.md) from the repository root. The first page follows a cart moving under several forces. The second compares ethene and ethane.

```python
from assignmentwriter import Assignment, AssignmentConfigOptions

pages = Assignment(AssignmentConfigOptions(
    file="examples/academic.md", style="neat", paper="white",
    ink="blue", heading_color="red", x_height=15, line_spacing=60,
)).create()
pages.save_pdf("lab.pdf", searchable=True)
```

[Table formatting](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md#tables) · [Aligned calculations](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md#aligned-calculations) · [Diagram commands](https://github.com/TheHritu/AssignmentWriter/blob/main/docs/formatting.md#diagrams)

## Style gallery

Select a style to open its searchable ten-page PDF. The previews use the same sentence, ink and letter height.

| Style (10-page PDF) | Handwriting sample |
| --- | --- |
| [**cursive**](https://github.com/TheHritu/AssignmentWriter/blob/main/results/showcase_cursive_10page.pdf) | ![Connected cursive](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/sample-cursive.webp) |
| [**neat**](https://github.com/TheHritu/AssignmentWriter/blob/main/results/showcase_neat_10page.pdf) | ![Rounded letters](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/sample-neat.webp) |
| [**letter**](https://github.com/TheHritu/AssignmentWriter/blob/main/results/showcase_letter_10page.pdf) | ![Closely joined writing](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/sample-letter.webp) |
| [**css**](https://github.com/TheHritu/AssignmentWriter/blob/main/results/showcase_css_10page.pdf) | ![Separated italic letters](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/sample-css.webp) |
| [**essay**](https://github.com/TheHritu/AssignmentWriter/blob/main/results/showcase_essay_10page.pdf) | ![Looping cursive](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/sample-essay.webp) |
| [**quill**](https://github.com/TheHritu/AssignmentWriter/blob/main/results/showcase_quill_10page.pdf) | ![Slanted cursive with narrow loops](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/sample-quill.webp) |
| [**scholar**](https://github.com/TheHritu/AssignmentWriter/blob/main/results/showcase_scholar_10page.pdf) | ![Upright letters with wider word spacing](https://raw.githubusercontent.com/TheHritu/AssignmentWriter/main/docs/assets/sample-scholar.webp) |

Change the pen and rhythm with `pen="gel"` and `speed="careful"`.

For long documents such as the [rain journal](https://github.com/TheHritu/AssignmentWriter/blob/main/examples/field-notes.md), pass `Assignment.iter_pages()` or `assignmentwriter.plugins.iter_notebook_pages(...)` to `assignmentwriter.save_pdf` to stream pages to disk. Searchable PDFs include equation source and crossed-out words.

## CLI

Run the commands that use `examples/` from the [repository root](https://github.com/TheHritu/AssignmentWriter), or replace the paths with your own files.

```bash
assignmentwriter list
assignmentwriter -s neat -f examples/academic.md --paper white --ink blue --heading-color red --x-height 15 --line-spacing 60 --searchable -o lab.pdf
assignmentwriter "My first page" -s neat -o hello.png
assignmentwriter preview -i examples/notebook.png --start-row 1 --save-layout paper.json -o guides.png
assignmentwriter doctor -i examples/notebook.png --layout paper.json -s neat --x-height-ratio 0.27 -f examples/free-fall.md --json
assignmentwriter notebook -i examples/notebook.png --layout paper.json -s neat --x-height-ratio 0.27 -f examples/free-fall.md --searchable --no-overwrite -o notes.pdf
```

Use `doctor --strict` for status 1 on warnings. Run `python -m assignmentwriter` if the console shortcut is unavailable.

[Source](https://github.com/TheHritu/AssignmentWriter) · [Report an issue](https://github.com/TheHritu/AssignmentWriter/issues) · [MIT license](https://github.com/TheHritu/AssignmentWriter/blob/main/LICENSE)
