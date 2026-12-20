---
title: "HomerView User Guide"
---

HomerView is a screen-reader companion for reading the web. It works with
**JAWS** and with **NVDA**, and the two are kept at parity on purpose: the same
commands, the same answers, on keys chosen to suit each screen reader's own
conventions. Where this guide gives two keys, the first is JAWS and the second
is NVDA.

Parity is a standing goal of the project rather than a description of how things
happen to stand. A feature is not finished when it works on one screen reader:
every command, every message and every page HomerView generates is built in an
equivalent form for both, and each follows that screen reader's own conventions
where they differ. So a report opens in a tab titled the same way on either, and
anything shown in a viewer names itself on its first line, because a virtual view
has no title bar to read.

## What HomerView is

HomerView launches and drives its own copy of Microsoft Edge through the Chrome
DevTools Protocol. That connection is the whole point. It lets HomerView ask the
browser questions that a screen reader, which sees only the rendered result,
cannot answer:

- the page as scripts have actually built it, including links that were not in
  the file the server sent
- the browser's own cookies and user agent, so a file behind a sign-in can be
  fetched exactly as a click would fetch it
- what a link's server says about the thing at the other end, before you go
  there

It uses a separate browser profile, so your ordinary browsing is untouched.

## What HomerView deliberately does not do

With JAWS, HomerView adds no command for listing headings, links or form
fields, or for moving to the main region: JAWS already does those well, and a
second way of doing them would be one more thing to remember for no gain. Where
HomerView does take a key JAWS knows, such as Control+F or F3, it runs JAWS's
own command underneath, so you never get less than JAWS gives on its own.

HomerView adds a command only where it can do something your screen reader
cannot, or can do it noticeably better. Reverse find exists because JAWS has no
key that opens its find set to search backward. Pattern find exists because neither screen reader can
search by regular expression. Copy All exists because selecting a whole page and
copying it takes the browser's selection, which drags in the navigation and the
footers.

## Getting started

### Starting HomerView

**Alt+Control+Shift+H** opens the HomerView browser window. Press it again later and
it takes you back. The key sits on the HomerView icon on your desktop. It is a
Windows key, not a screen reader key. So it works with JAWS, with NVDA, and
with neither.

Every other HomerView key works while that window is in front. Elsewhere the
key does nothing here. Your own program gets it instead

### The Alternate Menu

**Alt+F10** opens a list of every command, with JAWS and with NVDA alike, each with
its key beside it. This is the discovery surface: nothing in HomerView is hidden
behind a keystroke you must already know. Arrow to a command and press Enter.

It is the same Alternate Menu as in DbDo, EdSharp and FileDir, and it lists the
commands that work where you are now. **Control+F** filters the list to the commands
you type, **Control+J** jumps to the next match and **F3** repeats it. The buttons
**Menu order**, **Name order** and **Key order** rearrange it, and **Shift+F1** on a
command tells you more about it.

### Keys shared with the Homer Suite

HomerView uses the same keys as the other Homer Suite apps wherever the browser and
your screen reader leave them free. Its windows are the browser's tabs:

- **F4**, Current Windows, lists the tabs and moves to the one you choose
- **Shift+F4**, Say Windows Open, says their names
- **Control+Shift+F4**, Close All but Current Window, closes the others
- **Control+F4** closes a tab, and **Control+Tab** moves among them, as the browser does

Help is on the same keys too: **Alt+F1** About, **Alt+Shift+F1** ReadMe,
**Control+Shift+F1** History of Changes, **Control+F1** Key Describer Toggle, and
**Alt+F12** Play Tutorials. **Control+F12** copies the log. **Alt+Backslash** opens
the page's folder in File Explorer, and **Control+Shift+Backslash** opens it in FileDir.

### The Hotkey Summary

**Hotkey Summary**, on the Alternate Menu, shows every command in a window where each
key line is a link. Press Enter on a line to run that command. It has no key, as in
every Homer app. To confirm which build is loaded, press **Alt+F1**, About
HomerView, which gives the version and the installation time.

## Tutorial

The Quick Start in ReadMe.htm gets you moving in five minutes. This tutorial
goes further, and assumes you have HomerView running.

### Reading an article properly

Open a news article or a long blog post — somewhere with a lot of navigation
around the content.

Press **Shift+Q** / **Shift+J**, Jump to Probable Main. On a page that declares
its main region you land there and hear "Main content, as the page declares it".
On a page that declares nothing, HomerView weighs every part of the page — how
much text it holds, how much of that text is links — and moves you to the
winner, saying "Main content, by weighing the page". Either way you are past the
navigation in one keystroke.

