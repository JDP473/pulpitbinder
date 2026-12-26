# Pulpit Binder

A sermon workspace for preachers: write the manuscript, bind it to the PowerPoint, preach from a unified view, and see the whole body of preaching on a dashboard.

Today it runs inside Claude as a published page on Jarred Pettijohn's account, which supplies the Claude analysis, sync across devices, file storage, and the Canva connection. The same file also runs for any preacher at sermon.freely.church, with accounts, sync, and Claude on each preacher's own Anthropic key (see [saas/README.md](saas/README.md)).

## What it does

The menu has two modes. **The binder** is every sermon at once: Sermons and the Overview. **A sermon** is the one that is open: Write, Study, Present, Materials, and Analysis. The menu shows only the sections of the mode it is in. Inside a sermon, its name at the top of the page is also the way to another sermon (or Ctrl+K), and "Binder" in the menu goes back out. In the binder, "Continue" goes back to the screen that was left. Settings, light or dark, importing, and who is signed in are under the account button, at the foot of the side column or the right of the top bar. The page opens on the screen and sermon it was last on.

On a wide screen (1100px and up) the layout is **the Desk**: a narrow rail of sections at the left, each an icon with its name; the open sermon in a bar across the top, with a box that finds another sermon (Ctrl+K); and a line along the foot that says whether the sermon is saved, how long it is, how many slides it has, and when it is for. Tablets and phones keep the top bar and the bottom bar.

