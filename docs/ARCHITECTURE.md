# Architecture

Everything lives in `pulpit-binder.html`: CSS tokens and styles at the top, the markup for each tab, then one script wrapped in an IIFE. There is no build step.

## Views

| Tab | Section id | Render entry |
|---|---|---|
| Dashboard | `#view-dash` | `renderDash()` gathers every sermon, `drawDash()` draws |
| Sermons: By month, By series, By topic, By book, List, Planning | `#view-sermons` (`#sv-tabs`, `#sv-body`) | `renderSermons()` gathers the same rows, `drawSermons()` draws the chosen view (`svMonth`, `svSeries`, `svTopics`, `svBooks`, `svList`, `svPlan`) |
| Build: Details, Slides, Listen, Bindings | `#view-build` (`#build-details`, `#build-slides`, `#build-listen`, `#build-bind`) | `renderBindings()`, `renderSlidesTab()`, `renderListen()`, `renderMediaPanel()` |
| Build: Edit manuscript | `#view-edit` | `renderGutter()`, `renderSuggestions()`, `renderOutline()` |
| Present | `#view-present` | `renderPresent()` |
| Analysis | `#view-analysis` | `renderAnalysis()`, `renderAI()` |

`setView(v)` switches views and remembers the place in the URL hash. Build's sections use the `#subtabs` bar and `goBuild(sub)`; the editor is still its own view internally (`edit`), shown under the Build tab.

### The shell: the binder, and one sermon

`setView` also sets the mode, `body[data-mode]`: `binder` for `sermons` and `dash` (`BINDER_VIEWS`), `sermon` for every other view. `shellMode()` hides the `.tab` buttons that do not belong to the mode, and shows `#tab-binder` (a plain button, not a tab) inside a sermon. The open sermon `S` stays loaded on binder screens; it is only not shown.

- The header (`header.top`) holds the brand, `#btn-new-top` (binder only), the menu (`nav.tabs`, with the tab list in `.tabs-in`), and the account block `#acct`: the saved mark `#sync` and `#btn-acct`, whose menu `#acct-menu` holds Settings, light or dark, Import sermons, and Delete several. The hosted shim adds Account, Site admin, and Sign out to that menu.
- The open sermon is named in `#sermon-bar`, at the top of `#main`, in sermon mode only: `#sermon-card` (the title, which opens the sermon list), the time to preach, `#btn-sermon` with what belongs to this sermon (Versions, the blog, Delete), and the details row.
- `goBinder()` returns to `lastBinderView`. `continueSermon()` (the Continue buttons on Sermons and the Overview) returns to `lastSermonView`. `spOpen` enters a sermon when it is chosen from the binder and keeps the screen when another is chosen from inside one.
- `menuWire(btn, menu)` gives both menus their keyboard handling.
- `pb-last` in `localStorage` is `{ view, id }`: the last screen and the last open sermon on this device, written by `setView` and `openRec` (`rememberPlace`). At boot the remembered sermon is opened if it is still there; a hash in the address decides the screen, otherwise the remembered screen does, and a remembered sermon screen whose sermon is gone becomes the Sermons list. A first visit opens Write.
- `acctWho(user)` names the account when the page is told who is signed in: `claude.hosted` on the hosted site, or `user.me()` on Claude where the page has been granted profiles. Otherwise it reads "Your binder".
- Layout: the Desk from 1100px (below), a row across the top from 701 to 1099px, and on a phone a top bar with a bottom bar that holds two sections in the binder and six inside a sermon.

### The Desk (1100px and wider)

All of it is the last layer of the stylesheet ("The Desk") plus a few elements that are hidden everywhere else.

- The rail is `header.top` at `--app-nav: 76px`: the same `.tab` buttons, icon over name. `main` has no padding of its own; each `.view` carries its margins, and `#view-edit` has none so its panes run edge to edge.
- `#sermon-bar` is sticky at the top of every sermon screen. `#btn-cmd` in it opens the sermon chooser, as the title and Ctrl+K do.
- `#statusbar` is fixed along the foot in sermon mode (not in Present or Settings). `renderStatusBar()` fills it, called from `renderEditStats()` and when the deck changes; `setSync` copies the saved mark into `#stb-sync`.
- Writing is three panes in `.edit`. `deskLayout()` moves the one outline (`#side-ol`) into `#ol-col` from 1280px (`olMQ`, `body.ol-docked`) and back into the dock below that; `olOn()` is what `renderOutline` and its callers ask instead of `sideTab === "ol"`. The dock (`.sg-col`) gains a Slides tab (`#side-sl`, from 1100px): `placeSlides("side" | "view")` moves the one deck grid (`#slides-box`) between the dock and the Slides section of Write, the way `placeStudy` moves the study. The outline column and the dock are sticky and scroll on their own; the page itself still scrolls the manuscript, so everything that depends on the window's scroll is unchanged.
- Sermons opens on List (`svSub` starts as `"list"`). From 1280px (`svPeekMQ`) `svList` puts `#sl-peek` beside the table: `peekShow(r)` draws the chosen sermon with `svListMore(r)`; `svL.sel` remembers it.
- Present: `renderPresent` fills `#pv-ol` with the headings found in the sections and `updatePresent` marks the one being preached (`.on`, and `.done` before it). It shows from 1280px when there are two or more headings, and not in full screen.
- Test: `tests/browser/desk.py`.

