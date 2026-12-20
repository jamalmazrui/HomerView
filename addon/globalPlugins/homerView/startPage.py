"""Markup for the page the HomerView Edge window opens.

about:blank opens a window NVDA has nothing to say about: no document, no tree
interceptor, no announcement, and no sign the window is ready. This page loads
instantly, needs no network, and carries a banner, a navigation landmark, a
main landmark and headings, so every HomerView command has something to work on
the moment the window appears.

The links meet a strict test: the thing itself must be free and open source
software, not merely a company that publishes some. That test excludes more
than it admits, and the exclusions are worth naming because each is a service
people reasonably assume is open.

DuckDuckGo's browser apps are open source and its search service is not, so the
service fails. GitHub hosts an enormous amount of free software and is itself
proprietary. LinkedIn is proprietary. Grok is a proprietary service; some model
weights have been published, which is not the same thing as the service being
open. None of them belong here under this rule.
"""

startPageVersion = "7514fc75"

startPageText = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="homerViewStartVersion" content="{version}">
<title>HomerView Start Page</title>
</head>
<body>
<h1>HomerView Start Page</h1>
<header>
<p>HomerView start page</p>
</header>
<nav aria-label="Places to start">
<h2>Places to start</h2>
<p>Everything here is free, and free in the thing itself rather than only in its
publisher. For software that means an open source licence. For a library it means
the works are free to read.</p>
<ul>
<li><a href="https://en.wikipedia.org/">Wikipedia</a>
&mdash; a general encyclopedia written and revised by volunteers. The articles are
under a Creative Commons ShareAlike licence, and the MediaWiki software that runs
them is under the GNU General Public License.</li>
<li><a href="https://www.gutenberg.org/">Project Gutenberg</a>
&mdash; more than seventy thousand books whose copyright has expired, as plain text,
EPUB and Kindle files. Nothing here asks you to sign in, and plain text is the
easiest thing a screen reader ever meets.</li>
<li><a href="https://archive.org/">Internet Archive</a>
&mdash; a library of web pages, books, audio and film, including the Wayback Machine
that keeps old copies of pages that have changed or gone. Its own software is under
the GNU Affero General Public License, though some of the books it lends are
borrowed rather than free.</li>
<li><a href="https://joinmastodon.org/">Mastodon</a>
&mdash; social posting run on servers that anyone can set up, rather than on one
company's. The server software is under the GNU Affero General Public License, and
the servers talk to each other, so your account is not tied to one of them.</li>
<li><a href="https://searx.space/">SearXNG instances</a>
&mdash; a search tool that passes your question to several search engines at once and
merges the answers. GNU Affero General Public License, and you can run your own copy
if you would rather not use someone else's.</li>
<li><a href="https://ollama.com/">Ollama</a>
&mdash; a way to run language models on your own computer. Nothing you type goes
anywhere else, and it is under the MIT License.</li>
<li><a href="https://www.mozilla.org/">Mozilla</a>
&mdash; the makers of the Firefox browser and the Thunderbird mail program. Both are
open source under the Mozilla Public License.</li>
<li><a href="https://www.gnu.org/">GNU Project</a>
&mdash; where most of the licences above come from. It treats software freedom as
the point rather than a side effect.</li>
</ul>
</nav>
<main>
<p>This window belongs to HomerView. Press Control+L to type a web address.</p>
<!-- COMMANDS BEGIN. Written by makeDocs; do not edit between the markers. -->
<h2>Commands</h2>
<p>These work the same way whether you use JAWS or NVDA. Press Alt+F10
for the full list, including the few that differ.</p>
<ul>
<li><strong>About HomerView</strong>, Alt+F1 &mdash; Display version and release date, and where HomerView keeps its files.</li>
<li><strong>Append Clipboard</strong>, Control+Shift+Apostrophe &mdash; Add the clipboard text to the end of a file you name.</li>
<li><strong>Choose Browser</strong>, Alt+Shift+B &mdash; Choose which Chromium browser HomerView drives, from the ones installed here.</li>
<li><strong>Clear Clipboard</strong>, Alt+Shift+Apostrophe &mdash; Empty the clipboard.</li>
<li><strong>Close All but Current Window</strong>, Control+Shift+F4 &mdash; Close every window but the current one.</li>
<li><strong>Complete Selection</strong>, Shift+F8 &mdash; Select text from starting point to cursor.</li>
<li><strong>Copy All</strong>, Control+F8 &mdash; Copy all text to clipboard.</li>
<li><strong>Copy Append</strong>, Alt+C &mdash; Add the selected text or the current line to the end of the clipboard.</li>
<li><strong>Copy Line</strong>, Control+C &mdash; Copy selected text to clipboard, or copy current line if no selection.</li>
<li><strong>Copy Log</strong>, Control+F12 &mdash; Copy the session log to the clipboard as a file.</li>
<li><strong>Current Windows</strong>, F4 &mdash; Switch to a window you pick from the list.</li>
<li><strong>Dismiss Dialog</strong>, Alt+Shift+D &mdash; Close a browser dialog that is blocking the window.</li>
<li><strong>Edit Settings</strong>, Alt+Shift+E &mdash; Edit HomerView's settings file.</li>
<li><strong>Elevate Version</strong>, Control+F11 &mdash; Download and install the latest HomerView.</li>
<li><strong>Extract Main Content</strong>, Shift+F9 &mdash; Extract the readable part of the page into a page of its own that you can search, save or send.</li>
<li><strong>Find Contacts</strong>, Alt+Shift+C &mdash; Find who to tell about this site: email addresses, the accessibility statement, contact pages and social media.</li>
<li><strong>Forward Find</strong>, Control+F &mdash; Search forward for string, using NVDA's own find so the dialog and its behaviour are the ones you already know.</li>
<li><strong>Forward Find at Cursor</strong>, Alt+F3 &mdash; Search forward for chunk or selected text, on the key EdSharp uses for it.</li>
<li><strong>Forward Find with Regex</strong>, Control+F3 &mdash; Search forward for regular expression, which NVDA's own find cannot do.</li>
<li><strong>Go to Start of Selection</strong>, Alt+Shift+F8 &mdash; Return to start position of selection.</li>
<li><strong>History of Changes</strong>, Control+Shift+F1 &mdash; Open the history of HomerView's changes, newest first.</li>
<li><strong>Key Describer Toggle</strong>, Control+F1 &mdash; Turn key describing on or off: a key says its command instead of running it.</li>
<li><strong>Launch HomerView</strong>, Alt+Control+Shift+H &mdash; Start HomerView, or switch to it, from its desktop shortcut.</li>
<li><strong>Link Target</strong>, Alt+L &mdash; Ask what is actually at that link without going there: what kind of thing, how big, and whether it ends up where it claims.</li>
<li><strong>List Names</strong>, Alt+N &mdash; List the people, places, organizations and dates a page mentions, saved as Names.htm in the page's folder and opened.</li>
<li><strong>Open Document</strong>, Control+O &mdash; Open a Word file, spreadsheet, slide deck, PDF or ebook, converting it to a page so every command here works on it.</li>
<li><strong>Page Folder</strong>, Alt+Shift+F &mdash; Open this page's folder in File Explorer, to browse what was saved from it.</li>
<li><strong>Page Folder in FileDir</strong>, Control+Shift+Backslash &mdash; Open this page's folder in FileDir, to work with what was saved from it, as Page Folder opens it in Explorer.</li>
<li><strong>Page Links to Clipboard</strong>, Alt+Shift+P &mdash; Copy every link address on the page to the clipboard, as EdSharp copies a path on the same key.</li>
<li><strong>Play Tutorials</strong>, Alt+F12 &mdash; Play the spoken tutorials.</li>
<li><strong>Read All</strong>, Alt+F8 &mdash; Say all text, without moving the cursor.</li>
<li><strong>ReadMe</strong>, Alt+Shift+F1 &mdash; Open the quick start.</li>
<li><strong>Recent Pages</strong>, Alt+R &mdash; Open a page from the list of those recently used, on the key EdSharp uses for its recent files.</li>
<li><strong>Reverse Find</strong>, Control+Shift+F &mdash; Search backward for string.</li>
<li><strong>Reverse Find at Cursor</strong>, Alt+Shift+F3 &mdash; Search backward for chunk or selected text.</li>
<li><strong>Reverse Find with Regex</strong>, Control+Shift+F3 &mdash; Search backward for regular expression.</li>
<li><strong>Save Clipboard</strong>, Control+Apostrophe &mdash; Save the clipboard text to a file you name.</li>
<li><strong>Save Page</strong>, Control+S &mdash; Save the page in any of nine formats.</li>
<li><strong>Say Clipboard</strong>, Alt+Apostrophe &mdash; Say the clipboard text.</li>
<li><strong>Say Metadata</strong>, Alt+M &mdash; Say what the page claims about itself: author, publisher, date and licence.</li>
<li><strong>Say Windows Open</strong>, Shift+F4 &mdash; Say how many windows are open, and their titles.</li>
<li><strong>Say Yield</strong>, Alt+Y &mdash; Say how many characters, words and lines are in all or the selected text.</li>
<li><strong>Search Next</strong>, F3 &mdash; Repeat the last search, forward.</li>
<li><strong>Search Previous</strong>, Shift+F3 &mdash; Repeat the last search, backward.</li>
<li><strong>Session Log</strong>, Control+Shift+L &mdash; Open a copy of this session's log, for working out what went wrong.</li>
<li><strong>Start Selection</strong>, F8 &mdash; Mark starting point of text to be selected, so Shift need not be held while you move.</li>
<li><strong>Web Download</strong>, Alt+Shift+W &mdash; Download files linked from a web page.</li>
<li><strong>Yield with Regex</strong>, Control+Shift+Y &mdash; Count parts of text matching a regular expression, which answers how many rather than where.</li>
</ul>
<!-- COMMANDS END -->
<h2>Documentation</h2>
<p>These open in this window, where every HomerView command works on them. They
are also in the Alternate Menu, on Alt+F10.</p>
<ul>
<li><a href="ReadMe.htm">Quick start</a> &mdash; the first ten minutes.</li>
<li><a href="HomerView.htm">User guide</a> &mdash; every command and what it does.</li>
<li><a href="History.htm">History of changes</a> &mdash; what changed in each version.</li>
<li><a href="Developer.htm">Developer notes</a> &mdash; architecture, conventions, building.</li>
</ul>
<h2>About this page</h2>
<p>Every HomerView command appears in the NVDA Input Gestures dialog under the
HomerView category, where it can be reassigned.</p>
<p>Commands only work in windows HomerView itself opened. An Edge window that was
already running when you pressed Alt+Control+Shift+H has no debugging connection and
cannot be given one, so HomerView opens its own window and carries your current
address across.</p>
</main>
<footer>
<p>HomerView writes its session log to HomerView.log in the folder this page came from.</p>
</footer>
</body>
</html>
"""


def getStartPageText():
    return startPageText.format(version=startPageVersion)


def getVersionMarker():
    return f'content="{startPageVersion}"'
