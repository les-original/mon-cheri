# **mon-cheri**
## Printable crimps for braided cable simps.
`mon-cheri` are open-source, printed crimps to keep bicycle brake and shifter cable ends from fraying. They look neat, are easy to grip and removable for maintenaince. 

## Two screw sizes, one cable size, many shapes
`mon-cheri` comes in a few shapes.
- **tri** - a triangle
- **ball** - a small round
- **barrel** - a puck-shaped
- **square** - a square
- **heart** - a classic heart
- **hex** - a six-sided nut-like shape
- **bean** - a horizontal oval
- **drop** - a teardrop with a blunt tip
- **squircle** - a rounded square with a slight tilt

Each shape is provided in M3 and M4 sizes. 

M3 allows some shapes be a bit smaller (lighter!) but the threads are delicate, and the hex wrench size is *rare*.

M4 is a more common hex wrench size to carry, and makes everything a bit more robust.

Every `mon-cheri` should fit typical brake and shifter cables of all sorts.

### Recommended grub screw lengths

| Style  | tri      | ball     | barrel   | heart    | square   | hex      | bean     | drop     | squircle |
|--------|----------|----------|----------|----------|----------|----------|----------|----------|----------|
| **M3** | 4 mm     | 5 mm     | 5 mm     | 4 mm     | 4 mm     | 4 mm     | 5 mm     | 4 mm     | 4 mm     |
| **M4** | 5 - 6 mm | 3.5-4 mm | 3.5-4 mm | 5 - 6 mm | 5 - 6 mm | 5 - 6 mm | 3.5-4 mm | 5 - 6 mm | 5 - 6 mm |


## Instructions
1. You'll need a short grub (headless) screw
1. Print in a tough, outdoor-friendly filament like PETG
   1. Use at least 2 perimeters. They're so small infill doesn't make much of a difference.
   1. Keep the STLs the way they load. They are turned so the layers run along the screw, because tightening it pulls the crimp apart in that direction. The `bean` isn't turned yet: stand it on the end opposite the cable hole.
   1. Add a brim for `ball`, `barrel` and `bean`. They're round, so they barely touch the bed.
1. Use a poker to bore out the cable hole to clear any stringing
1. Thread in the grub screw - keep it straight!
1. Place it on the end of a cleanly cut cable
1. Tighten down to a reasonable tension - *not too tight!*
1. Ride your bike!
1. Next time you need to remove the cables or make adjustments, just loosen up and repeat. 



## Source files
This project is created using FreeCAD -  a free and open source program. Design source files are available and accessible in this repository.

You can make adjustments to most parameters that drive the model, and so long as they're reasonable it should not break! This can be useful if your grub screws are a tight or loose fit, or if you'd like to create a larger size.

After exporting new STLs, run `python3 scripts/orient_for_print.py` to turn them into their print orientation. It needs numpy.

If you think your contribution would benefit others, feel free to open a pull request.

Suggestions or some troubles? Please open a new issue in this repository.

---
An open source product from the good people at [Les Original](https://www.lesoriginal.com)

Say thanks on Instagram [@lesoriginal](https://www.instagram.com/lesoriginal)