## Sermon record

```
{ id, updatedAt, example,
  meta: { title, text, when, service, place, speaker, wpm, series },
  html,                 // the manuscript (rich text)
  transcript,           // plain text derived from html
  slides: [ ... ],      // rendered PowerPoint models, PDF pages, or made slides
  manual: { sec: slideIndex },   // pinned bindings
  ai,                   // Claude substance analysis
  suggestions, dismissed,
  media: { link, file, preached },
  syncedAt, syncedSig,  // the account's updatedAt this copy last matched, and its signature then
  base }                // the details, study and materials as they were then, for merging
```

Kept in IndexedDB (`pulpit-binder` / `sermons`) and synced to the account.

## What counts as a change

`sigOf(rec)` hashes a sermon in six units that belong together: `body` (manuscript, deck, pinned bindings), `meta`, `study`, `mat`, `media` and `ai`. Empty values and key order are ignored (`tidy`), so a default filled in on open is not a change.

- `commitSave` compares the signature with the one from the last save (`lastSig`). If it is the same, the record is written on the device but `updatedAt` stays and nothing is pushed. This is what keeps a sermon from changing when it is only opened, on this device or another.
- Showing a saved study passage again (`stStart(ref, true)`) and reading a recording's length do not save at all.

## Sync layout (Claude db capability)

- `data/users/<userId>/<sermonId>`: metadata, part counts, and `dash` (a compact summary used by the Dashboard).
- `data/users/<userId>/<sermonId>/parts/<name>.<k>`: chunks of 60,000 characters (`core`, `html`, `preached`, `pdf`, `s<i>` per slide).
- Large binaries go to the assets store and are referenced as `{asset: id}`.
- The sermon document records `hashes` of each part. A push compares against them and writes only parts that changed, so a new session or another device does not resend everything. Slides are sent only when `deckVer` or the slide count differs from the account's copy.
- Each uploaded file is remembered on the device by its SHA-256 (`kv` key `asset-<hash>`), so the same picture is never uploaded twice.
- Writes go a few at a time. A save waits 0.5 s after typing stops, then about 0.6 s more before pushing (at most 4 s during steady typing).
- Nothing is dropped on the way (`tests/browser/syncsafe.py`):
  - `flushPending()` writes every waiting timer (editor text, Markdown source, recording text, theme, the save itself, the push) before another sermon opens (`openRec`) and on `pagehide` or when the page is hidden.
  - A browser does not always finish an IndexedDB write begun as the page closes, so that flush also writes the sermon's text and details to `localStorage` (`pb-last-<id>`, `lastKeep`), which is finished at once. The copy is dropped when the real save lands. On the next visit `lastRestore()` runs before the library is read: a copy newer than the saved sermon is put back (and then goes up as any unsent change does), an older one is thrown away.
  - Sermons waiting to go up sit in `outbox`. A push that fails moves to `failing` and is retried with backoff (2 s doubling to 60 s; 10 min for a full store), and at once on `online` or when the page is shown again. A full store or a revoked grant gets its own status text. The pill reads "Synced" only when nothing is queued, sending, or failing.
  - Each record carries `syncedAt`, the account's `updatedAt` it last matched; `unsent(r)` is true when it changed since. A copy with unsent changes is never replaced by a pull (on start, on opening from the library, or from `watchCurrent`).
  - Before writing, `pushRecord` reads the account's record fresh; if that read fails, nothing is written and the push is retried. If another tab or device changed it since `syncedAt` (`tab` identifies the open page), `settle` compares the two copies unit by unit against the copy they both started from (`syncedSig`, and `base` for a key by key merge of the details, study and materials):
    - the same on both, or changed only in the account: this device takes the account's copy and sends nothing;
    - changed only here: it goes up as usual;
    - changed in different units: each unit comes from the side that changed it;
    - the same unit changed on both: this device's wording stays and the other copy is kept as a `conflict` version of the same sermon.
    No second sermon is ever made. A sermon being typed in is left alone and the push is tried again. Older copies without `syncedAt` are matched by time on the first snapshot; one without `syncedSig` that differs from the account keeps its wording and the account's copy becomes a version.
  - Leftover chunks are deleted only after the sermon's own document points past them. A picture that won't upload leaves the text to go up anyway; `picsPending` on the record and its account document sends the slides again on the next push.
  - Each write is retried once after a short pause on `unavailable` or `resource_exhausted`. Listeners that end are opened again.
  - `store.put` waits for IndexedDB to confirm and says so (`localTrouble`) when the browser refuses.
