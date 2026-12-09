# Pipeline map source

This folder builds the project's pipeline map: one HTML page that shows the run step by step,
with what each step reads and writes. The page works offline and makes no outside request.
In the page, select a box to see its details, select a line to see what it connects, and use the
view buttons to follow one path through the run.

| File | What it is | Edit it? |
|---|---|---|
| `map.json` | This project's map: header, boxes, lines, outlines, views and details. | Yes. The only file with project content. |
| `map-format.md` | The format of `map.json`. | No |
| `renderer.html` | The page's design and behaviour, the same in every project. | Only for a design change |
| `fonts.css` | The three fonts, embedded in the page. | No |
| `FONT-LICENSES.txt` | The fonts' licence, the SIL Open Font License 1.1. | No |
| `build.py` | Checks `map.json` and writes the page. Python 3.10 or later, standard library only. | No |
| `check.py` | Optional checks in a real browser. | No |

## Rebuild the page

```
python build.py map.json OUTPUT.html
```

Paths can point anywhere. If `map.json` has a problem, the script lists every problem and
writes nothing.

## Check the page

```
python check.py OUTPUT.html --shots SHOTS_FOLDER
```

It needs Playwright for Python and an installed Microsoft Edge; add `--channel chrome` to use
Google Chrome instead. It opens every box, selects every line, tries every view, a link to a
box, the phone layout and the print layout, and fails on any error in the page. It saves
screenshots and a PDF in `SHOTS_FOLDER` for a visual review. Keep that folder out of version
control.

Without Playwright, open the page and check by hand:

1. Every box opens with its details, and Escape closes it.
2. Every line, when selected, outlines its two boxes.
3. Every view button fades what its path does not use, and shows a note.
4. Adding `#` and a box id to the address opens that box.
5. In a window narrower than 760 px, the map runs top to bottom with nothing cut off.
6. Print preview shows the map on A4 landscape pages.
7. The browser console shows no error.

Then look at the whole map for lines crossing boxes or labels, lines hidden behind boxes, and
outlines cutting through boxes.

## When the run changes

1. Edit `map.json` to match the code. `map-format.md` describes every field.
2. Set `checked` to today's date.
3. Rebuild the page and check it.
4. Commit `map.json` and the page together.
