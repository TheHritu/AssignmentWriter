# Formatting handwritten notes

[README](../README.md) · [Notebook guide](guide.md#write-on-your-own-notebook) · [Text](#text-and-lists) · [Size](#text-size) · [Pens](#inline-pens) · [Maths](#maths) · [Tables](#tables) · [Diagrams](#diagrams) · [HTML](#html)

Start with a UTF-8 Markdown file, or pass the same text to Python. This example produces the [falling-ball PDF](../results/falling-ball.pdf).

```python
from assignmentwriter import Assignment, AssignmentConfigOptions

notes = r"""# A falling ball
Drop a ball from rest. How far does it fall in ==two seconds==?
Ignore air resistance and take $g=10\,m/s^2$.
$$ s=\frac{gt^2}{2}=20\,m $$"""

job = Assignment(AssignmentConfigOptions(
    text=notes, style="neat", ink="blue", heading_color="red",
))
job.create().save_pdf("falling-ball.pdf", searchable=True)
```

![Handwritten free-fall question, highlighted time and worked calculation](assets/quick-start.webp)

## Choose an input format

| Where you write | What to put in the input |
| --- | --- |
| Generated paper with `AssignmentConfigOptions` | Use the default `fmt="auto"` or choose `"markdown"` for everything below. Use `"plain"` to keep markup literal. |
| [Blank ruled photo](guide.md#write-on-your-own-notebook) with `render_notebook()` | Pass the same `notes` string. Each photo uses the Markdown parser. |
| [Partly written page](guide.md#partly-written-pages-and-worksheets) with `page.write()` | Use plain lines, tables and `::` commands. Use `::derive` for calculations. Headings and inline emphasis are literal here. |
| [Worksheet](guide.md#answer-lines-and-boxes) with `page.fill()` | Supply one answer per field. A field can hold plain text, a whole `$...$` formula or a single display block that fits the box. |

In Python, put an `r` before a string containing backslashes. For the CLI, save the notes in a file and pass `-f notes.md` so the shell leaves dollar signs alone. The CLI equivalent of `fmt` is `--format`.

## Text and lists

| Type in your notes | On the page |
| --- | --- |
| `# Chapter`, `## Topic`, `### Example` | Three heading sizes |
| `**force**`, `*speed*`, `__work__` | Bold, italic, underline |
| `==two seconds==`, `~~old value~~` | Highlight, strike through |
| `H~2~O`, `x^2^` | Subscript, superscript |
| `CO<sub>2</sub>`, `x<sup>2</sup>`, `<u>result</u>` | Inline alternatives |
| `[color=#9c2024]Important[/color]` | A different ink colour for one phrase |
| `[pen=brush]Signature[/pen]` | [Switch pens](#inline-pens) for a word or phrase |
| `[size=125%]Main idea[/size]` | [Larger text](#text-size) within a line |
| `` `velocity` `` | Code in contrasting ink |
| `- Measure the height`, `1. Record the time` | Bullet or numbered item |
| `- [ ] Repeat`, `- [x] Done` | Empty or checked box |
| `> Check the units.` | Indented quotation |
| `---` on its own line | Horizontal rule |

Start each heading, list item or quotation on a new line. Leave a blank line between paragraphs. See [the rain journal](../examples/field-notes.md) for a longer example.

**Symbol shortcuts.** All styles except Essay convert `->`, `<-`, `<->`, `=>`, `+/-`, `!=`, `<=` and `>=` in ordinary text. To keep those characters on generated paper, set `auto_symbols=False` or pass `--no-auto-symbols`.

## Text size

Use `[size=...]` around a word or phrase on generated paper or a blank ruled photo. Close the tag on the same line. You can combine it with colour, emphasis and highlighting.

```text
[size=150%]**Key idea**[/size] The slope gives the velocity.
[size=0.8]Note the units.[/size] The result is [size=24px]==5 m/s==[/size].
```

- `150%`, `1.5` and `1.5em` all mean one and a half times the surrounding size, including in headings.
- `24px` sets the height of a lowercase x to 24 pixels on the working page. On a series of photos, the first photo sets the scale and later pages follow their ruling. Use percentages to keep the same proportions across notebooks.
- Use a positive number. Larger words wrap earlier and can occupy extra ruled rows. The original size resumes after `[/size]`.

To change the whole page, use `x_height` on generated paper or `x_height_ratio` on a notebook photo.

[Word spacing](guide.md#word-spacing-and-fatigue) scales with the word after the space. At `150%`, a 20-pixel gap becomes 30 pixels.

## Inline pens

Use `[pen=...]` in Markdown on generated pages or blank ruled photos. Choose `ballpoint`, `gel`, `fountain`, `pencil`, `marker` or `brush`. Close the tag on the same input line. The phrase can wrap across printed lines and pages. After `[/pen]` the previous pen resumes.

```text
# [pen=brush][color=teal]Field notes[/color][/pen]
[pen=pencil]~~42 cm~~[/pen] [pen=gel][color=red]**24 cm**[/color][/pen]
The answer is [pen=marker stroke_width=2.2]==2 km away==[/pen].
[size=120%][pen=fountain nib_angle_deg=30]__Conclusion__[/pen][/size]
[pen pressure_gain=1.3 motion_speed=5]Signed by Asha[/pen]
```

Leave out the model to adjust the current pen. For example, `[pen ink_flow=0.7]light[/pen]` lowers the flow for one word. You can also nest a pen inside another pen. Markup never loads a profile from a file.

| Inline setting | Accepted values |
| --- | --- |
| `stroke_width` | More than 0 and up to 48 pixels |
| `ink_flow`, `pressure_gain` | 0 to 3 |
| `nib_angle_deg` | −360 to 360 degrees clockwise |
| `motion_speed` | 0.05 to 200 lowercase x-heights per second |

Pen tags keep the surrounding colour. Use `[color=...]` to change it. Set `paper_surface` on the page. Use [`AdditionalPenConfig`](guide.md#advanced-pen-simulation) for pen quality, the pen seed and saved profiles. Use `fmt="plain"` to print the tags literally.

[Pen gallery](../README.md#pen-examples) · [All six pages (PDF)](assets/advanced-pens.pdf) · [Run the Python examples](guide.md#formatted-pen-examples)

## Maths

Use `$F=ma$` or `\(F=ma\)` within a sentence. Put a display between `$$...$$` or `\[...\]` on its own line. Displays are centred by default. Add `\flushleft` inside the display to start at the writing margin.

```text
For $a\ne 0$, solve $ax^2+bx+c=0$.
$$ x=\frac{-b\pm\sqrt{b^2-4ac}}{2a} $$
$$ \int_0^\pi \sin(x)\,dx = 2 $$
$$ \sum_{i=1}^n i=\frac{n(n+1)}{2} $$
$$ \begin{bmatrix}1 & 2 \\ 3 & 4\end{bmatrix} $$
$$ \flushleft W=16\,J $$
```

The renderer supports a subset of LaTeX. Group multi-character indices with braces as in `v_{max}`. Matrices accept `matrix`, `pmatrix` and `bmatrix`. The [symbol list](../assignmentwriter/_figures.py) includes Greek letters, operators and functions. Unsupported commands raise an error. Tall fractions and matrices reserve extra writing rows.

| [Spring experiment](../examples/science.md) | [Formula sheet](../examples/notation.md) |
| :---: | :---: |
| ![Spring measurements and work calculation](assets/demo-science.webp) | ![Equations, matrix, reaction and geometry](assets/demo-notation.webp) |

### Aligned calculations

Start with a left side and an equals sign. Separate steps with `;`. Later steps may start with `=`. The first equals sign in each step lines up with the one above it.

```text
::derive W=(F-f)d; =(6-2)\times 4; =16\,J
```

For generated paper and blank ruled photos, you can also write one step per line using `aligned`. Keep each derivation within 40 steps and the available page height.

```text
$$ \begin{aligned}
v &= u + at \\
  &= 0 + 2 \times 4 \\
  &= 8\,m/s
\end{aligned} $$
```

## Tables

```text
| Force | Size | Direction | Work |
| :--- | ---: | :---: | ---: |
| Pull | 6 N | Right | 24 J |
| Friction | 2 N | Left | -8 J |
```

Use 2–8 columns, with the same number of cells in each row. The separator under the header sets the alignment. Use `:---` for left, `:---:` for centre and `---:` for right. Plain `---` also works. To include a vertical bar in a cell, escape it as `\|`.

Cells accept text or a complete expression such as `$F=ma$`. Words wrap inside a cell. Split long formulas yourself. Long tables repeat the header when split into blocks. Start a new table after 200 body rows. On a partly written page, each block needs consecutive free rows.

[![Worked examples of forces, a table, an energy mind map and a chemistry flowchart](assets/academic.webp)](../examples/academic.md)

[Open the lab notebook source](../examples/academic.md)

## Diagrams

Put each `::` command on a line of its own. The examples below supply all labels and values.

### Forces and geometry

```text
::forces N:90:9 mg:-90:9 F:0:6 f:180:2
::triangle A B C
::circle r
```

Each force uses `label:angle:magnitude`. Zero degrees points right and positive angles turn anticlockwise. The longest arrow sets the scale. Use up to 12 distinct directions, positive magnitudes and short labels. The triangle has a right angle at its first vertex. The circle shows a labelled radius.

### Chemistry

```text
$$ \ce{2H2 + O2 -> 2H2O} $$
::structure CH3-C(=O)-OH
::structure HC#CH
::reaction CH2=CH2 + H2 -> Ni | CH3-CH3
```

Use `\ce{...}` inside a formula for a compact reaction. For structural drawings, separate groups with `-`, `=` or `#` for single, double or triple bonds. A group can have up to two single-group branches in parentheses.

In `::reaction`, separate molecules with `+` and put one `->` between the two sides. Write an optional condition before `|`, as with `Ni` above. Without a condition, put the products directly after the arrow. Supply the coefficients and products yourself. The renderer draws what you enter without checking valence or balancing the reaction.

### Flowcharts and mind maps

```text
::flowchart Start -> Record data -> Stable? -> Yes:Report | No:Repeat
::mindmap Energy | Kinetic:speed,mass | Potential:height,spring
```

Connect two to seven flowchart stages with `->`. A final decision can have two labelled outcomes separated by `|`. A mind map starts with the central topic. Add up to eight branches separated by `|` and up to four comma-separated leaves after each branch name.

## HTML

Generated pages in `cursive`, `neat`, `letter`, `css`, `quill` and `scholar` support `fmt="html"`. Use a small set of tags for headings, paragraphs, lists, quotations and inline styles.

```html
<h2>Water</h2>
<p>Write <b>H<sub>2</sub>O</b> and <mark>check the units</mark>.</p>
<p><span style="color:#9c2024; font-size:125%">Repeat the reading.</span></p>
```

Use `font-size` with the same [size units](#text-size) as Markdown. You can also use `<i>`, `<u>`, `<s>`, `<sup>`, `<blockquote>`, `<ul>`, `<ol>` and `<li>`. For equations, tables and drawings, choose Markdown.

## When something does not fit

- **Clipped or rejected expression** — Split the calculation into shorter steps or reduce the letter height.
- **Missing character** — The renderer warns and leaves a gap for unsupported characters. To catch the first one during development, use the filter below before rendering.
- **Crowded photo** — [Preview the writable rows](guide.md#check-the-page-layout) and leave space for the full table or drawing.

```python
import warnings
from assignmentwriter import UnsupportedCharacterWarning

warnings.simplefilter("error", UnsupportedCharacterWarning)
```