- `data/users/<userId>/<sermonId>/versions/<id>`: one version of the sermon (see below), with any overflow in `versions/<id>/parts/<k>`.
- `data/users/<userId>/_prefs`: settings (default translation, favorites).
- `data/users/<userId>/_dash`: the latest Claude read across all sermons.
- `data/users/<userId>/_plan`: the sermon plan (see Sermons and the plan).
- Ids starting with `_` are not sermons and are skipped in the library.

## Versions

A version is the sermon as it stood at one moment: details, manuscript, bindings, study, materials, the preached transcript, and the deck by the ids of pictures already uploaded. It is one document, the JSON gzipped and base64 encoded in `z` (a manuscript fits well inside one 60,000 character chunk), with `at`, `kind`, `label`, `device`, `deviceName`, `words`, `vsig`, and `hasDeck` or `deckFrom`. The deck is stored once and later versions borrow it (`deckFrom`) until it changes.

- The id is the time in base 36 plus a hash of the content (`vsig`: body, details without the live code, preached text, study notes). Two devices recording the same moment write the same document.
- A version is only made when what the sermon says has changed. Opening a sermon writes nothing (`tests/browser/versions.py`, case 1).
- Kinds:
  - `auto`: `verBefore`, called by `pushRecord` before it replaces the account's copy, keeps that copy when it is not already a version and either the last version is ten minutes behind it, or a new sitting began (another tab or device, or a ten minute pause) at least a minute after the last version. The sermon document remembers its newest version in `ver`, so this needs no extra read in the usual case.
  - `before`: the sermon just before an older version is restored.
  - `conflict`: the other device's copy, from `settle`.
  - `named`: "Save a version now", or a name given to any version.
- `verThin` keeps everything from the last day, one a day for thirty days, one a week after that, thirty unnamed at most. Named versions stay, a conflict stays thirty days, and a version another borrows its deck from stays.
- Without an account, the same rule runs in `commitSave` (`verLocalTick`) and versions are kept in `kv` as `ver-<sermon>-<id>`, text only. `verSendLocal` sends them up once the account is reachable.
- Deleting a sermon deletes its versions (`verDeleteAll`).
- The panel is `#ver-modal`, opened from the sermon menu: read, compare with now (`verDiffNodes`, paragraphs then words), name, restore, open as a new sermon, delete. The device's name for the list is kept in localStorage (`pb-device-name`).

## Manuscript building blocks

- Slide cue: `<div class="pb-slide" data-n data-k>`; `data-k` spans several slides.
- Pause: `<span class="pb-cue">PAUSE</span>`.
- Scripture section: `<div class="pb-scripture" data-ref data-ver data-texts='{"ESV":{"t":tokens,"s":"bg|claude|typed"}}'>`. Tokens: `{{16}}` verse number, `_italic_`, `\n` line, `\n\n` paragraph.

## Binding text to slides

`rebuild()` splits the manuscript into sections, treats cues and pins as fixed points, and aligns the rest with a dynamic-programming match on words between them. `buildSteps()` produces the Present sequence so every slide is shown, including slides with no matching text.

A change to the deck (`deckEdited`) updates the manuscript, its cues, and the slide column at once; the Details slide list and Bindings, out of sight while writing, redraw when the browser is idle (`deckViewsSoon`). Dialogs hand focus back with `preventScroll`, and adding a slide puts the caret at the paragraph it came from and keeps those words where they were on screen.

## Slides