Now press **Shift+F9**, Extract Main Content. HomerView runs Mozilla's
Readability over the page, saves it as `Main.htm` in the page's folder, and
opens it in a tab of its own: the article, its title and byline, and its links,
without the surrounding furniture. Every
other HomerView command works on that tab, because it is a real page in
HomerView's own browser.

If you would rather have the text than the tab, **Alt+F8** is Read All. It reads
the whole page from the top and does not move your cursor, which is the
difference between it and your screen reader's Say All: that one starts wherever
you are and leaves you further down.

### Deciding whether to follow a link

Put the cursor on any link and press **Alt+L**, Link Target.

HomerView asks the link's server about the thing at the other end without
fetching the whole of it, and tells you what it is: a web page, a PDF, a Zip
archive; how big; the title of the page if it is a page; roughly how many words
and how many minutes that is; whether there is a paywall; and, importantly,
whether the address ends up somewhere other than where it appeared to point.
Shortened links are resolved and named.

If the link cannot be reached at all, you still get its address, because that
was known before anything was asked.

### Finding things

In HomerView's browser, **Control+F** opens your screen reader's own find, which
searches the page as your screen reader shows it, rather than the browser's find
bar. With JAWS it is JAWS's own Find, the same as Control+JAWSKey+F, and it says
the line it lands on.

- **Control+Shift+F** opens the same find, set to search **backward**.
- **Control+F3** searches forward for a **regular expression**.
- **Control+Shift+F3** searches backward for one.
- **F3** and **Shift+F3** move to the next and previous match, of whichever kind
  of find you did last.

Try **Control+F3** with a pattern like `\d{4}` to jump between years on a page,
or `\$[\d,]+` to move between prices.

**Control+Shift+E**, Extract with Regex, answers the other
question: not "where is the next one" but "what are they all". It gathers every
match into a window, each separated by a form feed between blank lines, so they
read as a series of small pages rather than a run-on list.

### Selecting a passage

HomerView uses EdSharp's convention, which is a pair rather than a drag:

1. Move to where the passage begins and press **F8**, Start Selection.
2. Move to where it ends — by arrow, by heading, by find, however suits.
3. Press **Shift+F8**, Complete Selection.

Then **Control+C** copies it. With no selection, Control+C copies the line the
cursor is on, which is the case that comes up most often and which the browser's
own Control+C does nothing about.

**Alt+C**, Copy Append, adds the selection or the line to what is already on the
clipboard, with a blank line between. That is how you gather three passages from
different parts of a page into one note without a second window to paste into.

**Control+F8** copies the whole page.

### Gathering files from a page

Find a page with documents on it — an agency's publications page is ideal — and
press **Alt+Shift+W**, Web Download.

HomerView tells you what is there by kind: "pdf: PDF document, 11. docx: Word
document, 6. html: Web page, 1." and offers you the sensible ones already filled
in. Page addresses and script assets are listed but not chosen for you, since
they are numerous and rarely wanted; type `html` if you want them.

As with urlFido, a type can also be a name pattern: `*report*.pdf` takes only
the PDFs whose names say report, and `*.pdf` is the same as `pdf`. To try a
choice first, check **List the files without downloading them**, Alt+L: a box
lists the names that would come, and nothing is fetched. (With JAWS, type the
same patterns in the box Web Download shows.)

Then each file is named aloud as it is fetched, and silence after a name means
it arrived. Only a failure says anything more. At the end a message box gives
the count, the folder and anything that did not come.

The files go to the page's own folder under Downloads, beside anything else that
page has produced, and a second run adds to it rather than replacing it. Names
are unescaped first: a file arriving as `Annual%20Report.pdf` is saved as
`Annual Report.pdf`, since a screen reader reads every escape aloud.

The reason this works where a plain download would not is that the request
carries the browser's own cookies, user agent and referrer, plus the Sec-Fetch
headers a click produces. A file gated behind a sign-in comes to you as it would
to a click.

### Checking accessibility

**Alt+Shift+A** runs Deque's axe-core over the page and writes a readable
report to your Downloads folder as `Axe-<page title>.htm`, then opens it.

The report starts in plain language — how many problems, and the reminder that
an automated tool finds roughly thirty to forty per cent of accessibility
problems. Then the severity breakdown, the failure rate (impact-weighted faults
per thousand bytes of page, for comparing a page with itself over time), the
three most common problems, the recommended next steps, and then each problem
with its WCAG criterion **named** and its conformance level given, up to five
places each with the selector, the element and the engine's own explanation.