- **Overview:** every sermon at once: frequency, length, Bible coverage by book and section, themes, doctrines, approach, tone, themes over time, and Claude's read across all of it.
- **Sermons:** every sermon laid out six ways, each its own tab on the page, with a search across them. It opens on the list:
  - **List:** every sermon as one row with its date, text, series, service, length, and slides. Filter by year, service, series, book, and what a sermon has (slides, a recording, Claude's reading, more than one time preached); sort by a heading. The arrow beside a sermon shows the rest (each time it was preached, its big idea, themes, and Scripture) with links to every part of the sermon and each of its materials. From 1280px wide, one sermon is shown in full beside the list: the open sermon to begin with, then whichever row is clicked, with buttons into each of its parts.
  - **By month:** a year of Sundays, one row a month and one column for each Sunday in it, showing what was preached at each service. Sermons on other days follow their month. Sundays still ahead can be planned from the grid. On a phone the months stack, newest first.
  - **By series:** each series or tag with its sermons in the order they were preached, and anything planned for it.
  - **By topic:** the themes, doctrines, approach, or tone Claude's analysis found, most preached first, with when each was last preached.
  - **By book:** sermons under the book of their primary text, in the Bible's order, then by chapter and verse.
  - **Planning:** the weeks ahead, service by service. Each service is open, planned, or already a sermon. Plan one with a title, text, series, and notes; keep ideas with no date and give them one later; lay out a whole series a week at a time (Claude can draft the weeks from what it should cover); move a plan whose date has passed. **Start writing** turns a plan into a sermon dated for its service, with the passage as a Scripture section and the planning note in the study notes. Claude's ideas from the Overview can be kept as ideas. The plan syncs with the account.
- **Write** (once called Build), in three sections:
  - **Details:** sermon details (date, time, place, service, text, tags), the slide deck (.pptx rendered to match PowerPoint, or a PDF export), and a recording link or file with an as-preached transcript.
  - **Series documents:** shown when a sermon has a series or tag; the other sermons that share it, readable in place, with a button to open one, and **Next sermon in the series**, which recommends the next text (the next passage in order, plus Claude's options) and creates the sermon with the series, text, title, and date filled in.
  - **Bindings:** which slide goes with which part of the text.
  - **Edit manuscript:** rich text manuscript with headings H1 to H4, highlights, pauses, slide cues, and Scripture sections (type a reference, press Tab, choose among favorite translations; with a Bible file chosen for Scripture Presenter, Tab takes the verses from it, with or without # in front of the reference). Every Scripture section you add makes its own passage slides, two verses a slide, as soon as its text loads or is pasted. A section and its slides stay together: write around it, move it, cut and paste it, or change its reference, and its slides go with it, in the order of the text; delete it and they go too (Undo brings them back). A slide you move away from its section yourself stays where you put it. Any slide can be edited or turned into another kind from the slide column, from Bindings, or (on a phone) by tapping its slide cue; a slide read from a PowerPoint can be remade as a slide made here. Slides sit in a column beside the text and stay in sync. Side panel (the dock), which you can drag wider, with Claude's suggestions, the deck (Slides, on a wide screen: every slide in order, to move, edit, or delete without leaving the text), an outline view (auto outline, add headings, and Write, which drafts a section's text with Claude from your prompt and places it under that heading), and the Text Study. From 1280px wide the outline has a column of its own at the left of the manuscript, always in view, instead of a tab. Highlight text or use a Scripture section to make new slides (quote, key verse, big idea, summary points, fill in the blank, question, Canva illustration, photo). **Generate slides**, beside Expand slides, has Claude read the sermon as it stands and propose a set of slides, each at the paragraph it belongs to; untick the ones you do not want and add the rest, and one Undo takes them all out.
- **Study:** compare translations, cross references, background and word study, how the text has been read, mind maps, notes. **Questions** are conversations: ask Claude now or save the question for later, then keep going with follow-ups or the quick prompts (Go deeper, Show me in Scripture, The other side, How would I preach it?). Highlight any phrase in the study, or use Tell me more on a key word or observation, to have Claude elaborate.
- **Post to the blog** (More menu): posts the sermon to the Ghost blog at blog.pettijohn.me, tagged Sermon plus its series tags. Post the manuscript as written (slide cues and pauses removed, Scripture sections as quotations) or a blog homily Claude reworks it into; publish or save as a draft, and posting again updates the same post. It goes through the Pulpit Live connector (`live/worker.js`), which keeps the Ghost Admin key as the Worker secret `GHOST_ADMIN_KEY`.
- **Present:** the manuscript scrolls and the matching slide follows along. Works on phones, with smaller slides so the text leads. From 1280px wide the sermon's headings are listed beside the text, the one being preached marked; a click goes to that part.
- **Materials:** slide themes (a library of 41 preset looks by kind, themes you save for other sermons, and controls for colors, background style or picture, border, lettering, layout, and finishing touches; Claude proposes colors, typefaces, a texture, and a Canva header picture from the sermon's text; previews on the sermon's own words; styles new slides, restyles made slides, adds title and Scripture slides, saves backgrounds), the bulletin notes page, a Scripture reading page (sermon name and the passage for whoever reads it), social invitations, and quote cards.
- **Analysis:** word count, timing, passages cited, recurring words, voice, as-preached comparison, share text and chapters, and Claude's substance analysis.

## Repository layout

| Path | What it is |
|---|---|
| `pulpit-binder.html` | The whole app: markup, styles, and script in one file. This is what gets published. |
| `docs/ARCHITECTURE.md` | How the file is organized, the data model, sync layout, and integrations. |
| `saas/` | sermon.freely.church: the server, public page, account pages, and the shim that runs this file outside Claude. |
| `docs/ROADMAP.md` | The path from the Claude-hosted version to a standalone product. |
| `tests/browser/` | Playwright scripts that load the page with mocked Claude, Canva, and Firecrawl. |
| `tests/usability/` | A step-at-a-time browser for usability walk-throughs by smaller Claude models. |
| `tests/node/` | jsdom checks for boot and sync, and the live view end to end (`live.js`). |
| `tests/fixtures/` | A generic 12-slide deck and placeholder images for tests. |

## Running the tests

```bash
cd tests/node && npm install && cd ../..
node tests/node/live.js       # live view: the relay, the viewer page, and the app together (no browser needed)
python3 tests/browser/livestuck.py   # the same in a real browser, with the relay run on this machine (after: pip install playwright, below)
pip install playwright        # uses an installed Chromium
python3 tests/browser/dash.py # dashboard with 26 seeded sermons
python3 tests/browser/sermons.py   # the Sermons tab: by month, series, topic, book, and as a list, Planning, and the plan syncing between machines
python3 tests/browser/pk.py   # slide picker, Canva mock, Scripture slides
python3 tests/browser/desk.py    # the wide-screen layout: the rail, the list with a sermon beside it, the outline column, the dock's Slides tab, Present's headings
python3 tests/browser/nav.py     # the menu's two modes, the sermon's name as the chooser, the account menu, opening where he left off
python3 tests/browser/shell.py   # sidebar, Settings page, AI and images
python3 tests/browser/reading.py   # Scripture reading page on Materials
python3 tests/browser/scfmt.py   # formatting Scripture and slides following it
python3 tests/browser/genslides.py   # Generate slides: what Claude proposes, what is left out, choosing, adding at the right paragraphs, one Undo
python3 tests/browser/presentbtns.py   # Present: Previous and Next large on every screen, Resend slide only while live
python3 tests/browser/pptxout.py   # saves the deck as .pptx (open tests/out/export.pptx to check it)
python3 tests/browser/pptxanim.py   # Save PowerPoint with animations: passage slides as pictures with Morph between them, and the Scripture Presenter's bar and run through the book (open tests/out/export-animated.pptx and export-presenter.pptx in PowerPoint to see the motion)
python3 tests/browser/canvahd.py   # full-size Canva pictures through the export flow
python3 tests/browser/scauto.py   # passage slides made when a Scripture section is added
python3 tests/browser/sclink.py   # a Scripture section and its slides stay together through writing, moving, cutting and pasting, a new reference, and Undo
python3 tests/browser/slideedit.py   # editing slides and changing their kind
python3 tests/browser/hosted.py   # sermon.freely.church: sign up, sync, Claude, sharing, account and admin pages
python3 tests/browser/hosted_pictures.py   # sermon.freely.church: picture keys in Account, painting a slide with them
python3 tests/browser/libmenu.py   # the open-sermon card and More menu at every width
python3 tests/browser/usability.py   # what the usability walk-throughs turned up, kept fixed
python3 tests/browser/syncsafe.py   # nothing is lost between the editor and the account
python3 tests/browser/versions.py   # versions, and two machines that never make a second sermon
```

`pk.py` and `sc.py` also need `tests/fixtures/samples.json` (Bible Gateway print-view markdown for ESV, LSB, and NKJV). It is not committed because the Bible text is copyrighted; capture it locally if you need those tests.

Screenshots go to `tests/out/`.

## Usability walk-throughs

`tests/usability/` holds a browser that a tester drives one step at a time from screenshots alone. Smaller Claude models play preachers who have never seen the app and report where they got lost; see [tests/usability/README.md](tests/usability/README.md).

## Your sermons are not in this repo

Manuscripts, slides, recordings, and analyses sync to the Claude account under the published page, or to the sermon.freely.church server for preachers there. This repository holds code only.
