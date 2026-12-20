"""Every HomerView command: its name, its key, and what it does.

One table, and everything else reads from it. The gesture bindings, the
Alternate Menu, the hotkey summary and the published documentation all come
from here, so none of them can disagree with another or drift from the code.

## How a command is named

Two words at least, in title case, verb first where there is a verb. Say
Address, Find Pattern, Fetch Files. One word is not a name; it is a label, and
a list of labels cannot be searched by the thing you half remember.

## How a key is chosen

The first letter of the first word, where that letter is free. Failing that,
the first letter of the second word. A letter from the middle of a word is not
used, because nobody remembers it: the single exception is X for extract and
export, which is a convention older than any of this.

Beyond that, in order:

  - A key NVDA uses on either the desktop or the laptop layout is never taken.
  - Alt+Control with a letter, and Alt+Control+Shift with a letter, are never
    taken either. Those belong to Windows desktop and start menu shortcuts,
    which a user may have set for themselves, and a program that overrides one
    is taking something that was not its to take. Alt+Control with a function
    key is not in that convention and is used.
  - A JAWS default is used where it is free, because a blind Windows user has
    had those in their fingers for years. The element lists are here for that
    reason: NVDA+F5, NVDA+F6 and NVDA+Shift+F7 are where JAWS puts them.
  - Failing that, an EdSharp binding, since these are the same hands. Where the
    command is the same as EdSharp's, EdSharp's own sentence describes it, so
    the two programs read alike: Find at Cursor on Alt+F3, Web Download on
    Alt+Shift+W, Recent Files on Alt+R, and the whole accent family.
  - A key Edge uses may be taken when HomerView does everything Edge did with
    it and more, which is why Control+O and Control+S are here. Where it does
    not supersede, the key is left alone: plain F1 opens Edge's own help and
    stays Edge's, so HomerView's documentation uses F1 with a modifier instead.
  - Where Edge has two keys for one thing, one of them may be taken. F4 selects
    the address bar, and so do Control+L and Alt+D, so F4 is available.
  - Where a key resembles one that already exists, the resemblance is the
    mnemonic. F9 is Edge's reading view, so Shift+F9 makes HomerView's own.
  - Fewer modifiers is better, because it is easier to press.
  - An Office convention is worth adopting: F1 for documentation, F3 for
    finding again, F8 for selecting.
  - Several rarely used commands that answer one question belong on one key
    with a picker, not on several keys. Checking a page for accessibility is
    one command that asks which engine, not two commands.

## What a description says

Worded as the rest of the Homer Suite words them, so a person hears one voice
in DbDo, EdSharp, FileDir and HomerView: it begins with the verb, as an
instruction ("Say the web address of this page."), never "Says ...", and ends
with a full stop. Where the key is not obvious, a second short sentence says why
that key, because the reader who has to look a command up should come away able
to remember it. (Until 17 November 2026 a third of these began "Says", "Moves",
"Lists"; the suite audit made them alike.)

## The shape of the key tells you where it works

A single letter or a plain modifier works inside a HomerView page, where
nothing else is listening. Alt+NVDA works anywhere, because NVDA takes those
before any program sees them. A command with both has the short key for the
page and the long one for everywhere else.
"""