**Alt+Shift+E** runs IBM's Equal Access engine instead. Its unified ruleset
folds EN 301 549 and Section 508 in with WCAG, which is the superset several
procurement regimes actually ask about. It writes four files — `IBM.json`,
`IBM.csv`, `IBM.xlsx` and `IBM.htm` — into the same folder, and opens the HTML
report.

Use both. They disagree usefully.

### Finding who to tell

**Alt+Shift+C**, Find Contacts, answers the question that follows an
accessibility check: who do I tell?

It looks in three places — the page in front of you, the site's home page,
because a contact link lives in a footer an article may not carry, and the
handful of addresses an accessibility statement usually lives at. That last one
is why a statement is found at all, since most sites that have one never link to
it from an article.

You get the statement if there is one, email addresses, accessibility and
contact pages, and social media accounts. It is a command of its own rather than
a section of a report, because the question gets asked at other times.

### Finding out who and what a page is about

**Alt+N**, List Names, answers a question headings and links cannot: not how the
page is arranged or where it goes, but *who and what it is about*.

It reads the page's text with compromise, a rule-based English parser, and lists
the people, places, organizations, dates, amounts of money and percentages it
finds. The result is saved as `Names.htm` in the page's folder and opened.

On a long report this is the fastest way to see who is involved; on a page of
deadlines the list of dates is the thing you came for.

It guesses, and the report says so on its own first page. A rule-based tagger
will call a company a person now and then and will miss a name it has not seen.
Treat it as a starting point rather than an index.

### Opening a document that is not a web page

**Control+O** opens a file dialog — the classic Windows one, with a real folder
tree — and will open a Word document, a PDF, an ebook, a spreadsheet or a slide
deck by converting it to a web page first. After that every HomerView command
works on it: find, extract, select, copy, read all.

**Control+S** saves the page you are on, as a web page, as a complete archive
that keeps everything the page uses in one file, or as anything pandoc can write
— Word, OpenDocument, Markdown, EPUB — chosen simply by naming the file.

It no longer offers the markup, the image, the PDF or the accessibility tree.
Those are written automatically whenever you run an accessibility check, which
is when they are actually wanted.

Conversion needs pandoc or 2htm. HomerView looks for them where they usually
live and says plainly when neither is there.

### Finding who to tell

**Alt+Shift+C** / **Alt+Shift+C**, Find Contacts, answers the question that
follows an accessibility check.

It looks in three places: the page in front of you, the site's home page —
because a contact link lives in a footer an article may not carry — and the
handful of addresses an accessibility statement usually lives at. That last one
is why a statement gets found at all, since most sites that have one never link
to it from an article.

You get the statement if there is one, email addresses, accessibility and
contact pages, and social media accounts.

## Reference

### Where things go

One folder per page, under Downloads, named after the page. Everything that page
produces goes in it, each file named for what made it. The folder is kept
between runs and each tool replaces its own files, so a second accessibility
check does not disturb what you downloaded, and a download replaces the file of
the same name rather than piling up numbered copies.

Written when you ask for them:

- **`Main.htm`** — the readable article, from Extract Main Content
- **`Names.htm`** — the people, places and dates, from List Names
- **Downloaded files**, under their own names, from Web Download

Written by the axe check:

- **`Axe.htm`** — the readable report
- **`Axe.json`** — the engine's own findings, for doing something else with

Written by the IBM check:

- **`IBM.htm`**, **`IBM.json`**, **`IBM.csv`**, **`IBM.xlsx`** — the same
  findings as a report, as data, as a table, and as a workbook

Written automatically by either check. This is the page itself, kept as evidence
of what was tested:

- **`Page.htm`** — the markup *after script has run*, which is what the engine
  actually tested and is not what the server sent
- **`Page.png`** — the whole page as a sighted person sees it, for showing
  somebody what a finding refers to
- **`Page.pdf`** — the page as it would print, one file to attach to a complaint
- **`Tree.json`** — the accessibility tree: every node with its role, its name,
  and where a node was left out, **the reasons why**. Nothing else HomerView
  produces answers the question of why something on screen is absent from the
  reading order.

Those four used to be things you asked for one at a time from Save Page. That
was the wrong shape: nobody wants a screenshot of a page for its own sake, they
want it when a report says something is wrong. By the time you are reading the
report it is too late to go back and capture the page as it then was, so the
evidence is taken at the same moment as the finding.

And elsewhere:

- **%LOCALAPPDATA%\\HomerView\\logs** — the log, one file per installation,
  holding the installation and every session since.
- **%LOCALAPPDATA%\\HomerView\\EdgeProfile** — HomerView's browser profile.

#### What HomerView keeps, and what it clears

HomerView keeps a folder of its own under your local application data. Here is
everything in it and why.

**Kept:**