- PowerPoint: parsed with JSZip into a model (boxes, images, lines, tables, placeholders inherited from layout and master, theme colors) and drawn as HTML.
- PDF export: rendered page images via pdf.js, for exact appearance.
- Reordering (Slides tab, `moveSlide(from, to)`): thumbnails in deck order, moved by mouse drag, a held-then-dragged finger, the arrow buttons, or Alt with an arrow key. Numbered slide cues and pins follow their slide; a cue spanning several slides grows to cover the run they now sit in; "next slide" cues stay relative. One undo step per move.
- Made slides: `made` is quote, scripture, keyverse, statement, points, point, blanks, question, title, infographic, bigref, define, contrast, outline, refs, blank, art, or photo, styled from `deckTheme()`.
- Generate slides (`gsPrompt`, `gsRow`, `gsAdd`, dialog `#gs-modal`): Claude gets the manuscript by numbered paragraph and the deck as it is, and returns slides with the paragraph each comes up at. `gsRow` builds each one through the picker's own `newDraft`, `takeAnswer`, and `draftSlides`, and drops what does not hold up: a quote that is not in the manuscript word for word, quoted words with no name or reference, a passage the sermon does not cite, a passage or key verse where there is no Scripture section, and anything the deck already says. No Bible text comes from Claude. The ticked ones go in with `putSlides`, under one undo step.
- Slide themes: a theme is colors, typefaces, a background style, and optional choices (`TH_OPTS` for the lists, `TH_NUMS` for the sliders); a theme that sets none of them looks as themes always have. `thLayers()` describes a background as layers, drawn as CSS by `themeBg()` and on a canvas by `thPaintBg()`, so the slide, the saved backgrounds, and the PowerPoint agree. `thApply()` puts a theme on a slide as classes and variables; `made()` in the PowerPoint writer reads the same choices. `PRESETS` is the library, and themes a person saves live in `settings.myThemes`. A new choice has to be added in all three places (stylesheet, `thApply`, `made`). Test: `node tests/browser/themeopts.js`.

## Integrations

- Claude (sample): substance analysis, suggestions, auto outline, slide drafts, proposed slides for a whole sermon, picture descriptions, Scripture fallback, dashboard read.
- Firecrawl: Bible Gateway print view for Scripture text, parsed by `parseBG()`.
- Canva: `generate-image`, polled with `get-generate-image-job`. Only a small preview (about 200 pixels wide) comes back inline, plus the picture's Canva media id.
- App shell: at 1100px and wider the header becomes a left sidebar (open sermon, sections in preparation order, Settings, light or dark); Present folds it to icons. The open sermon's name and details sit in a sermon bar at the top of the page. Tablets keep the top bar and phones the bottom bar. Settings is a page of its own (`#settings`, opened with `openSettings`, closed with `closeSettings` or by choosing any section).
- AI services: `AI_SERVICES` lists every provider with its kind and where it runs. `settings.aiTier` (fast, balanced, careful) adjusts the tier `askJson` sends; `settings.imgService` (canva, claude-draw, none) decides who paints Illustration slides and theme header pictures. Claude drawing asks for an SVG (`DRAW_ASK`), cleans it with `cleanSvg`, and turns it into a PNG for header pictures.
- Scripture formatting: bold, italic, underline, and four highlight colors are applied from a floating toolbar (`#sc-fmt`) over a selection in a Scripture section. They are stored in the section's text as invisible private-use marks (U+E001 to U+E014) around runs of words, never across a verse number or line break (`scPieces`, `scFromPieces`); `scPlainText` strips them. A slide made from a section keeps `sc: {id, a, z}` (section id and first and last verse) and `syncScSlides` rewrites its text whenever the section changes; older slides link themselves by matching their words the first time their section is touched.
- PowerPoint export (`deckPptx`, "Save slides as PowerPoint" on Materials, in the "Slides as PowerPoint" panel): writes the .pptx by hand with JSZip (blank layout, plain theme, notes master). Made slides are the theme background as a picture plus one editable text box; slides read from a .pptx are rebuilt from the parsed model; PDF pages go in as pictures. Notes hold the slide's own notes, then the manuscript paragraphs that bring it up, so Presenter View shows the manuscript. Saved through `downloads` (pptx is on its allowlist). Checked with python-pptx, not yet opened in PowerPoint itself.
- Sermon PDF (`sermonPdf`, "Save sermon PDF with slides beside" in Details): the manuscript on letter pages with each slide small in a right-hand column beside the section that brings it up (the same slides Present marks with SLIDE cues). Pages are laid out as HTML off screen (`.pdfp`, always light), sections that run past a page are cut between words by `pdfCut` (a verse number stays with its verse; a section's slides stay with its first part), then each page is drawn with html2canvas and written as a picture page by `jpegPdf`.
- Copy a slide (`copySlidePic`): clicking a slide picture in Bindings or in the editor's slide popup (or its "Copy picture" button) draws the slide at 1920 pixels wide with `slideCanvas` and writes a PNG to the clipboard, ready to paste into PowerPoint. Where the clipboard refuses pictures, the PNG is saved through `downloads` instead. Present is left alone, since clicking there moves through the sermon.
- Full-size pictures: the page can't download from Canva, so it places the media on the one 1920 x 1080 page of a design in the viewer's Canva titled "Pulpit Binder full-size pictures" (`read-design` with a transaction, `edit-design` `update_fill` on the page background, then commit) and exports that page with `export-design` as a PNG. The export link is signed and expires within about a day; the viewer opens it, saves the file, and chooses it to swap in. The design is found with `search-designs` (its id cached in `localStorage` as `pb-canva-holder`) or made once with `create-design` and `get-create-design-async-job`. Exports run one at a time because they share that page. Slides and themes keep `media`, `hdUrl`, and `canva`; a saved slide's popup exports again once the link has expired.

## Listen

The manuscript read aloud through the browser's own voices (`speechSynthesis`; the page can't reach a voice service). `listenChunks()` splits it by heading (or by paragraph when there are none); choosing a point takes its sub-points with it. `listenBuild()` makes one queue item per sentence or silence, each with a rate, pitch, volume, and the pause after it: questions lift, bold or highlighted sentences slow and land, a short line after a long one gets a beat, repeated openings build, Scripture is slower with its reference read as words ("Psalm 119, verses 105 through 106"), headings are announced, PAUSE cues are 1.4 s of silence, and the last paragraph softens. Delivery: Preaching, Teaching, or Plain scales those changes. "Direct the delivery with Claude" asks for a tone and pause per line (`LS_TONES`), cached like every `askJson` answer. Pause cancels and resumes at the same sentence; a watchdog moves on if a browser drops a sentence's end. The read-along box marks the sentence being read and scrolls itself, never the page.

