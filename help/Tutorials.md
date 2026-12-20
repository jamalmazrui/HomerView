# Tutorials

## Contents

- [0 - Overview](#0-overview)
- [1 - User Interface](#1-user-interface)
- [2 - Install and Launch](#2-install-and-launch)
- [3 - Read an Article Properly](#3-read-an-article-properly)
- [4 - Decide Whether to Follow a Link](#4-decide-whether-to-follow-a-link)
- [5 - Find Things](#5-find-things)
- [6 - Select and Copy a Passage](#6-select-and-copy-a-passage)
- [7 - Gather Files from a Page](#7-gather-files-from-a-page)
- [8 - Check Accessibility](#8-check-accessibility)
- [9 - Conclusion](#9-conclusion)
- [1. Where to Go Next](#1-where-to-go-next)

<!-- walkthrough: written by makeTutorials.py, do not edit between the markers -->

## 0 - Overview

What HomerView is, two keys of the screen reader's own, and the table of contents.

**Before you start:** Nothing is needed; this walk is listened to.

### Step 1

HomerView opens its own copy of Microsoft Edge and talks to the browser directly, so it can answer what a screen reader cannot: the page as its scripts built it, what is at the other end of a link before you go, and files behind a sign-in fetched as a click would fetch them. It adds a command only where your screen reader cannot do the job, or cannot do it as well.

### Step 2

Two voices take these walks. I am the host; the other voice plays the screen reader. It is a simulation, so your own reader's words may differ a little.

### Step 3: Insert+Up Arrow

You know your screen reader's own keys already, and three of them are worth remembering whenever you feel lost or unsure. Insert plus Up Arrow says the line you are on again.

Screen reader:

- Seattle is a seaport city on the West Coast of the United States.

### Step 4: Insert+Tab

Insert plus Tab says what has the focus: its name, its role, and its value or state.

Screen reader:

- Seattle, Wikipedia, document

### Step 5: Insert+T

Insert plus T says the title of the window.

Screen reader:

- Seattle - Wikipedia - Microsoft Edge

### Step 6

On a laptop keyboard, Caps Lock usually stands in for Insert, though in some laptop layouts the line command moves to a letter, such as Caps Lock plus L. And if speech goes by before you catch it, your reader can replay it: Insert plus X in some readers, a speech history in others.

### Step 7

Now the table of contents. I say the number and the title; the reader says what the walk covers.

### Step 8

One, User Interface.

Screen reader:

- The HomerView window, the menu of every command, the hotkey summary, the rules its keys follow, and where help lives.

### Step 9

Two, Install and Launch.

Screen reader:

- The installer, the scripts it sets up for your screen reader, and the key that opens HomerView.

### Step 10

Three, Read an Article Properly.

Screen reader:

- Past the navigation in one key, the article alone in a tab, and the whole page read without moving.

### Step 11

Four, Decide Whether to Follow a Link.

Screen reader:

- What is at the other end of a link, before you go there.

### Step 12

Five, Find Things.

Screen reader:

- Searching backwards, searching by pattern, and gathering every match.

### Step 13

Six, Select and Copy a Passage.

Screen reader:

- A passage selected in two keys, copied, and passages gathered from across a page.

### Step 14

Seven, Gather Files from a Page.

Screen reader:

- Every document on a page fetched at once, with the browser's own sign-in.

### Step 15

Eight, Check Accessibility.

Screen reader:

- Two accessibility engines over a page, readable reports, and who to tell.

### Step 16

Nine, Conclusion.

Screen reader:

- What to carry away, the words HomerView uses, the help built in, and where to learn more.

### Step 17

Ten walks, each under five minutes, under an hour together: the overview, the user interface, seven tasks, and the conclusion. They are a course, not a reference: each one assumes those before it.

**Something to try:** Take walks one and two, then the task you need today.

## 1 - User Interface

HomerView's window and how it is reached, the menu of every command, the hotkey summary, the rule that it adds only what the screen reader cannot do, the patterns its keys follow, and where help lives.

**Before you start:** HomerView is installed.

### Step 1

HomerView is a browser window of its own, with your screen reader in charge of reading it. I name each part; the reader shows it.

### Step 2: Alt+Control+Shift+H

Alt plus Control plus Shift plus H opens the HomerView browser, or brings it back.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 3: Insert+T

Its own window, on a start page, in a separate browser profile, so your ordinary browsing is untouched. The same key later brings you back rather than opening another. Every other HomerView key works only while this window is in front. Insert plus T, the reader's own key, says the title.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 4: Alt+F10

Nothing is hidden behind a key you must already know. Alt plus F10 opens a list of every command, each with its key beside it.

Screen reader:

- Commands list box

Confirm the wording with a live run: buildTutorials -live.

### Step 5: Down Arrow

Down Arrow moves through them; a command's name, then its key.

Screen reader:

- Link Target, Alt plus L

Confirm the wording with a live run: buildTutorials -live.

### Step 6

Escape closes the list. On it, Hotkey Summary shows every command as a line you can press Enter on to run it. It has no key of its own, as in every Homer app; the Alternate Menu finds it by name.

Screen reader:

- Hotkey Summary

Confirm the wording with a live run: buildTutorials -live.

### Step 7: Escape

Escape. Now the rule behind HomerView: it adds a command only where your screen reader cannot do the job, or does it noticeably worse. So it has no list of headings or links: your reader has those. It searches backwards, and by pattern, because readers do not.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 8: Alt+L

The key patterns are the kit's. The letter is the first letter of a word: Alt plus L, L for Link. Shift reverses: Control plus F3 searches forward by pattern, Control plus Shift plus F3 backwards. F8 is selection: F8 starts it, Shift plus F8 completes it.

Screen reader:

- web page, Seattle - Wikipedia, about 12,000 words, 48 minutes

Confirm the wording with a live run: buildTutorials -live.

### Step 9: Shift+Q

A few keys depend on the screen reader, because each reserves different letters: Jump to Probable Main is Shift plus Q, or, with some screen readers, Shift plus J. The menu shows the right one for yours.

Screen reader:

- Main content, as the page declares it

### Step 10

Help is in four places. I say which; the reader says the key. Every command, by name.

Screen reader:

- Alt plus F10, the command list

### Step 11

Every key, with the version.

Screen reader:

- Alt plus Shift plus H, the hotkey summary

### Step 12

The guide and the hotkeys, as documents.

Screen reader:

- HomerView dot m d, and hotkeys dot m d

### Step 13: Alt+Control+Shift+H

A planned misstep: pressing a HomerView key in another program does nothing for HomerView; that program gets the key. Alt plus Control plus Shift plus H brings HomerView back first.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 14

What this walk taught. I name the command; the reader gives the key.

### Step 15

Every command, by name.

Screen reader:

- Alt plus F10

### Step 16

Every key, with the version.

Screen reader:

- Alt plus Shift plus H

**Something to try:** Open the menu of every command and find three commands you did not know.

## 2 - Install and Launch

The installer finds your screen reader and sets up its scripts; then the key that opens HomerView from anywhere.

**Before you start:** HomerView_setup.exe is downloaded from the HomerView page on GitHub.

### Step 1

One want: HomerView working with your screen reader, without a restart.

### Step 2: Enter

I open the downloaded setup program and allow it to make changes.

Screen reader:

- Setup - HomerView dialog
- Welcome to the HomerView Setup Wizard

Confirm the wording with a live run: buildTutorials -live.

### Step 3: Enter

Enter takes Next on each page; the defaults are right.

Screen reader:

- Select Destination Location

Confirm the wording with a live run: buildTutorials -live.

### Step 4: Tab

The last page offers the scripts for each screen reader it finds on this computer, marked, each saying Install, Update or Reinstall. For one reader it also compiles the scripts for every version installed and asks the reader to reload them, so no restart is normally needed.

Screen reader:

- Install Pandoc, converts documents, checked, 3 of 3

Confirm the wording with a live run: buildTutorials -live.

### Step 5: Space

A planned misstep: clearing that box. HomerView's keys would then do nothing. Space marks it back.

Screen reader:

- checked

Confirm the wording with a live run: buildTutorials -live.

### Step 6: Enter

Enter installs.

Screen reader:

- Finish button

Confirm the wording with a live run: buildTutorials -live.

### Step 7: Alt+Control+Shift+H

The key on HomerView's desktop icon opens it from anywhere, with any screen reader or none.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 8: Alt+F1

To confirm which build is loaded: Alt plus F1, About HomerView, gives the version and when it was installed.

Screen reader:

- HomerView, installed

Confirm the wording with a live run: buildTutorials -live.

### Step 9

If the opening key does nothing, another program has taken it; set a different one in the icon's properties. What this walk taught. I name the step; the reader gives the key.

### Step 10

Open HomerView.

Screen reader:

- Alt plus Control plus Shift plus H

### Step 11: Control+F1

The documentation is a key away from any page. Control plus F1 opens the user guide in the HomerView window; plain F1 stays Edge's own help.

Screen reader:

- HomerView User Guide

Confirm the wording with a live run: buildTutorials -live.

### Step 12: Alt+Shift+F1

Alt plus Shift plus F1 opens the quick start, the first ten minutes of HomerView, for anyone new to it.

Screen reader:

- HomerView Quick Start

Confirm the wording with a live run: buildTutorials -live.

### Step 13: Alt+F1

Control plus Shift plus F1 opens the history of changes, and Alt plus F1 says the version and where HomerView keeps its files.

Screen reader:

- About HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 14: Alt+F10

Hotkey Summary, on the Alternate Menu, lists every command with its key in a window of its own, the quickest way to learn the keys. Alt plus F10 lists it with every other command.

Screen reader:

- Alternate Menu

Confirm the wording with a live run: buildTutorials -live.

### Step 15: Alt+F10

Alt plus F10, the Alternate Menu, lists every command in one alphabetized list, for the moment a key will not come to mind.

Screen reader:

- Alternate Menu

Confirm the wording with a live run: buildTutorials -live.

### Step 16: Escape

Escape closes it without running anything.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 17

Control plus F11 checks for a newer HomerView and installs it, as F11 does in other Homer programs.

### Step 18

If something goes wrong, Alt plus Shift plus L copies the log to the clipboard as a file, ready to attach to an email.

### Step 19

HomerView keeps its own copy of the browser, so its settings and its sign ins never disturb your everyday Edge.

### Step 20: Alt+Shift+B

Alt plus Shift plus B, Choose Browser, picks which Chromium browser it drives, from those installed here.

Screen reader:

- Choose Browser dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 21: Escape

Escape leaves the choice as it was.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 22

Which build is loaded.

Screen reader:

- Alt plus Shift plus H

**Something to try:** Press Alt plus Shift plus H after installing and listen to the version line.

## 3 - Read an Article Properly

Past the navigation in one key, the article alone in a tab of its own, and the whole page read from the top without moving the cursor.

**Before you start:** HomerView is open on a news article with a lot of navigation around it.

### Step 1

One want: the article, not the menus, links and footers around it.

### Step 2: Alt+Control+Shift+H

Alt plus Control plus Shift plus H opens the HomerView browser, or brings it back.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 3: Shift+Q

Shift plus Q is Jump to Probable Main; where your screen reader keeps Q for itself, HomerView puts it on Shift plus J, and Hotkey Summary, Alt plus Shift plus H, shows which. On a page that declares its main region, I land there.

Screen reader:

- Main content, as the page declares it

### Step 4: Shift+Q

On a page that declares nothing, HomerView weighs every part -- how much text, how much of it links -- and moves to the winner.

Screen reader:

- Main content, by weighing the page

### Step 5: Shift+F9

Shift plus F9 is Extract Main Content: the article, its title, byline and links, saved and opened in a tab of its own, without the surrounding furniture.

Screen reader:

- Seattle, heading level 1

Confirm the wording with a live run: buildTutorials -live.

### Step 6: Alt+F8

Every HomerView command works on that tab, because it is a real page. Alt plus F8 is Read All: it reads the whole page from the top, and does not move the cursor.

Screen reader:

- Seattle. Seattle is a seaport city on the West Coast of the United States.

Confirm the wording with a live run: buildTutorials -live.

### Step 7

A planned misstep: the screen reader's own Say All starts where you are and leaves you further down. Read All starts at the top and leaves you where you were.

### Step 8: Control+Down Arrow

Inside the article, Control plus Down Arrow moves by paragraph and reads it, as it does in Word.

Screen reader:

- The study followed four hundred families for ten years.

Confirm the wording with a live run: buildTutorials -live.

### Step 9: Alt+Down Arrow

Alt plus Down Arrow moves by sentence, for a closer reading.

Screen reader:

- Most moved at least once.

Confirm the wording with a live run: buildTutorials -live.

### Step 10: Alt+Up Arrow

Alt plus Up Arrow goes back a sentence to hear it again.

Screen reader:

- The study followed four hundred families for ten years.

Confirm the wording with a live run: buildTutorials -live.

### Step 11: Z

Z moves to the next thing of the same kind as the one I am on: the next paragraph, the next list item, the next link.

Screen reader:

- The results surprised the authors.

Confirm the wording with a live run: buildTutorials -live.

### Step 12: Alt+Z

Alt plus Z moves to the next thing of a different kind, past a long run of links to the text after them.

Screen reader:

- heading level 2, Methods

Confirm the wording with a live run: buildTutorials -live.

### Step 13: Shift+F9

Shift plus F9 sets the readable part of the page apart, in a page of its own, without the menus and advertisements around it.

Screen reader:

- Extracted main content

Confirm the wording with a live run: buildTutorials -live.

### Step 14: Alt+Delete

Alt plus Delete says where I am: the line, the column and how far through the page.

Screen reader:

- Line 42, column 1, 38 percent

Confirm the wording with a live run: buildTutorials -live.

### Step 15: ScrollLock

Scroll Lock starts reading continuously, and stops it again, when I would rather listen than step.

Screen reader:

- Reading

Confirm the wording with a live run: buildTutorials -live.

### Step 16: Alt+M

Alt plus M says what the page claims about itself: its author, its publisher and its date.

Screen reader:

- Author: Lena Ortiz. Published 3 March 2026

Confirm the wording with a live run: buildTutorials -live.

### Step 17

What this walk taught. I name the command; the reader gives the key.

### Step 18

Jump past the navigation.

Screen reader:

- Shift plus Q

### Step 19

The article alone.

Screen reader:

- Shift plus F9

### Step 20

Read all, without moving.

Screen reader:

- Alt plus F8

**Something to try:** Open a long article, jump to its main content, and extract it.

## 4 - Decide Whether to Follow a Link

Alt plus L asks a link's server what is at the other end -- a page, a PDF, an archive -- how big, its title, about how long to read, any paywall, and where it really goes.

**Before you start:** HomerView is open on a page with links.

### Step 1

One want: to know what a link leads to before spending the time to follow it.

### Step 2: Alt+Control+Shift+H

Alt plus Control plus Shift plus H opens the HomerView browser, or brings it back.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 3: Alt+L

I move to a link. Alt plus L, L for Link, is Link Target.

Screen reader:

- web page, Pike Place Market - Wikipedia, about 4,000 words, 16 minutes

Confirm the wording with a live run: buildTutorials -live.

### Step 4

HomerView asked the link's server without fetching the whole thing: what kind of thing it is, how big, its title if it is a page, roughly how long to read, and whether there is a paywall.

### Step 5: Alt+L

I move to a shortened link and ask again.

Screen reader:

- bit dot l y slash 3xTq goes to w w w dot seattle dot gov slash parks, web page, Seattle Parks and Recreation

Confirm the wording with a live run: buildTutorials -live.

### Step 6

Shortened links are resolved and named, and a link that ends somewhere other than where it seemed to point says so.

### Step 7: Alt+L

A planned misstep: a link to a server that cannot be reached. HomerView still says its address, which was known before anything was asked.

Screen reader:

- archive dot example dot org slash old, could not be reached

Confirm the wording with a live run: buildTutorials -live.

### Step 8: Alt+U

Alt plus U says where the link at the cursor would go, its address, before I decide anything.

Screen reader:

- https colon slash slash example dot org slash report dot pdf

Confirm the wording with a live run: buildTutorials -live.

### Step 9

Link Target, Alt plus L, goes further: what kind of thing is there, how big it is, and whether it ends somewhere else.

### Step 10: Alt+L

For a document, it says the kind and the size, so a large download is no surprise.

Screen reader:

- PDF document, 4.2 megabytes

Confirm the wording with a live run: buildTutorials -live.

### Step 11: Alt+L

For a link that redirects, it says where it really lands, which is how a disguised link shows itself.

Screen reader:

- Redirects to a different site: example dot net

Confirm the wording with a live run: buildTutorials -live.

### Step 12: Alt+Shift+P

Alt plus Shift plus P copies every link address on the page to the clipboard, for checking a page's links all at once.

Screen reader:

- 24 links copied

Confirm the wording with a live run: buildTutorials -live.

### Step 13: Alt+Apostrophe

Alt plus Apostrophe says what is on the clipboard, to hear what was copied.

Screen reader:

- https colon slash slash example dot org

Confirm the wording with a live run: buildTutorials -live.

### Step 14: Alt+A

Alt plus A says this page's own address; pressed twice, it spells it; three times, it copies it.

Screen reader:

- https colon slash slash example dot org slash news

Confirm the wording with a live run: buildTutorials -live.

### Step 15

Deciding first saves a trip to a page that was never wanted, and a download that was never meant.

### Step 16: Alt+R

Alt plus R opens a recent page, for the moment a link already followed is wanted again.

Screen reader:

- Recent Pages dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 17

A link that opens a document rather than a page is common in government and university sites; asking first is how to know which it is.

### Step 18: Alt+Q

Alt plus Q looks something up with free services that need no account, such as a word in the link's text that is unfamiliar.

Screen reader:

- Query Web dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 19: Escape

Escape closes it, and the cursor is back on the link.

Screen reader:

- link, Annual report

Confirm the wording with a live run: buildTutorials -live.

### Step 20

What this walk taught. I name the command; the reader gives the key.

### Step 21

What is at the other end of a link.

Screen reader:

- Alt plus L

**Something to try:** Ask about three links before following any of them.

## 5 - Find Things

Searching backwards, which a screen reader's own find does not, searching by pattern, moving between matches, and gathering every match into one window.

**Before you start:** HomerView is open on a page with dates or prices on it.

### Step 1

One want: the years mentioned on a long page, and the place where one appears. Your reader's own Control plus F searches forward, and HomerView leaves it alone.

### Step 2: Alt+Control+Shift+H

Alt plus Control plus Shift plus H opens the HomerView browser, or brings it back.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 3: Control+Shift+F

Control plus Shift plus F searches backwards, which the screen reader's find cannot.

Screen reader:

- Find Backwards dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 4: Control+F3

Escape. Control plus F3 searches forward for a pattern: backslash d, open brace, four, close brace, for any four-digit year.

Screen reader:

- Find Pattern dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 5: Enter

I type the pattern and press Enter.

Screen reader:

- 1851, The first settlers arrived at Alki Point in 1851.

Confirm the wording with a live run: buildTutorials -live.

### Step 6: F3

F3 goes to the next match and Shift plus F3 to the one before, of whichever kind of find came last.

Screen reader:

- 1869, Seattle was incorporated as a town in 1869.

Confirm the wording with a live run: buildTutorials -live.

### Step 7: Control+Shift+E

Control plus Shift plus E, where your screen reader leaves that key free, answers the other question -- not where is the next one, but what are they all. It gathers every match into a window, each on a small page of its own.

Screen reader:

- Matches, 1851, page 1 of 24

Confirm the wording with a live run: buildTutorials -live.

### Step 8

A planned misstep: a pattern with a typing slip finds nothing, and HomerView says so rather than moving. Shift plus F3 after a backwards find goes forward: Shift reverses whichever came last.

### Step 9: Control+F

Control plus F, Forward Find, uses the screen reader's own find, so its dialog is the familiar one.

Screen reader:

- Find dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 10: F3

F3 finds the next match, and Shift plus F3 the one before, whichever kind of find was used last.

Screen reader:

- The second match

Confirm the wording with a live run: buildTutorials -live.

### Step 11: Alt+F3

Alt plus F3 finds the next place the text at the cursor appears, with no typing at all.

Screen reader:

- The word again, three paragraphs on

Confirm the wording with a live run: buildTutorials -live.

### Step 12

Control plus F3 finds by regular expression, which plain find cannot: any number, or any date.

### Step 13: Alt+Y

Alt plus Y says how many characters, words and lines the page holds, or the selection.

Screen reader:

- 8,412 characters, 1,390 words, 212 lines

Confirm the wording with a live run: buildTutorials -live.

### Step 14

Control plus Shift plus Y counts the matches of a regular expression, which answers questions such as how many prices are on this page.

### Step 15: Alt+Shift+Y

Alt plus Shift plus Y says how the page is built: how many headings, links and form fields.

Screen reader:

- 12 headings, 87 links, 3 forms

Confirm the wording with a live run: buildTutorials -live.

### Step 16: Control+G

Control plus G goes to a percentage of the page, the way EdSharp does: 50 is the middle.

Screen reader:

- Go to Percent dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 17: Escape

Escape, and Alt plus G repeats the last go, or moves a step further.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 18

What this walk taught. I name the command; the reader gives the key.

### Step 19

Search backwards.

Screen reader:

- Control plus Shift plus F

### Step 20

Search by pattern.

Screen reader:

- Control plus F3

### Step 21

Every match at once.

Screen reader:

- Control plus Shift plus E

**Something to try:** Gather every year on a page with Control plus Shift plus E and the pattern backslash d, open brace, 4, close brace.

## 6 - Select and Copy a Passage

A passage selected in two keys rather than a drag, copied, the line copied when nothing is selected, passages gathered with Copy Append, and the whole page copied without its furniture.

**Before you start:** HomerView is open on a long page.

### Step 1

One want: three passages from different parts of a page in one note, without a second window to paste into.

### Step 2: Alt+Control+Shift+H

Alt plus Control plus Shift plus H opens the HomerView browser, or brings it back.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 3: F8

I move to where the passage begins. F8 starts the selection.

Screen reader:

- Start Selection

Confirm the wording with a live run: buildTutorials -live.

### Step 4: Shift+F8

I move to where it ends, by arrow, by heading or by find. Shift plus F8 completes it.

Screen reader:

- Seattle is a seaport city on the West Coast of the United States. It is the seat of King County, Washington. selected

Confirm the wording with a live run: buildTutorials -live.

### Step 5: Control+C

Control plus C copies it. With nothing selected, Control plus C copies the line I am on, which the browser's own copy does not.

Screen reader:

- Copied

Confirm the wording with a live run: buildTutorials -live.

### Step 6: Alt+C

For the second passage, Alt plus C, Copy Append, adds it to what is already on the clipboard, with a blank line between.

Screen reader:

- Appended

Confirm the wording with a live run: buildTutorials -live.

### Step 7: Alt+C

A planned misstep: Control plus C for the third passage would replace the first two. Alt plus C again keeps all three.

Screen reader:

- Appended

Confirm the wording with a live run: buildTutorials -live.

### Step 8: Control+F8

Control plus F8 copies the whole page, without its navigation and footers.

Screen reader:

- Page copied, 11,850 words

Confirm the wording with a live run: buildTutorials -live.

### Step 9

Start, then complete a selection.

Screen reader:

- F8
- Shift plus F8

### Step 10: Control+Space

Control plus Space selects the chunk at the cursor, a run of characters with no spaces in it, such as a web address or a code.

Screen reader:

- selected

Confirm the wording with a live run: buildTutorials -live.

### Step 11: Shift+Space

Shift plus Space says what is selected, or spells it if pressed twice.

Screen reader:

- ABC-1234

Confirm the wording with a live run: buildTutorials -live.

### Step 12: Alt+Shift+F8

Alt plus Shift plus F8 returns to where the selection began, to check its start.

Screen reader:

- Start of selection

Confirm the wording with a live run: buildTutorials -live.

### Step 13: Control+Apostrophe

Control plus Apostrophe saves the clipboard to a text file, proposing a name, so a passage gathered over several pages can be kept.

Screen reader:

- Save Clipboard dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 14: Escape

Escape. Control plus Shift plus Apostrophe adds the clipboard to the end of a text file, rather than replacing it.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 15: Alt+Shift+Apostrophe

Alt plus Shift plus Apostrophe empties the clipboard, so an append starts afresh.

Screen reader:

- Clipboard cleared

Confirm the wording with a live run: buildTutorials -live.

### Step 16

Alt plus F8 reads the whole page aloud without moving the cursor, to hear a passage in context before copying it.

### Step 17

These are the keys EdSharp uses for the same work, so a passage moves from a page to a document with the same habits.

### Step 18: Control+C

Copy Line, Control plus C, copies the selection, or the current line when nothing is selected, so one line needs no selecting at all.

Screen reader:

- Copied

Confirm the wording with a live run: buildTutorials -live.

### Step 19: Alt+C

Alt plus C adds the selection, or the current line, to what is already on the clipboard, gathering lines from different places into one.

Screen reader:

- Appended

Confirm the wording with a live run: buildTutorials -live.

### Step 20: Control+F8

Control plus F8 copies the whole page's text in one press, for pasting into a document of your own.

Screen reader:

- All text copied

Confirm the wording with a live run: buildTutorials -live.

### Step 21

What this walk taught. I name the command; the reader gives the key.

### Step 22

Add to the clipboard.

Screen reader:

- Alt plus C

**Something to try:** Gather three passages from one page into one note with Alt plus C, and paste it into a document.

## 7 - Gather Files from a Page

Alt plus Shift plus W, Web Download, lists the documents on a page by kind, fetches the kinds you choose, or only the files whose names fit a pattern, with the browser's own sign-in, and names each as it arrives; a test fetch lists them first.

**Before you start:** HomerView is open on a page with documents on it, such as an agency's publications.

### Step 1

One want: every report on a publications page, without clicking each one.

### Step 2: Alt+Control+Shift+H

Alt plus Control plus Shift plus H opens the HomerView browser, or brings it back.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 3: Alt+Shift+W

Alt plus Shift plus W, W for Web, is Web Download. HomerView says what is there, by kind.

Screen reader:

- pdf: PDF document, 11. docx: Word document, 6. html: Web page, 1.

### Step 4: Enter

The sensible kinds are already filled in; page addresses are listed but not chosen, since they are many and rarely wanted. Enter fetches.

Screen reader:

- annual dash report dot p d f

Confirm the wording with a live run: buildTutorials -live.

### Step 5

Silence after a name means it arrived; only a failure says more. The request carries the browser's own sign-in, so a file behind a sign-in comes as it would to a click.

### Step 6

At the end, a message box gives the count, the folder, and anything that did not come.

Screen reader:

- 7 files downloaded to c colon backslash users backslash Pat backslash Downloads backslash seattle dot gov

Confirm the wording with a live run: buildTutorials -live.

### Step 7

They go to the page's own folder under Downloads, and names are unescaped first, so Annual percent 20 Report arrives as Annual Report. A planned misstep: running it again adds to the folder rather than replacing it.

### Step 8

Each file is saved into this page's folder, kept by HomerView for everything saved from the page.

### Step 9: Alt+Shift+F

Alt plus Shift plus F opens that folder in File Explorer, to see what was gathered.

Screen reader:

- Page folder

Confirm the wording with a live run: buildTutorials -live.

### Step 10: Alt+L

Before gathering, Alt plus L on one file's link says its kind and size, so a large download is no surprise.

Screen reader:

- PDF document, 1.8 megabytes

Confirm the wording with a live run: buildTutorials -live.

### Step 11: Control+S

Control plus S saves the page itself, in any of nine formats, beside the files gathered from it.

Screen reader:

- Save Page dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 12: Escape

Escape, for now.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 13: Control+O

Control plus O opens a Word file, a spreadsheet, a slide deck, a PDF or an ebook as a page, so everything here works on it too.

Screen reader:

- Open Document dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 14: Escape

Escape. A downloaded PDF can be opened that way, read with the same keys, and searched with the same finds.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 15

For many pages at once, urlFido, another Homer program, fetches the same way from a list; Web Download suits the page you are on.

### Step 16: Alt+Shift+W

Like urlFido, Web Download also takes a name pattern, to fetch only some of a kind. Alt plus Shift plus W again.

Screen reader:

- pdf: PDF document, 11. docx: Word document, 6. html: Web page, 1.

### Step 17: Alt+T

Alt plus T goes to Types to download. I type star report star dot p d f: only the PDFs whose names say report.

Nothing is listened for here: focus moves to the Types box and the typing follows at once. Confirm the wording with a live run: buildTutorials -live.

### Step 18: Alt+L

To try it first, Alt plus L checks List the files without downloading them, urlFido's test fetch.

Screen reader:

- List the files without downloading them (test fetch) check box, checked

### Step 19: Enter

Enter. A box names what would come, and nothing is fetched.

Screen reader:

- Test fetch
- 3 files would be downloaded:

The count depends on the page. Confirm with a live run: buildTutorials -live.

### Step 20: Escape

Escape closes it. Run again without the check, and Enter fetches just those three.

Nothing is listened for here: the dialog closes back to the page, and the next step goes on from there.

### Step 21: Shift+F4

Shift plus F4 says the names of the open tabs, and F4 lists them to switch between pages, when files come from several.

Screen reader:

- 2 tabs: Reports, Archive

Confirm the wording with a live run: buildTutorials -live.

### Step 22

Each page keeps a folder of its own, so files from different pages never mix.

### Step 23

What this walk taught. I name the command; the reader gives the key.

### Step 24

Every document on a page.

Screen reader:

- Alt plus Shift plus W

### Step 25

Only the files whose names fit, listed first.

Screen reader:

- A name pattern, and List the files without downloading them

**Something to try:** Gather every PDF from a publications page, then open its folder.

## 8 - Check Accessibility

Two accessibility engines over the page -- Deque's axe-core and IBM's Equal Access -- each writing a readable report, and Find Contacts for who to tell.

**Before you start:** HomerView is open on a page to check.

### Step 1

One want: what is wrong with a page's accessibility, and who to tell.

### Step 2: Alt+Control+Shift+H

Alt plus Control plus Shift plus H opens the HomerView browser, or brings it back.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 3: Alt+Shift+A

Alt plus Shift plus A, A for Accessibility, asks which engine should test the page. The first choice, Deque's axe-core, is the one I want, so Enter.

Screen reader:

- Test this page for accessibility dialog
- Which engine should test this page?
- Deque axe-core, with a report and how to reach the publisher

Confirm the wording with a live run: buildTutorials -live.

### Step 4: Enter

Enter runs it and opens a readable report.

Screen reader:

- Accessibility report for Seattle Parks and Recreation, heading level 1

Confirm the wording with a live run: buildTutorials -live.

### Step 5

It starts in plain words: how many problems, and that an automated tool finds only some of them, so a person still checks the rest. Then the worst first, each with its WCAG criterion named and its level.

### Step 6: Alt+Shift+A

Alt plus Shift plus A again, and this time Down Arrow to IBM's Equal Access, which folds Section 508 and EN 301 549 in with WCAG. The dialog remembers the last engine chosen.

Screen reader:

- Test this page for accessibility dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 7: Down Arrow

Down Arrow, then Enter.

Screen reader:

- IBM Equal Access, saving JSON, CSV, a spreadsheet and a web page

Confirm the wording with a live run: buildTutorials -live.

### Step 8: Enter

Enter.

Screen reader:

- Equal Access report for Seattle Parks and Recreation, heading level 1

Confirm the wording with a live run: buildTutorials -live.

### Step 9: Alt+Shift+C

Use both; they disagree usefully. Then Alt plus Shift plus C, Find Contacts, answers who to tell: it looks on this page, the home page, and where accessibility statements usually live.

Screen reader:

- 2 contacts: accessibility at seattle dot gov, on the accessibility statement; a feedback form, on the home page

Confirm the wording with a live run: buildTutorials -live.

### Step 10

A planned misstep: reading a report of no problems as a clean bill of health. An automated check finds only some problems; a person using the page finds the rest.

### Step 11: Alt+Shift+C

Alt plus Shift plus C, Find Contacts, finds who to tell: email addresses, the accessibility statement, and contact forms.

Screen reader:

- Contacts for this site

Confirm the wording with a live run: buildTutorials -live.

### Step 12: Alt+F10

Report Accessibility, from the Alternate Menu, tests the page and writes a report addressed to whoever publishes the site.

Screen reader:

- Alternate Menu

Confirm the wording with a live run: buildTutorials -live.

### Step 13: Enter

I type report, and Enter.

Screen reader:

- Report Accessibility

Confirm the wording with a live run: buildTutorials -live.

### Step 14

The report is a page of its own, plain and polite, ready to send to the contact just found.

### Step 15: Alt+Shift+Y

Alt plus Shift plus Y, before testing, says how the page is built, which often explains a result: no headings, or a form with unlabelled fields.

Screen reader:

- 0 headings, 112 links, 1 form

Confirm the wording with a live run: buildTutorials -live.

### Step 16

An automated test finds many problems but not all; the report says so, and lists what a person should still check.

### Step 17

For a whole site, urlCheck, another Homer program, checks a list of pages and drafts a conformance report.

### Step 18

Checking takes a minute, and a clear report makes a fix far more likely than a complaint.

### Step 19: Alt+Shift+D

Alt plus Shift plus D closes a browser dialog that blocks the page, such as a cookie banner, before testing.

Screen reader:

- Dialog dismissed

Confirm the wording with a live run: buildTutorials -live.

### Step 20: Alt+Shift+A

Alt plus Shift plus A again, after a site fixes its page, shows whether the fix worked.

Screen reader:

- Check Accessibility dialog

Confirm the wording with a live run: buildTutorials -live.

### Step 21: Escape

Escape, for now.

Screen reader:

- HomerView

Confirm the wording with a live run: buildTutorials -live.

### Step 22

What this walk taught. I name the command; the reader gives the key.

### Step 23

Check with axe-core, Equal Access or both.

Screen reader:

- Alt plus Shift plus A, then choose the engine

### Step 24

Who to tell.

Screen reader:

- Alt plus Shift plus C

**Something to try:** Check one page with both engines and compare what each found.

## 9 - Conclusion

The conclusion and summary of the walks; the words HomerView uses, in two voices; then more information: the help built in and where to learn more.

**Before you start:** Nothing is needed; this walk is listened to.

### Step 1

To finish: what to carry away, the words HomerView uses, and where to get help. First, the summary. HomerView does only what your screen reader cannot, so the two together cover a page: your reader for headings and links, HomerView for what lies behind them.

Screen reader:

- Alt plus L, Link Target

### Step 2

Every command is in one list, so nothing has to be remembered first.

Screen reader:

- Alt plus F10, the command list

### Step 3

And it works in its own window, so it never gets in your reader's way elsewhere.

Screen reader:

- Alt plus Control plus Shift plus H

### Step 4

Now the words, in alphabetical order. I say the term; the reader says what it means.

### Step 5

axe-core.

Screen reader:

- Deque's accessibility engine, run by Alt plus Shift plus A.

### Step 6

Copy Append.

Screen reader:

- Alt plus C: the selection, or the line, added to what is already on the clipboard.

### Step 7

Equal Access.

Screen reader:

- IBM's accessibility engine, chosen after Alt plus Shift plus A, with Section 508 and EN 301 549 folded in.

### Step 8

Extract Main Content.

Screen reader:

- Shift plus F9: the article alone, in a tab of its own.

### Step 9

Link Target.

Screen reader:

- Alt plus L: what is at the other end of a link, before you go.

### Step 10

pattern.

Screen reader:

- A regular expression: a description of text to find, such as any four digits.

### Step 11

Probable Main.

Screen reader:

- Where the page's content most likely begins, declared or weighed.

### Step 12

profile.

Screen reader:

- HomerView's own browser settings and sign-ins, kept apart from your ordinary browsing.

### Step 13

Read All.

Screen reader:

- Alt plus F8: the whole page from the top, without moving the cursor.

### Step 14

Web Download.

Screen reader:

- Alt plus Shift plus W: every document on a page, fetched with the browser's own sign-in.

### Step 15

Last, more information. Every command, by name, and every key with the version.

Screen reader:

- Alt plus F10
- Alt plus Shift plus H

### Step 16

HomerView dot m d is the guide, with its own tutorial and troubleshooting; hotkeys dot m d lists every key; and the HomerView page on GitHub, at github dot com slash JamalMazrui slash HomerView, has the newest version.

**Something to try:** Open a page you read often and use three HomerView commands on it.

<!-- walkthrough ends -->

## 1. Where to Go Next

Press F1 for the guide, and Alt+F10 for every command in one window, the
Hotkey Summary among them.
