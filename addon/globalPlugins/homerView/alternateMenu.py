"""One list of every command, presented two ways.

The Homer interface has two commands for finding other commands. The Alternate
Menu, Alt+F10, puts all of them in a single alphabetised list box, so a command
can be run without remembering its key. The Hotkey Summary, which has no key and
is found on that menu, shows the same set as a document that can be read and searched.

Both read from one table. A command that exists but is unbound still appears,
with its key shown as none, because a command nobody can find is no better than
one that does not exist.

The list box shows the name first and the key after it, so first-letter
navigation lands on the command name rather than on a modifier.
"""

import wx

import addonHandler

from . import output
import gui
import ui

from .logger import homerLog

addonHandler.initTranslation()

dialogHeight = 460
dialogWidth = 620


dLastChoice = {}


class CommandEntry:
    def __init__(self, sName, sGesture, sDescription, functionAction, sScope):
        self.functionAction = functionAction
        self.sDescription = sDescription
        self.sGesture = sGesture
        self.sName = sName
        self.sScope = sScope

    @property
    def sLabel(self):
        # A command with no key simply shows its name. Saying "none" told the
        # reader nothing they could act on and sounded like something had gone
        # wrong, which for a first-time user is worse than silence.
        return f"{self.sName}, {self.sGesture}" if self.sGesture else self.sName


class AlternateMenuDialog(wx.Dialog):
    """A single alphabetised list of commands, run with Enter."""

    def __init__(self, lEntries):
        # Translators: Title of the dialog listing all HomerView commands.
        super().__init__(gui.mainFrame, title=_("HomerView commands"))
        self.lEntries = lEntries
        boxOuter = wx.BoxSizer(wx.VERTICAL)
        # Translators: Label of the list of commands.
        labelList = wx.StaticText(
            self, label=_("Command, and key. Control+J finds, F3 repeats:"))
        boxOuter.Add(labelList, 0, wx.ALL, 10)
        self.listCommands = wx.ListBox(
            self,
            choices=[entry.sLabel for entry in lEntries],
            size=(dialogWidth, dialogHeight - 160),
        )
        boxOuter.Add(self.listCommands, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        self.labelDescription = wx.StaticText(self, label="", size=(dialogWidth, 48))
        boxOuter.Add(self.labelDescription, 0, wx.ALL, 10)
        boxButtons = self.CreateButtonSizer(wx.OK | wx.CANCEL)
        boxOuter.Add(boxButtons, 0, wx.EXPAND | wx.ALL, 10)
        self.SetSizerAndFit(boxOuter)
        # Reopening the menu should put you back where you were. Someone
        # working through several commands should not have to walk the list
        # from the top each time.
        iStart = 0
        for iIndex, entry in enumerate(lEntries):
            if entry.sName == dLastChoice.get("name"):
                iStart = iIndex
                break
        if lEntries:
            self.listCommands.SetSelection(iStart)
            self._showDescription(iStart)
        # The same find and copy chords every Lbc list answers.
        from .homer.lbc import ListSearch

        ListSearch.bind(self.listCommands)
        self.listCommands.Bind(wx.EVT_LISTBOX, self._onSelect)
        self.listCommands.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.EndModal(wx.ID_OK))
        self.listCommands.SetFocus()

    def _onSelect(self, event):
        self._showDescription(event.GetSelection())

    def _showDescription(self, iIndex):
        if 0 <= iIndex < len(self.lEntries):
            self.labelDescription.SetLabel(self.lEntries[iIndex].sDescription)


def showAlternateMenu(lEntries):
    """Show the menu after the current script returns, then run the choice.

    Showing it during the script left NVDA believing focus was still in the
    page: a real session recorded arrow keys resolving to the page's own line
    navigation while the menu sat open and silent.
    """
    wx.CallAfter(_showAlternateMenu, lEntries)