## Dashboard

`dashSummary(rec)` reduces a sermon to word count, references, reading grade, voice counts, and the key analysis fields. Summaries are cached, saved with each sermon's sync metadata, and pulled from `core` and `html` parts for older sermons that lack one.

## Sermons and the plan

The Sermons tab draws the Dashboard's rows (`dashRows`, from `gatherDash`) six ways; `svSub` is the view showing, remembered in `localStorage` (`pb-sermons-sub`). A sermon presented more than once sits on each day it was preached (`svByDay`). Days are named by their local date (`svKey`). `drawSermons` skips a redraw that would show the same thing, so a sync arriving does not take the focus or close a group.

- By month (`svMonth`): one row a month, one column for each Sunday. From 900px down the months stack, newest first for this year and earlier, and a month with nothing in it folds to its heading.
- By series, By topic, By book: groups are `<details>` (`svGroup`); which are open is kept in `svOpenState` for the visit. A sermon's book comes from its primary text (`svBookOf`).
- List (`svList`): one table row a sermon. The filters and the sort are in `svL` and last for the visit; the choices in each filter come from the whole binder. Year and service are matched against the same time a sermon was preached, and the row shows that time's date. A row's details (`svListMore`) are built when its arrow is first pressed. `svOpen(id, where, at)` opens a sermon at one part (`details`, `edit`, `slides`, `listen`, or a section) and, for Materials, at one panel. From 900px down the table becomes cards and the headings are kept for screen readers only, so sorting is also a menu. A hundred rows are drawn at a time.
- Planning (`svPlan`): the weeks ahead for the services that have a day of the week in Settings. Sunday services are shown until the preacher chooses otherwise (`pb-plan-svcs` in `localStorage`). A place is filled by a sermon dated that day for that service, else by a plan entry, else it is open.

The plan is `plan`, a map of entries `{ id, u, date, service, title, text, series, note }`; an entry with no date is an idea. It is kept in `localStorage` (`pb-plan`) and as one document in the account, `_plan` (`{ items, updatedAt }`).

- Each entry carries `u`, the time it last changed. `applyPlan` merges the account's copy entry by entry, the newer `u` winning, and sends the result back when this device was ahead. A removed entry stays as `{ id, u, x: 1 }` for 60 days so the removal reaches every device.
- `planPush` writes the whole document, so it never runs before the account's copy has been read once (`planCloudSeen`). A plan made before the account was reachable is merged in on the first snapshot.
- `planStart` turns an entry into a sermon (`blank()` with the title, text, series, service, and the date at that service's time, the passage as a Scripture section, the note in the study notes) and removes the entry, so a service is never both planned and written.
- "Lay out a series" (`#ps-modal`) makes one entry a week on a service, passing over weeks already filled (`psDates`). Claude drafts the lines from the series name and what it covers (`askJson`, id `plan-series`); each aim becomes that entry's note.
- Checked by `tests/browser/sermons.py`, including two machines and a third that planned before it reached the account.