- **logs** — what each part of HomerView did. A log is worth nothing the day
  after it is deleted, so these are rolled when they grow rather than removed.
- **EdgeProfile** — the browser profile HomerView uses. It has to be separate:
  a Chromium browser will not open a control port on your everyday profile.
- **cache** — files HomerView fetched once and would only fetch again.
- **recent.txt** — your recent pages list.
- **Start.htm** — the page HomerView opens with.

**Cleared:**

- **temp** — documents HomerView converted for you to read. These go after
  **7 days**. Set `temporaryDays` in the settings file to change that.
- **The browser's caches** — these grow without limit. HomerView clears one
  when it passes 200 MB, and only while the browser is closed. Your bookmarks,
  settings and sign-ins are never touched.

The clearing happens when HomerView starts, not when it closes. A program that
tidies up as it closes only tidies up when it closed properly, and that is the
time there was nothing to tidy.

If a converted document is cleared, its entry in the recent pages list goes at
the same time, so the list never offers you a page that is no longer there.

### The log

Everything HomerView does is logged: every command, every answer, every failure,
in the order it happened.

- **Alt+Shift+L** / **Control+Shift+L** puts the log on the clipboard, ready
  to attach to a message.
- **Control+Shift+L** opens the same log to read.

### HomerView's own documents

- **Control+F1** — this guide
- **Alt+Shift+F1** — ReadMe, the quick start
- **Control+Shift+F1** — the history of changes, as in every Homer app
- **Hotkeys** — every command with its keys, from the menu
- **Alt+F1** — which build is loaded and where everything lives
- The developer guide and the announcement are on the Alternate Menu

### What needs HomerView's own browser

HomerView does two kinds of work, and it helps to know which is which.

Most of it works in **any Edge window**. The finds. The selection commands. The
Alternate Menu and the Hotkey Summary. Everything to do with the clipboard. The
settings. All of the documentation. None of that asks the page a question, so
none of it needs anything special.

The rest asks the page a question, or acts on it. That work goes through the
Chrome DevTools Protocol. The protocol only answers a browser that HomerView
started itself. Press **Alt+Control+Shift+H** to get one. The HomerView icon on
your desktop does the same thing.

Press one of those commands in an ordinary Edge window and HomerView says so in
one sentence, and names the key. It does not fail quietly.

**These work in any Edge window, in full:**

- About HomerView, Alternate Menu, Hot Key Help, Report Diagnostics
- Append Clipboard, Clear Clipboard, Copy Append, Save Clipboard, Say Clipboard,
  Copy Log
- Choose Browser, Edit Settings
- Complete Selection, Copy Line, Go to Start of Selection, Start Selection
- Developer Guide, History of Changes, Announcement, ReadMe,
  Session Log, User Guide
- Forward Find, Search Next, Reverse Find,
  Search Previous
- Launch HomerView, Link Target
- **Open Document.** The file is converted the same way whatever browser you
  use, so this is the same result and not a lesser one.

**These have a lesser route in any Edge window:**

These read the page from your screen reader's own view of it instead of from
the browser. That view can miss content in a frame, or added after the page
settled. Each one says which view it used, so you always know.

- Copy All, Read All
- Page Links to Clipboard
- Jump to Probable Main, which finds a main element but cannot guess

**These need HomerView's browser:**

- Check Accessibility with axe, Check with Equal Access
- Dismiss Dialog, Say Metadata
- Extract Main Content, Extract with Regex, Yield with Regex
- Find Contacts, List Names
- Forward Find at Cursor, Reverse Find at Cursor,
  Forward Find with Regex, Reverse Find with Regex
- Save Page, Page Folder, Web Download
- Recent Pages, Current Windows, Say Windows Open
- Elevate Version

### Hotkeys

This section is also available as a document of its own, Hotkeys.htm, and as the
Hotkey Summary on the Alternate Menu, where every key is a link you can press Enter
on. Each entry gives the NVDA key and the JAWS key.

#### Starting HomerView

- **Alternate Menu**
    - NVDA: Alt+F10
    - JAWS: Alt+F10
    - Present all commands in a single, alphabetized list. F10 opens a menu bar in Windows, and this is the menu HomerView has instead.
- **Hotkey Summary**
    - NVDA: no key, on the Alternate Menu
    - JAWS: no key, on the Alternate Menu
    - Display this list of command names, hot keys, and descriptions in a new window.
- **Launch HomerView**
    - Both: Alt+Control+Shift+H, the desktop shortcut
    - Opens the HomerView browser window, or takes you back to it. The key is on the desktop icon. It is a Windows key, not a screen reader key. So it works with JAWS, with NVDA, and with neither.

#### Changing how HomerView behaves

