# AssignmentWriter guide

[Back to the README](../README.md) · [Write on your own notebook](#write-on-your-own-notebook) · [Worksheets](#partly-written-pages-and-worksheets) · [Check layout](#check-the-page-layout) · [Safe exports](#safe-exports) · [Notebook alignment](#notebook-alignment) · [Styles](#style-gallery) · [Formatting](formatting.md) · [Python API](#python-api)

## Quick start

With Python 3.9 or newer, run `pip install assignmentwriter -U`. For a notebook photo, use the [photo tutorial](#write-on-your-own-notebook). To try the renderer without a photo, run the [generated paper example](../README.md#generate-paper-from-scratch) and compare it with the [searchable falling-ball PDF](../results/falling-ball.pdf).

To work from the source instead, run these commands in the project root to render the [sample notes](../examples/notes.md).

```bash
python -m pip install .
assignmentwriter -f examples/notes.md -s neat --ink blue --heading-color red -o science.pdf
```

Open **science.pdf** to see the result on register paper. For a single line, try `assignmentwriter "My first page" -o hello.png`.

<details>
<summary>Get the source and run without a console shortcut</summary>

```bash
git clone --branch main https://github.com/TheHritu/AssignmentWriter.git
cd AssignmentWriter
python -m pip install .
python -m assignmentwriter list
```

Check that `assignmentwriter --version` prints `assignmentwriter 3.5.0`. Run `python -m assignmentwriter` in place of `assignmentwriter` if the executable is missing from your PATH.

</details>

## Write on your own notebook

**Get a sample working first.** Save [write_on_notebook.py](../examples/notebooks/write_on_notebook.py) and [spiral.jpg](../examples/notebooks/spiral.jpg) together. Run `python write_on_notebook.py` in that folder. The script writes a `written` folder beside the photo. Compare [the guide overlay](../results/notebooks/guides.png) with [the finished image](../results/notebooks/notes.png). Try searching the [sample PDF](../results/notebooks/notes.pdf) or open your own copy in `written/notes.pdf`.

### Use your photo and text

1. Keep both margins in view and hold the camera parallel to the paper. A sideways photo can rotate automatically when the ruling is clear. If neither side has a visible margin, check the orientation in the preview.
2. Place the photo beside the script. Edit `PHOTO = Path(__file__).with_name("spiral.jpg")` to use its filename, including the extension. To keep your original file elsewhere, use an absolute `Path` instead.
3. Replace `NOTES` with your text. For a UTF-8 file beside the script, use `NOTES = PHOTO.with_name("notes.md").read_text(encoding="utf-8")`. Run the script again.
4. Check `written/guides.png` against the printed lines. Every render uses the original photo. The blue and orange guide marks stay out of the finished notes.
5. Open `written/notes.pdf` for all pages. A single image is `notes.png`. Longer inputs produce `notes_1.png`, `notes_2.png` and so on. The same image is reused for each page unless you pass multiple photos.

The script replaces previous outputs with matching names. Use a different output folder for each document you want to keep.

### Fine-tune the fit

AssignmentWriter follows the printed lines and looks for a margin or border on each side. The orange guides show where the ink can go. They sit a little inside the printed border, with the gap based on the line spacing. On pages without a border, the detector checks where the ruling ends and leaves room for bindings and folds.

You can override either edge while keeping automatic line detection. Save the [curved page](../examples/notebooks/fold.jpg) as `fold.jpg` beside your script. The example stops writing at 82% of the page width to leave room for the fold.

```python
from assignmentwriter import NotebookLayout
from assignmentwriter.plugins import preview_notebook, render_notebook

photo = "fold.jpg"
layout = NotebookLayout(start_row=1, right=0.82)
preview_notebook(photo, layout=layout).save("fold-guides.png")
pages = render_notebook(
    photo, "# Under the lens\nThe onion cells look like little bricks.",
    layout=layout, style="letter", ink="blue", heading_color="red",
)
pages.save("fold-notes.png")
```

Use the same `layout` for preview and writing. These settings match the [photo gallery](../README.md#more-notebook-photos). The fractions refer to the width of the prepared image.

| Blank photo                                        | Layout settings                           | Alignment guide                                                                                                  | Finished page                                            |
| -------------------------------------------------- | ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| [White spiral](../examples/notebooks/spiral.jpg)   | `start_row=1`                             | [The guide](../results/notebooks/guides.png) leaves the rings clear.                                             | [Plant growth](../results/notebooks/notes.png)           |
| [Red margin](../examples/notebooks/red-margin.jpg) | `start_row=1`                             | [The blue lines](../results/notebooks/red-margin-guides.png) follow the printed ruling.                          | [Measuring shadows](../results/notebooks/red-margin.png) |
| [Curved page](../examples/notebooks/fold.jpg)      | `start_row=1, right=0.82`                 | [The right boundary](../results/notebooks/fold-guides.png) keeps ink away from the fold. Check any magenta rows. | [Under the lens](../results/notebooks/fold.png)          |
| [Wire binding](../examples/notebooks/wire.jpg)     | `start_row=1, left=0.54, auto_crop=False` | [The left boundary](../results/notebooks/wire-guides.png) clears the unusually wide margin in this close-up.     | [At the river](../results/notebooks/wire.png)            |

### Troubleshoot a notebook photo

| Symptom                                                 | What to try                                                                                                                                                   |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Writing starts too low or touches the header            | `start_row=0` uses the first detected line. Increase it to leave more rows free. The default is 3.                                                            |
| Letters touch the line above                            | Try `x_height_ratio=0.25` in `render_notebook` to make small letters a quarter of the row spacing.                                                            |
| The detector cuts off a binding                         | Pass `NotebookLayout(auto_crop=False)` to both calls.                                                                                                         |
| A guide crosses multiple lines or many rows are magenta | Retake the photo under diffuse light. If the lines remain too faint, set both `first_line` and `row_gap` using the [alignment controls](#notebook-alignment). |
| The photo shows two facing pages                        | A clear dark fold and regular lines on both sides enable automatic splitting. For a faint fold, use `NotebookLayout(spread=True, split_at=0.48)` if the fold is 48% across the image. |

Use generated paper for blank, unruled sheets. The detector needs visible horizontal lines to estimate spacing automatically.

## Partly written pages and worksheets

For a blank background, `render_notebook()` can repeat the photo as many times as needed. For an existing page, use `inspect_page()` to work on one copy. It accepts a file path or a Pillow image.

On a detected spread, `inspect_page()` keeps both pages in one image and counts rows down the left page first, then down the right. The green guides stop at the fold. Use `auto_crop=False` to keep the original frame and turn off automatic spread detection. If the fold is too faint to detect, inspect a crop of each page separately.

```python
from assignmentwriter.plugins import inspect_page

page = inspect_page("results/notebooks/notes.png")
print(page.kind, page.occupied_rows, page.next_row)
print(page.confidence)
for warning in page.warnings:
    print(warning)
page.preview(protection=True).save("available.png")
page.write("Both shoots grew again.").save("continued.png")
```

The green dot marks where the next line begins. Green lines show available space from `next_row` onward, grey lines show earlier gaps and red dots mark rows with writing. Orange guides trace the detected borders and reserved headers. With `protection=True`, pink highlights existing ink and protected areas. A drawing may leave room on both sides. Row numbers start at zero.

### Review detection quality

`page.confidence` reports scores between 0 and 1 for the features the detector could assess. They measure visible evidence. A high score cannot guarantee that every mark was found. Check `page.warnings` and compare the overlay with the original page before saving.

| Score | What it measures |
| --- | --- |
| `perspective` | How much of the weakest page edge is visible. A score of zero with no detected corners means the full frame was kept. |
| `ruling` | How much of each estimated notebook line has visible contrast, averaged across rows. |
| `ink` | The fraction of detected marks in the central area that have strong contrast. Check faint strokes in the pink overlay. |
| `margin` | The fraction of sampled strips that show the detected border or margin. For two margins the weaker side determines the score. |
| `headers` | The fraction of reserved fields matched to printed labels. Other fields were inferred from their position. |
| `worksheet` | The average of the numbered field scores. Check individual scores in `page.field_confidence`. |

- **Continue notes.** By default, `write()` starts after the last detected line of text. Use `start_row=0` to fill gaps from the top. See [supported input for existing notes](formatting.md#choose-an-input-format). A table or diagram needs a continuous area that fits across consecutive free rows. A page that runs out of space raises `ValueError` before saving.
- **Use a grid.** On square paper, `page.kind` is `"grid"`. The detector measures the row pitch and column positions. See [aligned calculations](formatting.md#aligned-calculations) to place equals signs in a shared column. Photograph the entire grid with clear, continuous lines.
- **Check perspective.** Include all four page edges on a contrasting desk. The detector keeps the frame when it cannot find a reliable outline. Use `auto_crop=False` to disable cropping. To set the corners yourself, pass `corners=[(0.08, 0.05), (0.94, 0.02), (0.97, 0.96), (0.03, 0.99)]` in clockwise order from the top left. Values are fractions of the upright source width and height.
- **Protect a region.** Inspect `page.image.size` after correction. Pass `exclude=[(120, 180, 420, 380)]` to a new `inspect_page()` call to reserve a diagram, printed instructions or a missed margin. Each rectangle gives the left, top, right and bottom in pixels on the corrected page. Its longest edge is capped at 2400 pixels.

For [tables](formatting.md#tables) and [diagrams](formatting.md#diagrams), check that the preview shows enough consecutive rows clear of protected areas.

### Answer lines and boxes

Save your own worksheet photo as `worksheet.jpg` beside the script, or pass its path to `inspect_page()`.

The detector looks for rectangles, empty cells in ruled tables and solid, dashed or dotted answer lines. It numbers adjacent blanks from left to right, starting at 1. It skips printed cells when it can identify the column dividers. For uneven rows or a different reading order, use `answer_boxes`.

```python
from assignmentwriter.plugins import inspect_page

sheet = inspect_page("worksheet.jpg")
sheet.preview(worksheet=True).save("numbered.png")
print(sheet.fields)
print(sheet.field_confidence, sheet.warnings)
```

Review amber fields before writing. A zero score flags a blocked, occupied or undersized field. Other scores measure the visible fraction of the bottom edge, so a dotted line may score lower even if its location is correct. Clear boxes you supply manually receive a score of 1. To see detected ink, use `sheet.preview(worksheet=True, protection=True)`.

For a preview with four fields, this example skips the second and places a formula in the third.

```python
answers = ["Four", None, "$x^2$", "The plant grew towards the window."]
sheet.fill(answers, style="neat").save_pdf("answers.pdf", searchable=True)
```

If you only want to fill certain fields, use `sheet.fill({1: "Four", 3: "$x^2$"}).save("selected.png")`. Unlisted fields stay blank.

Pass `answer_boxes=[(110, 200, 630, 265), (110, 355, 630, 425)]` to `inspect_page()` to replace the detected list with your own rectangles in answer order. Use the corrected page coordinates. Leave a little room inside the border. Supply a short answer, a formula enclosed in dollar signs, a Markdown table or a single diagram command. A large answer box can hold a whole derivation, for example `sheet.fill({4: "::derive x = 5 + 3; = 8"}).save("working.png")`. Wrong counts, occupied fields, overlaps with exclusions and oversized answers raise `ValueError`.

Detection compares strokes with nearby paper and checks for common printed English labels such as Date, Page and Name. The detector uses position and size when a label is unclear. It does not read handwriting or solve printed questions. Faint marks, busy backgrounds, cropped edges and unusual layouts can cause mistakes. Always review the preview and save to a new file. Searchable PDFs include the text you add.

## Check the page layout

```bash
assignmentwriter doctor -s essay -f examples/field-notes.md
assignmentwriter doctor -i examples/notebook.png -s neat --start-row 1 --x-height-ratio 0.27 -f examples/free-fall.md
```

The first command plans the [rain journal](../examples/field-notes.md) on generated paper. The second checks the [free-fall notes](../examples/free-fall.md) against the [ruled sheet](../examples/notebook.png). Compare the [detected lines](assets/demo-guides.webp) with the [finished page](assets/demo-free-fall.webp). Pass the same style, size and spacing options you will use for the final pages. The planner balances short paragraph endings and tries to keep headings, quotes, formula labels and list items with their text. Very small pages can force a split. Inspect any reported break, single-word continuation or last page under a quarter full.

### Reports for scripts

```bash
assignmentwriter list --json
assignmentwriter doctor -i examples/notebook.png --start-row 1 --json
assignmentwriter doctor -s neat -f examples/science.md --json --strict
```

`list --json` returns the installed version, styles with their papers, inks, pens, speeds and commands. With `doctor --json`, standard output holds one JSON object on a completed check. Send errors on standard error to your log.

| Report field | Meaning                                                                                                                                        |
| ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `page_count` | Number of planned output pages. A photo without `-f` measures the paper only and returns zero pages.                                           |
| `pages`      | Each page has `used_rows` and `capacity`.                                                                                                      |
| `sheets`     | Each prepared notebook sheet has `capacity`, `row_gap_px`, `safe_width_px` and zero-based `uncertain_rows`. Generated paper has an empty list. |
| `issues`     | Layout warnings, weak rows and any unsupported character warnings collected by the CLI.                                                        |

`doctor` exits with **0** for a completed check. With `--strict` it returns **1** when there are issues and still prints the report. Invalid arguments, unreadable files and invalid layouts return **2** with a diagnostic on standard error. Check the exit status before parsing a report. A clean result does not guarantee that a photograph is aligned correctly.

In Python, `Assignment(config).preflight()` returns a list of `(used_rows, capacity)` pairs and a list of layout issues. The notebook API returns a `PreflightReport`. Python emits unsupported characters through the standard warnings module.

```python
from pathlib import Path
from assignmentwriter.plugins import check_notebook

notes = Path("examples/free-fall.md").read_text(encoding="utf-8")
report = check_notebook("examples/notebook.png", notes, start_row=1, style="neat")
print(report.as_dict())
```

## Safe exports

The default is to replace existing output files. Use `--no-overwrite` for scheduled jobs or shared folders. It applies to generated paper, `notebook`, `photo` and both outputs of `preview --save-layout`. The corresponding Python option is `overwrite=False` on `save_images`, `save_pdf`, `write_on_photo` and the save methods of `AssignmentResult`.

- Files are encoded in temporary folders next to their destinations. Allow disk space for a complete export and, on filesystems without hard links, backups of existing outputs.
- Each file is replaced separately after encoding succeeds. If a later replacement fails, the exporter attempts to restore earlier files. A failed restoration reports the backup location. A crash or power loss can interrupt a multi-file update.
- Use a fresh folder per job. Exports leave unrelated files and surplus pages from earlier, longer jobs untouched. Avoid concurrent writes to the same output.
- The CLI guards source files and layout paths against accidental replacement. When passing an iterator directly, use `sources=[...]` to protect input paths, for example `save_pdf(pages, "out.pdf", sources=["notes.md"])`.

## Notebook alignment

Use a blank ruled page in even light. The detector looks for the outer edges of a bright page against a darker background and corrects perspective when the edges are clear. It then fits a curve to each detected rule. A page that already fills the frame can stay uncropped. Use `--no-crop` to preserve the surrounding desk or binding.

```bash
assignmentwriter preview -i examples/notebook.png --start-row 2 --save-layout paper.json -o guides.png
assignmentwriter notebook -i examples/notebook.png --layout paper.json -f examples/notes.md -o notes.pdf
assignmentwriter notebook -i examples/notebooks/spiral.jpg -i examples/notebooks/red-margin.jpg -f examples/notes.md -o alternating.pdf
```

For an open notebook, save a photo of both pages as `open.jpg`. Adjust `--split-at` to the position of the fold in your photo.

```bash
assignmentwriter preview -i open.jpg --spread --split-at 0.49 --save-layout book.json -o halves.png
assignmentwriter notebook -i open.jpg --layout book.json -f examples/notes.md -o both-sides.pdf
```

A layout stores the controls you set. Each render detects the remaining guides on the original photo. CLI flags override saved values. Green marks the first writing row, grey the skipped rows, blue the rows to follow and orange the two writing boundaries. The detector can bridge one or two missing rules between well-spaced neighbours. Magenta marks rows where fewer than 8 of 13 local checks found a convincing rule. Check these against the photo and override the guides when necessary. Explicit left and right limits override automatic binding detection on those sides. Use the original photo for rendering.

| Control                                             | Meaning                                                                                                                                                |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `--start-row 2`                                     | Skip two detected rules. Zero uses the first. The default skips three. One final rule is reserved for descenders.                                      |
| `--left 0.16 --right 0.94`                          | Write between 16% and 94% of the sheet width. Either side can be set independently.                                                                    |
| `--first-line 0.10 --row-gap 0.04`                  | Replace automatic ruling with a first line 10% down and further lines every 4% of page height. Supply both values. Use `--start-row 0` to begin there. |
| `--bend 0.004`                                      | Bow the middle of each line down by 0.4% of page height. Negative values bow upward.                                                                   |
| `--corners 0.08 0.05 0.94 0.02 0.97 0.96 0.03 0.99` | Supply four x,y pairs measured on the original upright photo. Order is top left, top right, bottom right, bottom left.                                 |
| `--spread --split-at 0.49`                          | Split after perspective correction, 49% across the image. Write left then right, one page per half. The default is 50%.                                |
| `--x-height-ratio 0.27 --stroke-width 2.1`          | Set small-letter height relative to line spacing and stroke width in working pixels.                                                                   |
| `--no-enhance`                                      | Skip the brightness and contrast adjustment.                                                                                                           |

The corner coordinates refer to the camera image. Margins, bend and ruling apply to each corrected half. The same layout applies to every `-i` input. The writer wraps for the narrowest usable page and cycles through the photos in order until the text runs out. It does not generate empty pages for unused photos. To use several pictures in Python, pass a list of paths to `render_notebook` or `iter_notebook_pages`.

If automatic guides miss pale lines, set the first line and spacing by hand. On the [sample sheet](../examples/notebook.png), the first line is 60 pixels from the top and the lines are 26 pixels apart. Divide both measurements by the image height (590 pixels).

```bash
assignmentwriter preview -i examples/notebook.png --first-line 0.1017 --row-gap 0.04407 --start-row 0 --left 0.15 --right 0.92 --save-layout manual.json -o check.png
```

### Notebook plugins

| Command    | Purpose                                                 | Default output          |
| ---------- | ------------------------------------------------------- | ----------------------- |
| `doctor`   | Estimate page count and check the ruling or page breaks | Terminal report         |
| `preview`  | Check one photo or one spread                           | `guides.png`            |
| `notebook` | Write every page and alternate backgrounds if supplied  | `notebook.pdf`          |
| `photo`    | Write one photo and warn if text overflows              | `photo_handwritten.png` |

Use `assignmentwriter list` to see the available plugins. For per-command details try `assignmentwriter doctor --help` or `assignmentwriter notebook --help`.

## Pen and movement

The letter shapes change with the entry stroke and surrounding letters. The renderer can lift between stems, vary a double crossbar or open a bowl. It leaves space between `r` and `n` and between `c` and `l`. The essay hand fits tall strokes and descending loops to the line spacing.

Choose a writing instrument with `pen` in Python or `--pen` in the CLI. Use `ink` to set its colour, for example `pen="pencil", ink="graphite"`. Pressure, baseline movement, pace and slant carry across nearby words.

`--speed careful`, `normal` and `rushed` change the writing rhythm and natural spacing. `--fatigue` runs from 0 to 1 and controls gradual changes down a page. Its default is 0.35. Set `--seed` for a repeatable render using the same options, source and library versions. The default seed is 42 on generated paper and 77 on a photograph. Mark intentional corrections with `~~old~~ new`. The program never invents mistakes in the source.

```bash
assignmentwriter -s neat --pen gel --speed careful --fatigue 0.2 -f examples/notes.md -o revision.pdf
assignmentwriter -s letter --pen pencil --ink graphite --speed rushed "A quick note" -o pencil.png
```

### Advanced pen simulation

Choose a pen with `pen="ballpoint"`. For more control, create an `AdditionalPenConfig` and pass it as `pen_config`. You can reuse it on generated pages and notebook photos. Keep `paper_surface`, `stroke_width` and the ink colours on the page itself.

Use [inline pens](formatting.md#inline-pens) to change the nib or pressure for a single phrase.

```python
from assignmentwriter import AdditionalPenConfig
from assignmentwriter.plugins import render_notebook

notes = """# Before the night walk
Meet by the old bridge at [pen=marker]==6 pm==[/pen].
- [x] Pack the [pen=fountain nib_angle_deg=30]__spare battery__[/pen]
- [ ] Bring a torch and a pencil"""

settings = AdditionalPenConfig(ink_flow=0.95, pressure_gain=1.1)
page = render_notebook(
    "examples/notebooks/spiral.jpg", notes,
    style="quill", pen="ballpoint", ink="blue", heading_color="red",
    pen_config=settings, paper_surface="photo",
    fatigue=0.6, fatigue_rate=2, seed=19,
)
page.save("walk.png")
```

Replace the photo path with your own ruled page. For generated paper, pass the same pen settings to `AssignmentConfigOptions`. On a [partly written page or worksheet](#partly-written-pages-and-worksheets), `write()` and `fill()` accept the pen settings for the whole job. Their plain-text fields do not parse inline tags.

![One line written six ways with the neat hand](assets/advanced-pens.png)

The default is `pen="ballpoint"`. Select a different pen by name, or omit the name when using a saved profile. All seven handwriting styles use the same six pens.

**Ink colour stays with the page.** The style and paper supply the defaults. Use `ink`, `heading_color` and `accent_color` as usual, or `[color=red]...[/color]` for a single correction. Pen pressure and flow affect darkness.

| Setting | What to try |
| --- | --- |
| `pen` | `"ballpoint"` for fine lines, `"gel"` for solid ink, `"fountain"` for directional strokes, `"pencil"` for grain, `"marker"` for a broad chisel or `"brush"` for flexible strokes. |
| `paper_surface` | `"notebook"` is the default. Try `"smooth"` for crisp edges, `"absorbent"` for more spread, `"toothy"` for visible grain or `"photo"` to sample fine texture from the page. This leaves the ruling and layout alone. |

The seven fields of `AdditionalPenConfig` are optional. Each defaults to `None` so the renderer can use the pen profile or page defaults.

| Field | What to try |
| --- | --- |
| `pen_profile` | Use a [saved nib](#reuse-a-nib), JSON bytes or a `Profile` object. Omit `pen` to use the profile's model. |
| `ink_flow`, `pressure_gain` | Both accept 0 to 3. Start near 1. Lower flow for lighter ink or raise pressure for heavier strokes. |
| `nib_angle_deg` | Rotate a directional tip clockwise, from −360 to 360 degrees. Round tips look the same at any angle. |
| `motion_speed` | Travel speed in lowercase x-heights per second, from 0.05 to 200. Defaults to 5.5 for careful writing, 8 for normal and 11 for rushed. Use `speed` to change the hand's rhythm and spacing. |
| `pen_seed` | Vary pen marks independently of the hand. Defaults to `seed`. Use a non-negative integer. |
| `pen_quality` | Use `"balanced"` for everyday writing, `"draft"` for a softer preview or `"fine"` for thin strokes. Fine takes more time and memory. |

Keep the same text, style and seed to compare advanced pens without moving the letters. A broad nib can still touch nearby lines. Check the margins with `Assignment.preflight()` or `check_notebook()` before rendering a long document. Each page starts with a fresh pen, even when [hand fatigue](#word-spacing-and-fatigue) continues.

### Formatted pen examples

The [example script](../examples/advanced_pens.py) uses the notebook photos in the repository. Download or clone the project, keep the full `examples/` folder together and run these commands from the project root.

```bash
python -m pip install .
python -m examples.advanced_pens
```

The script saves six WebP images and a searchable `advanced-pens.pdf` in `pages/advanced-pens/`. It uses the sample sheets linked below. The [gallery](../README.md#pen-examples) and its [six-page PDF](assets/advanced-pens.pdf) show the same pens on different notebook photos.

Each page starts with the pen name as a centred Markdown heading, such as `# **Fountain Pen**`. The heading and notes share the same pen and handwriting style. Set `heading_color` and `ink` separately to change the palette.

| Gallery page | Pen | Style | Heading colour | Body ink | Script input |
| --- | --- | --- | --- | --- | --- |
| [Storm distance](assets/pen-fountain.webp) | Fountain Pen | `neat` | `#BB174A` | `#681633` | [Red margin](../examples/notebooks/red-margin.jpg) |
| [Night walk](assets/pen-ballpoint.webp) | Ballpoint Pen | `quill` | `#174EF0` | `blue` | [Spiral](../examples/notebooks/spiral.jpg) |
| [Shadow measurements](assets/pen-pencil.webp) | Pencil | `scholar` | `#3C354C` | `graphite` | [Wire binding](../examples/notebooks/wire.jpg) |
| [Water cycle](assets/pen-marker.webp) | Marker | `letter` | `#008354` | `#075C57` | [Curved page](../examples/notebooks/fold.jpg) |
| [Bicycle speeds](assets/pen-gel.webp) | Gel Pen | `neat` | `#8B24C6` | `#482073` | [Dated page](../examples/notebooks/v-blank-notebook.jpg) |
| [Postcard](assets/pen-brush.webp) | Brush Pen | `cursive` | `#DE5213` | `#89300F` | [Ruled paper](../examples/notebook.png) |

Use `==text==` to highlight a phrase without changing the pen. For a deliberate pen change, see [inline pens](formatting.md#inline-pens).

### Reuse a nib

For a custom nib, set `pen_profile` in `AdditionalPenConfig` and let the profile choose the pen. The [example file](../examples/fine-nib.awpen) stores physical settings only. A legacy `ink` field is ignored. Explicit `stroke_width`, `nib_angle_deg`, `ink_flow` and `pressure_gain` take precedence over profile values.

```python
from assignmentwriter import AdditionalPenConfig, Assignment, AssignmentConfigOptions

nib = AdditionalPenConfig(
    pen_profile="examples/fine-nib.awpen",
    nib_angle_deg=30,
    pressure_gain=0.95,
)
config = AssignmentConfigOptions(
    text="Take a second reading after five minutes.",
    style="quill", ink="navy", pen_config=nib,
)
Assignment(config).create().save("reading.png")
```

To compare the built-in pens from the command line, run `assignmentwriter pens compare --style neat --compact --save pens.png`. Use `assignmentwriter pens --help` for the other commands.

### Word spacing and fatigue

All seven styles accept the same settings on generated pages and blank notebook photos.

```python
from assignmentwriter import Assignment, AssignmentConfigOptions
from assignmentwriter.plugins import render_notebook

hand = dict(
    style="neat", seed=42,
    min_spacing=0.8, max_spacing=1.4, randomize_space=True,
    starting_fatigue=0.5, fatigue=0.5, fatigue_rate=30,
    max_fatigue=10, continuous_fatigue=True,
)
notes = "The first leaves appear.\nMeasure the plant again tomorrow."
pages = Assignment(AssignmentConfigOptions(text=notes, **hand)).create()
photo = render_notebook("examples/notebooks/spiral.jpg", notes, **hand)
```

**Word spacing** uses the height of a lowercase x as its unit. If that height is 20 pixels, the example above leaves 16 to 28 pixels between words. Each style keeps its usual letter shapes and joins. [Inline text size](formatting.md#text-size) scales each gap with the word that follows it.

- **Fixed spacing** — Set either `min_spacing` or `max_spacing` to a non-negative value. If you set both, the default `randomize_space=False` uses their midpoint.
- **Variable spacing** — Set `min_spacing < max_spacing` and enable `randomize_space=True` to choose a new gap for each pair of words. Reuse the same seed to reproduce the gaps. The equivalent CLI flags are `--min-spacing 0.8 --max-spacing 1.4 --randomize-space`.

Both bounds default to `None`, so `randomize_space=True` on its own keeps the style's usual spacing.

**Fatigue** starts at `starting_fatigue` (default `0`) and increases with the fraction of rows used. In the two-page notebook example, fatigue starts at `0.5` and reaches `10` about two thirds of the way down [page 1](assets/max-fatigue.png). It stays at `10` throughout [page 2](assets/continuous-fatigue.pdf).

- **Rate of change** — `fatigue` ranges from `0` to `1` and defaults to `0.35`. The non-negative multiplier `fatigue_rate` defaults to `1`. Set it to `2` for twice the usual change or `0` to hold the starting level constant.
- **Ceiling** — `max_fatigue` defaults to `1`. Choose any finite, non-negative value at least as high as `starting_fatigue`. For example, `0.75` lowers the ceiling and `10` raises it. Raising the ceiling alone leaves the rate unchanged. Above `1`, pen pressure and movement change more gradually to keep the strokes legible.
- **Page breaks** — By default, each page starts at `starting_fatigue`. With `continuous_fatigue=True`, the first row of the next page picks up at the previous page's final level. Fatigue can keep growing until it reaches the ceiling. A new document always starts fresh.

## Style gallery

Compare the same sentence in all seven styles. Select a style to open its searchable ten-page PDF, or [see how the same sentence varies across a single page](assets/repetition-test.png).

| Style (10-page PDF)                                   | Handwriting                           | Default paper | Sample                                               |
| ----------------------------------------------------- | ------------------------------------- | ------------- | ---------------------------------------------------- |
| [**cursive**](../results/showcase_cursive_10page.pdf) | Slanted, connected strokes            | `spiral`      | ![Connected cursive](assets/sample-cursive.webp)     |
| [**neat**](../results/showcase_neat_10page.pdf)       | Rounded letters with distinct spacing | `register`    | ![Rounded letters](assets/sample-neat.webp)          |
| [**letter**](../results/showcase_letter_10page.pdf)   | Small, closely joined writing         | `stationery`  | ![Closely joined writing](assets/sample-letter.webp) |
| [**css**](../results/showcase_css_10page.pdf)         | Separate letters with an italic slant | `exam`        | ![Separated italic letters](assets/sample-css.webp)  |
| [**essay**](../results/showcase_essay_10page.pdf)     | Low, looping cursive on plain paper   | `essay`       | ![Looping cursive](assets/sample-essay.webp)         |
| [**quill**](../results/showcase_quill_10page.pdf) | Slanted cursive with narrow loops | `stationery` | ![Slanted cursive with narrow loops](assets/sample-quill.webp) |
| [**scholar**](../results/showcase_scholar_10page.pdf) | Upright letters with wider word spacing | `stationery` | ![Upright letters with wider word spacing](assets/sample-scholar.webp) |

Compare [Quill and Scholar on notebook photos](../README.md#more-notebook-photos). Both work with `AssignmentConfigOptions`, `render_notebook()`, `page.write()` and `page.fill()`. The [formatting guide](formatting.md#choose-an-input-format) lists the input each accepts.

To make a searchable PDF, render the [rain journal](../examples/field-notes.md) from the repository root. This command saves it as `journal.pdf`.

```bash
assignmentwriter -f examples/field-notes.md -s cursive --speed careful --searchable -o journal.pdf
```

Try `careful`, `normal` and `rushed` with the same style and seed to compare the effect of speed.

For a different background, pass `--paper` on generated pages. Use `available_papers("neat")` in Python to check the choices for a particular style. The `essay` engine uses `essay`, `cream` or `white`.

Choose `navy`, `blue`, `black`, `red`, `green`, `purple`, `brown`, `teal`, `orange`, `magenta` or `graphite`. For a custom colour, quote a six-digit hex value such as `--ink "#142c92"`.

## Python API

### Use a notebook photo

Follow the [photo tutorial](#write-on-your-own-notebook) for automatic line detection, previews, custom margins and multi-page export. For a short single-page note, use this convenience function.

```python
from assignmentwriter import write_on_photo

write_on_photo("examples/notebooks/spiral.jpg", "A note for tomorrow.", "reminder.png", start_row=1)
```

`write_on_photo` returns the saved path and warns if the text overflows. Use `render_notebook` when you need every page. Both accept `x_height_ratio` for letter height relative to the detected row spacing and `stroke_width` for pen thickness.

### Generate paper from scratch

```python
from assignmentwriter import Assignment, AssignmentConfigOptions

config = AssignmentConfigOptions(
    text="# Chemistry\n\nWater is H~2~O. Glucose is C~6~H~12~O~6~.",
    style="neat",
    paper="register",
    ink="#142c92",
    heading_color="red",
    page_numbers=True,
)
pages = Assignment(config).create()
pages.save("pages/")
pages.save_pdf("chemistry.pdf")
```

Use exactly one of `text` or `file`. Both `Assignment.create()` and `render_notebook()` return an `AssignmentResult`. Iterate over it for Pillow images, use `pages.image` for the first page or `pages[1]` for the second.

| Call                                           | Files written                                                             |
| ---------------------------------------------- | ------------------------------------------------------------------------- |
| `pages.save("notes.png")`                      | `notes.png` for one page, or `notes_1.png`, `notes_2.png` and so on       |
| `pages.save("pages/")`                         | `pages/page_01.png`, `pages/page_02.png` and so on                        |
| `pages.save_pdf("notes.pdf")`                  | One image-based PDF containing every page                                 |
| `pages.save_pdf("notes.pdf", searchable=True)` | Adds invisible text at the rendered lines, like `--searchable` on the CLI |

Search uses the typeset text and the original equation and diagram commands. Selection follows approximate line positions. Save directly from the renderer because a reopened PNG lacks the text data. Searchable PDFs include readable source text even where the visible writing is faint or crossed out.

<details>
<summary>Generated page settings and command-line equivalents</summary>

| Python option                                           | CLI option                                                      | Purpose                                                                  |
| ------------------------------------------------------- | --------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `file`                                                  | `-f`, `--file`                                                  | UTF-8 input file                                                         |
| `style`, `paper`                                        | `-s`, `-p`                                                      | Handwriting and paper theme                                              |
| `title`, `date`                                         | `--title`, `--date`                                             | First-page title and optional essay date                                 |
| `ink`, `heading_color`                                  | `--ink`, `--heading-color`                                      | Body and heading colours                                                 |
| `highlight_color`, `accent_color`                       | `--highlight-color`, `--accent-color`                           | Highlighter and list or quote details                                    |
| `fmt`                                                   | `--format`                                                      | [Choose an input format](formatting.md#choose-an-input-format)                                    |
| `auto_symbols=False`                                    | `--no-auto-symbols`                                             | [Symbol shortcuts](formatting.md#text-and-lists)                                            |
| `page_numbers=True`                                     | `--page-numbers`                                                | Add page numbers                                                         |
| `pen`, `speed`, `fatigue`                               | `--pen`, `--speed`, `--fatigue`                                 | Ink texture, writing rhythm and drift down the page                      |
| `min_spacing`, `max_spacing`                             | `--min-spacing`, `--max-spacing`                                | Fixed word gap or bounds in x-heights                                    |
| `randomize_space=True`                                  | `--randomize-space`                                             | Vary the gap between words within the chosen range                       |
| `starting_fatigue`, `fatigue_rate`                       | `--starting-fatigue`, `--fatigue-rate`                          | Initial fatigue and rate of change on each page                          |
| `max_fatigue`                                           | `--max-fatigue`                                                 | Upper limit for fatigue, default `1`                                      |
| `continuous_fatigue=True`                               | `--continuous-fatigue`                                          | Carry the ending fatigue level across page breaks                        |
| `seed`                                                  | `--seed`                                                        | Repeatable variation, default `42` on generated paper and `77` on photos |
| `x_height`, `line_spacing`, `stroke_width`, `slant_deg` | `--x-height`, `--line-spacing`, `--stroke-width`, `--slant-deg` | Letter size, row spacing, pen width and slant                            |

Use `-o` or `--save` for the output destination. A `.pdf` extension selects PDF automatically. For generated pages, `--pdf` also forces PDF output.

</details>

### Long documents

The CLI streams generated pages and notebook photos to disk. In Python, use the iterators below to keep memory use independent of the number of finished images. The renderer still holds the text layout. A PDF replaces an existing file only once every page has been written.

```python
from pathlib import Path
from assignmentwriter import Assignment, AssignmentConfigOptions, save_images, save_pdf
from assignmentwriter.plugins import iter_notebook_pages

notes = Path("examples/notes.md").read_text(encoding="utf-8")
assignment = Assignment(AssignmentConfigOptions(text=notes, style="neat"))
save_pdf(assignment.iter_pages(), "science.pdf")
sheets = iter_notebook_pages("examples/notebook.png", notes, start_row=2)
save_images(sheets, "pages/")
```

Each iterator is single-use. Call `iter_pages()` again to repeat a render, or use `create()` when you need to index pages or save the same images several times.

When [reporting an issue](https://github.com/TheHritu/AssignmentWriter/issues), include the command, Python version and a short input that reproduces it. For alignment problems, a cropped guide image with personal details removed helps.

· © 2026 TheHritu · [Buy me a coffee](https://www.buymeacoffee.com/hritu)