def _showAlternateMenu(lEntries):
    # The command that opened this menu has no business being in it.
    # The command that opened this menu has no business being in it. Launching
    # the browser does belong, because this menu opens before the browser
    # exists, and someone who has just found the menu should be able to start
    # HomerView from it rather than being told to press another key first.
    lEntries = [e for e in lEntries if "alternate menu" not in e.sName.lower()]
    if _showSuiteAlternateMenu(lEntries):
        return
    lSorted = sorted(lEntries, key=lambda entry: entry.sName.lower())
    homerLog.info(f"Alternate menu: {len(lSorted)} commands")
    gui.mainFrame.prePopup()
    try:
        dialog = AlternateMenuDialog(lSorted)
        iResult = dialog.ShowModal()
        iSelection = dialog.listCommands.GetSelection()
        dialog.Destroy()
    finally:
        gui.mainFrame.postPopup()
    if iResult != wx.ID_OK or iSelection < 0:
        homerLog.info("Alternate menu cancelled")
        return
    entry = lSorted[iSelection]
    homerLog.info(f"Alternate menu chose: {entry.sName}")
    # Wait for focus to finish returning to the page before running anything.
    #
    # Closing the dialog hands focus back to the document, and NVDA announces
    # that document as it arrives. A command run in that instant speaks into
    # the announcement and is cut off by it: the log shows the command ran and
    # produced its answer, and the user heard nothing. Letting the transition
    # finish first is the whole fix, and it costs a fraction of a second.
    wx.CallLater(settleMilliseconds, runChosenCommand, entry)


settleMilliseconds = 350


# THE SUITE'S OWN ALTERNATE MENU (19 December 2026, Jamal: "I wonder if the alternate-menu should be replaced by an
# Lbc-based dialog from HomerView.exe, generated dynamically, so that it has all the current context, but also adds the
# capabilities of the alternate-menu in the other suite apps, such as filtering and ordering").
#
# HomerView.exe shows the kit's SuiteCommands.showAlternateMenu, the dialog DbDo, EdSharp and FileDir show on Alt+F10:
# Control+F filters, Control+J jumps, F3 repeats, Menu order, Name order and Key order rearrange it, and Shift+F1 on a
# command says its passage from the guide. NVDA still decides what applies now -- the page's commands only when a
# HomerView page has focus -- and hands exactly those over, so the dialog is built afresh each time from the context.
# The answer is the row's number in what was handed over; the command runs here, once focus has settled on the page.
#
# THE OLD DIALOG STAYS AS THE FALLBACK. When HomerView.exe is not found, cannot start, or answers with an error, the
# wx dialog above is shown instead, so Alt+F10 never goes silent; the log says which one was used and why.
def _showSuiteAlternateMenu(lEntries):
    import os, subprocess, tempfile, threading
    try:
        from .homer.conversion import homerProgram
        sExe = homerProgram("HomerView")
    except Exception:
        homerLog.exception("Alternate menu: looking for HomerView.exe raised")
        sExe = ""
    if not sExe or not os.path.isfile(sExe):
        homerLog.info("Alternate menu: HomerView.exe was not found, so the add-on's own list is shown")
        return False
    from . import commands
    dGroup = {}
    for iGroup, (sGroup, lInGroup) in enumerate(commands.grouped()):
        for _sScript, dCommand in lInGroup:
            dGroup[dCommand["name"].lower()] = (iGroup, sGroup)
    lOrdered = sorted(lEntries, key=lambda e: (dGroup.get(e.sName.lower(), (999, ""))[0], e.sName.lower()))
    def clean(sValue):
        return str(sValue or "").replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()
    lsLines = []
    for iIndex, entry in enumerate(lOrdered):
        sGroup = dGroup.get(entry.sName.lower(), (999, "Everything else"))[1]
        lsLines.append("\t".join([clean(sGroup), clean(entry.sName), clean(entry.sGesture), clean(entry.sDescription), str(iIndex)]))
    sFolder = tempfile.gettempdir()
    sArgument = os.path.join(sFolder, "HomerViewAlternateMenu.txt")
    sAnswer = os.path.join(sFolder, "HomerViewAlternateMenu.xml")
    try:
        with open(sArgument, "w", encoding="utf-16") as fArgument:
            fArgument.write("\n".join(lsLines))
        if os.path.exists(sAnswer):
            os.remove(sAnswer)
    except Exception:
        homerLog.exception("Alternate menu: the command list could not be written")
        return False
    homerLog.info(f"Alternate menu: {len(lOrdered)} commands handed to HomerView.exe")
    try:
        # The dialog may take the foreground: NVDA has the keyboard, so it lets the program it starts come in front.
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    except Exception:
        pass

    def wait():
        iExit = -1
        try:
            iExit = subprocess.run([sExe, "alternatemenu", sAnswer, "@" + sArgument],
                                   cwd=os.path.dirname(sExe)).returncode
        except Exception:
            homerLog.exception("Alternate menu: HomerView.exe could not be started")
        wx.CallAfter(finish, iExit)

    def finish(iExit):
        sValue, sError = _answerValues(sAnswer)
        homerLog.info(f"Alternate menu: HomerView.exe answered {iExit}, value {sValue!r}, error {sError!r}")
        if iExit != 0 or sError:
            # Shown here instead, so the command list is never lost to a fault in the other program.
            lSorted = sorted(lEntries, key=lambda entry: entry.sName.lower())
            gui.mainFrame.prePopup()
            try:
                dialog = AlternateMenuDialog(lSorted)
                iResult = dialog.ShowModal()
                iSelection = dialog.listCommands.GetSelection()
                dialog.Destroy()
            finally:
                gui.mainFrame.postPopup()
            if iResult == wx.ID_OK and iSelection >= 0:
                wx.CallLater(settleMilliseconds, runChosenCommand, lSorted[iSelection])
            return
        if not sValue.isdigit() or int(sValue) >= len(lOrdered):
            homerLog.info("Alternate menu cancelled")
            return
        entry = lOrdered[int(sValue)]
        homerLog.info(f"Alternate menu chose: {entry.sName}")
        wx.CallLater(settleMilliseconds, runChosenCommand, entry)

    threading.Thread(target=wait, name="HomerViewAlternateMenu", daemon=True).start()
    return True


