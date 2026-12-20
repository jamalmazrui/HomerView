"""HomerView: NVDA browse mode combined with the Edge DevTools Protocol.

This release carries the two browse-mode commands and the connection machinery
they need. The commands themselves are defined in pageBuffer, so that they exist
only inside HomerView Edge documents and leave Chrome, Firefox, ordinary Edge
windows, and native applications untouched.

The logger is imported first, so that the session log is open before any other
HomerView module has a chance to record anything.
"""

import os
import weakref

import wx

from . import logger
from . import paths
from .logger import abbreviate, homerLog, logError, logSection, logThreadContext, needsHomerView
from . import identity
# THE KIT'S KEY HANDLING (2 November 2026). HomerView's keys follow the same
# framework as every Homer app's screen reader scripts, in JAWS and NVDA alike
# (the homer-screen-reader skill's key-handling reference): each key has a WAY
# -- capture, pass quietly, pass then speak, speak then pass -- and a WHERE --
# everywhere, or only here with a fallback elsewhere. HomerView's commands are
# captured: the script does the work, through HomerView's own code. They act
# only here -- on a page in browse mode, or in HomerView's own browser -- and
# elsewhere the key goes on to whatever has focus, as though it were not bound.
# keys.py is the kit module both apps share; the build copies it into homer.
from .homer import keys

import addonHandler

from . import output
from . import pathClipboard
import api
import globalPluginHandler
import gui
import gui.settingsDialogs
import ui
from controlTypes import Role
from scriptHandler import script

from . import alternateMenu
from . import browsers
from . import commands
from . import convert
from . import dialogs
from . import documents
from . import lbc
from . import saveAs as saveAsModule
from . import download
from . import homerCommands as homerCommandsModule
from . import selfTest
from .pageBuffer import HomerViewBuffer, HomerViewDocument, bindFallbackGestures
from .history import history
from .service import service

addonHandler.initTranslation()


# PAGE-LEVEL COMMANDS THAT SHOULD ALSO WORK OUTSIDE BROWSE MODE.
#
# These are bound on the browse-mode buffer, which is NVDA's equivalent of
# JAWS's [Virtual Keys]: they fire while reading a page and NOT in the address
# bar, in a form field, or in focus mode. But none of them acts at the cursor
# -- they act on the PAGE, the WINDOW or the PROGRAM -- so there is no reason
# for them to stop working the moment focus moves to an edit box.
#
# The gesture is bound HERE TOO, and getScript below hands it back to the
# buffer whenever browse mode is active, so the existing behaviour (repeat
# presses, speakOnDemand, everything) is untouched in the case that already
# works. This fallback runs only when the buffer would not have fired at all.
#
# THE COMMAND FUNCTION IS THE SAME ONE. Each buffer script is a one-line call
# to homerCommands.<name>(treeInterceptor); this looks the interceptor up from
# the focus instead of from self, and calls exactly that. No second
# implementation to drift.
def tableKeys(sScript, sFallback):
    """A command's keys from commands.py, as "Y, or Alt+NVDA+E"; sFallback when the table has none for it."""
    try:
        from .pageBuffer import describeGesture
        lKeys = commands.byScript().get(sScript, {}).get("keys", [])
        if lKeys: return ", or ".join(describeGesture(s) for s in lKeys)
    except Exception:
        logError("The keys of " + sScript + " could not be read from the table")
    return sFallback


dOutsideBrowseMode = {
    "kb:control+f8": "copyAll",
    "kb:alt+m": "pageInformation",
    "kb:alt+shift+p": "pageUrls",
    "kb:shift+f4": "sayTabs",
}


# COMMANDS THAT BELONG TO THE BROWSER, NOT TO EVERY PROGRAM.
#
# A global plugin's gestures fire in EVERY application, so without this list
# Control+S in Word would save HomerView's page and Shift+F9 in Notepad would
# extract an article from a browser the user was not looking at. getScript
# below returns None for these unless the focus is in HomerView's own Edge,
# which lets the key reach whatever the user is actually using.
#
# The test is by PROCESS, not by name: an ordinary Edge window is also called
# msedge, and HomerView's commands must not act on a page in one of those.
#
# THIS IS THE SAME SCOPE THE JAWS SIDE GETS FROM msedge.jkm, reached by a
# different road. The rule for membership is the same one: a command that acts
# on the PAGE, the WINDOW or the PROGRAM belongs here, and works in any mode
# while the browser is in front.
#
# Commands defined in homerCommands are NOT here because they do not need to
# be: they are bound to the browse-mode tree interceptor, which is NVDA's own
# equivalent of [Virtual Keys] and already scopes them to a document.
# EVERY GLOBAL COMMAND IS NOW BROWSER SCOPED, AND THE LIST IS DERIVED RATHER
# THAN TYPED. It used to be thirteen names written out here, which is a list
# that drifts: a command added to the table and not to this set is a key that
# fires in Word, and nothing would say so.
#
# WHY SCOPING RATHER THAN NOT BINDING AT ALL. NVDA offers two ways to keep a
# key out of other programs: bind it on the browse mode class, or bind it
# globally and refuse it when the focus is elsewhere. The first is the wrong
# one here. Browse mode bindings do not fire in forms mode or in the address
# bar, and these are exactly the commands that must -- opening a document,
# saving the page, reporting the address. Refusing the key instead gives the
# scope wanted, in every cursor mode, and NVDA passes the key on to whatever
# has focus, which is what the JAWS side gets from an application key map.
#
# THE ONE THAT USED TO BE EXEMPT WAS LAUNCHING, and it is exempt no longer.
# Starting the browser from outside the browser is now a Windows shortcut key,
# Alt+Control+Shift+H, on the desktop icon the installer creates. So no HomerView key
# does anything in any other program, on either screen reader.
def _browserScopedScripts():
    """The name of every command in the table, as NVDA spells a script."""
    try:
        return frozenset("script_" + s for s in commands.byScript())
    except Exception:
        logError("The command table could not be read, so no key will be scoped")
        return frozenset()


