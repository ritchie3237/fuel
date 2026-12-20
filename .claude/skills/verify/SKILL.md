---
name: verify
description: How to build/launch/drive this repo's static HTML apps for verification.
---

# Verifying this repo

This repo is a collection of self-contained static HTML pages (no build, no server).
Open them directly with `file://` URLs in the preinstalled Chromium via Playwright.

## Launch

```bash
cd <scratchpad> && npm install playwright   # browsers are preinstalled, no download
node -e "..." # executablePath: '/opt/pw-browsers/chromium-<rev>/chrome-linux64/chrome'
```

Note: the generic `/opt/pw-browsers/chromium` path is a marker file, not a directory —
use the versioned binary (`ls /opt/pw-browsers`; e.g. `chromium-1243/chrome-linux64/chrome`).

## Gotchas learned

- `ravensburger-shelf-planner.html` persists the working state in **IndexedDB** (DB
  `rvShelfPlanner`, store `kv` key `state`; saves are debounced — call `flushSave()` before
  reloading) and the named **project library** in store `projects`
  (`{id:{name,snap,savedAt,accessedAt}}`; in-memory `projectsCache`, read with `loadProjects()`).
  Legacy localStorage keys `rvShelfPlanner6`/`rvProjects6` are migrated on boot. Reset with
  `localStorage.clear(); indexedDB.deleteDatabase('rvShelfPlanner'); location.reload()`.
  Re-uploading opens `#dlgUpload` (buttons `upUpdate`/`upAdd`/`upReplace`/`upCancel`);
  "Update" merges by article number and keeps positions.
- Layout changes are non-destructive: `syncLayouts()` + `placeIntoFreeSpace()`; one front
  facing per product (`maxBlockFacings`: side 2, front 1). Drops that don't fit are refused
  with a toast; over-full levels get `.level.over`. Assert with `levelUsedCm(lvl, tpl)`.
- Mona-style test workbook (J =IMAGE web images, K/L Place-in-Cell `_localImage` pictures,
  scrambled rich-value chain, one solid colour per picture) is built by a Python script —
  identify which picture landed where by sampling a pixel of `q.img`/`q.imgSide`/`q.imgOpen`.
- Both tools carry user-editable reference tables persisted in localStorage: the planner's
  **Category→icon** map is `rvIconRules` (`[{category,kind}]`, consulted first by `themeKind`);
  the filler's **Image sources** table is `rvImgSources` (`[{label,prefix,template}]`, driving
  `urlForEan` — template tokens `{art5}` = EAN digits 8–12, `{ean}` = full barcode). Both have
  add/delete/reset/export-import. `ravensburger-tools-user-guide.html` is the end-user guide.
- `rv-front-image-filler.html` writes the Front column as `<f>_xlfn.IMAGE("url","alt")</f>` —
  the `_xlfn.` prefix is REQUIRED for post-2007 functions (without it Excel shows `=@IMAGE`/
  `#NAME?`). German Excel renders/evaluates it as `=BILD(…)`.
- Unplaced products render below the planogram as a red **draggable tray** (`.traycard`,
  dragstart payload `{tray: pid}`); `onDrop` places a dropped tray card on the level.
  No-dimension products get a default box (flagged `missingDims`) so they still place.
  Undo is an in-memory `undoStack` (`pushUndo()` before mutations); deleting a shelf
  renumbers the rest. HTML5 drag is flaky headless — test `onDrop` by dispatching a
  `DragEvent('drop')` with a `DataTransfer`, and drive undo via a real handler.
- Per-shelf blende (fascia) config lives in `shelfBlende` keyed by shelf id; icons are
  inline white SVGs by category (kids/toddler/metime/fan/games/explorers/flora), and the
  Special Offer category renders as a red gradient panel (all others blue). The blende
  editor has an explicit icon/category picker (7 categories per Nina's Übersicht PDF); an
  explicit `kind` in shelfBlende wins over the theme-name guess. Import splits products by
  sheet-tab name → matching theme; a single unmatched tab lands on the SOLE theme area when
  only one exists (Nina's "one Kids shelf" flow), else the active theme. Front/side/open map
  to labelled columns (front→J, side→K, open→L); Front never borrows the Side image when a
  Front column exists. NB: real Ravensburger files store the Front (J) photo as an Excel
  "image in cell" rich value (cell `vm=` → metadata.xml futureMetadata → rdrichvalue.xml →
  rdRichValueWebImage.xml blip → media), NOT a drawing anchor — the reader resolves that
  chain; Side (K) photos are ordinary floating drawings. Test file: scratchpad NZ2.xlsx.
- HTML5 drag-and-drop tests: use a viewport tall enough that the whole page fits
  (e.g. 1500×2100). If Playwright scrolls mid-drag, the dragstart hit-tests against
  the post-scroll element and grabs the wrong block — a harness artifact, not an app bug.
- Validate the app's .xlsx exports with `pip3 install openpyxl` + `load_workbook`,
  and `unzip -t` for zip integrity.

## Flows worth driving (shelf planner)

Demo auto-loads on first boot. Drive: held-aside dims form → block click editor →
drag between levels → Export Excel / Export PNG downloads → reload (persistence) →
CSV import with German headers/semicolons/mm units → junk-file error path →
Top100 CSV (stars + eye-level) → shrink level heights (unplaced list).
