"""Render a notebook page for each of the six pens in AssignmentWriter 3.5.

Run `python -m examples.advanced_pens` from the repository root. The script
reads the photos in examples/ and writes six WebPs and advanced-pens.pdf
to pages/advanced-pens/ under the current working directory.
"""

from pathlib import Path

from assignmentwriter import AdditionalPenConfig, save_pdf
from assignmentwriter.plugins import render_notebook

HERE = Path(__file__).resolve().parent

# Each bundled sheet has a different number of lines. The second value is
# the lowercase letter height as a fraction of the space between rules.
BUNDLED = {
    "fountain": ("notebooks/red-margin.jpg", 0.30),
    "ballpoint": ("notebooks/spiral.jpg", 0.32),
    "pencil": ("notebooks/wire.jpg", 0.22),
    "marker": ("notebooks/fold.jpg", 0.25),
    "gel": ("notebooks/v-blank-notebook.jpg", 0.31),
    "brush": ("notebook.png", 0.28),
}


def _write(notes, *, pen, ink, heading_color, start_row=1, **options):
    """Render the notes on the example sheet selected for this pen."""
    filename, height_ratio = BUNDLED[pen]
    path = HERE / filename
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing {path}. Download the complete examples folder, including notebooks/."
        )
    return render_notebook(
        path,
        notes,
        pen=pen,
        ink=ink,
        heading_color=heading_color,
        accent_color=ink,
        start_row=start_row,
        x_height_ratio=height_ratio,
        paper_surface="photo",
        **options,
    )


def fountain():
    """Use a slanted nib for a worked example on red-margin paper."""
    notes = r"""# **Fountain Pen**

## How far away is the storm?
I counted **six seconds** between the flash
and the first sound of thunder.

Take the speed of sound as $340\,m/s$.
$$ d=vt=340\times 6=2040\,m $$

The lightning struck about ==2 km away==."""
    return _write(
        notes,
        style="neat",
        pen="fountain",
        ink="#681633",
        heading_color="#BB174A",
        pen_config=AdditionalPenConfig(nib_angle_deg=32),
        stroke_width=2.1,
        speed="careful",
        fatigue=0,
        seed=31,
    )


def ballpoint():
    """Vary word spacing and hand fatigue across a checklist."""
    notes = """# **Ballpoint Pen**

## Before the night walk
Meet by the old bridge at ==6 pm==.

- [x] Charge the camera
- [x] Pack the __spare battery__
- [ ] Bring a torch and a pencil
- [ ] Check the last bus home

> Listen for owls near the bend."""
    return _write(
        notes,
        style="quill",
        pen="ballpoint",
        ink="blue",
        heading_color="#174EF0",
        stroke_width=2.8,
        min_spacing=0.8,
        max_spacing=1.25,
        randomize_space=True,
        starting_fatigue=0.1,
        fatigue=0.6,
        fatigue_rate=2,
        max_fatigue=1.2,
        seed=19,
        pen_config=AdditionalPenConfig(pen_seed=81),
    )


def pencil():
    """Cross out a measurement and underline the conclusion in graphite."""
    notes = """# **Pencil**

## Shadows at noon
9 am - 86 cm
Noon - ~~42 cm~~ 24 cm
3 pm - 73 cm

Shortest shadow at __noon__.
Check hourly tomorrow."""
    return _write(
        notes,
        style="scholar",
        pen="pencil",
        start_row=0,
        ink="graphite",
        heading_color="#3C354C",
        pen_config=AdditionalPenConfig(pressure_gain=1.2, ink_flow=1.2, motion_speed=5.5),
        min_spacing=0.95,
        stroke_width=2.65,
        enhance=False,
        seed=11,
    )


def marker():
    """Use a teal chisel tip for the headings, definitions and chemical subscripts."""
    notes = """# **Marker**

## The water cycle
Water changes state but stays H~2~O.
[size=120%]Evaporation[/size]
Liquid water turns into water vapour.
[size=120%]Condensation[/size]
Water vapour cools into tiny droplets.
[size=120%]Precipitation[/size]
Rain or snow falls from the clouds.

> Where does the water go next?"""
    return _write(
        notes,
        style="letter",
        pen="marker",
        ink="#075C57",
        heading_color="#008354",
        pen_config=AdditionalPenConfig(nib_angle_deg=42, ink_flow=0.92),
        stroke_width=2.25,
        seed=7,
    )


def gel():
    """Work through a calculation in violet gel ink."""
    notes = r"""# **Gel Pen**

## A bicycle rolls downhill
The rider starts from rest. Every two seconds,
we record the speed of the bicycle.

## Observations
At the start, the speed is 0 m/s.
After 2 seconds, it reaches 3 m/s.
After 4 seconds, it reaches 6 m/s.
After 6 seconds, it reaches 9 m/s.

## Average acceleration
$$ a=\frac{v-u}{t}=\frac{9-0}{6}=1.5\,m/s^2 $$

## Check the result
The speed grows by ==3 m/s== every two seconds.
With constant acceleration, $v=u+at$.
$$ v=0+1.5\times 6=9\,m/s $$"""
    return _write(
        notes,
        style="neat",
        pen="gel",
        ink="#482073",
        heading_color="#8B24C6",
        pen_config=AdditionalPenConfig(ink_flow=0.85),
        seed=29,
    )


def brush():
    """Write a postcard with a larger closing and a bold brush signature."""
    letter = """# **Brush Pen**

## Postcard from the hills
Sunday, just after sunrise

Dear Mira,

The first train woke me at five. I opened the window just in time to see its last red carriage vanish into the mist.

By six, the sky was the colour of tea. I tried to paint it, but the light kept changing.

I saved the __window seat__ for you.
[size=125%]See you soon,[/size]
**Asha**"""
    return _write(
        letter,
        style="cursive",
        pen="brush",
        start_row=0,
        ink="#89300F",
        heading_color="#DE5213",
        pen_config=AdditionalPenConfig(pressure_gain=1.07),
        stroke_width=2.5,
        speed="careful",
        seed=8,
    )


def save_examples(folder):
    """Save the six WebPs in folder and return the path to their searchable PDF."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    def pages():
        """Save each preview and yield its pages in the same order for the PDF."""
        for example in (fountain, ballpoint, pencil, marker, gel, brush):
            result = example()
            result.save(folder / f"pen-{example.__name__}.webp")
            yield from result

    return save_pdf(pages(), folder / "advanced-pens.pdf", searchable=True)


if __name__ == "__main__":
    pdf = save_examples("pages/advanced-pens")
    print(f"Saved the notebook images and {pdf.name} in {pdf.parent}")