setBrowserScopedScripts = _browserScopedScripts()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    scriptCategory = "HomerView"

    def __init__(self):
        super().__init__()
        logSection("Global plugin initialising")
        self._dSelfTest = {}
        self.iDocumentsMatched = 0
        self.iDocumentsSeen = 0
        # The port file's modified time, last time a focus change looked at
        # it. Stops one browser being probed on every focus event.
        self._nPortFileSeen = 0
        self.setInterceptorsSeen = weakref.WeakSet()
        service.start()
        # Reattach silently to an Edge instance left running by an earlier NVDA
        # session. This is queued rather than called, so NVDA never waits for it.
        service.submit("attach", service.taskAttach)
        self._addSettingsPanel()
        self._addMenuItem()
        service.functionOpenDocument = lambda: self.script_openOtherFormat(None)
        self._publishCommands()
        homerLog.info("Global plugin ready")

    def _publishCommands(self):
        """Make the global commands visible in the Alternate Menu."""
        for sName, sGesture, sDescription, sScript in (
            (_("Launch HomerView Edge"), "Alt+Control+Shift+H",
             _("Launch or reconnect the HomerView instance of Microsoft Edge"), "launchHomerView"),
            (_("Accessibility report"), "Alt+Shift+A",
             _("Test the page and find how to report the problems to the publisher"), "accessibilityReport"),
            (_("Page explorer"), "Y, or Alt+NVDA+E",
             _("Summarise the page structure and its visual aspects"), "explorePage"),
            (_("Extract main content"), "Alt+NVDA+X",
             _("Open the readable part of the page as a plain document"), "extractMainContent"),
            (_("Download files"), "Alt+NVDA+W",
             _("List the file types linked from the page and download the ones you choose"), "downloadFiles"),
            (_("Page folder"), "Alt+Shift+F",
             _("Open this page's folder in File Explorer, to browse what was saved"), "openPageFolder"),
            (_("Show page folder in FileDir"), "",
             _("Open this page's folder in FileDir, to work with what was saved"), "showPageFolderInFileDir"),
            (_("Open saved page in EdSharp"), "",
             _("Open a saved or extracted copy of this page in EdSharp"), "openSavedPageInEdSharp"),
            (_("Dismiss browser dialog"), "Alt+Shift+D",
             _("Close a Microsoft Edge dialog that is blocking the window"), "dismissDialog"),
            (_("Connection status"), "",
             _("Report whether HomerView is connected to Microsoft Edge"), "reportConnection"),
            (_("Accessibility test only"), "",
             _("Test the page with axe-core and report the counts"), "runAxe"),
            (_("Open the session log"), "",
             _("Open the HomerView log file for this session"), "openLog"),
            (_("Open a document"), "Control+O",
             _("Open a Word, Excel, PowerPoint, PDF or Markdown document as a web page"), "openOtherFormat"),
            (_("Save the page as"), "Control+S",
             _("Save the current page as a web page, Markdown, or plain text"), "saveAs"),
            (_("Recently opened"), "",
             _("List the pages and documents opened in HomerView, so you can find one again"),
             "recentPages"),
            (_("Alternate menu"), "Alt+F10",
             _("List every HomerView command in one alphabetical list"), "alternateMenu"),
            (_("Report the page address"), "Alt+A, or Alt+NVDA+U",
             _("Report the web address of the HomerView page, from anywhere in the window"),
             "reportAddressAnywhere"),
            (_("Submit the form"), "Control+Enter",
             _("Submit the form you are filling in, from any field"), "submitForm"),
            (_("Ask Copilot about this page"), "Alt+NVDA+P",
             _("Copy the page text and open Edge's Copilot sidebar, ready to paste and ask"),
             "openCopilot"),
            (_("ReadMe"), "Alt+Shift+F1",
             _("Open the HomerView quick start in the HomerView window"), "openQuickStart"),
            (_("User guide"), "",
             _("Open the full HomerView user guide in the HomerView window"), "showHelp"),
            (_("History of changes"), "Control+Shift+F1",
             _("Open the HomerView history of changes in the HomerView window"), "showHistory"),
            (_("Hotkeys"), "",
             _("Open every HomerView command with its keys, in the HomerView window"), "openHotkeys"),
            (_("Developer notes"), "",
             _("Open the HomerView developer guide in the HomerView window"), "openDeveloperNotes"),
            (_("Elevate version"), "Control+F11, or Alt+NVDA+F11",
             _("Check for a newer HomerView and install it"), "elevateVersion"),
            (_("Look something up"), "Alt+Q, or Alt+NVDA+Q",
             _("Define a word, check the weather, find books, and more, with no account needed"),
             "webUtilities"),
            (_("Choose active browsers"), "",
             _("Choose which other installed browsers HomerView's keys work in"), "chooseActiveBrowsers"),
            (_("Choose browser"), "Alt+Shift+B",
             _("Choose which Chromium browser HomerView drives"), "chooseBrowser"),
            (_("Edit settings"), "Alt+Shift+E",
             _("Open the settings file, where every preference lives"), "openSettings"),
            (_("Self test"), "",
             _("Check that all three ways of reaching the browser are working"), "selfTest"),
        ):
            # THE KEYS FROM THE ONE TABLE (10 November 2026). These keys were typed here a second time, beside
            # commands.py, and History's drifted (Shift+F1 here, Control+Shift+F1 there) until a release check
            # caught it. A script the table knows takes its keys from there, written as the Hotkeys document writes
            # them; the text above stays only for a script the table does not have.
            sGesture = tableKeys(sScript, sGesture)
            functionScript = getattr(self, "script_" + sScript, None)
            if functionScript:
                service.registerGlobalCommand(
                    sName, sGesture, sDescription, lambda f=functionScript: f(None)
                )
            else:
                homerLog.warning(f"No script exists for the published command {sName}")
        # The page-level fallbacks, bound last so they cannot displace a
        # published command that already claimed the same key.
        for sGesture in dOutsideBrowseMode:
            try:
                if sGesture not in (getattr(self, "_gestureMap", None) or {}):
                    self.bindGesture(sGesture, "outsideBrowseMode")
            except Exception:
                logError(f"The fallback {sGesture} could not be bound")
        # Record what is bound globally, so a key that does nothing can be
        # checked against this list rather than guessed at.
        try:
            dMap = getattr(self, "_gestureMap", None) or {}
            homerLog.info(f"HomerView global gestures bound: {len(dMap)}")
            for sKey in sorted(dMap):
                homerLog.info(f"  global {sKey} -> {getattr(dMap[sKey], '__name__', dMap[sKey])}")
        except Exception:
            logError("The global gesture map could not be recorded")

    def _addSettingsPanel(self):
        """Put HomerView in NVDA's Settings dialog.

        An experienced user looks in Preferences before they look in the
        documentation. An add-on with no page there looks as though it has
        nothing to configure, which here would be untrue.
        """
        try:
            from . import settingsPanel

            gui.settingsDialogs.NVDASettingsDialog.categoryClasses.append(
                settingsPanel.HomerViewSettingsPanel)
            self.classSettingsPanel = settingsPanel.HomerViewSettingsPanel
            homerLog.info("Added the HomerView page to NVDA's settings")
        except Exception:
            self.classSettingsPanel = None
            logError("The settings panel could not be added")

    def _addMenuItem(self):
        """Put HomerView in the NVDA menu, under Tools.

        This is the other place a user explores first, and it matters more here
        than for most add-ons: someone who has not yet learned a single key can
        start the browser and open the guide from a menu they already know how
        to reach.
        """
        self.menuItems = []
        try:
            menuTools = gui.mainFrame.sysTrayIcon.toolsMenu
            self.menuHomerView = wx.Menu()
            for sLabel, sHelp, functionCommand in (
                # Translators: An item in the HomerView menu.
                (_("&Launch HomerView Edge"), _("Start the browser, or bring its window forward"),
                 lambda event: self.script_launchHomerView(None)),
                # Translators: An item in the HomerView menu.
                (_("&All commands..."), _("List every HomerView command"),
                 lambda event: self.script_alternateMenu(None)),
                # Translators: An item in the HomerView menu.
                (_("&Look something up..."), _("Define a word, check the weather, find books"),
                 lambda event: self.script_webUtilities(None)),
                # Translators: An item in the HomerView menu.
                (_("&ReadMe"), _("Open the HomerView quick start"),
                 lambda event: documents.openDocument("readMe")),
                # Translators: An item in the HomerView menu.
                (_("&User guide"), _("Open the full HomerView user guide"),
                 lambda event: documents.openDocument("guide")),
                # Translators: An item in the HomerView menu.
                (_("&History of changes"), _("Open the HomerView history of changes"),
                 lambda event: documents.openDocument("history")),
                # EVERY DOCUMENT HERE (10 November 2026): each document HomerView ships is an item of its own.
                # Translators: An item in the HomerView menu.
                (_("Hot&keys"), _("Open the list of every command and key"),
                 lambda event: documents.openDocument("hotkeys")),
                # Translators: An item in the HomerView menu.
                (_("&Developer notes"), _("Open the notes for developers"),
                 lambda event: documents.openDocument("developer")),
                # Translators: An item in the HomerView menu.
                (_("Announce&ment"), _("Open the announcement of this version"),
                 lambda event: documents.openDocument("announce")),
                # Translators: An item in the HomerView menu.
                (_("Check for a &newer version..."), _("Check for a newer HomerView and install it"),
                 lambda event: self.script_elevateVersion(None)),
                # Translators: An item in the HomerView menu.
                (_("A&bout HomerView"), _("Show the version and where HomerView keeps its files"),
                 lambda event: documents.show("about")),
            ):
                item = self.menuHomerView.Append(wx.ID_ANY, sLabel, sHelp)
                gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, functionCommand, item)
                self.menuItems.append(item)
            # Translators: The HomerView submenu in NVDA's Tools menu.
            self.itemHomerView = menuTools.AppendSubMenu(self.menuHomerView, _("Homer&View"))
            homerLog.info("Added the HomerView menu to NVDA's Tools menu")
        except Exception:
            self.itemHomerView = None
            logError("The NVDA menu item could not be added")

    def terminate(self):
        homerLog.info(
            f"Global plugin terminating after seeing {self.iDocumentsSeen} documents, "
            f"{self.iDocumentsMatched} of them belonging to HomerView"
        )
        try:
            service.stop()
        except Exception:
            logError("Shutting the service down raised")
        try:
            logger.stopSession()
        except Exception:
            pass
        super().terminate()

    def chooseNVDAObjectOverlayClasses(self, obj, clsList):
        """Mark HomerView Edge documents so they gain the HomerView browse mode.

        This runs for every object NVDA creates, so it must stay free of input
        and output. The role test comes first and is cheap, which keeps what
        follows to a handful of calls per page rather than thousands.

        The rest was not free, and that was a real cost rather than a
        theoretical one. Every document object wrote two log lines, each of
        which is a synchronous file write, on the thread NVDA uses to build the
        page. A page with many frames produced dozens of them before the reader
        heard anything.

        Now a document that is not HomerView's is dismissed in silence, since
        there is nothing to say about the ordinary case and it is the common
        one. Only the documents that matter are described, and the running
        totals are still there for anyone reading the log afterwards.
        """
        try:
            if obj.role != Role.DOCUMENT:
                return
            self.iDocumentsSeen += 1
            bMine = service.isHomerViewObject(obj)
            if not bMine:
                # Nothing written. This is the common case and it is not
                # interesting, and writing about it costs the reader time on
                # the thread that is building their page.
                return
            clsList.insert(0, HomerViewDocument)
            self.iDocumentsMatched += 1
            # Only now, when there is something worth recording.
            sAppName = (getattr(getattr(obj, "appModule", None), "appName", "") or "").lower()
            sName = abbreviate(getattr(obj, "name", "") or "", 120)
            homerLog.info(
                f"Document {self.iDocumentsSeen} is a HomerView page, and the "
                f"{self.iDocumentsMatched} to be: appName={sAppName} "
                f"processId={getattr(obj, 'processID', 0)} name={sName}"
            )
        except Exception:
            logError("Classifying an object raised")

    @script(
        # Translators: Input help mode message for the page-level commands
        # when they are used outside browse mode.
        description=_(
            "Runs the HomerView page command on this key when browse mode is not "
            "active, so it works in the address bar and in form fields too"
        ),
        category="HomerView",
    )
    def script_outsideBrowseMode(self, gesture):
        """Run a page-level command against the page the focus is in.

        getScript only returns this when browse mode is NOT active, so the
        buffer's own binding is untouched in the case that already works.
        """
        sCommand = ""
        try:
            from . import homerCommands
            for sGesture in getattr(gesture, "normalizedIdentifiers", None) or []:
                if sGesture in dOutsideBrowseMode:
                    sCommand = dOutsideBrowseMode[sGesture]
                    break
            if not sCommand:
                return
            # NOT EVERY COMMAND TAKES THE PAGE. Most are defined as
            # <name>(treeInterceptor), but sayTabs() takes nothing at all --
            # it asks the browser about its windows, not the page about
            # itself. Calling them all the same way would have thrown on the
            # first press of Shift+F4, so the signature is READ rather than
            # assumed, exactly as the buffer does by passing sayTabs as a bare
            # callable and the others as lambdas over self.
            import inspect
            functionCommand = getattr(homerCommands, sCommand)
            bWantsPage = len(inspect.signature(functionCommand).parameters) > 0
            treeInterceptor = getattr(api.getFocusObject(), "treeInterceptor", None)
            if bWantsPage and treeInterceptor is None:
                # Translators: Reported when a page command is used where there
                # is no page.
                ui.message(_("There is no page here"))
                return
            homerLog.info(f"Command outside browse mode: {sCommand}")
            if bWantsPage:
                functionCommand(treeInterceptor)
            else:
                functionCommand()
        except Exception:
            logError(f"The command {sCommand or gesture} could not be run outside browse mode")

    def getScript(self, gesture):
        """Resolve a global key, recording the ones that matter.

        Every keypress in Windows passes through here, so logging all of them
        would drown the file. Two are worth keeping: any key HomerView claims,
        and any key pressed while Edge has focus, which is where a conflict
        with the browser would show itself.
        """
        functionScript = super().getScript(gesture)
        # THE BUFFER WINS WHENEVER BROWSE MODE IS ACTIVE.
        #
        # A global plugin is asked FIRST, so binding a page command here would
        # otherwise SHADOW the browse-mode one -- the same trap as an
        # application key map on the JAWS side. Returning None hands the key
        # straight back, so reading a page behaves exactly as it did, repeat
        # presses and all, and this fallback runs only where the buffer would
        # not have fired.
        #
        # AND ONLY IN HOMERVIEW'S OWN BROWSER. Outside it these keys belong to
        # whatever the user is actually using.
        if (
            functionScript is not None
            and getattr(functionScript, "__name__", "") == "script_outsideBrowseMode"
        ):
            # Way: capture. Where: only here, in HomerView's own browser; elsewhere the key goes on.
            if keys.onlyHere(functionScript, self._focusIsHomerViewEdge()) is None:
                return None
            try:
                treeInterceptor = getattr(api.getFocusObject(), "treeInterceptor", None)
                if treeInterceptor is not None and getattr(
                        treeInterceptor, "passThrough", True) is False:
                    return None
            except Exception:
                logError("Browse mode could not be tested; the fallback is not used")
                return None
        if (
            functionScript is not None
            and getattr(functionScript, "__name__", "")
            in setBrowserScopedScripts
            and keys.onlyHere(functionScript, self._focusIsHomerViewEdge()) is None
        ):
            # Way: capture. Where: only here, in HomerView's own browser; elsewhere the key goes on.
            # Outside HomerView's own browser this key belongs to whatever has
            # focus. Testing for Edge by name was not enough: an ordinary Edge
            # window is also called msedge, so Control+S in a browser HomerView
            # did not open would have saved HomerView's page, and Control+Enter
            # would have submitted a form on a page the user was not looking
            # at. The process test is the one that means what it says.
            return None
        try:
            bMine = functionScript is not None
            bInEdge = self._focusAppName() == "msedge"
            if bMine or bInEdge:
                lIdentifiers = list(getattr(gesture, "normalizedIdentifiers", None) or [])
                sName = getattr(functionScript, "__name__", "") if functionScript else ""
                homerLog.debug(
                    f"Key seen globally: {lIdentifiers} -> {sName or 'no global command'}"
                    f"{' (HomerView)' if bMine else ''}, focus in "
                    f"{self._focusAppName() or 'unknown'}"
                )
        except Exception:
            pass
        return functionScript

    def _focusIsHomerViewEdge(self):
        """Say whether the focused window belongs to HomerView's own browser.

        The process identifiers are what distinguish HomerView's Edge from any
        other. They are already tracked, because every object NVDA creates is
        tested against them, so this costs an integer set lookup.

        Before the browser has been launched there are no identifiers to
        compare, and then no key is HomerView's: see identity.py.

        THAT FALLBACK USED TO SAY "msedge" IN SO MANY WORDS, which was wrong
        in two directions once any Chromium browser could be the one: it
        missed the chosen browser when that was Chrome, and it claimed an
        ordinary Edge window when it was not. It now asks which browser was
        chosen and compares against that.
        """
        # NO NAME FALLBACK (18 October 2026). With no process known -- before
        # launch, after the browser closed -- every key keeps its normal
        # browser and screen-reader meaning; Connect and Launch are commands.
        # The old fallback compared program names, which claimed an ordinary
        # window of the same browser. The rule is identity.keyBelongsToHomerView.
        try:
            focus = api.getFocusObject()
            iProcessId = getattr(focus, "processID", 0)
            bMine = identity.keyBelongsToHomerView(iProcessId, service.setProcessIds)
            if not bMine and service.setProcessIds:
                homerLog.debug(
                    f"Focus is process {iProcessId}, not one of HomerView's "
                    f"{sorted(service.setProcessIds)}"
                )
            return bMine
        except Exception:
            logError("The focused process could not be identified")
        return False

    def _chosenBrowserName(self):
        """The chosen browser's executable name, as NVDA spells an appName.

        NVDA takes the application name from the executable without its
        extension and in lower case, which is what the stem of the chosen
        path gives. Edge when nothing has been chosen, which is what this
        test compared against before there was a choice to make.
        """
        try:
            _sName, sPath = browsers.chosenBrowser()
            if sPath:
                return os.path.splitext(os.path.basename(sPath))[0].lower()
        except Exception:
            logError("The chosen browser could not be read")
        return "msedge"

    def _focusAppName(self):
        try:
            return (getattr(getattr(api.getFocusObject(), "appModule", None), "appName", "") or "").lower()
        except Exception:
            return ""

    def event_gainFocus(self, obj, nextHandler):
        """Confirm the browse mode commands are attached, and attach them if not.

        The weak set check comes first so this costs almost nothing on repeat
        focus events, and nothing here performs input or output.
        """
        try:
            self._ensureBufferCommands(obj)
        except Exception:
            logError("Checking the tree interceptor raised")
        try:
            self._rememberForeignEdgePage(obj)
        except Exception:
            logError("Noting the foreign Edge page raised")
        try:
            self._attachToBrowserStartedElsewhere(obj)
        except Exception:
            logError("Looking for a browser started elsewhere raised")
        nextHandler()

    def _attachToBrowserStartedElsewhere(self, obj):
        """Notice a HomerView browser that something other than NVDA started.

        THE DESKTOP SHORTCUT IS WHY THIS EXISTS. Alt+Control+Shift+H runs
        HomerView.exe, which starts the browser or brings it back, and NVDA is
        not involved. Without this, NVDA would not know that browser was there
        until the next time it was asked to do something, and the first thing
        the reader tries is usually a HomerView key, which would be refused
        because the process is not recognised as HomerView's.

        NVDA NEVER NEEDED TO BE THE ONE THAT STARTED IT. The protocol is a
        local socket found through the port file, and the identity comes from
        the browser itself through SystemInfo.getProcessInfo, so being the
        parent process was never part of how any of this works. taskAttach
        already reconnects to a browser left by an earlier NVDA session; this
        is the same thing at a different moment.

        WHERE THE COST IS KEPT DOWN, because a focus event fires constantly.
        Four cheap tests come first, in order: already connected, no browser
        in focus, this process is already known, and nothing new in the port
        file since the last look. Only then is anything queued, and the queue
        is what does the waiting -- nothing here touches the network, and
        nothing here waits for anything.

        This is deliberately NOT in the identity test. That one runs for every
        object NVDA creates and must stay an integer set lookup with no
        input or output of any kind.
        """
        if service.isConnected():
            return
        if self._focusAppName() != self._chosenBrowserName():
            return
        try:
            iProcessId = getattr(obj, "processID", 0)
        except Exception:
            return
        if iProcessId and iProcessId in service.setProcessIds:
            return
        # The port file is the evidence that a browser of ours is running. Its
        # modified time is checked rather than its contents, so a browser that
        # has come and gone is not probed twice for the same file.
        try:
            pathPort = service.edgeManager.pathPortFile
            if not pathPort.is_file():
                return
            nStamp = pathPort.stat().st_mtime
        except Exception:
            return
        if getattr(self, "_nPortFileSeen", 0) == nStamp:
            return
        self._nPortFileSeen = nStamp
        homerLog.info(
            "A browser of ours is in front and is not one HomerView started, "
            "so an attach is queued"
        )
        service.submit("attach", service.taskAttach)

    def _rememberForeignEdgePage(self, obj):

        """Note the address of an Edge page that HomerView did not open.

        There is no way to give a running browser a debugging connection, so the
        best that can be done is to carry the user's place across when HomerView
        does open its own window. This reads one property and performs no input
        or output, so it is safe on the thread that drives speech.
        """
        try:
            sAppName = (getattr(getattr(obj, "appModule", None), "appName", "") or "").lower()
            if sAppName != "msedge":
                return
            if service.isHomerViewProcess(getattr(obj, "processID", 0)):
                return
            treeInterceptor = getattr(obj, "treeInterceptor", None)
            if not treeInterceptor:
                return
            sAddress = (getattr(treeInterceptor, "documentConstantIdentifier", "") or "").strip()
            if "://" not in sAddress or sAddress == service.sForeignEdgeUrl:
                return
            service.sForeignEdgeUrl = sAddress
            homerLog.info(
                "Noted an Edge page HomerView did not open, in case it should be carried "
                f"across on the next launch: {abbreviate(sAddress, 300)}"
            )
        except Exception:
            logError("The foreign Edge address could not be noted")

    def _ensureBufferCommands(self, obj):
        treeInterceptor = getattr(obj, "treeInterceptor", None)
        if not treeInterceptor:
            return
        try:
            if treeInterceptor in self.setInterceptorsSeen:
                return
        except TypeError:
            # Not weak referenceable. Binding twice is harmless, so continue.
            pass
        if not service.isHomerViewObject(obj):
            return
        try:
            self.setInterceptorsSeen.add(treeInterceptor)
        except TypeError:
            pass
        homerLog.info(
            "Tree interceptor for a HomerView page: method resolution order is "
            f"{[cls.__name__ for cls in type(treeInterceptor).__mro__]}"
        )
        if isinstance(treeInterceptor, HomerViewBuffer):
            homerLog.info("Preferred route used: the composed class is in effect")
            self._logBoundGestures(treeInterceptor)
            return
        homerLog.warning(
            "The composed class did not take effect, so the fallback route is being used. "
            "The two browse mode commands will work but will not appear in Input Gestures."
        )
        bindFallbackGestures(treeInterceptor)
        self._logBoundGestures(treeInterceptor)

    def _logBoundGestures(self, treeInterceptor):
        """Record the gesture map, so a missing binding is visible immediately."""
        try:
            dMap = getattr(treeInterceptor, "_gestureMap", None) or {}
            lHomer = sorted(
                f"{sKey} -> {getattr(vScript, '__name__', vScript)}"
                for sKey, vScript in dMap.items()
                if hasattr(HomerViewBuffer, getattr(vScript, "__name__", "") or "")
            )
            homerLog.info(f"HomerView gestures bound on this page: {len(lHomer)}")
            for sLine in lHomer:
                homerLog.debug(f"  bound {sLine}")
            lOther = len(dMap) - len(lHomer)
            homerLog.debug(f"Other gestures bound by NVDA on this buffer: {lOther}")
        except Exception:
            logError("The gesture map could not be recorded")

    @script(
        # Translators: Input help mode message for Launch HomerView.
        description=_("Launches or reconnects the HomerView copy of Microsoft Edge. H for HomerView, and it works anywhere because nothing is running yet."),
        category="HomerView",
        gesture="kb:alt+control+shift+h",
    )
    def script_launchHomerView(self, gesture):
        homerLog.info("Command: launch or reconnect")
        # Translators: Reported while HomerView Edge is starting.
        ui.message(_("Launching HomerView"))
        service.submit(
            "launch",
            service.taskLaunch,
            self._reportLaunched,
            self._reportError,
        )

    @script(
        # Translators: Input help mode message for Report Connection.
        description=_("Says whether HomerView is connected to the browser, and how."),
        category="HomerView",
    )
    def script_reportConnection(self, gesture):
        homerLog.info("Command: report the connection status")
        if service.isConnected():
            homerLog.info(
                f"Connected on port {service.iPort} with process identifiers "
                f"{sorted(service.setProcessIds)}"
            )
            # Translators: Reported when HomerView has a working connection.
            ui.message(_("HomerView is connected on port {port}").format(port=service.iPort))
        else:
            homerLog.info("Not connected")
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))

    @script(
        # Translators: Input help mode message for Dismiss Dialog.
        description=_("Closes a browser dialog that is blocking the window. D for Dismiss, and it works anywhere because a dialog is what has the focus."),
        category="HomerView",
        gesture="kb:alt+shift+d",
    )
    def script_dismissDialog(self, gesture):
        homerLog.info("Command: dismiss a blocking dialog")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        service.submit("closeDialogs", service.taskCloseDialogs, self._reportDialogsClosed, self._reportError)

    @script(
        # Translators: Input help mode message for List Names.
        description=_(
            "Lists the people, places, organizations and dates a page mentions, "
            "saved as Names.htm in the page's folder and opened. A rule-based "
            "engine reads the text, so it guesses; the report says so."
        ),
        category="HomerView",
        gesture="kb:alt+n",
    )
    def script_listNames(self, gesture):
        homerLog.info("Command: list names")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        # Translators: Reported while the page is read for names.
        ui.message(_("Reading names"))
        service.submit(
            "listNames",
            service.taskListNames,
            self._reportListNames,
            self._reportError,
        )

    def _reportListNames(self, dSummary):
        """One spoken line: the list has just been opened in a tab of its own.

        A message box in front of it would take the focus away from the thing
        itself, which is the same rule the accessibility reports follow.
        """
        dCounts = dSummary.get("counts", {}) or {}
        sFound = ", ".join(
            f"{iCount} {sHeading.lower()}" for sHeading, iCount in dCounts.items()
        )
        # Translators: Reported after the names on a page have been listed.
        ui.message(
            _("{found}. Saved as Names.htm in {folder}.").format(
                # The folder's last part, without importing pathlib into a
                # module that has managed without it.
                folder=os.path.basename(dSummary.get("folder", "")),
                found=sFound,
            )
        )

    @script(
        # Translators: Input help mode message for Find Contacts.
        description=_(
            "Finds who to tell about this site: email addresses, the "
            "accessibility statement, contact pages and social media. Looks at "
            "this page, the home page, and the addresses a statement usually "
            "lives at."
        ),
        category="HomerView",
        gesture="kb:alt+shift+c",
    )
    def script_findContacts(self, gesture):
        homerLog.info("Command: find contacts")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        # Translators: Reported while contact discovery is running.
        ui.message(_("Finding contacts"))
        service.submit(
            "findContacts",
            service.taskFindContacts,
            self._reportFindContacts,
            self._reportError,
        )

    def _reportFindContacts(self, dSummary):
        """Show the channels, as the JAWS side does.

        Shown rather than spoken: this is a list of addresses to read at your
        own pace and copy from, not a sentence.
        """
        dContacts = dSummary.get("contacts", {}) or {}
        lLines = ["Who to tell about " + (dSummary.get("pageUrl") or "")]
        if dContacts.get("statement"):
            lLines += ["", "Accessibility statement", dContacts["statement"]]
        for sKey, sHeading in (
            ("mailto", "Email"),
            ("accessibility", "Accessibility pages"),
            ("contact", "Contact pages"),
            ("social", "Social media"),
        ):
            lValues = dContacts.get(sKey) or []
            if lValues:
                lLines += ["", sHeading] + [str(v) for v in lValues[:12]]
        if len(lLines) == 1:
            # Translators: Reported when no contact channel could be found.
            ui.message(_("No contacts found"))
            return
        # A buffer, not a message box: a list of addresses to read at your
        # own pace and copy from, which is what the JAWS side puts in its
        # user buffer.
        output.buffer(_("HomerView contacts"), lLines)

    @script(
        # Translators: Input help mode message for Report Accessibility.
        description=_(
            "Tests the page and writes a report addressed to whoever publishes "
            "the site. Reached by Check Accessibility once an engine is chosen."
        ),
        category="HomerView",
    )
    def script_accessibilityReport(self, gesture):
        homerLog.info("Command: accessibility report")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        # Translators: Reported while the accessibility test is running.
        ui.message(_("Checking"))
        service.submit(
            "accessibilityReport",
            service.taskAccessibilityReport,
            self._reportAccessibilityReport,
            self._reportError,
        )

    @script(
        # Translators: Input help mode message for Check with Axe.
        description=_("Tests the page with Deque's axe-core engine. Offered by Check Accessibility."),
        category="HomerView",
    )
    def script_runAxe(self, gesture):
        homerLog.info("Command: run axe-core")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        # Translators: Reported while the accessibility test is running.
        ui.message(_("Checking with axe"))
        service.submit("runAxe", service.taskRunAxe, self._reportAxeResults, self._reportError)

    @script(
        # Translators: Input help mode message for Explore Page.
        description=_("Describes how the page is laid out, including what a sighted person can see that your reading order never mentions. E for Explore; Y is a second key because NVDA leaves it free."),
        category="HomerView",
        speakOnDemand=True,
    )
    def script_explorePage(self, gesture):
        homerLog.info("Command: explore the page")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        # Translators: Reported while the page structure is analysed.
        ui.message(_("Exploring"))
        service.submit(
            "explorePage", service.taskExplorePage, self._showPageSummary, self._reportError
        )

    @script(
        # Translators: Input help mode message for Extract Main Content.
        description=_("Extracts the readable part of the page into a page of its own that you can search, save or send. F9 is Edge's own reading view, and Shift+F9 is HomerView's, which works on pages Edge will not."),
        category="HomerView",
        gesture="kb:shift+f9",
    )
    def script_extractMainContent(self, gesture):
        homerLog.info("Command: extract the main content")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        # Translators: Reported while the readable part of the page is found.
        ui.message(_("Extracting"))
        service.submit(
            "extractMainContent",
            service.taskExtractMainContent,
            self._reportMainContent,
            self._reportError,
        )

    @script(
        # Translators: Input help mode message for Page Folder.
        description=_(
            "Open this page's folder in File Explorer, to browse what was saved from "
            "it. Nothing is created: if nothing has been saved from this page, it says "
            "so. Alt+Shift+F, beside Alt+Shift+W which fills the folder; Alt+Backslash, as Open in Explorer "
            "in every Homer app."
        ),
        category="HomerView",
        gestures=["kb:alt+shift+f", "kb:alt+\\"],
    )
    def script_openPageFolder(self, gesture):
        homerLog.info("Command: open the page folder")
        from . import homerCommands

        lbc.afterScript(lambda: homerCommands.openPageFolder(
            getattr(api.getFocusObject(), "treeInterceptor", None)))

    @script(
        # Translators: Input help mode message for Page Folder in FileDir.
        description=_("Open this page's folder in FileDir, to work with what was saved from it. "
                      "Control+Shift+Backslash, as Show in FileDir in DbDo and EdSharp."),
        category="HomerView",
        gesture="kb:control+shift+\\",
    )
    def script_showPageFolderInFileDir(self, gesture):
        homerLog.info("Command: show the page folder in FileDir")
        from . import homerCommands

        lbc.afterScript(homerCommands.showPageFolderInFileDir)

    @script(
        # Translators: Input help mode message for Open Saved Page in EdSharp.
        description=_("Open a saved or extracted copy of this page in EdSharp; with none saved, offer to make one."),
        category="HomerView",
    )
    def script_openSavedPageInEdSharp(self, gesture):
        homerLog.info("Command: open a saved copy of the page in EdSharp")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        lbc.afterScript(self._openSavedPageNow)

    def _openSavedPageNow(self):
        """One copy opens at once; several are offered newest first; none brings the two ways to make one. Nothing
        is converted or overwritten: the choice of saving runs Save Page itself, which asks for its own file name."""
        from . import homerCommands

        try:
            lCopies = homerCommands.savedPageCopies()
        except Exception:
            logError("The saved copies of the page could not be found")
            lCopies = []
        if len(lCopies) == 1:
            homerCommands.openSavedPageInEdSharp(lCopies[0])
            return
        if lCopies:
            sChoice = lbc.dialogChoose(
                # Translators: Title of the dialog choosing a saved copy of the page.
                _("Open Saved Page in EdSharp"),
                # Translators: Prompt above the saved copies, newest first.
                _("Saved copies of this page, newest first."),
                [f"{p.name} - {p.parent.name}" for p in lCopies],
            )
            if not sChoice:
                homerLog.info("Open saved page in EdSharp cancelled")
                return
            for pathCopy in lCopies:
                if sChoice == f"{pathCopy.name} - {pathCopy.parent.name}":
                    homerCommands.openSavedPageInEdSharp(pathCopy)
                    return
            return
        # Translators: The choice that saves the page before EdSharp can open it.
        sSave = _("Save Page first")
        # Translators: The choice that extracts the main content before EdSharp can open it.
        sExtract = _("Extract Main Content first")
        sChoice = lbc.dialogChoose(
            # Translators: Title of the dialog offered when nothing has been saved from the page.
            _("Open Saved Page in EdSharp"),
            # Translators: Prompt when the page has no saved copy yet.
            _("Nothing has been saved from this page yet. Make a copy first, then run this command again."),
            [sSave, sExtract],
        )
        homerLog.info(f"Open saved page in EdSharp, nothing saved: chose {sChoice!r}")
        if sChoice == sSave:
            self._saveAsNow()
        elif sChoice == sExtract:
            self.script_extractMainContent(None)

    @script(
        # Translators: Input help mode message for Web Download.
        description=_("Pick files to download from a web page, on the key EdSharp uses for it."),
        category="HomerView",
        gesture="kb:alt+shift+w",
    )
    def script_downloadFiles(self, gesture):
        homerLog.info("Command: download files")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        # Translators: Reported while the page's links are examined.
        ui.message(_("Scanning links"))
        service.submit(
            "analyseLinks",
            service.taskAnalyseLinks,
            self._askWhichExtensions,
            self._reportError,
        )

    @script(
        # Translators: Input help mode message for Alternate Menu.
        description=_("Present all commands in a single, alphabetized list. F10 opens a menu bar in Windows, and this is the menu HomerView has instead."),
        category="HomerView",
        gesture="kb:alt+f10",
    )
    def script_alternateMenu(self, gesture):
        """The menu, on one key that always works.

        There was a second, shorter key, Alt+F10, bound inside a HomerView page
        in the Homer tradition. It has been removed, and the reasoning is worth
        recording because brevity is usually the right call and here it is not.

        This is the command a person reaches for when they do not know what
        they are looking for. A key that answers in a page and does nothing in
        the address bar is indistinguishable, from the keyboard, from a key
        that is broken; and a discovery command that appears broken is worse
        than a longer one that never is. This project has watched that exact
        failure more than once, with a command silently out of scope and a
        tester reasonably concluding it did not work.

        So there is one key. It carries the NVDA modifier, which means NVDA
        takes it before any program sees it, so it works in the address bar, in
        a form field, in another application, and before Microsoft Edge has
        been started at all.

        Alt+F10 exists inside a HomerView page, matching the Homer interface.
        This one works everywhere, including before Edge has been launched,
        because a list of commands is no use if finding it needs a command.
        """
        homerLog.info("Command: alternate menu, from anywhere")
        logThreadContext("Alternate menu")
        lEntries = []
        treeInterceptor = getattr(api.getFocusObject(), "treeInterceptor", None)
        if isinstance(treeInterceptor, HomerViewBuffer):
            homerLog.info("A HomerView page has focus, so page commands are included")
            lEntries = treeInterceptor.buildCommandEntries()
        else:
            homerLog.info("No HomerView page has focus, so only global commands are listed")
            lEntries = service.buildGlobalCommandEntries()
            lEntries.append(
                alternateMenu.CommandEntry(
                    # Translators: Shown in the menu when no HomerView page has focus.
                    _("Page commands are not listed"), "",
                    _(
                        "The reading, selection, search and clipboard commands exist only "
                        "inside a HomerView page, and the commands that act on a page are "
                        "left out until there is one. Choose Launch HomerView Edge above, "
                        "then open this menu again from the page that opens."
                    ),
                    lambda: None, "Anywhere",
                )
            )
        alternateMenu.showAlternateMenu(lEntries)

    @script(
        # Translators: Input help mode message for Open Document.
        description=_("Opens a Word file, spreadsheet, slide deck, PDF or ebook, converting it to a page so every command here works on it. Control+O opens in every program; this one opens more."),
        category="HomerView",
    )
    def script_openOtherFormat(self, gesture):
        # Deferred like every other dialog, so NVDA has finished the script
        # before the file picker opens and can therefore announce it.
        lbc.afterScript(self._openOtherFormatNow)

    def _openOtherFormatNow(self):
        homerLog.info("Command: open another format")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not started. Press Alt+Control+Shift+H"))
            return
        def onPath(sPath):
            if not sPath:
                homerLog.info("Open cancelled")
                return
            # Translators: Reported while a document is converted and opened.
            ui.message(_("Opening {name}").format(name=os.path.basename(sPath)))
            service.submit(
                "openOtherFormat",
                service.makeOpenFileTask(sPath),
                self._reportOpened,
                self._reportError,
            )

        lbc.dialogOpenFile(
            # Translators: Title of the dialog for opening a document.
            _("Open a document in HomerView"), "", convert.buildOpenWildcard(),
            functionDone=onPath,
        )

    @script(
        # Translators: Input help mode message for Save Page.
        description=_("Saves the page in any of nine formats. Control+S saves in every program; this one saves more ways."),
        category="HomerView",
        gestures=['kb:control+s'],
    )
    def script_saveAs(self, gesture):
        homerLog.info("Command: save as")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not connected"))
            return
        lbc.afterScript(self._saveAsNow)

    def _saveAsNow(self):
        lLabels = [f"{sExtension} - {sText}" for sExtension, sText in convert.dSaveFormats.items()]
        sChoice = lbc.dialogChoose(
            # Translators: Title of the dialog choosing a save format.
            _("Save the page as"),
            # Translators: Prompt in the save format dialog.
            _("All three keep the page as it stands now, after any script has run."),
            lLabels,
        )
        if not sChoice:
            homerLog.info("Save cancelled at the format choice")
            return
        sFormat = sChoice.split(" - ")[0].strip()
        sExtension = sFormat if sFormat != "dom.htm" else "dom.htm"
        sSuggested = f"page.{sExtension}"
        try:
            obj = api.getFocusObject()
            sTitle = (getattr(getattr(obj, "treeInterceptor", None), "rootNVDAObject", None) or obj)
            sName = (getattr(sTitle, "name", "") or "").strip()
            if sName:
                sSuggested = "".join(c for c in sName if c not in '\\/*?:"<>|')[:80] + f".{sExtension}"
        except Exception:
            pass
        sPath = lbc.dialogSaveFile(
            # Translators: Title of the dialog for saving the page.
            _("Save the HomerView page"),
            str(paths.getDownloadsFolder() / sSuggested),
            f"{sExtension} files (*.{sExtension})|*.{sExtension}|All files (*.*)|*.*",
        )
        if not sPath:
            homerLog.info("Save cancelled at the file dialog")
            return
        # Translators: Reported while the page is being saved.
        ui.message(_("Saving"))
        service.submit(
            "saveAs",
            service.makeSaveAsTask("", sPath, sFormat),
            self._reportSaved,
            self._reportError,
        )

    @script(
        # Translators: Input help mode message for Recent Pages.
        description=_("Open a page from the list of those recently used, on the key EdSharp uses for its recent files."),
        category="HomerView",
        gesture="kb:alt+r",
    )
    def script_recentPages(self, gesture):
        homerLog.info("Command: recent pages")
        lRows = history.recent("", 60)
        dStore = history.describe()
        lParts = ["<h1>Recently opened</h1>"]
        lParts.append(
            f"<p>{len(lRows)} entries, newest first, from "
            f"{selfTest.escape(dStore.get('path', ''))}.</p>"
        )
        if not lRows:
            lParts.append("<p>Nothing has been recorded yet in this installation.</p>")
        else:
            # A list rather than a table. The reader is using a screen reader,
            # and a list is quicker to move through than four columns of which
            # three are usually the same.
            lParts.append("<ul>")
            for dRow in lRows:
                sWhen = str(dRow.get("recordedUtc", ""))[:16].replace("T", " at ")
                sTitle = str(dRow.get("title", "")).strip()
                sAddress = str(dRow.get("address", "")).strip()
                sKind = str(dRow.get("kind", "")).replace("Opened", " opened").replace(
                    "Viewed", " viewed").replace("Information", " information").replace(
                    "Scan", " scan")
                lPieces = [selfTest.escape(sTitle or sAddress or "untitled")]
                if sAddress and sTitle:
                    lPieces.append(
                        f'<a href="{selfTest.escape(sAddress)}">'
                        f"{selfTest.escape(sAddress)}</a>")
                lPieces.append(selfTest.escape(f"{sKind}, {sWhen}"))
                lParts.append("<li>" + "<br>".join(lPieces) + "</li>")
            lParts.append("</ul>")
        # Translators: Title of the history window.
        sTitle = _("HomerView history")
        output.show("\n".join(lParts), sTitle)

    @script(
        # Translators: Input help mode message for Say Address Anywhere.
        description=_("Says the web address from anywhere in the window, including the address bar."),
        category="HomerView",
        gesture="kb:NVDA+alt+u",
        speakOnDemand=True,
    )
    def script_reportAddressAnywhere(self, gesture):
        """Report the address when the browse mode command cannot.

        A command bound to the browse mode document only exists while that
        document has focus and is in browse mode. Press it from the address
        bar, from a toolbar, or from inside a form field in focus mode, and it
        never reaches the buffer at all: nothing runs, so nothing is spoken,
        and the key looks broken rather than inapplicable.

        This is the same command bound a second time, on the global plugin,
        where it is reached whatever has focus. It asks the browser rather than
        the buffer, so it works from anywhere in the window. It exists only
        while Microsoft Edge has focus, so it shadows nothing elsewhere.
        """
        homerLog.info("Command: report the page address, from anywhere")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not started. Press Alt+Control+Shift+H"))
            return
        service.submit(
            "activePageUrl",
            service.taskActivePageUrl,
            lambda sUrl: ui.message(sUrl or _("No address")),
            lambda exception: ui.message(_("No address")),
        )

    @script(
        # Translators: Input help mode message for Submit Form.
        description=_("Submits the form you are filling in, from any field in it, so you need not find the button."),
        category="HomerView",
        gesture="kb:control+enter",
    )
    def script_submitForm(self, gesture):
        homerCommandsModule.submitForm()

    @script(
        # Translators: Input help mode message for Consult Copilot.
        description=_("Copies the page text and opens Edge's Copilot sidebar, ready for a question. C for Copilot."),
        category="HomerView",
        gesture="kb:NVDA+alt+c",
    )
    def script_openCopilot(self, gesture):
        homerLog.info("Command: open Copilot")
        if not service.isConnected():
            # Translators: Reported when HomerView has no connection.
            ui.message(_("Not started. Press Alt+Control+Shift+H"))
            return
        # Translators: Reported while Copilot is opened.
        ui.message(_("Opening Copilot"))
        service.submit("openCopilot", service.taskOpenCopilot, self._reportCopilot,
                       self._reportError)

    def _reportCopilot(self, dContext):
        homerLog.info(f"Copilot: {dContext}")
        if not dContext.get("sent"):
            # Translators: Reported when the Copilot shortcut could not be sent.
            ui.message(_("Copilot did not open"))
            return
        # Translators: Reported after opening Copilot. The placeholder is a count.
        ui.message(
            _("Copilot opened. {characters} characters of the page are on the clipboard, "
              "ready to paste with Control+V.").format(characters=dContext.get("characters", 0))
        )

    @script(
        # Translators: Input help mode message for Quick Start.
        description=_("Open the first ten minutes of HomerView, for somebody new to it."),
        category="HomerView",
        gesture="kb:alt+shift+f1",
    )
    def script_openQuickStart(self, gesture):
        documents.openDocument("readMe")



    # THE HOTKEYS DOCUMENT HAS NO KEY (10 November 2026), as in every Homer app: Control+Shift+F1 opens the History of
    # Changes, and Hotkey Summary, on the Alternate Menu, lists every key. The document stays on the menu.
    @script(
        # Translators: Input help mode message for Hotkeys.
        description=_("Open every HomerView command with its keys."),
        category="HomerView",
    )
    def script_openHotkeys(self, gesture):
        documents.openDocument("hotkeys")

    @script(
        # Translators: Input help mode message for Developer Guide.
        description=_("Open the guide for developers."),
        category="HomerView",
    )
    def script_openDeveloperNotes(self, gesture):
        documents.openDocument("developer")

    @script(
        # Translators: Input help mode message for Elevate Version.
        description=_("Checks whether a newer HomerView exists and installs it."),
        category="HomerView",
        gestures=['kb:control+f11', 'kb:NVDA+alt+f11'],
    )
    def script_elevateVersion(self, gesture):
        homerCommandsModule.elevateVersion()

    @script(
        # Translators: Input help mode message for Query Web.
        description=_("Looks something up using free services that need no account: a definition, a place, the weather, a book. Q for Query."),
        category="HomerView",
        gestures=['kb:alt+q', 'kb:NVDA+alt+q'],
    )
    def script_webUtilities(self, gesture):
        homerCommandsModule.webUtilities()

    @script(
        # Translators: Input help mode message for Self Test.
        description=_("Checks that all three ways of reaching the browser are working."),
        category="HomerView",
    )
    def script_selfTest(self, gesture):
        homerLog.info("Command: self test")
        obj = api.getFocusObject()
        treeInterceptor = getattr(obj, "treeInterceptor", None)
        lUi, bUi, lBuffer, bBuffer = selfTest.runNvdaSide(treeInterceptor)
        self._dSelfTest = {
            _("The browser window, through NVDA objects and the Windows API"): (lUi, bUi),
            _("The page as NVDA built it, through browse mode"): (lBuffer, bBuffer),
        }
        if not service.isConnected():
            self._dSelfTest[_("The page through the DevTools Protocol")] = (
                [("Result", needsHomerView)], False
            )
            self._showSelfTest(None)
            return
        # Translators: Reported while the self test runs.
        ui.message(_("Testing"))
        service.submit("selfTest", service.taskSelfTest, self._showSelfTest, self._reportError)

    def _showSelfTest(self, tProtocol):
        if tProtocol:
            lFindings, bQuery, bAction = tProtocol
            self._dSelfTest[_("The protocol, asking the browser")] = (lFindings, bQuery)
            self._dSelfTest[_("The protocol, acting on the browser")] = (
                [("Result", "an input event was accepted" if bAction else "no input event was accepted")],
                bAction,
            )
        sHtml = selfTest.buildReportHtml(self._dSelfTest)
        # Translators: Title of the self test window.
        sTitle = _("HomerView self test")
        output.show(sHtml, sTitle)

    @script(
        # Translators: Input help mode message for Hotkey Document.
        description=_("Open the shipped list of every command, key and description. Hotkey Summary, on the Alternate Menu, builds the same list from the program itself; this opens the copy that came with it."),
        category="HomerView",
    )
    def script_openHotkeyDocument(self, gesture):
        documents.openDocument("hotkeys")

    @script(
        # Translators: Input help mode message for Announcement.
        description=_("Open the announcement of this version."),
        category="HomerView",
    )
    def script_openAnnouncement(self, gesture):
        documents.openDocument("announce")

    @script(
        # Translators: Input help mode message for Log to Clipboard.
        description=_("Copy the HomerView log to the clipboard as a file, so Control+V "
                      "attaches it to an email rather than typing its name into one. "
                      "L for Log. Control+F12 is the key every Homer app uses for it."),
        category="HomerView",
        gestures=["kb:control+f12", "kb:alt+shift+l"],
    )
    def script_logToClipboard(self, gesture):
        """Put the log on the clipboard as a file rather than as its name."""
        from . import logger
        from . import pathClipboard

        if not logger.pathLogFile or not logger.pathLogFile.exists():
            # Translators: Reported when there is no log to copy.
            ui.message(_("No log yet"))
            return
        # Flushed first, so what gets attached includes whatever happened up to
        # the moment of asking, which is usually the part that matters.
        logger.flushLog()
        if pathClipboard.copyPaths([logger.pathLogFile]):
            # Translators: Reported after the log is put on the clipboard.
            ui.message(_("Log on the clipboard"))
        else:
            # Translators: Reported when the clipboard would not take the file.
            ui.message(_("Clipboard refused"))

    @script(
        # Translators: Input help mode message for Choose Active Browsers.
        description=_("Choose which other installed browsers HomerView's keys work in. On the menu; no key."),
        category="HomerView",
    )
    def script_chooseActiveBrowsers(self, gesture):
        homerLog.info("Command: choose the active browsers")
        from . import browserDialog
        from .homer import lbc

        # After the script returns, as every dialog here does.
        lbc.afterScript(lambda: wx.CallAfter(browserDialog.chooseActiveBrowsers))

    @script(
        # Translators: Input help mode message for Choose Browser.
        description=_("Choose which Chromium browser HomerView drives, from the ones installed here."),
        category="HomerView",
        gesture="kb:alt+shift+b",
    )
    def script_chooseBrowser(self, gesture):
        homerLog.info("Command: choose the browser")
        from . import browserDialog
        from .homer import lbc

        # AFTER THE SCRIPT RETURNS, which is the rule every dialog here
        # follows. A dialog opened during a script leaves NVDA believing focus
        # is still in the page, and the arrow keys go on driving the page
        # underneath while the dialog sits open and silent.
        lbc.afterScript(lambda: wx.CallAfter(browserDialog.chooseBrowser))

    @script(
        # Translators: Input help mode message for HomerView Settings.
        description=_("Open the HomerView settings file, where every preference lives."),
        category="HomerView",
        # ALT+SHIFT+E, AS THE TABLE AND THE SUITE SAY (15 November 2026, the keyboard audit's HV01): this said Alt+Shift+S,
        # so under NVDA Edit Settings answered a key no document named, and Alt+Shift+E did nothing.
        gesture="kb:alt+shift+e",
    )
    def script_openSettings(self, gesture):
        homerLog.info("Command: open the settings file")
        from . import settings

        pathSettings = settings.ensureSettings()
        ui.message(str(pathSettings))
        try:
            os.startfile(str(pathSettings))
        except OSError:
            logError(f"The settings file could not be opened: {pathSettings}")
            # Translators: Reported when Windows would not open the settings file.
            ui.message(_("Windows would not open the settings file"))

    @script(
        # Translators: Input help mode message for Session Log.
        description=_("Open a copy of this session's log, for working out what went wrong."),
        category="HomerView",
        gesture="kb:control+shift+l",
    )
    def script_openLog(self, gesture):
        homerLog.info("Command: open the log file")
        if not logger.pathLogFile:
            # Translators: Reported when no log file could be created.
            ui.message(_("No log"))
            return
        ui.message(str(logger.pathLogFile))
        try:
            # A copy, not the file itself. HomerView holds the log open for
            # writing for as long as NVDA is running, and an editor that asks
            # Windows for exclusive read cannot open it while that handle
            # exists. EdSharp is one such editor, and it fails with a stack
            # trace that says the file is in use by another process, which is
            # true and unhelpful.
            #
            # Copying costs a few milliseconds and removes the question. The
            # copy is named for the moment it was taken, so two of them can sit
            # side by side, and it goes in the temporary folder that Windows
            # clears on its own.
            import shutil
            import time as timeModule

            from . import paths as pathsModule

            logger.flushLog()
            pathCopy = (pathsModule.getTempFolder()
                        / f"HomerView-{timeModule.strftime('%Y%m%d-%H%M%S')}.log")
            try:
                shutil.copyfile(str(logger.pathLogFile), str(pathCopy))
                homerLog.info(f"Opening a copy of the log at {pathCopy}")
                os.startfile(str(pathCopy))
            except OSError:
                logError("The log could not be copied, so the original is being opened")
                os.startfile(str(logger.pathLogFile))
        except Exception:
            logError("Opening the log file raised")

    def _reportAxeResults(self, dSummary):
        dCounts = dSummary.get("counts", {})
        homerLog.info(f"axe-core finished: {dSummary}")
        # Translators: Reported after an accessibility test. The placeholders are
        # counts of axe-core results and the file the results were saved to.
        ui.message(
            _(
                "{violations} violations, {incomplete} needing review, {passes} passes. "
                "Saved to {path}"
            ).format(
                incomplete=dCounts.get("incomplete", 0),
                passes=dCounts.get("passes", 0),
                path=dSummary.get("path", ""),
                violations=dCounts.get("violations", 0),
            )
        )

    def _reportAccessibilityReport(self, dSummary):
        dCounts = dSummary.get("counts", {})
        dContacts = dSummary.get("contacts", {})
        iChannels = (
            dContacts.get("mailto", 0)
            + dContacts.get("accessibility", 0)
            + dContacts.get("contact", 0)
            + dContacts.get("social", 0)
        )
        homerLog.info(f"Report reported to the user: {dSummary}")
        # Translators: Reported after an accessibility report is generated.
        ui.message(
            _(
                "{violations} violations, {incomplete} needing review. "
                "{channels} reporting channels found. Report opened in a new tab."
            ).format(
                channels=iChannels,
                incomplete=dCounts.get("incomplete", 0),
                violations=dCounts.get("violations", 0),
            )
            if dSummary.get("opened")
            # Translators: Reported when the report was written but not opened.
            else _(
                "{violations} violations, {incomplete} needing review. "
                "{channels} reporting channels found. Saved to {path}"
            ).format(
                channels=iChannels,
                incomplete=dCounts.get("incomplete", 0),
                path=dSummary.get("reportPath", ""),
                violations=dCounts.get("violations", 0),
            )
        )

    def _showPageSummary(self, dSummary):
        """Put the summary in NVDA's browseable message window.

        This is NVDA's counterpart to the JAWS Results Viewer: a virtual
        document that can be read with the usual browse mode keys and closed
        with Escape.
        """
        homerLog.info(
            f"Page summary ready for {abbreviate(dSummary.get('title', ''), 120)}, "
            f"{dSummary.get('regions')} landmarks, {dSummary.get('visualCount')} visual notes"
        )
        # Translators: Title of the page summary window.
        sTitle = _("HomerView page explorer")
        try:
            ui.browseableMessage(dSummary["html"], sTitle, True)
        except TypeError:
            # Older signatures take the arguments by keyword only.
            ui.browseableMessage(dSummary["html"], title=sTitle, isHtml=True)

    def _announceDownload(self, sName):
        """Speak one file name from the worker thread."""
        wx.CallAfter(ui.message, sName)

    def _reportMainContent(self, dSummary):
        homerLog.info(f"Main content extracted: {dSummary}")
        try:
            service.openInTab(dSummary["pathUri"])
        except Exception:
            logError("Could not open the extracted document in a tab")
            ui.message(dSummary.get("path", ""))
            return
        # Translators: Reported after extracting the readable part of a page.
        ui.message(
            _("Main content extracted, {characters} characters, opened in a new tab").format(
                characters=dSummary.get("characters", 0)
            )
        )

    def _askWhichExtensions(self, dAnalysis):
        """Show what was found, then let the user say which types to fetch.

        Two fields rather than one prompt. What was found runs to a dozen lines
        or more and belongs in a box a reader can move through by line;
        squeezed into a prompt above a text box it becomes one long sentence
        that has to be heard in a single breath.

        The editable field holds the extensions alone, alphabetically and
        without counts, because it is a list to be edited rather than a report
        to be read. Counts in a field the user types into would only have to be
        deleted before the field was usable.
        """
        import wx

        from .homer import lbc as lbcModule

        lExtensions = dAnalysis.get("extensions") or []
        if not lExtensions:
            # Translators: Reported when a page links to no downloadable files.
            ui.message(_("No files linked"))
            return
        dCounts = dAnalysis.get("counts") or {}
        lDefault = dAnalysis.get("default") or lExtensions

        lFound = [
            # Translators: First line of the box listing what was found. The
            # placeholder is how many files were found.
            _("{count} files are linked from this page.").format(
                count=len(dAnalysis.get("links") or [])),
            "",
        ]
        lFound.extend(download.describeExtensions(sorted(lExtensions), dCounts))

        dialog = lbcModule.Dialog(sTitle=_("Download linked files"))
        dialog.addMemo(
            # Translators: Label of the read-only list of what was found.
            _("&What this page offers:"),
            "\n".join(lFound), bReadOnly=True, sName="found")
        dialog.addBand()
        dialog.addInputBox(
            # Translators: Label of the editable list of extensions.
            _("&Types to download, separated by spaces:"),
            " ".join(sorted(lDefault)), sName="types",
            sTip=_("Every type found is listed above. Add or remove any of them here. "
                   "A name pattern such as *report*.pdf takes only the files whose names fit it."))
        # TEST FETCH, FROM urlFido (18 December 2026): the same choice, answered
        # with the names that would come, so a pattern can be tried before
        # anything is fetched.
        dialog.addCheckBox(
            # Translators: Label of the check box that lists rather than downloads.
            _("&List the files without downloading them (test fetch)"), False, sName="test")
        dialog.addBand()
        dResults = dialog.complete(["OK", "Cancel"], 0)
        if dResults.get("result") != wx.ID_OK:
            homerLog.info("Download cancelled")
            return

        lChosen = download.parseExtensions(dResults.get("types", ""))
        if not lChosen:
            # Translators: Reported when the user cleared the extension list.
            ui.message(_("No file types were chosen"))
            return
        lLinks = download.chooseLinks(dAnalysis["links"], lChosen)
        iFiles = len(lLinks)
        homerLog.info(f"User chose {lChosen}, {iFiles} files, test fetch {bool(dResults.get('test'))}")
        if not iFiles:
            # Translators: Reported when nothing matched the chosen types.
            ui.message(_("No files matched the types you chose"))
            return
        if dResults.get("test"):
            lLines = [
                # Translators: First line of a test fetch, for one file and for
                # several. The placeholder is how many files would be downloaded.
                _("1 file would be downloaded:") if iFiles == 1
                else _("{count} files would be downloaded:").format(count=iFiles),
            ]
            lLines.extend("  " + download.fileNameForAnnouncement(d) for d in lLinks)
            # Translators: Title of the test fetch results.
            output.lines(_("Test fetch"), lLines)
            return
        # Translators: Reported when downloading starts.
        ui.message(_("Downloading {count} files").format(count=iFiles))
        service.submit(
            "downloadFiles",
            service.makeDownloadTask(dAnalysis, lChosen, self._announceDownload),
            self._reportDownloads,
            self._reportError,
        )

    def _reportDownloads(self, dSummary):
        """Say what arrived and what did not, in one box that can be copied.

        One shape for every outcome. A count spoken and gone is no use when
        eleven files were attempted and one arrived: the reader wants to know
        which, and why the others did not, and to be able to read it twice.
        """
        from . import output

        homerLog.info(f"Downloads finished: {dSummary}")
        iSaved = dSummary.get("saved", 0)
        iFailed = dSummary.get("failed", 0)
        if not iSaved and not iFailed:
            # Translators: Reported when nothing matched the chosen types.
            ui.message(_("No files matched the types you chose"))
            return

        lLines = []
        if iSaved:
            # Translators: Line in the download results. The placeholders are
            # how many files arrived and the folder holding them.
            lLines.append(_("{count} saved to {folder}").format(
                count=iSaved, folder=dSummary.get("folder", "")))
            lNames = [d.get("name", "") for d in (dSummary.get("files") or []) if d.get("name")]
            for sName in lNames[:20]:
                lLines.append("  " + sName)
            if len(lNames) > 20:
                # Translators: Shown when more files arrived than are listed.
                lLines.append(_("  and {count} more").format(count=len(lNames) - 20))
        else:
            # Translators: Line in the download results when nothing arrived.
            lLines.append(_("Nothing was saved."))

        if iFailed:
            lLines.append("")
            # Translators: Line in the download results. The placeholder is how
            # many files did not arrive.
            lLines.append(_("{count} did not arrive:").format(count=iFailed))
            dReasons = dSummary.get("reasons") or {}
            for sReason, iCount in sorted(dReasons.items(), key=lambda tPair: -tPair[1]):
                lLines.append(f"  {iCount}, {sReason}")
            if not dReasons:
                # Translators: Shown when the reasons could not be grouped.
                lLines.append(_("  the log has the detail"))

        output.lines(_("Download results"), lLines)

    def _reportOpened(self, dSummary):
        homerLog.info(f"Opened: {dSummary}")
        if dSummary.get("converted"):
            # Translators: Reported after converting and opening a document.
            ui.message(_("{name} converted and opened").format(name=dSummary.get("name", "")))
        else:
            # Translators: Reported after opening a file the browser reads directly.
            ui.message(_("{name} opened").format(name=dSummary.get("name", "")))

    def _reportSaved(self, dSummary):
        homerLog.info(f"Saved: {dSummary}")
        # Translators: Reported after saving the page.
        ui.message(
            _("Saved {name}, {characters} characters").format(
                characters=dSummary.get("characters", 0), name=dSummary.get("name", "")
            )
        )

    def _reportDialogsClosed(self, lDialogs):
        if not lDialogs:
            # Translators: Reported when no blocking dialog was present.
            ui.message(_("No Microsoft Edge dialog was blocking HomerView"))
            return
        # Translators: Reported after closing blocking dialogs.
        ui.message(_("Closed {count} Microsoft Edge dialog").format(count=len(lDialogs)))

    def _reportLaunched(self, dConnection):
        homerLog.info(f"Launch reported to the user: {dConnection}")
        if dConnection.get("existing"):
            if not dConnection.get("activated"):
                # Translators: Reported when Windows refused to raise the window.
                ui.message(_(
                    "HomerView is already running, but Windows would not bring its window "
                    "forward. Try Alt+Tab."))
            elif not dConnection.get("port"):
                # Translators: Reported when the window is open but unusable.
                ui.message(_(
                    "HomerView window opened, but its connection is gone, so commands will "
                    "not work. Close it and press Alt+Control+Shift+H again."))
            else:
                # Translators: Reported when an existing window was brought forward.
                ui.message(_("HomerView"))
            return
        sCarried = dConnection.get("carried") or ""
        if sCarried:
            # Translators: Reported when the page from another Edge window was
            # reopened in the HomerView window.
            ui.message(_("Reopened the page you were on"))
            return
        lDialogs = dConnection.get("dialogs") or []
        if lDialogs:
            # Translators: Reported when Edge opened a dialog that blocks the window.
            ui.message(
                _(
                    "Microsoft Edge is showing a dialog that may block the address "
                    "bar. Press Alt+Shift+D to close it."
                )
            )
            return
        # NOTHING IS SAID HERE ON PURPOSE.
        #
        # A browser window opening announces itself: NVDA reads the new window
        # and its page, as it does for any other window. Saying "ready" on top
        # of that is a second voice for one event, and it arrives just as the
        # reader is listening for the page. The window IS the confirmation.
        #
        # Every branch above still speaks, because each reports something the
        # window itself cannot: a refused activation, a lost connection, a
        # blocking dialog, a page carried over.
        homerLog.info("Launched; the window will announce itself")

    def _reportError(self, exception):
        homerLog.error(f"Launch failed: {exception}")
        ui.message(str(exception))