- **Choose Active Browsers**
    - NVDA: no key
    - JAWS: set activeBrowsers in the settings file, with Edit Settings
    - Mark the other browsers HomerView's keys should work in, besides the one it drives, so you can change browsers without setting anything up again. In a window HomerView did not open, a key does what the browser itself does.
- **Choose Browser**
    - NVDA: Alt+Shift+B
    - JAWS: Alt+Shift+B
    - Lists the browsers on this computer. Pick the one HomerView should use. Edge, Chrome, Brave and Vivaldi all work. B for Browser.
- **Edit Settings**
    - NVDA: Alt+Shift+E
    - JAWS: Alt+Shift+E
    - Opens the settings file in a text editor. Every HomerView preference is in it, and a note beside each one says what it does. S for Settings.

#### Reading the documentation

- **About HomerView**
    - NVDA: Alt+F1
    - JAWS: Alt+F1
    - Display version and release date, and where HomerView keeps its files.
- **Developer Guide**
    - NVDA: no key
    - JAWS: no key, on the Alternate Menu
    - Open the guide for developers.
- **History of Changes**
    - NVDA: Control+Shift+F1
    - JAWS: Control+Shift+F1
    - Display list of fixes and improvements.
- **Hotkeys**
    - NVDA: no key
    - JAWS: no key, on the Alternate Menu
    - Open the shipped list of every command, key and description. Hotkey Summary, on the Alternate Menu, builds the same list from the program itself; this opens the copy that came with it.
- **Copy Log**
    - NVDA: Control+F12, or Alt+Shift+L
    - JAWS: Control+F12
    - Copy the HomerView log to the clipboard as a file, so Control+V attaches it to an email rather than typing its name into one. Control+F12 is the key every Homer app uses for it; Alt+Shift+L, L for Log, still works.
- **Play Tutorials**
    - NVDA: Alt+F12
    - JAWS: Alt+F12
    - Play the spoken tutorials in the Homer Player, paused on the first walk, on the key every Homer app uses for them.
- **Announcement**
    - NVDA: no key
    - JAWS: no key, on the Alternate Menu
    - Open the announcement of this version.
- **ReadMe**
    - NVDA: Alt+Shift+F1
    - JAWS: Alt+Shift+F1
    - Open the first ten minutes of HomerView, for somebody new to it.
- **Session Log**
    - NVDA: Control+Shift+L
    - JAWS: Control+Shift+L
    - Open a copy of this session's log, for working out what went wrong.
- **Key Describer Toggle**
    - NVDA: Control+F1
    - JAWS: Control+F1
    - Turn key describing on or off: a key says its command instead of running it.
- **User Guide**
    - NVDA: no key
    - JAWS: no key, on the Alternate Menu
    - Open the HomerView guide.

#### Moving through a page

- **Go to Percent**
    - NVDA: Control+G
    - JAWS: left to JAWS's own command for this
    - Go to percentage point in document, as EdSharp does on the same key.
- **Go to Percent Again**
    - NVDA: Alt+G
    - JAWS: left to JAWS's own command for this
    - Repeat Go command, or move a step further with plus or minus.
- **Jump to Main**
    - NVDA: J, or Alt+NVDA+J
    - JAWS: **not yet on JAWS**
    - Jumps to the main content the page declares. J for Jump, and it is one of only three letters NVDA leaves free in a page.
- **Jump to Probable Main**
    - NVDA: Shift+J
    - JAWS: Shift+Q
    - Finds the main content of a page that declares none, by weighing every part of it, and says that it inferred rather than was told.
- **Next Different Kind**
    - NVDA: Alt+Z
    - JAWS: left to JAWS's own command for this
    - Moves to the next thing of a different kind, which JAWS does with D.
- **Next Paragraph**
    - NVDA: Control+DownArrow
    - JAWS: left to JAWS's own command for this
    - Moves to the next paragraph and reads it. Control with an arrow moves by paragraph in Word and in most editors.
- **Next Same Kind**
    - NVDA: Z
    - JAWS: left to JAWS's own command for this
    - Moves to the next thing of the same kind as the one you are on, whatever that is. Z because NVDA leaves it free, and JAWS does this with S.
- **Next Sentence**
    - NVDA: Alt+DownArrow
    - JAWS: left to JAWS's own command for this
    - Moves to the next sentence and reads it. Alt with an arrow moves by something larger than a line and smaller than a paragraph.
- **Previous Different Kind**
    - NVDA: Alt+Shift+Z
    - JAWS: left to JAWS's own command for this
    - Moves to the previous thing of a different kind.
- **Previous Paragraph**
    - NVDA: Control+UpArrow
    - JAWS: left to JAWS's own command for this
    - Moves to the previous paragraph and reads it.