# Each entry: script name, then the command's name, its keys, and what it does.
# An empty key list means the command is reachable from the Alternate Menu only,
# which is right for anything used once in a while.
lCommands = [
    # --- Getting started, and finding your way about ---------------------
    ("launchHomerView", "Launch HomerView", ["kb:alt+control+shift+h"],
     "Start HomerView, or switch to it, from its desktop shortcut."),
    ("alternateMenu", "Alternate Menu", ["kb:alt+f10"],
     "Pick any command from one list, in menu, name or key order."),
    # HOTKEY SUMMARY HAS NO KEY (24 November 2026), as in DbDo, EdSharp and FileDir: Alt+Shift+H is not a general key in
    # the Homer Suite, since a dialog's Help button takes it (Jamal's ruling of 23 November). Alt+F10, the Alternate
    # Menu, finds it by name, and lists every key in its key order.
    ("hotkeySummary", "Hotkey Summary", [],
     "List every command with its key and description."),

    # --- The documentation, all on F1, as Windows programs have always done
    # CONTROL+F1 IS THE KEY DESCRIBER, AS IN EVERY HOMER APP (10 November 2026, Jamal's ruling): it turns the screen
    # reader's own key describing on or off -- NVDA's input help, JAWS's keyboard help. Plain F1 stays Edge's, so the
    # guide has no key: it is an item of the menu, like the other documents.
    ("keyDescriber", "Key Describer Toggle", ["kb:control+f1"],
     "Turn key describing on or off: a key says its command instead of running it."),
    ("showHelp", "User Guide", [],
     "Open the HomerView guide."),
    ("openQuickStart", "ReadMe", ["kb:alt+shift+f1"],
     "Open the quick start."),
    ("showHistory", "History of Changes", ["kb:control+shift+f1"],
     "Open the history of HomerView's changes, newest first."),
    ("showAbout", "About HomerView", ["kb:alt+f1"],
     "Display version and release date, and where HomerView keeps its files."),
    ("openDeveloperNotes", "Developer Guide", [],
     "Open the guide for developers."),
    ("openHotkeyDocument", "Hotkeys", [],
     "Open the list of every command and key."),
    ("openAnnouncement", "Announcement", [],
     "Open the announcement of this version."),
    ("playTutorials", "Play Tutorials", ["kb:alt+f12"],
     "Play the spoken tutorials."),
    ("logToClipboard", "Copy Log", ["kb:control+f12", "kb:alt+shift+l"],
     "Copy the session log to the clipboard as a file."),
    ("openLog", "Session Log", ["kb:control+shift+l"],
     "Open a copy of this session's log, for working out what went wrong."),

    # --- Changing how HomerView behaves ----------------------------------
    ("chooseBrowser", "Choose Browser", ["kb:alt+shift+b"],
     "Choose which Chromium browser HomerView drives, from the ones installed "
     "here. B for Browser, and Alt+Shift with a letter is where the settings "
     "commands live because they are used once and then not again for months."),
    ("openSettings", "Edit Settings", ["kb:alt+shift+e"],
     "Edit HomerView's settings file."),
    # In the table since 17 November 2026: it had been on the Alternate Menu only, so the Hotkeys document and the
    # suite manifest did not know it.
    ("chooseActiveBrowsers", "Choose Active Browsers", [],
     "Choose which other installed browsers HomerView's keys work in, besides the one it drives."),

    # --- Moving through a page -------------------------------------------
    ("moveToMainContent", "Jump to Main", ["kb:j", "kb:NVDA+alt+j"],
     "Jump to the main content the page declares. J for Jump, and it is one of "
     "only three letters NVDA leaves free in a page."),
    ("proxyMainContent", "Jump to Probable Main", ["kb:shift+j"],
     "Find the main content of a page that declares none, by weighing every part "
     "of it, and says that it inferred rather than was told."),
    ("nextSentence", "Next Sentence", ["kb:alt+downarrow"],
     "Move to the next sentence and reads it. Alt with an arrow moves by "
     "something larger than a line and smaller than a paragraph."),
    ("priorSentence", "Previous Sentence", ["kb:alt+uparrow"],
     "Move to the previous sentence and reads it."),
    ("nextParagraph", "Next Paragraph", ["kb:control+downarrow"],
     "Move to the next paragraph and reads it. Control with an arrow moves by "
     "paragraph in Word and in most editors."),
    ("priorParagraph", "Previous Paragraph", ["kb:control+uparrow"],
     "Move to the previous paragraph and reads it."),
    ("nextSameType", "Next Same Kind", ["kb:z"],
     "Move to the next thing of the same kind as the one you are on, whatever "
     "that is. Z because NVDA leaves it free, and JAWS does this with S."),
    ("priorSameType", "Previous Same Kind", ["kb:shift+z"],
     "Move to the previous thing of the same kind as the one you are on."),
    ("nextDifferentType", "Next Different Kind", ["kb:alt+z"],
     "Move to the next thing of a different kind, which JAWS does with D."),
    ("priorDifferentType", "Previous Different Kind", ["kb:alt+shift+z"],
     "Move to the previous thing of a different kind."),
    ("goToPercent", "Go to Percent", ["kb:control+g"],
     "Go to percentage point in document, as EdSharp does on the same key."),
    ("goToPercentAgain", "Go to Percent Again", ["kb:alt+g"],
     "Repeat Go command, or move a step further with plus or minus."),

    # --- Finding ----------------------------------------------------------
    ("findText", "Forward Find", ["kb:control+f"],
     "Search forward for string, using NVDA's own find so the dialog and its "
     "behaviour are the ones you already know."),
    ("findTextBackwards", "Reverse Find", ["kb:control+shift+f"],
     "Search backward for string."),
    ("findByPattern", "Forward Find with Regex", ["kb:control+f3"],
     "Search forward for regular expression, which NVDA's own find cannot do."),
    ("findByPatternBackwards", "Reverse Find with Regex",
     ["kb:control+shift+f3"],
     "Search backward for regular expression."),
    ("findAgain", "Search Next", ["kb:f3"],
     "Repeat the last search, forward."),
    ("findAgainBackwards", "Search Previous", ["kb:shift+f3"],
     "Repeat the last search, backward."),
    ("findWordAtCursor", "Forward Find at Cursor", ["kb:alt+f3"],
     "Search forward for chunk or selected text, on the key EdSharp uses for it."),
    ("findWordAtCursorBackwards", "Reverse Find at Cursor", ["kb:alt+shift+f3"],
     "Search backward for chunk or selected text."),

    # --- Lists of things on the page --------------------------------------
    ("listHeadings", "List Headings", ["kb:NVDA+f6"],
     "List the headings on the page, on the key JAWS uses for its heading list."),
    ("listFormFields", "List Form Fields", ["kb:NVDA+f5"],
     "List the form fields on the page, on the key JAWS uses for its form field "
     "list."),
    ("listLinks", "List Links", ["kb:NVDA+shift+f7"],
     "List the links on the page, beside the key JAWS uses for its link list."),
    ("listAnyElements", "List Elements", ["kb:NVDA+alt+l"],
     "List any kind of element, including kinds NVDA's own Elements List does "
     "not offer. L for List."),
    ("explorePage", "Explore Page", ["kb:y", "kb:NVDA+alt+e"],
     "Describe how the page is laid out, including what a sighted person can see "
     "that your reading order never mentions. E for Explore. It gave up its bare "
     "Y: a single letter in browse mode reads as a navigation key, and this "
     "command does not move anywhere."),

    # --- Asking about the page --------------------------------------------
    ("reportPageAddress", "Say Address", ["kb:alt+a"],
     "Say the web address of this page. Twice spells it, three times copies it. "
     "A for Address."),
    ("reportAddressAnywhere", "Say Address Anywhere", ["kb:NVDA+alt+u"],
     "Say the web address from anywhere in the window, including the address bar."),
    ("pageInformation", "Say Metadata", ["kb:alt+m"],
     "Say what the page claims about itself: author, publisher, date and licence. "
     "M for Metadata."),
    ("sayPosition", "Say Position", ["kb:alt+delete", "kb:alt+numpadDelete"],
     "Say the current position: the line, the column and the percent."),
    ("sayYield", "Say Yield", ["kb:alt+y"],
     "Say how many characters, words and lines are in all or the selected text."),
    ("sayYieldStructure", "Yield Structure", ["kb:alt+shift+y"],
     "Say how the page is built: how many headings, links, forms and the rest."),
    ("sayYieldPattern", "Yield with Regex", ["kb:control+shift+y"],
     "Count parts of text matching a regular expression, which answers how many "
     "rather than where."),
    ("urlReference", "Say url", ["kb:alt+u"],
     "Say where the link at the cursor would go. U for url."),
    ("describeLinkTarget", "Link Target", ["kb:alt+l"],
     "Ask what is actually at that link without going there: what kind of thing, "
     "how big, and whether it ends up where it claims. L for Link."),
    ("pageUrls", "Page Links to Clipboard", ["kb:alt+shift+p"],
     "Copy every link address on the page to the clipboard, as EdSharp copies a "
     "path on the same key."),

    # --- Reading -----------------------------------------------------------
    ("readAll", "Read All", ["kb:alt+f8"],
     "Say all text, without moving the cursor."),
    ("toggleSayAll", "Toggle Reading", ["kb:scrolllock"],
     "Start reading continuously, or stops if it is already reading. Scroll Lock "
     "because nothing else in Edge, NVDA or Windows wants it."),
    ("saySelected", "Say Selected", ["kb:shift+space"],
     "Say the selected text."),
    ("sayChunk", "Say Chunk", ["kb:shift+backspace"],
     "Say chunk at cursor, or spell if repeated."),

    # --- Selecting and the clipboard ---------------------------------------
    ("startSelection", "Start Selection", ["kb:f8"],
     "Mark starting point of text to be selected, so Shift need not be held while "
     "you move."),
    ("completeSelection", "Complete Selection", ["kb:shift+f8"],
     "Select text from starting point to cursor."),
    ("goToSelectionStart", "Go to Start of Selection", ["kb:alt+shift+f8"],
     "Return to start position of selection."),
    ("selectChunk", "Select Chunk", ["kb:control+space"],
     "Select contiguous sequence of non-blank characters at cursor, or select the "
     "next chunk if a selection already exists."),
    ("copyAll", "Copy All", ["kb:control+f8"],
     "Copy all text to clipboard."),
    ("copyLineOrSelection", "Copy Line", ["kb:control+c"],
     "Copy selected text to clipboard, or copy current line if no selection."),
    ("copyAppend", "Copy Append", ["kb:alt+c"],
     "Add the selected text or the current line to the end of the clipboard."),
    ("quoteClipboard", "Say Clipboard", ["kb:alt+'"],
     "Say the clipboard text."),
    ("saveClipboard", "Save Clipboard", ["kb:control+'"],
     "Save the clipboard text to a file you name."),
    ("appendClipboard", "Append Clipboard", ["kb:control+shift+'"],
     "Add the clipboard text to the end of a file you name."),
    ("clearClipboard", "Clear Clipboard", ["kb:alt+shift+'"],
     "Empty the clipboard."),

    # --- Doing things to the page -------------------------------------------
    ("openOtherFormat", "Open Document", ["kb:control+o"],
     "Open a Word file, spreadsheet, slide deck, PDF or ebook, converting it to a "
     "page so every command here works on it. Control+O opens in every program; "
     "this one opens more."),
    ("saveAs", "Save Page", ["kb:control+s"],
     "Save the page in any of nine formats. Control+S saves in every program; "
     "this one saves more ways."),
    ("extractMainContent", "Extract Main Content", ["kb:shift+f9"],
     "Extract the readable part of the page into a page of its own that you can "
     "search, save or send. F9 is Edge's own reading view, and Shift+F9 is "
     "HomerView's, which works on pages Edge will not."),
    ("downloadFiles", "Web Download", ["kb:alt+shift+w"],
     "Download files linked from a web page."),
    # HANDING THE PAGE TO ANOTHER HOMER APP (17 November 2026, the keyboard audit's handoffs). Both are on the
    # Alternate Menu with no key: Page Folder keeps Alt+Shift+F and Explorer, and nothing is converted or overwritten.
    ("openSavedPageInEdSharp", "Open Saved Page in EdSharp", [],
     "Open a copy of this page that was saved or extracted earlier in EdSharp, to read or edit it as text. With none "
     "saved, it offers to save the page or extract its main content first."),
    ("showPageFolderInFileDir", "Page Folder in FileDir", ["kb:control+shift+\\"],
     "Open this page's folder in FileDir, to work with what was saved from it, as Page Folder opens it in Explorer."),
    ("openPageFolder", "Page Folder", ["kb:alt+shift+f", "kb:alt+\\"],
     "Open this page's folder in File Explorer, to browse what was saved from it. "
     "Nothing is created: if nothing has been saved from this page, it says so. "
     "Alt+Shift+F, beside Alt+Shift+W which fills the folder."),
    ("submitForm", "Submit Form", ["kb:control+enter"],
     "Submit the form you are filling in, from any field in it, so you need not "
     "find the button."),
    # INSTRUCT PAGE, NOT INVOKE SCRIPT (10 November 2026): DbDo and EdSharp invoke a script file; this carries out
    # instructions in ordinary words, a different command, so it has a name of its own.
    ("actOnPage", "Instruct Page", ["kb:alt+i"],
     "Carry out instructions written in ordinary words, such as click sign in. "
     "I for Instruct."),
    ("runAccessibilityCheck", "Check Accessibility", ["kb:alt+shift+a"],
     "Test the page for accessibility problems, asking which engine to use, and "
     "offers to report what it finds to whoever publishes the site. A for "
     "Accessibility."),
    ("openCopilot", "Consult Copilot", ["kb:NVDA+alt+c"],
     "Copy the page text and opens Edge's Copilot sidebar, ready for a question. "
     "C for Copilot."),
    ("webUtilities", "Query Web", ["kb:alt+q", "kb:NVDA+alt+q"],
     "Look something up using free services that need no account: a definition, "
     "a place, the weather, a book. Q for Query."),
    ("dismissDialog", "Dismiss Dialog", ["kb:alt+shift+d"],
     "Close a browser dialog that is blocking the window. D for Dismiss, and it "
     "works anywhere because a dialog is what has the focus."),

    # --- The window and its tabs ---------------------------------------------
    ("chooseTab", "Current Windows", ["kb:f4"],
     "Switch to a window you pick from the list. F4 is the Homer "
     "window list, and Edge has two other keys for what F4 does there."),
    ("sayTabs", "Say Windows Open", ["kb:shift+f4"],
     "Say how many windows are open, and their titles."),
    ("closeOtherTabs", "Close All but Current Window", ["kb:control+shift+f4"],
     "Close every window but the current one. Control+F4 closes one tab, so "
     "Control+Shift+F4 closes the rest."),

    # --- No speech keys (10 November 2026, Jamal's ruling): every message is chosen and short, and the screen
    # reader's own keys set its voice, so the voice rate, volume and punctuation keys are freed.

    # --- Occasional, and reached from the Alternate Menu ----------------------
    ("elevateVersion", "Elevate Version", ["kb:control+f11", "kb:NVDA+alt+f11"],
     "Download and install the latest HomerView."),
    ("recentPages", "Recent Pages", ["kb:alt+r"],
     "Open a page from the list of those recently used, on the key EdSharp uses "
     "for its recent files."),
    ("reportConnection", "Report Connection", [],
     "Say whether HomerView is connected to the browser, and how."),
    ("selfTest", "Self Test", [],
     "Check that all three ways of reaching the browser are working."),
]

