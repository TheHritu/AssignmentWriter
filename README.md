<!-- theme:header -->

<p align="center">
  <img src="https://assignmentwriter-covers.hrituraj5717.workers.dev/random.svg" width="100%" alt="AssignmentWriter · Python 3.9+ · MIT">
</p>

<!-- /theme:header -->

<p align="center">
  <strong>Turn Text into handwriting on your own notebook photos.</strong><br>
  Pick one of seven styles, continue a half-written page or create a new sheet. Everything runs locally.
</p>

<p align="center">
  <a href="#more-notebook-photos"><b>Notebook&nbsp;photos</b></a>&nbsp;·
  <a href="#whats-new-in-v35">New&nbsp;in&nbsp;v3.5</a>&nbsp;·
  <a href="#whats-new-in-v31">New&nbsp;in&nbsp;v3.1</a>&nbsp;·
  <a href="#install">Install</a>&nbsp;·
  <a href="#with-using-python">With&nbsp;using&nbsp;python&nbsp;</a>&nbsp;·
  <a href="#style-gallery">Styles</a>&nbsp;·
  <a href="#pen-examples">Pens</a>&nbsp;·
  <a href="docs/formatting.md">Formatting</a>&nbsp;·
  <a href="docs/guide.md">Guide</a>&nbsp;·
  <a href="#cli">CLI</a>
</p>

<!-- theme:divider -->

<p align="center">
  <img src="https://assignmentwriter-covers.hrituraj5717.workers.dev/divider.svg" width="100%" alt="">
</p>

<!-- /theme:divider -->

## Notebook photos

Start with a photo of a ruled page. `render_notebook()` detects the lines, follows their curves and reuses the background when a page fills up.

|                                             1 · Blank notebook                                              |                                                             2 · Detected lines                                                              |                                                       3 · Finished notes                                                       |
| :---------------------------------------------------------------------------------------------------------: | :-----------------------------------------------------------------------------------------------------------------------------------------: | :----------------------------------------------------------------------------------------------------------------------------: |
| [![Blank white notebook](examples/notebooks/v-blank-notebook.jpg)](examples/notebooks/v-blank-notebook.jpg) | [![Green starting row, blue ruling and orange margins](examples/notebooks/v-notebook-guides.png)](examples/notebooks/v-notebook-guides.png) | [![notes aligned to the photographed lines](examples/notebooks/v-notes-notebook.png)](examples/notebooks/v-notes-notebook.png) |