- **Previous Same Kind**
    - NVDA: Shift+Z
    - JAWS: left to JAWS's own command for this
    - Moves to the previous thing of the same kind as the one you are on.
- **Previous Sentence**
    - NVDA: Alt+UpArrow
    - JAWS: left to JAWS's own command for this
    - Moves to the previous sentence and reads it.

#### Finding text

- **Extract with Regex**
    - NVDA: Control+Shift+E
    - JAWS: Control+Shift+E
    - Gathers every match of a pattern for reading, each separated by a form feed between blank lines.
- **Forward Find**
    - NVDA: Control+F
    - JAWS: left to JAWS's own command for this
    - Search forward for string, using NVDA's own find so the dialog and its behaviour are the ones you already know.
- **Search Next**
    - NVDA: F3
    - JAWS: F3
    - Search forward for next match, of whichever kind of find was used last.
- **Forward Find at Cursor**
    - NVDA: Alt+F3
    - JAWS: Alt+F3
    - Search forward for chunk or selected text, on the key EdSharp uses for it.
- **Forward Find with Regex**
    - NVDA: Control+F3
    - JAWS: Control+F3
    - Search forward for regular expression, which NVDA's own find cannot do.
- **Forward Find**
    - NVDA: Control+F
    - JAWS: Control+F
    - Search forward for a string. This searches what your screen reader shows
      you, not what the browser's own find bar searches. The two are not the
      same page: your screen reader builds its own view to make the page easier
      to read and move around, and that is the view you are in.
- **Reverse Find**
    - NVDA: Control+Shift+F
    - JAWS: Control+Shift+F
    - Search backward for string.
- **Search Previous**
    - NVDA: Shift+F3
    - JAWS: Shift+F3
    - Search backward for previous match.
- **Reverse Find at Cursor**
    - NVDA: Alt+Shift+F3
    - JAWS: Alt+Shift+F3
    - Search backward for chunk or selected text.
- **Reverse Find with Regex**
    - NVDA: Control+Shift+F3
    - JAWS: Control+Shift+F3
    - Search backward for regular expression.

#### Listing what is on the page

- **Explore Page**
    - NVDA: Alt+NVDA+E or Y
    - JAWS: **not yet on JAWS**
    - Describes how the page is laid out, including what a sighted person can see that your reading order never mentions. E for Explore. It gave up its bare Y: a single letter in browse mode reads as a navigation key, and this command does not move anywhere.
- **List Elements**
    - NVDA: Alt+NVDA+L
    - JAWS: left to JAWS's own command for this
    - Lists any kind of element, including kinds NVDA's own Elements List does not offer. L for List.
- **List Form Fields**
    - NVDA: NVDA+F5
    - JAWS: left to JAWS's own command for this
    - List the form fields on the page, on the key JAWS uses for its form field list.
- **List Headings**
    - NVDA: NVDA+F6
    - JAWS: left to JAWS's own command for this
    - List the headings on the page, on the key JAWS uses for its heading list.
- **List Links**
    - NVDA: NVDA+Shift+F7
    - JAWS: left to JAWS's own command for this
    - List the links on the page, beside the key JAWS uses for its link list.

#### Asking about the page

- **Link Target**
    - NVDA: Alt+L
    - JAWS: Alt+L
    - Ask what is actually at that link without going there: what kind of thing, how big, and whether it ends up where it claims. L for Link.
- **List Names**
    - NVDA: Alt+N
    - JAWS: Alt+N
    - Lists the people, places, organizations and dates a page mentions. A rule-based engine reads the text, so it guesses; the report says so.
- **Page Links to Clipboard**
    - NVDA: Alt+Shift+P
    - JAWS: Alt+Shift+P
    - Copy every link address on the page to the clipboard, as EdSharp copies a path on the same key.
- **Say Address**
    - NVDA: Alt+A
    - JAWS: no key, on the menu
    - Says the web address of this page. Twice spells it, three times copies it. A for Address.
- **Say Address Anywhere**
    - NVDA: Alt+NVDA+U
    - JAWS: **not yet on JAWS**
    - Says the web address from anywhere in the window, including the address bar.
- **Say Metadata**
    - NVDA: Alt+M
    - JAWS: Alt+M
    - Says what the page claims about itself: author, publisher, date and licence. M for Metadata.
- **Say Position**
    - NVDA: Alt+Delete, or Alt+NumPadDelete
    - JAWS: left to JAWS's own command for this
    - Says the line, column and percentage position of the cursor. Delete sits among the navigation keys, which is where a position question belongs.