# Anything reached only from within another command, so it needs a name and a
# description but no key of its own.
lFolded = [
    ("listNames", "List Names", ["kb:alt+n"],
     "List the people, places, organizations and dates a page mentions, saved "
     "as Names.htm in the page's folder and opened. A rule-based engine reads "
     "the text, so it guesses; the report says so."),
    ("findContacts", "Find Contacts", ["kb:alt+shift+c"],
     "Find who to tell about this site: email addresses, the accessibility "
     "statement, contact pages and social media. Looks at this page, the home "
     "page, and the addresses a statement usually lives at."),
    ("accessibilityReport", "Report Accessibility",
     "Test the page and write a report addressed to whoever publishes the site. "
     "Reached by Check Accessibility once an engine is chosen."),
    ("runAxe", "Check with Axe",
     "Test the page with Deque's axe-core engine. Offered by Check Accessibility."),
    ("runIbmChecker", "Check with Equal Access",
     "Test the page with IBM's Equal Access engine. Offered by Check Accessibility."),
]


# How the commands are grouped for a reader, by what somebody is trying to do
# rather than by where the code keeps them. The order is the order a person
# meets them: starting, then reading, then acting, then the occasional.
#
# Both the Hotkey Summary command and the published list use this, so the two
# cannot disagree about what belongs where.
lGroups = [
    ("Starting HomerView", [
        "launchHomerView", "alternateMenu", "hotkeySummary"]),
    ("Reading the documentation", [
        "showHelp", "openQuickStart", "showHistory", "showAbout",
        "openDeveloperNotes", "openHotkeyDocument", "openAnnouncement", "playTutorials", "openLog",
        "logToClipboard"]),
    ("Moving through a page", [
        "moveToMainContent", "proxyMainContent", "nextSentence", "priorSentence",
        "nextParagraph", "priorParagraph", "nextSameType", "priorSameType",
        "nextDifferentType", "priorDifferentType", "goToPercent", "goToPercentAgain"]),
    ("Finding text", [
        "findText", "findTextBackwards", "findByPattern", "findByPatternBackwards",
        "findAgain", "findAgainBackwards", "findWordAtCursor",
        "findWordAtCursorBackwards"]),
    ("Listing what is on the page", [
        "listHeadings", "listFormFields", "listLinks", "listAnyElements",
        "explorePage"]),
    ("Asking about the page", [
        "reportPageAddress", "reportAddressAnywhere", "pageInformation",
        "sayPosition", "sayYield", "sayYieldStructure", "sayYieldPattern",
        "urlReference", "describeLinkTarget", "pageUrls"]),
    ("Reading aloud", [
        "readAll", "toggleSayAll", "saySelected", "sayChunk"]),
    ("Selecting and the clipboard", [
        "startSelection", "completeSelection", "goToSelectionStart", "selectChunk",
        "copyAll", "copyLineOrSelection", "copyAppend", "quoteClipboard",
        "saveClipboard", "appendClipboard", "clearClipboard"]),
    ("Acting on the page", [
        "openOtherFormat", "saveAs", "extractMainContent", "downloadFiles",
        "openSavedPageInEdSharp", "showPageFolderInFileDir",
        "submitForm", "actOnPage", "runAccessibilityCheck", "openCopilot",
        "webUtilities", "dismissDialog", "runAxe", "runIbmChecker",
        "accessibilityReport", "findContacts", "listNames"]),
    ("The window and its tabs", [
        "chooseTab", "sayTabs", "closeOtherTabs"]),
    ("Changing how HomerView behaves", [
        "chooseBrowser", "chooseActiveBrowsers", "openSettings"]),
    ("Now and then", [
        "elevateVersion", "recentPages", "reportConnection", "selfTest"]),
]