def _answerValues(sPath):
    """(value, error) from HomerView.exe's answer file: UTF-16 XML with a root holding value or error."""
    import os
    import xml.etree.ElementTree as ElementTree
    try:
        if not os.path.isfile(sPath):
            return "", "no answer file"
        with open(sPath, "rb") as fAnswer:
            bData = fAnswer.read()
        sText = bData.decode("utf-16") if bData[:2] in (b"\xff\xfe", b"\xfe\xff") else bData.decode("utf-8-sig")
        oRoot = ElementTree.fromstring(sText)
        return (oRoot.findtext("value") or "").strip(), (oRoot.findtext("error") or "").strip()
    except Exception as oError:
        homerLog.exception("Alternate menu: the answer could not be read")
        return "", str(oError) or "unreadable answer"


def runChosenCommand(entry):
    dLastChoice["name"] = entry.sName
    homerLog.info(f"Running {entry.sName} now that focus has settled")
    try:
        entry.functionAction()
    except Exception as exception:
        homerLog.exception(f"The command {entry.sName} failed from the menu")
        # A generic apology tells the user nothing and tells a bug report even
        # less. Naming the command and the fault means one spoken sentence is
        # enough to act on.
        # Translators: Reported when a command run from the menu failed. The
        # placeholders are the command name and the fault.
        ui.message(
            _("{name} failed: {reason}. The log has the detail.").format(
                name=entry.sName, reason=type(exception).__name__
            )
        )


def buildSummaryHtml(lEntries):
    """Return the same set as a document, grouped by where each command works."""
    import html

    def escape(sValue):
        return html.escape(str(sValue or ""), quote=True)

    dGroups = {}
    for entry in lEntries:
        dGroups.setdefault(entry.sScope, []).append(entry)
    lParts = ["<h1>HomerView commands</h1>"]
    lParts.append(
        "<p>Every command below also appears in NVDA's Input Gestures dialog under the "
        "HomerView category, where its key can be changed. Commands shown with no key "
        "have none assigned and can be run from the Alternate Menu on Alt+F10.</p>"
    )
    for sScope in sorted(dGroups):
        lParts.append(f"<h2>{escape(sScope)}</h2>")
        lParts.append("<table>")
        lParts.append("<thead><tr><th>Command</th><th>Key</th><th>What it does</th></tr></thead>")
        lParts.append("<tbody>")
        for entry in sorted(dGroups[sScope], key=lambda e: e.sName.lower()):
            lParts.append(
                f"<tr><td>{escape(entry.sName)}</td>"
                f"<td>{escape(entry.sGesture or 'none')}</td>"
                f"<td>{escape(entry.sDescription)}</td></tr>"
            )
        lParts.append("</tbody></table>")
    return "\n".join(lParts)


def showHotkeySummary(lEntries):
    from .homer import lbc

    lbc.afterScript(_showHotkeySummaryNow, lEntries)


def _showHotkeySummaryNow(lEntries):
    wx.CallAfter(_showHotkeySummary, lEntries)


def _showHotkeySummary(lEntries):
    sHtml = buildSummaryHtml(lEntries)
    # Translators: Title of the window listing all HomerView commands.
    sTitle = _("HomerView commands")
    output.show(sHtml, sTitle)