- **Say url**
    - NVDA: Alt+U
    - JAWS: Alt+L, where Link Target says the address and describes the page it leads to
    - Say where the link at the cursor would go. U for url.
- **Say Yield**
    - NVDA: Alt+Y
    - JAWS: Alt+Y
    - Say number of characters, words, and lines in all or selected text.
- **Yield Structure**
    - NVDA: Alt+Shift+Y
    - JAWS: no key, on the menu
    - Says how the page is built: how many headings, links, forms and the rest.
- **Yield with Regex**
    - NVDA: Control+Shift+Y
    - JAWS: Control+Shift+Y
    - Count parts of text matching a regular expression, which answers how many rather than where.

#### Reading aloud

- **Read All**
    - NVDA: Alt+F8
    - JAWS: Alt+F8
    - Say all text, without moving the cursor.
- **Say Chunk**
    - NVDA: Shift+Backspace
    - JAWS: left to JAWS's own command for this
    - Say chunk at cursor, or spell if repeated.
- **Say Selected**
    - NVDA: Shift+Space
    - JAWS: left to JAWS's own command for this
    - Say selected text, or spell if repeated.
- **Toggle Reading**
    - NVDA: ScrollLock
    - JAWS: **not yet on JAWS**
    - Starts reading continuously, or stops if it is already reading. Scroll Lock because nothing else in Edge, NVDA or Windows wants it.

#### Selecting and the clipboard

- **Append Clipboard**
    - NVDA: Control+Shift+Apostrophe
    - JAWS: Control+Shift+Apostrophe
    - Adds the clipboard to the end of a text file rather than replacing it.
- **Clear Clipboard**
    - NVDA: Alt+Shift+Apostrophe
    - JAWS: Alt+Shift+Apostrophe
    - Empties the clipboard, so an append starts afresh.
- **Complete Selection**
    - NVDA: Shift+F8
    - JAWS: Shift+F8
    - Select text from starting point to cursor.
- **Copy All**
    - NVDA: Control+F8
    - JAWS: Control+F8
    - Copy all text to clipboard.
- **Copy Append**
    - NVDA: Alt+C
    - JAWS: Alt+C
    - Append selected text to clipboard, or append current line if no selection.
- **Copy Line**
    - NVDA: Control+C
    - JAWS: Control+C
    - Copy selected text to clipboard, or copy current line if no selection.
- **Go to Start of Selection**
    - NVDA: Alt+Shift+F8
    - JAWS: Alt+Shift+F8
    - Return to start position of selection.
- **Save Clipboard**
    - NVDA: Control+Apostrophe
    - JAWS: Control+Apostrophe
    - Saves the clipboard to a text file, proposing a name.
- **Say Clipboard**
    - NVDA: Alt+Apostrophe
    - JAWS: Alt+Apostrophe
    - Say clipboard text, or spell if repeated. The apostrophe is a quotation mark, and a clipboard holds a quotation.
- **Select Chunk**
    - NVDA: Control+Space
    - JAWS: left to JAWS's own command for this
    - Select contiguous sequence of non-blank characters at cursor, or select the next chunk if a selection already exists.
- **Start Selection**
    - NVDA: F8
    - JAWS: F8
    - Mark starting point of text to be selected, so Shift need not be held while you move.

#### Acting on the page

- **Check Accessibility**
    - NVDA: Alt+Shift+A
    - JAWS: Alt+Shift+A
    - Tests the page for accessibility problems, asking which engine to use, and offers to report what it finds to whoever publishes the site. A for Accessibility.
- **Check with Axe**
    - NVDA: no key
    - JAWS: Alt+Shift+A, as Check Accessibility with axe
    - Tests the page with Deque's axe-core engine. Offered by Check Accessibility.
- **Check with Equal Access**
    - NVDA: no key
    - JAWS: no key, on the menu
    - Tests the page with IBM's Equal Access engine. Offered by Check Accessibility.
- **Consult Copilot**
    - NVDA: Alt+NVDA+C
    - JAWS: no key, on the menu
    - Copies the page text and opens Edge's Copilot sidebar, ready for a question. C for Copilot.
- **Dismiss Dialog**
    - NVDA: Alt+Shift+D
    - JAWS: Alt+Shift+D
    - Closes a browser dialog that is blocking the window. D for Dismiss, and it works anywhere because a dialog is what has the focus.
- **Extract Main Content**
    - NVDA: Shift+F9
    - JAWS: Shift+F9
    - Extracts the readable part of the page into a page of its own that you can search, save or send. F9 is Edge's own reading view, and Shift+F9 is HomerView's, which works on pages Edge will not.