def grouped():
    """Every command in reading order, grouped, with nothing left out.

    Anything the grouping forgot lands in a final group rather than vanishing,
    because a command missing from the list a reader is given is worse than a
    command in a slightly odd place.
    """
    dByScript = byScript()
    setPlaced = {s for _sTitle, lNames in lGroups for s in lNames}
    lResult = []
    for sTitle, lNames in lGroups:
        lEntries = [(s, dByScript[s]) for s in lNames if s in dByScript]
        if lEntries:
            lResult.append((sTitle, lEntries))
    lLeft = [(s, dByScript[s]) for s in sorted(dByScript) if s not in setPlaced]
    if lLeft:
        lResult.append(("Everything else", lLeft))
    return lResult


def byScript():
    """The table keyed by script name, which is how the code reaches it."""
    dByScript = {}
    for sScript, sName, lKeys, sDescription in lCommands:
        dByScript[sScript] = {
            "description": sDescription,
            "keys": list(lKeys),
            "name": sName,
        }
    # BOTH SHAPES, BECAUSE THE TABLE HOLDS BOTH. lFolded was meant for
    # commands with no key of their own, three fields to a row -- and two
    # rows have since acquired a key and a fourth field. Unpacking three
    # raised ValueError on the fourth, which broke makeDocs outright and,
    # worse, would have been swallowed anywhere the call sits inside a try.
    #
    # Reading the row by its length accepts what is actually there. The
    # alternative, moving those two rows back to lCommands, is a change to
    # what the table means that would have to be made again the next time
    # somebody adds a key to a folded command.
    for oRow in lFolded:
        if len(oRow) == 4:
            sScript, sName, lKeys, sDescription = oRow
        else:
            sScript, sName, sDescription = oRow
            lKeys = []
        dByScript[sScript] = {
            "description": sDescription,
            "keys": list(lKeys),
            "name": sName,
        }
    return dByScript