[Photo shown above](examples/notebooks/v-blank-notebook.jpg) · [Full-size result](examples/notebooks/v-notes-notebook.png) · [Starter script](examples/notebooks/write_on_notebook.py) with [spiral.jpg](examples/notebooks/spiral.jpg) ·
[Continue existing notes](#continue-a-partly-written-page) · [Fill worksheets](#fill-a-worksheet) · [Draw tables and diagrams](#tables-and-diagrams)

## What's new in v3.5

**Advanced pen simulation** works with all seven handwriting styles. Pick a pen for the page with `pen="fountain"`, then switch for a word or two with `[pen=marker]**Important**[/pen]`. Your usual ink and heading colours still apply.

[![The same sentence in the neat style, written with ballpoint, gel, fountain, pencil, marker and brush](docs/assets/advanced-pens.png)](docs/guide.md#advanced-pen-simulation)

[Pen gallery](#pen-examples) · [All six pages (PDF)](docs/assets/advanced-pens.pdf) · [Pen settings](docs/guide.md#advanced-pen-simulation) · [Mix pens with formatting](docs/formatting.md#inline-pens)

**Fatigue controls** let you choose how tired the handwriting gets and whether it resets at a page break. The examples show two consecutive pages from the same notebook.

- **Fatigue limit** — Raise the default ceiling from `1` to `10` with `max_fatigue=10`. This example uses `fatigue_rate=30` so the handwriting reaches that limit on page 1 ( **see [Example](docs/assets/max-fatigue.png)** ).
- **Continuous fatigue** — Each page normally starts fresh. Set `continuous_fatigue=True` to pick up where the previous page left off. Page 2 starts at `10` and stays there ( **see [Example](docs/assets/continuous-fatigue.pdf)** ).

[Fatigue settings and Python example](docs/guide.md#word-spacing-and-fatigue)

## What's new in v3.1

All seven handwriting styles support these controls on generated pages and blank ruled notebook photos. Existing settings keep their original look.

- **Word spacing** — Set a fixed gap between words or vary it with `min_spacing=0.8, max_spacing=1.4, randomize_space=True` ( **see [Example](docs/assets/radomize-space.png)** ).
- **Fatigue** — Choose how tired the writing looks at the start of each page with `starting_fatigue`. Set `fatigue_rate=0` to keep it steady or `2` to double the usual rate of change ( **see [Example](docs/assets/fatigue-rates&starting-fatigue.png)** ).
- **Text size** — Enlarge a phrase with `[size=150%]Key idea[/size]` or shrink a note with `[size=80%]See below[/size]`. The rest of the line keeps its original size ( **see [Example](docs/assets/text-size-formatting.png)** ).

[Spacing and fatigue examples](docs/guide.md#word-spacing-and-fatigue) · [Markdown text sizes](docs/formatting.md#text-size) · [HTML font sizes](docs/formatting.md#html)

## Install

Install or upgrade [AssignmentWriter from PyPI](https://pypi.org/project/assignmentwriter/) with [Python 3.9 or newer](pyproject.toml).

```bash
pip install assignmentwriter -U
```

## With using python

### Write on your own notebook

**1. Photograph a blank ruled page.** Hold the camera above the page in even light. Include both margins and keep the lines visible from left to right. Save the photo as `spiral.jpg` beside your script, or change `photo` below to your JPG or PNG path. You can also use the [sample photo](examples/notebooks/spiral.jpg).

**2. Replace the sample text and run the script** from the folder containing your photo. The renderer detects the ruling automatically. Here, `start_row=1` skips one detected line at the top.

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

**3. Check the result.** Open `notes.png` or `notes.pdf`. For longer notes, the images are numbered `notes_1.png`, `notes_2.png` and so on. The PDF includes every page. The downloadable script puts these files in a `written` folder beside the photo.

The optional `guides.png` preview shows where the writing will land. **Green** marks the first writing line, **blue** the remaining lines, **orange** the margins and **magenta** any uncertain rows. Set `start_row=0` in both calls to begin on the first detected line, or increase it to leave space for a heading.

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

The pink overlay shows protected areas, including faint pencil marks. Check that it covers the notes you want to keep. If part of a drawing is missing, use `exclude` to reserve it. The detector checks the four page edges, (red) margins on either side, header boxes and square grids.

Writing starts after the last detected text row. Pass `start_row=0` to fill earlier gaps. Text can fit on either side of a drawing. A table or diagram needs a clear patch of consecutive rows. If the content cannot fit, `write()` raises `ValueError`. See [formatting on partly written pages](docs/formatting.md#choose-an-input-format).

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

The preview numbers answer boxes, empty table cells and solid, dotted or dashed lines from 1. Review amber fields before filling them. Pass a dictionary to fill selected spaces, or a list with one entry per field and `None` for each blank you want to skip. See [worksheet answer formats](docs/formatting.md#choose-an-input-format).

Scores range from 0 to 1 and describe how clearly the detector can see the page features. Always check the preview for missed writing or blanks. [Set your own corners, protected areas and answer boxes](docs/guide.md#partly-written-pages-and-worksheets).

### More notebook photos

|                                             Quill                                              |                                         Scholar                                         |
| :--------------------------------------------------------------------------------------------: | :-------------------------------------------------------------------------------------: |
|       [![careful quill writing](docs/assets/q-notebook.jpg)](docs/assets/q-notebook.jpg)       |  [![careful scholar writing](docs/assets/s-notebook.jpg)](docs/assets/s-notebook.jpg)   |
| `style="quill",stroke_width=0.6, fatigue=0, speed ="careful", layout=NotebookLayout(left=0.2)` | `style="scholar", stroke_width=1.1, fatigue=0.5, speed ="careful", x_height_ratio=0.25` |

|                                       Essay                                        |                                       Letter                                       |                                           CSS                                            |
| :--------------------------------------------------------------------------------: | :--------------------------------------------------------------------------------: | :--------------------------------------------------------------------------------------: |
| [![careful essay writing](docs/assets/v-notebook.png)](docs/assets/v-notebook.png) | [![rushed letter writing](docs/assets/m-notebook.png)](docs/assets/m-notebook.png) | [![css writing at normal speed](docs/assets/r-notebook.png)](docs/assets/r-notebook.png) |
|                   `speed="careful", stroke_width=0.6, fatigue=0`                   |     `speed="rushed", stroke_width=1.1, fatigue=0.3, NotebookLayout(left=0.23)`     |                                     `speed="normal"`                                     |

[Notebook settings and troubleshooting](docs/guide.md#write-on-your-own-notebook)

<details>
<summary><strong>Read a Markdown file and write it on a ruled sheet</strong></summary>

Run this example from the repository root with [notebook.png](examples/notebook.png) and [free-fall.md](examples/free-fall.md).

```python
from pathlib import Path
from assignmentwriter.plugins import render_notebook

notes = Path("examples/free-fall.md").read_text(encoding="utf-8")
pages = render_notebook(
    "examples/notebook.png", notes, style="neat", start_row=1,
    x_height_ratio=0.27, ink="blue", heading_color="red",
)
pages.save("free-fall.png")
```

|                            Original sheet                            |                      Detected lines                      |                            Finished page                            |
| :------------------------------------------------------------------: | :------------------------------------------------------: | :-----------------------------------------------------------------: |
| [![Blank ruled paper](examples/notebook.png)](examples/notebook.png) | ![Ruling and safe margins](docs/assets/demo-guides.webp) | ![Free-fall notes in blue and red](docs/assets/demo-free-fall.webp) |

</details>

<details>
<summary><strong>Write across an open notebook</strong></summary>

Photograph both pages together and save the photo as `open.jpg`. AssignmentWriter looks for a dark fold with regular ruling on both sides. The [sample notes](examples/notes.md) flow from the left page to the right.

```python
from pathlib import Path
from assignmentwriter.plugins import preview_notebook, render_notebook

preview_notebook("open.jpg", start_row=1).save("guides.png")
pages = render_notebook(
    "open.jpg",
    Path("examples/notes.md").read_text(encoding="utf-8"),
    start_row=1,
    style="neat", heading_color="red", x_height_ratio=0.29,
)
pages.save("spread/")
```

<p align="center">
  <img src="docs/assets/leaf-1.webp" width="47%" alt="Left page with the start of the photosynthesis notes">
  <img src="docs/assets/leaf-2.webp" width="47%" alt="Right page with the remaining list, quotation and question">
</p>

Check that the guides stop at the spine. If the fold is faint, pass `layout=NotebookLayout(spread=True, split_at=0.5)` to both calls. Import `NotebookLayout` from `assignmentwriter` and adjust `split_at` to the fold's position across the photo. For separate sheets, pass `["left.jpg", "right.jpg"]` directly to `render_notebook()`.

</details>

## Generate paper from scratch

No photo is needed for generated paper. This example draws a physics question in blue ink, adds a red heading and highlights the time. It creates a PNG and a searchable PDF from the same page.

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

<p align="center">
  <a href="results/falling-ball.pdf"><img src="docs/assets/quick-start.webp" width="100%" alt="Handwritten output of the Python example with a highlighted question and the calculation for a 20 metre fall"></a><br>
  <sub><a href="results/falling-ball.pdf">Open the searchable PDF</a></sub>
</p>

Use `pages.image` for the first Pillow image, `pages[1]` for the second or `pages.save("pages/")` for a folder of numbered images.

## Tables and diagrams

[![Handwritten work and energy calculations, a force diagram, a comparison table and a mind map beside a chemistry lesson with a reaction and a flowchart](docs/assets/academic.webp)](examples/academic.md)

Render the [lab notebook](examples/academic.md) from the repository root. The first page follows a cart moving under several forces. The second compares ethene and ethane.

```python
from assignmentwriter import Assignment, AssignmentConfigOptions

pages = Assignment(AssignmentConfigOptions(
    file="examples/academic.md", style="neat", paper="white",
    ink="blue", heading_color="red", x_height=15, line_spacing=60,
)).create()
pages.save_pdf("lab.pdf", searchable=True)
```

[Table formatting](docs/formatting.md#tables) · [Aligned calculations](docs/formatting.md#aligned-calculations) · [Diagram commands](docs/formatting.md#diagrams)

## Style gallery

<img src="docs/assets/river.webp" width="100%" alt="Blue cursive follows the lines of a photographed spiral notebook">

Compare the same sentence with the same ink, letter height and seed. Select a style to open its searchable ten-page PDF.

| Style · PDF                                        | The little ball rolls down the hill.                                        |
| -------------------------------------------------- | --------------------------------------------------------------------------- |
| [**cursive**](results/showcase_cursive_10page.pdf) | ![Connected cursive](docs/assets/sample-cursive.webp)                       |
| [**neat**](results/showcase_neat_10page.pdf)       | ![Rounded letters](docs/assets/sample-neat.webp)                            |
| [**letter**](results/showcase_letter_10page.pdf)   | ![Closely joined writing](docs/assets/sample-letter.webp)                   |
| [**css**](results/showcase_css_10page.pdf)         | ![Separated italic letters](docs/assets/sample-css.webp)                    |
| [**essay**](results/showcase_essay_10page.pdf)     | ![Looping cursive](docs/assets/sample-essay.webp)                           |
| [**quill**](results/showcase_quill_10page.pdf)     | ![Slanted cursive with narrow loops](docs/assets/sample-quill.webp)         |
| [**scholar**](results/showcase_scholar_10page.pdf) | ![Upright letters with wider word spacing](docs/assets/sample-scholar.webp) |

Pass `style="letter"`, `pen="gel"` or `speed="careful"` to `AssignmentConfigOptions` to change the writing. Keep `seed=42` while comparing settings.

[Compare papers and speeds](docs/guide.md#style-gallery)

## Pen examples

Each page uses one pen and one handwriting style, from the title to the last line. Open a thumbnail to see the strokes up close, or [view all six pages in a PDF](docs/assets/advanced-pens.pdf).

|                                               Fountain pen                                                |                                               Ballpoint pen                                               |                                 Pencil                                  |
| :-------------------------------------------------------------------------------------------------------: | :-------------------------------------------------------------------------------------------------------: | :---------------------------------------------------------------------: |
| [![fountain pen with a highlighted answer](docs/assets/pen-fountain.webp)](docs/assets/pen-fountain.webp) | [![Nighblue ballpoint with a highlights](docs/assets/pen-ballpoint.webp)](docs/assets/pen-ballpoint.webp) | [![graphite](docs/assets/pen-pencil.webp)](docs/assets/pen-pencil.webp) |

|                                   Marker                                   |                               Gel pen                               |                                    Brush pen                                    |
| :------------------------------------------------------------------------: | :-----------------------------------------------------------------: | :-----------------------------------------------------------------------------: |
| [![teal marker](docs/assets/pen-marker.webp)](docs/assets/pen-marker.webp) | [![violet gel](docs/assets/pen-gel.webp)](docs/assets/pen-gel.webp) | [![burnt orange brush](docs/assets/pen-brush.webp)](docs/assets/pen-brush.webp) |

[Try all six pens on the included notebooks](docs/guide.md#formatted-pen-examples) · [Python source](examples/advanced_pens.py) · [Mix pens with inline formatting](docs/formatting.md#inline-pens)

<details>
<summary>Try the pencil on a wire-bound notebook</summary>

Run this from the repository root with the [wire-bound notebook](examples/notebooks/wire.jpg). Use `heading_color` for the headings and `ink` for the body text. Pass [`AdditionalPenConfig`](docs/guide.md#advanced-pen-simulation) as `pen_config` to adjust pressure, ink flow and speed.

```python
from assignmentwriter import AdditionalPenConfig
from assignmentwriter.plugins import render_notebook

notes = """# **Pencil**

## Shadows at noon
9 am - 86 cm
Noon - ~~42 cm~~ 24 cm
3 pm - 73 cm

Shortest shadow at __noon__.
Check hourly tomorrow."""

render_notebook(
    "examples/notebooks/wire.jpg", notes,
    style="scholar", pen="pencil", ink="graphite", heading_color="#3C354C",
    pen_config=AdditionalPenConfig(pressure_gain=1.2, ink_flow=1.2, motion_speed=5.5),
    start_row=0, x_height_ratio=0.22, min_spacing=0.95, stroke_width=2.65,
    paper_surface="photo", enhance=False, seed=11,
).save("shadows.png")
```

</details>

## Maths and diagrams

|                       [Spring experiment](examples/science.md)                       |                          [Formula sheet](examples/notation.md)                           |
| :----------------------------------------------------------------------------------: | :--------------------------------------------------------------------------------------: |
| ![Spring measurements, integral and work calculation](docs/assets/demo-science.webp) | ![Quadratic formula, sum, matrix, reaction and geometry](docs/assets/demo-notation.webp) |

[Maths notation and worked examples](docs/formatting.md#maths)

## Long documents

Set `continuous_fatigue=True` to carry fatigue across page breaks. Use `max_fatigue` to raise or lower the ceiling and `fatigue_rate` to control how quickly you reach it. See [fatigue settings](docs/guide.md#word-spacing-and-fatigue) for a worked example.

Use `preflight()` to check page breaks and `iter_pages()` to write one page at a time. This example uses the [rain journal](examples/field-notes.md).

```python
from assignmentwriter import Assignment, AssignmentConfigOptions, save_pdf

job = Assignment(AssignmentConfigOptions(
    file="examples/field-notes.md", style="essay", page_numbers=True,
))
rows, issues = job.preflight()
print(f"{len(rows)} pages", issues)
save_pdf(job.iter_pages(), "journal.pdf", searchable=True, overwrite=False)
```

For photos, use `check_notebook` and `iter_notebook_pages` from `assignmentwriter.plugins`. [Safe exports](docs/guide.md#safe-exports) explains how to protect existing files. Searchable PDFs retain equation source and crossed-out words.

## CLI

```bash
assignmentwriter list
assignmentwriter -s neat -f examples/academic.md --paper white --ink blue --heading-color red --x-height 15 --line-spacing 60 --searchable -o lab.pdf
assignmentwriter "The river bends around the hill." -s cursive -o river.png
assignmentwriter -s neat -f examples/science.md --ink blue --heading-color red --searchable -o spring.pdf
```

Preview a notebook, check the page breaks, then write the notes.

```bash
assignmentwriter preview -i examples/notebook.png --start-row 1 --save-layout paper.json -o guides.png
assignmentwriter doctor -i examples/notebook.png --layout paper.json -s neat --x-height-ratio 0.27 -f examples/free-fall.md --json
assignmentwriter notebook -i examples/notebook.png --layout paper.json -s neat --x-height-ratio 0.27 --ink blue --heading-color red -f examples/free-fall.md --no-overwrite -o notes.pdf
```

Use `doctor --strict` to return status 1 on warnings. If the shortcut is unavailable, use `python -m assignmentwriter`. See the [command guide](docs/guide.md#notebook-plugins) for more options.

## Coffee is love, coffee is life.

<a href="https://www.buymeacoffee.com/hritu" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/default-yellow.png" alt="Buy Me A Coffee" style="height: 41px !important;width: 174px !important;" ></a>

<!-- theme:divider -->

<p align="center">
  <img src="https://assignmentwriter-covers.hrituraj5717.workers.dev/divider.svg" width="100%" alt="">
</p>

<!-- /theme:divider -->

<!-- theme:signoff -->

<p align="center">
  <img src="https://assignmentwriter-covers.hrituraj5717.workers.dev/signoff.svg" width="100%" alt="Thanks for using AssignmentWriter">
</p>

<!-- /theme:signoff -->

<p align="center">
  <a href="docs/guide.md">Guide</a>&nbsp;·
  <a href="https://github.com/TheHritu/AssignmentWriter/issues">Report&nbsp;an&nbsp;issue</a>&nbsp;·
  <a href="LICENSE">MIT</a>&nbsp;·
  <a href="https://www.buymeacoffee.com/hritu">Support&nbsp;the&nbsp;project</a>
</p>