- **Find Contacts**
    - NVDA: Alt+Shift+C
    - JAWS: Alt+Shift+C
    - Finds who to tell about this site: email addresses, the accessibility statement, contact pages and social media.
- **Instruct Page**
    - NVDA: Alt+I
    - JAWS: **not yet on JAWS**
    - Carries out instructions written in ordinary words, such as click sign in. I for Instruct.
- **Open Document**
    - NVDA: Control+O
    - JAWS: Control+O
    - Opens a Word file, spreadsheet, slide deck, PDF or ebook, converting it to a page so every command here works on it. Control+O opens in every program; this one opens more.
- **Page Folder**
    - NVDA: Alt+Shift+F, or Alt+Backslash
    - JAWS: Alt+Shift+F
    - Opens the folder where HomerView keeps what you saved from this page, so
      you can look through it in File Explorer. It creates nothing: if you have
      not saved anything from this page yet, it says so. F for Folder, beside
      Alt+Shift+W, which fills the folder. Alt+Backslash opens a folder in
      File Explorer in every Homer app.
- **Open Saved Page in EdSharp**
    - NVDA: no key
    - JAWS: no key, on the menu
    - Opens a copy of this page that you saved or extracted earlier in EdSharp,
      to read or edit it as text: the extracted article, Main.htm, or a web
      page, Markdown or text copy Save Page wrote to Downloads under the page's
      name. Several copies are offered newest first. With none, it offers Save
      Page or Extract Main Content first. It never converts or overwrites
      anything.
- **Page Folder in FileDir**
    - NVDA: Control+Shift+Backslash
    - JAWS: Control+Shift+Backslash
    - Opens this page's folder in FileDir, to work with what you saved from it,
      as Page Folder opens it in File Explorer. It creates nothing.
- **Query Web**
    - NVDA: Alt+Q, or Alt+NVDA+Q
    - JAWS: **not yet on JAWS**
    - Looks something up using free services that need no account: a definition, a place, the weather, a book. Q for Query.
- **Report Accessibility**
    - NVDA: no key
    - JAWS: **not yet on JAWS**
    - Tests the page and writes a report addressed to whoever publishes the site. Reached by Check Accessibility once an engine is chosen.
- **Save Page**
    - NVDA: Control+S
    - JAWS: Control+S
    - Saves the page in any of nine formats. Control+S saves in every program; this one saves more ways.
- **Submit Form**
    - NVDA: Control+Enter
    - JAWS: no key, on the menu
    - Submits the form you are filling in, from any field in it, so you need not find the button.
- **Web Download**
    - NVDA: Alt+Shift+W
    - JAWS: Alt+Shift+W
    - Pick files to download from a web page, on the key EdSharp uses for it.

#### The window and its tabs

- **Close All but Current Window**
    - NVDA: Control+Shift+F4
    - JAWS: no key, on the menu
    - Closes every tab but the one you are reading. Control+F4 closes one tab, so Control+Shift+F4 closes the rest.
- **Current Windows**
    - NVDA: F4
    - JAWS: no key, on the Alternate Menu
    - Lists the HomerView tabs and switches to the one you choose. F4 is the Homer window list, and Edge has two other keys for what F4 does there.
- **Say Windows Open**
    - NVDA: Shift+F4
    - JAWS: Shift+F4
    - Says the names of the open tabs without moving the keyboard anywhere.

#### Now and then

- **Elevate Version**
    - NVDA: Control+F11, or Alt+NVDA+F11
    - JAWS: Control+F11
    - Checks whether a newer HomerView exists and installs it.
- **Recent Pages**
    - NVDA: Alt+R
    - JAWS: Alt+R
    - Open a page from the list of those recently used, on the key EdSharp uses for its recent files.
- **Report Connection**
    - NVDA: no key
    - JAWS: no key, on the menu
    - Says whether HomerView is connected to the browser, and how.
- **Self Test**
    - NVDA: no key
    - JAWS: **not yet on JAWS**
    - Checks that all three ways of reaching the browser are working.

## Troubleshooting

**A command says the browser is not running.** Press Alt+Control+Shift+H
to launch or reconnect.

**A key does nothing.** Open the Alternate Menu and run the command from there.
If it works from the menu, the key is being taken by something else. Report it
with the log attached.

**Edge shows a warning about an unsupported command-line flag.** It should not
any more; if it does, the log's launch line lists every flag passed.

**An accessibility check says the engine could not be loaded.** That means the
engine could not be downloaded; check the internet connection. It is cached
after the first successful run.

**Opening a Word file or PDF says it could not be converted.** Install pandoc or
2htm. HomerView finds them but does not ship them.

**Something took a long time and nothing came back.** Send the log. Every
command records how long its parts took.