# Scripts that live on the global plugin rather than on the page buffer. Their
# keys are bound there even without the NVDA modifier, because that is where the
# script is; the plugin gates them to HomerView's own browser by process, which
# is what stops Control+S acting on a HomerView page from an unrelated window.
# Commands that must answer from anywhere, page or not: launching, the menu,
# and the few things a reader needs when no page has focus.
setAnywhereScripts = {
    "alternateMenu", "dismissDialog", "elevateVersion",
    "launchHomerView", "openAnnouncement", "openCopilot", "openHotkeyDocument",
    "recentPages", "reportAddressAnywhere", "reportConnection", "selfTest",
    "webUtilities",
}

# chooseBrowser, openSettings and openPageFolder are bound by @script on the global plugin (10 November 2026), so the
# page's bindings, now made from this table, leave them out rather than bind them twice.
setGlobalScripts = {
    "chooseActiveBrowsers", "chooseBrowser", "openPageFolder", "openSavedPageInEdSharp", "openSettings",
    "showPageFolderInFileDir",
    "downloadFiles", "extractMainContent", "logToClipboard", "openDeveloperNotes",
    "openLog",
    "openQuickStart", "saveAs", "submitForm",
}


def pageGestures():
    """The gestures that belong to a HomerView page, keyed by gesture."""
    dGestures = {}
    for sScript, _sName, lKeys, _sDescription in lCommands:
        # A command bound on the global plugin is not bound here as well, or
        # both would answer the same key and which one won would depend on
        # where the focus happened to be.
        if sScript in setGlobalScripts or sScript in setAnywhereScripts:
            continue
        # Both kinds. A page command may have an NVDA key as well, and the
        # buffer binds it in the same map: the key still only reaches this
        # class, which is what scopes it to a HomerView page.
        for sKey in lKeys:
            dGestures[sKey] = sScript
    return dGestures


def globalGestures():
    """The gestures bound on the global plugin, keyed by script name."""
    dGestures = {}
    for sScript, _sName, lKeys, _sDescription in lCommands:
        # Only what the global plugin owns. A page command's NVDA key is bound
        # on the buffer, not here, or the two would both answer it.
        lGlobal = lKeys if sScript in setGlobalScripts else []
        if sScript in setAnywhereScripts:
            lGlobal = list(lKeys)
        if lGlobal:
            dGestures[sScript] = lGlobal
    return dGestures
