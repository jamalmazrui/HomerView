; HomerView_setup.iss
; Compile with Inno Setup 6.
; Source root and installation destination: C:\HomerView

#define AppName "HomerView"
; THE VERSION COMES FROM ONE PLACE, and it is not this file.
;
; It used to be written here AND in the add-on manifest, and the two were kept
; level by hand. They stopped being level: the manifest said 1.48.3 while the
; documentation described 1.48.5, and tagRelease refused to publish because the
; installer it found on disk carried a version already released. Nothing was
; broken; the release simply did not happen, and the reason was two numbers that
; had to agree and no mechanism making them.
;
; manifest.ini is the source. build reads it and writes version.txt
; beside this script, and this reads that. A build must therefore precede a
; compile, which was already true and is now enforced rather than remembered.
#if FileExists(SourcePath + "\version.txt")
#define FileHandle FileOpen(SourcePath + "\version.txt")
#define AppVersion Trim(FileRead(FileHandle))
#expr FileClose(FileHandle)
#else
#error version.txt is missing. Run build before compiling this script.
#endif
#define AppPublisher "Jamal Mazrui"
; A stable name on purpose. The version lives in the add-on's manifest and
; reaches this script through version.txt. Putting it in the file name as well
; meant this line had to be edited for every release, and forgetting would break
; the compile for a reason unrelated to the change.
#define AddonFile "HomerView.nvda-addon"

[Setup]
AppId={{E728BC1D-448B-4D56-A549-4C5603A3A9B5}

; THE UNINSTALLER IS STATED, NOT ASSUMED.
;
; NVDA can remove an add-on from its own Add-on Store. JAWS has nothing of the
; kind: scripts compiled into a settings folder and keys written into a user's
; default.jkm stay there until something takes them out. So the uninstaller is
; the only way back, and it must be somewhere a person can find it.
;
; Inno does all four of these by default. They are written down anyway, because
; a default that nobody has stated is a default that a later edit can turn off
; without anyone noticing.
Uninstallable=yes
CreateUninstallRegKey=yes
UninstallFilesDir={app}
UninstallDisplayName={#AppName} {#AppVersion}
UninstallDisplayIcon={app}\exec\HomerView.exe
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL=https://github.com/JamalMazrui/HomerView
DefaultDirName={autopf}\HomerView
DefaultGroupName={#AppName}
; Prompts kept to the minimum, matching the pattern in the other Homer
; installers. The directory page stays, because a user who installs to a
; different drive should be able to say so. Everything else is suppressed:
; there is no Start Menu folder to choose, no separate licence page, no
; component or task selection, and no readme afterwards.
DisableProgramGroupPage=yes
; Hidden when a previous install of the same AppId is found, which is what the
; other Homer Tools do: a reinstall then asks nothing at all and goes where the
; last one went. A first install still chooses the folder. This used to be no,
; on the reasoning that the page was worth seeing because it says where the
; program is going. It says that on the finished page too, and a page that only
; ever needs Enter is a page that has stopped being read.
DisableDirPage=auto
DisableReadyPage=yes
DisableFinishedPage=no
AllowNoIcons=yes
; Remember where it went last time, and pre-fill the directory page with that
; rather than proposing the default again. Someone reinstalling presses Enter
; and it goes back where it was; someone who wants it elsewhere can still say
; so, because the page is shown either way.
;
; This was briefly set to no, to force upgrades off the old C:\HomerView path
; that early versions used. That path is behind us and the setting is back to
; matching the other Homer installers.
UsePreviousAppDir=yes
UsePreviousGroup=yes
PrivilegesRequired=admin
; PER-USER AREAS ON PURPOSE, WHICH IS WHAT THIS ACKNOWLEDGES. Inno warns on
; every compile that an admin installer is touching {localappdata} and
; {userappdata}. It is right that those resolve to the user who ran the
; installer; that is exactly the user whose JAWS and NVDA settings, and whose
; HomerView data, this is for. Installing for a different person by typing an
; administrator's password on their account would reach the administrator's
; folders, and the scripts are then installed by that person from the Start
; menu. The warning had appeared in every build log, and a warning that is
; always there hides the one that is new.
UsedUserAreasWarning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; release reads the version from this file's version resource and expects
; to find it in the repository root, so that is where it is written.
; THE INSTALLER IS WRITTEN TO THE TOP OF THE PROJECT, as in every Homer app,
; where scripts\release looks for it (exec until 26 September 2026). With the
; build writing into exec while release looked at the top first, a
; HomerView_setup.exe left at the top from an older build was the one
; published: 1.48.53, when version.txt said 1.48.63.
OutputDir=.
OutputBaseFilename=HomerView_setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; The licence is summarised on the welcome page rather than given a page of its
; own, which is one page fewer to pass through. The full text installs as
; License.txt beside the program.
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=HomerView installer
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
ChangesAssociations=no
CloseApplications=no
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel2=This will install [name/ver], which drives Microsoft Edge through the Chrome DevTools Protocol, with commands for NVDA and for JAWS.%n%nHomerView is free software under the MIT License The full text installs as License.txt.%n%nAccepting the defaults throughout installs the NVDA add-on and the JAWS scripts as well as the program files.
FinishedLabel=Setup has installed [name/ver] on your computer.%n%nThe marked boxes below install what is missing or out of date. NVDA loads the add-on when it next starts.

; No Tasks section. The one optional step, installing the add-on into NVDA, is
; offered as a checkbox on the Finish page through the Run section below, which
; is one fewer wizard page than a task would need.

; SOURCES ARE RELATIVE, AS THE KIT'S TEMPLATE WRITES THEM, and it matters more
; than style. Inno resolves a relative Source against this script's own
; folder, so nothing is lost. What was lost by writing C:\HomerView\ in
; front of every one: the kit's tidy decides what belongs to a project
; partly from these lines, and it compares the NAME. A Source line that
; carries a drive and folder matches nothing, so on 25 September 2026 every
; file named only here -- the six generated .htm documents -- was taken for
; a stray draft and moved to notes\drafts, and the next build stopped with
; "HomerView.htm does not exist".
; THE DOCUMENTATION LIVES IN help\, AS THE KIT LAYS A PROJECT OUT, and it is
; installed to {app}\help so the installed tree mirrors the project. ReadMe
; and the licence stay at the top, where a person looks first. The old docs\
; folder, a stale second copy of the same files, is not shipped any more.
[Files]
; The add-on package, which is what the Run section hands to NVDA.
Source: "exec\{#AddonFile}"; DestDir: "{app}\exec"; Flags: ignoreversion

; Documentation, as Markdown and as a web page. The web page is what the
; Alternate Menu and the start page open, in the HomerView window.
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.htm"; DestDir: "{app}"; Flags: ignoreversion
Source: "help\HomerView.md"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\HomerView.htm"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\History.md"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\History.htm"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\Announce.md"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\Announce.htm"; DestDir: "{app}\help"; Flags: ignoreversion
; The spoken tutorials and their audio, made by the build before this is compiled (8 October 2026).
Source: "help\Tutorials.md"; DestDir: "{app}\help"; Flags: ignoreversion skipifsourcedoesntexist
Source: "help\Tutorials.htm"; DestDir: "{app}\help"; Flags: ignoreversion skipifsourcedoesntexist
Source: "help\TutorialFeed.xml"; DestDir: "{app}\help"; Flags: ignoreversion skipifsourcedoesntexist
Source: "help\tutorials\*.mp3"; DestDir: "{app}\help\tutorials"; Flags: ignoreversion skipifsourcedoesntexist
Source: "help\tutorials\Tutorials.m3u"; DestDir: "{app}\help\tutorials"; Flags: ignoreversion skipifsourcedoesntexist
Source: "help\hotkeys.md"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\hotkeys.htm"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\Developer.md"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "help\Developer.htm"; DestDir: "{app}\help"; Flags: ignoreversion
Source: "configs\Hotkeys.inix"; DestDir: "{app}\configs"; Flags: ignoreversion
Source: "License.md"; DestDir: "{app}"; DestName: "License.txt"; Flags: ignoreversion

; Source, so the installed copy can be read and rebuilt.
Source: "addon\*"; DestDir: "{app}\addon"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: ".git,.venv,__pycache__,*.pyc,venv"
Source: "HomerView_setup.iss"; DestDir: "{app}"; Flags: ignoreversion

; Build scripts only. The repository scripts, the sweep that tidies the
; development folder, and the two Git configuration files belong to that
; folder and have no meaning in an installation: nobody installs HomerView in
; order to create its GitHub repository, and a .gitignore beside the program
; is at best confusing.
;
; cleanDir was named here until 31 August 2026, on the two lines directly
; under this comment explaining why it should not be. It moves anything the
; project does not name, which is the last program that belongs in an
; installation folder.
Source: "build.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "build.ps1"; DestDir: "{app}"; Flags: ignoreversion

; The development plan, kept for its historical value.

; The converters, if they are sitting beside this script when it is compiled.
; The installation folder is the first place HomerView looks for either.
Source: "2htm.exe"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
; pandoc is NOT packaged. It is about 220 megabytes, which GitHub refuses and
; which is a long download to impose on someone who may already have it or may
; never open an ebook. The Run section below offers to fetch it instead.
; The JAWS side. The bridge is the one piece JAWS scripting cannot supply for
; itself, and the scripts are copied into every JAWS version by the script
; below rather than by this section, because they must be compiled in place.
Source: "exec\HomerView.exe"; DestDir: "{app}\exec"; Flags: ignoreversion skipifsourcedoesntexist
; The kit's route table, read by the kit's Conversion compiled into HomerView.exe (26 October 2026).
Source: "exec\conversions.inix"; DestDir: "{app}\exec"; Flags: ignoreversion skipifsourcedoesntexist
Source: "HomerView.cs"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "scripts\jaws\*"; Excludes: "*.jsb"; DestDir: "{app}\scripts\jaws"; Flags: ignoreversion skipifsourcedoesntexist
Source: "scripts\installJawsScripts.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion skipifsourcedoesntexist
; No compiled HomerView.jsb is shipped (29 September 2026): the scripts are
; compiled on this machine, for each JAWS version, or not installed at all.
; The start page, built once by the build from the add-on's own generator so
; both screen readers show the same page and neither composes its own.
Source: "templates\Start.htm"; DestDir: "{app}\templates"; Flags: ignoreversion skipifsourcedoesntexist
; The accessibility engines, fetched by the build so the first scan on a new
; machine does not wait on a CDN while JAWS is blocked.
Source: "Axe.js"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "Ace.js"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "Nlp.js"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
; version.txt travels with the program so Elevate Version can tell which build
; is running. The #define above reads it at COMPILE time to set AppVersion;
; that does not put a copy beside the program, which is what the runtime needs.
Source: "version.txt"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
; The Results box, shown after every finish-page step has run. It is not an
; option and has no checkbox: it always runs, and always last.
Source: "scripts\summarizeSetup.cmd"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "scripts\summarizeSetup.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
; version.txt travels with the program so Elevate Version can tell what is
; running without parsing it out of anything.
Source: "version.txt"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "scripts\installJawsScripts.cmd"; DestDir: "{app}\scripts"; Flags: ignoreversion skipifsourcedoesntexist
; Run by installJawsScripts.ps1, not by hand. It writes the MyExtensions file
; that makes JAWS load our scripts at all, and puts the keys into the user's own
; copy of default.jkm.
Source: "scripts\chainJawsScripts.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion skipifsourcedoesntexist
; AND ITS .cmd, WHICH WAS NEVER SHIPPED. Choose Browser rebinds the JAWS keys
; inside the newly chosen browser by running chainJawsScripts.cmd -- from the
; bridge on JAWS and from the add-on on NVDA -- and both look for the .cmd.
; Only the .ps1 was installed, so on every installed copy the rebind quietly
; did not happen and the keys stayed bound in the old browser. Found on
; 26 September 2026 while moving the scripts, by mapping every caller.
Source: "scripts\chainJawsScripts.cmd"; DestDir: "{app}\scripts"; Flags: ignoreversion skipifsourcedoesntexist
; One line, the version. Written by build so the installed scripts and
; their log can say which build they came from without being told.
Source: "version.txt"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

Source: "scripts\installPandoc.cmd"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "scripts\installPandoc.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion

[Icons]
; A Start Menu group is created only if the user asks for one, since
; DisableProgramGroupPage and AllowNoIcons are both yes.
Name: "{group}\HomerView read me"; Filename: "{app}\ReadMe.htm"
Name: "{group}\HomerView app guide"; Filename: "{app}\help\HomerView.htm"
Name: "{group}\HomerView history of changes"; Filename: "{app}\help\History.htm"
Name: "{group}\HomerView developer notes"; Filename: "{app}\help\Developer.htm"
; A shortcut runs as whoever double-clicks it, so this one can point at the
; add-on file directly and let the file association do its work.
Name: "{group}\Install the HomerView add-on in NVDA"; Filename: "{app}\scripts\installJawsScripts.cmd"; Parameters: "-bNvda -bQuiet"; WorkingDir: "{app}"; Flags: runminimized
Name: "{group}\Uninstall HomerView"; Filename: "{uninstallexe}"

; THE ONE KEY THAT WORKS WHEN THE BROWSER IS NOT IN FRONT, and the reason
; HomerView can now say it changes no default screen reader setting at all.
;
; Every other HomerView key lives with the browser: on JAWS in the browser's
; own key map, on NVDA on the browse mode class. None of them exists outside
; it. That leaves exactly one thing unreachable -- starting the browser, or
; coming back to it from another program -- and this is it.
;
; A WINDOWS SHORTCUT KEY RATHER THAN A SCREEN READER BINDING, because it has
; to work whichever screen reader is running, or none. HomerView.exe
; reconnects to a running HomerView browser and raises its window, asks for a
; window if the process is alive without one, and starts the browser
; otherwise. So the same icon serves JAWS and NVDA equally.
;
; ON THE DESKTOP, AND NOT OPTIONAL. Windows only honours a shortcut key on a
; .lnk that sits on the desktop or in the Start menu, so a shortcut the user
; can decline is a key that sometimes does not exist. The Start menu entries
; above deliberately carry no HotKey: the same key on two shortcuts is a
; conflict, not a fallback.
;
; WHY ALT+CONTROL+SHIFT+H AND NOT ALT+CONTROL+H. Alt+Control+H was the first
; choice and it was already taken, by HomerScribe's own desktop shortcut. Two
; .lnk files claiming one shortcut key is not an error anywhere: Windows gives
; it to one of them and says nothing about the other, so the symptom is the
; wrong program opening, or nothing opening, with no message either way.
;
; Alt+Control+Shift+letter is the same reserved family and is a place the other
; Homer tools are not. Inno takes shift here: a bug in 6.4.0 needed it written
; as Shift rather than Shift+, and 6.4.1 fixed that.
;
; AFTER CHANGING A SHORTCUT KEY, WINDOWS MAY HOLD THE OLD ONE until the user
; logs off or restarts. Inno's own documentation warns of it. So if HomerScribe
; still does not answer Alt+Control+H straight after this installs, that is why,
; and a log off settles it.
;
; If Alt+Control+Shift+H is silent, something else has registered it as a global
; hotkey and wins. The shortcut's key can be changed in its properties, and
; the guide says so.
Name: "{autodesktop}\HomerView"; Filename: "{app}\exec\HomerView.exe"; Parameters: "launch"; WorkingDir: "{app}"; HotKey: "ctrl+alt+shift+h"; Comment: "Open HomerView, or come back to it. Alt+Control+Shift+H."

[Run]
; Back to the shell, which is what worked, plus the one flag that was missing.
;
; The history is worth recording, because the second change here was a mistake
; and the first was incomplete.
;
; Originally this used shellexec on the add-on file, which asks Windows to open
; it with whatever is registered for the type. NVDA registers itself, so NVDA
; received it. That worked.
;
; A user then reported ShellExecuteEx failing with an access violation, and it
; was replaced with a direct call to nvda.exe. That was a speculative fix for a
; fault that could not be reproduced, and it broke the path that worked: an
; installer running as administrator starts a child process as administrator,
; and an elevated NVDA cannot join the ordinary one already running.
;
; The likely explanation of both reports is the same missing flag. Opening a
; file through the shell often reaches the running program in the user's own
; context, which is why it worked here, but it is not guaranteed to, which
; would explain a failure elsewhere. runasoriginaluser makes it certain by
; running as the account that started Setup rather than the elevated one.
;
; So this is the original mechanism with the flag it always needed. If it fails
; again, the answer is not another mechanism: it is installing from the file,
; which the finish page now explains in every case.
; OFFERED ONLY WHERE NVDA IS, AS THE JAWS LINE IS OFFERED ONLY WHERE JAWS IS.
; Until 26 September 2026 this line had no Check, so a machine with JAWS alone
; was offered, marked, an NVDA add-on it could not install -- and a message
; box on this page then warned that the marked box would fail. An installer
; offers the components this machine can use and nothing else. Someone who
; installs NVDA later has the Start menu item for the add-on.
; (The NVDA entry itself follows the JAWS one below: JAWS first, NVDA second,
; worded alike, on every Homer finish page.)

; Pandoc, fetched rather than packaged, for the same reason HomerScribe fetches
; Ollama: it is far too large to ship and not everybody needs it.
;
; Checked by default because the reader who needs it is the reader who cannot
; tell in advance that they do: they find out when an ebook will not open. The
; script notices a copy already on the machine and copies that instead of
; downloading, so marking it when pandoc is present costs a second.
;
; runascurrentuser matters. winget installs per user, into the profile of
; whoever is signed in, and this installer is running elevated.
; The JAWS scripts, checked by default when JAWS is installed and absent
; entirely when it is not. A checkbox offering to install scripts for a screen
; reader the user does not have is a question with only one sensible answer,
; which is not worth asking.
;
; runasoriginaluser matters more here than anywhere. JAWS keeps its settings
; under the user's own roaming application data, and this installer runs
; elevated; without the flag the scripts would go into the administrator's
; profile and the user would see nothing at all.
; Run through the wrapper rather than PowerShell directly, so a refusal to run
; the script at all is still recorded. The log is one timestamped file in
; %LOCALAPPDATA%\HomerView\logs, and the window stays open until a key is
; pressed so nothing scrolls away unread.
;
; The version is handed over rather than looked up. Nothing that reaches the
; installation folder carries it, and a log that does not say which build wrote
; it has to be dated by guesswork.
; NO CONSOLE WINDOW, AND NO KEY TO PRESS.
;
; This used to leave a console open on "Press any key to close this window",
; on the reasoning that nothing should scroll away unread. But the person
; installing cannot read it either way: it is a wall of console output at the
; end of an installation, and it stops the installer dead until a key is
; pressed. Everything it said is in the log, and what MATTERS is now summarised
; in one message box at the end, which a screen reader reads properly.
;
; -bQuiet was already there for the silent case; runhidden keeps the window
; from appearing at all. waituntilterminated stays, so the summary can report
; what happened rather than guess.
; THE OLD SET COMES OUT BEFORE THE NEW ONE GOES IN.
;
; This is the same script with -bUninstall, which reads the manifest an
; earlier release wrote and puts every file it touched back as it was. It
; runs FIRST, and only when InitializeSetup found an old install and the
; reader chose to continue.
;
; NOT postinstall, DELIBERATELY: a postinstall entry is a checkbox on the
; finish page, and this is not a choice to offer twice. The reader already
; agreed at the prompt, and a box they could unmark would leave BOTH sets
; of keys installed -- the one outcome this exists to prevent. A comment
; cannot sit inside the entry either: a line continuation ends at one.
; reader chose to continue. Removing before installing means the two sets
; never exist at once, so no key ever has two bindings.
Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-bUninstall -bQuiet"; \
  WorkingDir: "{app}"; \
  StatusMsg: "Removing the older HomerView scripts for JAWS..."; \
  Flags: runasoriginaluser waituntilterminated runhidden; \
  Check: RemovingOldScripts

; THE SAME STEP AGAIN, FOR A SILENT INSTALLATION.
;
; Every postinstall entry carried skipifsilent, which is right for the two that
; need a person -- the add-on opens NVDA's own dialog, and pandoc is a 220 MB
; download nobody should be given without being asked. (Since 4 December 2026 they
; say Check: homerFinishRuns instead: a plain /SILENT still skips them, while
; /silent /default runs the marked ones, as Enter on the finish page would, and a
; person is watching that run.) But it meant that
; /SILENT copied the files, reported success, and installed NO JAWS SCRIPTS AT
; ALL. An installer that succeeds without doing the thing is the same fault as
; a check that passes without checking.
;
; So this entry runs the JAWS step when, and only when, the wizard is silent.
; runhidden because there is no window worth showing, and -bQuiet so the
; wrapper does not stop at "press any key" that nobody is there to press.
Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-sVersion {#AppVersion} -bQuiet"; \
  WorkingDir: "{app}"; \
  Flags: runhidden runasoriginaluser waituntilterminated; \
  Check: JawsAndSilent

; THE FINISH PAGE (29 September 2026; HomerDev FinishPage.md). Three groups,
; Install and Update marked, Reinstall unmarked; within each, alphabetical by
; the component's name, ignoring case: JAWS scripts, NVDA add-on, pandoc. The
; JAWS scripts and the NVDA add-on are judged like any component, by
; installJawsScripts -sState, and the add-on is installed without starting
; NVDA, so no second screen reader talks over JAWS.
; PANDOC IN THE KIT'S THREE SHAPES: "Install pandoc <version>" marked when it
; is absent, "Update pandoc from <old> to <new>" marked when a newer one exists,
; "Reinstall pandoc <version>" unmarked when it is current. So Enter installs
; what is missing, updates what is stale, and reinstalls nothing. Run directly,
; not through {cmd} with doubled quotes, which the kit found fails silently.
; ---- 1. Install, marked
Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-sVersion {#AppVersion} -bQuiet"; \
  WorkingDir: "{app}"; \
  Description: "{code:labelJaws}"; \
  Flags: postinstall runasoriginaluser waituntilterminated runhidden; \
  Check: homerFinishRuns and isInstallJaws

Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-bNvda -bQuiet"; \
  WorkingDir: "{app}"; \
  Description: "{code:labelNvda}"; \
  Flags: postinstall runasoriginaluser waituntilterminated runhidden; \
  Check: homerFinishRuns and isInstallNvda

Filename: "{app}\scripts\installPandoc.cmd"; Parameters: "noPause"; \
  WorkingDir: "{app}\scripts"; Description: "{code:labelPandoc}"; \
  Flags: postinstall runascurrentuser waituntilterminated; \
  Check: homerFinishRuns and isInstallPandoc

; ---- 2. Update, marked
Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-sVersion {#AppVersion} -bQuiet"; \
  WorkingDir: "{app}"; \
  Description: "{code:labelJaws}"; \
  Flags: postinstall runasoriginaluser waituntilterminated runhidden; \
  Check: homerFinishRuns and isUpdateJaws

Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-bNvda -bQuiet"; \
  WorkingDir: "{app}"; \
  Description: "{code:labelNvda}"; \
  Flags: postinstall runasoriginaluser waituntilterminated runhidden; \
  Check: homerFinishRuns and isUpdateNvda

Filename: "{app}\scripts\installPandoc.cmd"; Parameters: "noPause"; \
  WorkingDir: "{app}\scripts"; Description: "{code:labelPandoc}"; \
  Flags: postinstall runascurrentuser waituntilterminated; \
  Check: homerFinishRuns and isUpdatePandoc

; ---- 3. Reinstall, unmarked
Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-sVersion {#AppVersion} -bQuiet"; \
  WorkingDir: "{app}"; \
  Description: "{code:labelJaws}"; \
  Flags: postinstall runasoriginaluser waituntilterminated runhidden unchecked; \
  Check: homerFinishRuns and isReinstallJaws

Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-bNvda -bQuiet"; \
  WorkingDir: "{app}"; \
  Description: "{code:labelNvda}"; \
  Flags: postinstall runasoriginaluser waituntilterminated runhidden unchecked; \
  Check: homerFinishRuns and isReinstallNvda

Filename: "{app}\scripts\installPandoc.cmd"; Parameters: "noPause"; \
  WorkingDir: "{app}\scripts"; Description: "{code:labelPandoc}"; \
  Flags: postinstall runascurrentuser waituntilterminated unchecked; \
  Check: homerFinishRuns and isReinstallPandoc
;
; LAUNCH, MARKED, AFTER THE RESULTS BOX (2 November 2026). This installer had no Launch entry at all, so pressing
; Enter on the finish page installed the scripts and closed, and HomerView never started -- the Homer pattern says
; Launch is marked and starts the program after the Results box is read. The entry only leaves a marker; the summary
; helper shows the Results box and then starts HomerView, as the person who ran Setup. TWO pairs of quotes, since the
; value starts with one.
FileName: "{cmd}"; \
  Parameters: "/c md ""{localappdata}\{#AppName}\logs"" 2>nul & echo launch > ""{localappdata}\{#AppName}\logs\{#AppName}_launch.flag"""; \
  Description: "Launch {#AppName} (desktop hotkey Alt+Control+Shift+H)"; \
  Flags: postinstall runhidden runasoriginaluser; Check: homerLaunchWanted

[UninstallRun]
; Take the JAWS scripts back out. Ours to remove, since we put them there, and
; leaving compiled scripts behind for a program that is gone would be untidy at
; best and confusing at worst.
;
; No runasoriginaluser here: that is a [Run] flag and [UninstallRun] does not
; accept it, which is what stopped this script compiling the first time. The
; uninstaller usually runs as the user who is removing the program, so the
; settings folder it finds is theirs.
; THE LOG GOES SOMEWHERE THAT SURVIVES THE UNINSTALL.
;
; HomerView normally logs into its own data folder, and [UninstallDelete] below
; deletes that folder a moment later -- so a removal that went wrong would erase
; the only record of how. The removal log goes to the temporary folder instead,
; where it outlives the program and can still be sent.
; -bQuiet (28 November 2026, GitHub issue 5: "the uninstall progress dialog seems to stay on for ever"). Without it the script
; ended in "Press any key to close this window" -- in a hidden window, where no key can reach it -- and the uninstaller
; waited for it until Task Manager ended it. The add-on's removal below always had -bQuiet; this one never did.
Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-bUninstall -bQuiet -pathLogFile ""{%TEMP}\HomerViewUninstall.log"""; \
  WorkingDir: "{app}"; \
  Flags: runhidden waituntilterminated skipifdoesntexist; \
  RunOnceId: "RemoveJawsScripts"

; NO runasoriginaluser below. It is a [Run] flag and [UninstallRun] rejects it;
; the comment above records that this exact mistake stopped the script compiling
; once already, and I made it again while writing this entry.
;
; And the NVDA add-on, removed without starting NVDA (29 September 2026).
; nvda.exe has no --remove-addon argument -- it answered with an invalid
; command line parameter -- and starting it brought a second screen reader up
; over JAWS. The folder is moved to homerView.delete, which NVDA skips, and
; deleted; the setup log records it.
Filename: "{app}\scripts\installJawsScripts.cmd"; \
  Parameters: "-bNvdaRemove -bQuiet"; \
  WorkingDir: "{app}"; \
  Flags: runhidden waituntilterminated; \
  RunOnceId: "RemoveNvdaAddon"

[UninstallDelete]
; ONLY WHAT HOMERVIEW MADE FOR ITSELF, NEVER THE WHOLE FOLDER. The kit's rule:
; a folder that may hold something the user made is never removed wholesale.
; On 24 September 2026 a wholesale line deleted Whisper on every HomerScribe
; upgrade. This one read "{localappdata}\HomerView" until 26 September, and
; that folder holds two things that are the reader's: recent.txt, their list
; of pages, and the browser profile, with every sign-in they made in
; HomerView's window. Uninstalling to reinstall cleanly -- the usual first
; step with a problem -- took both. So this names what HomerView made for its
; own use, the same list TidyDataFolder in the bridge clears: the logs, the
; fetched engines, the converted documents, its copy of the start page, and
; the browser caches, which Chromium rebuilds from nothing. Downloads are
; not touched either; reports and fetched files are the user's.
Type: filesandordirs; Name: "{localappdata}\HomerView\logs"
Type: filesandordirs; Name: "{localappdata}\HomerView\cache"
Type: filesandordirs; Name: "{localappdata}\HomerView\temp"
Type: files; Name: "{localappdata}\HomerView\Start.htm"
Type: files; Name: "{localappdata}\HomerView\*.log"
Type: filesandordirs; Name: "{localappdata}\HomerView\EdgeProfile\Default\Cache"
Type: filesandordirs; Name: "{localappdata}\HomerView\EdgeProfile\Default\Code Cache"
Type: filesandordirs; Name: "{localappdata}\HomerView\EdgeProfile\Default\GPUCache"
Type: filesandordirs; Name: "{localappdata}\HomerView\EdgeProfile\Default\Service Worker\CacheStorage"
Type: filesandordirs; Name: "{localappdata}\HomerView\EdgeProfile\GrShaderCache"
Type: filesandordirs; Name: "{localappdata}\HomerView\EdgeProfile\ShaderCache"
Type: files; Name: "{app}\HomerView.log"
Type: files; Name: "{app}\HomerView.previous.log"
Type: files; Name: "{app}\Axe.json"
Type: files; Name: "{app}\Ace.json"
Type: files; Name: "{app}\HomerView.db"
Type: files; Name: "{app}\HomerView.jsonl"
Type: files; Name: "{app}\templates\Start.htm"
Type: files; Name: "{app}\Start.htm"
Type: files; Name: "{app}\Axe.js"
Type: files; Name: "{app}\Ace.js"
Type: files; Name: "{app}\Nlp.js"
Type: files; Name: "{app}\version.txt"
; exec holds the binaries now, and build is kept on this list on purpose: an
; installation made before 26 September 2026 still has one, and uninstalling
; should take it too.
Type: filesandordirs; Name: "{app}\exec"
Type: filesandordirs; Name: "{app}\build"
Type: filesandordirs; Name: "{app}\dist"

[Code]

{ THE KIT'S COMPONENT TABLE, included from inside [Code] as the kit requires:
  an include that declared a [Code] section of its own would start a second
  one, and this section's functions would replace its definitions rather than
  add to them. HomerDev may live elsewhere; the build can say where with
  /DHomerDev=, and C:\HomerDev is the standing default. }
#ifndef HomerDev
  #define HomerDev "C:\HomerDev"
#endif
// HomerView writes its own screen-reader wrappers (labelJaws, isInstallJaws ...), which
// call its own readerLabel; this tells the kit's components to leave theirs out, since
// Inno refuses a function defined twice (8 October 2026: Duplicate identifier LABELJAWS).
// In [Code] a comment is // or braces: a line beginning with ; stopped the compile on
// 9 October 2026 ("BEGIN expected" on line 567).
// THE KIT'S SCREEN READER FUNCTIONS (10 October 2026): asked through HomerView's own script, which chains its
// JAWS scripts into the defaults; the verbs and marks are the kit's.
#define HomerReaderScript "installJawsScripts.cmd"
#include HomerDev + "\Templates\HomerComponents.iss"

{ PANDOC, THE ONE COMPONENT HOMERVIEW DEPENDS ON FROM OUTSIDE. Registered once
  in InitializeSetup; everything the finish page and the results box say about
  it comes from that one registration. It lives machine-wide, in its own
  Program Files\Pandoc, shared by every Homer app -- until 26 September 2026
  it was copied into this app's folder, where an upgrade could destroy it. }
var
  iPandoc: Integer;

function labelPandoc(sParam: String): String;  begin Result := homerLabel(iPandoc); end;
function isInstallPandoc(): Boolean;           begin Result := homerIs(iPandoc, 0); end;
function isUpdatePandoc(): Boolean;            begin Result := homerIs(iPandoc, 1); end;
function isReinstallPandoc(): Boolean;         begin Result := homerIs(iPandoc, 2); end;

{ ---------------------------------------------------------------------------
  Finding NVDA.

  This no longer launches anything. It answers one question: is NVDA installed
  on this machine at all. When it is not, the add-on cannot be handed to it by
  any means, and the finish page says so and gives the manual route rather than
  letting the attempt fail with a number.

  Four places are looked at, in the order most likely to be right.
  --------------------------------------------------------------------------- }

var
  gsNvdaPath: String;
  gbNvdaChecked: Boolean;

function FindNvda(): String;
var
  sPath: String;
begin
  Result := '';

  { Where NVDA's own uninstaller records the installation. }
  if RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\NVDA',
      'UninstallString', sPath) then
  begin
    sPath := RemoveQuotes(sPath);
    sPath := ExtractFilePath(sPath) + 'nvda.exe';
    if FileExists(sPath) then
    begin
      Result := sPath;
      Exit;
    end;
  end;

  { The App Paths entry, which Windows keeps for programs that register one. }
  if RegQueryStringValue(HKLM,
      'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\nvda.exe', '', sPath) then
  begin
    sPath := RemoveQuotes(sPath);
    if FileExists(sPath) then
    begin
      Result := sPath;
      Exit;
    end;
  end;

  { The usual folders, for an installation that recorded neither. }
  sPath := ExpandConstant('{autopf}\NVDA\nvda.exe');
  if FileExists(sPath) then
  begin
    Result := sPath;
    Exit;
  end;
  sPath := ExpandConstant('{commonpf32}\NVDA\nvda.exe');
  if FileExists(sPath) then
    Result := sPath;
end;

{ Kept as the cache for HaveNvda below, which is now its only caller. }
function GetNvdaPath(Param: String): String;
begin
  if not gbNvdaChecked then
  begin
    gsNvdaPath := FindNvda();
    gbNvdaChecked := True;
    Log('HomerView: NVDA was ' + gsNvdaPath);
  end;
  Result := gsNvdaPath;
end;

{ Whether JAWS is installed for this user.
  Its settings live under the user's roaming application data, one folder per
  version, and that folder is what JAWS actually loads scripts from. If it is
  not there, JAWS is not here, and the checkbox is not offered. }
function HaveJaws(): Boolean;
var
  sPath: String;
  findRec: TFindRec;
begin
  Result := False;

  // A MACHINE-WIDE CHECK FIRST, AND THIS IS NOT BELT AND BRACES.
  //
  // The user application data constant resolves to the profile of whoever the
  // installer is RUNNING AS. When a standard user starts it and types an
  // administrator's password, that is a DIFFERENT ACCOUNT, whose profile has
  // no JAWS settings -- so JAWS went undetected, the checkbox was never
  // offered, no scripts were installed, and the key did nothing afterwards.
  // A tester lost an evening to exactly this. The program folder belongs to
  // the machine and cannot be fooled by elevation.
  //
  // WRITTEN WITH // RATHER THAN BRACES ON PURPOSE. A brace comment ends at the
  // FIRST closing brace, so naming a constant like the one above inside one
  // terminates the comment early and the rest of the sentence is compiled as
  // code. That is exactly what happened here: "Unknown identifier 'resolves'".
  if DirExists(ExpandConstant('{commonpf}\Freedom Scientific\JAWS'))
     or DirExists(ExpandConstant('{commonpf32}\Freedom Scientific\JAWS')) then
  begin
    Result := True;
    Log('HomerView: JAWS found in the program folder');
    Exit;
  end;

  sPath := ExpandConstant('{userappdata}\Freedom Scientific\JAWS');
  if not DirExists(sPath) then
    Exit;
  { A year folder, rather than merely the parent, because an uninstalled JAWS
    can leave the parent behind empty. }
  if FindFirst(sPath + '\*', findRec) then
  begin
    try
      repeat
        if (findRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
        begin
          if (findRec.Name <> '.') and (findRec.Name <> '..') then
          begin
            if DirExists(sPath + '\' + findRec.Name + '\Settings') then
            begin
              Result := True;
              Log('HomerView: JAWS ' + findRec.Name + ' found');
              Exit;
            end;
          end;
        end;
      until not FindNext(findRec);
    finally
      FindClose(findRec);
    end;
  end;
end;

// Both conditions in one identifier, because a Check clause names a function
// of ours rather than taking an expression. WizardSilent is built in and is
// true for /SILENT and /VERYSILENT alike.
// NOT IN A /DEFAULT RUN (4 December 2026): there the finish page's own JAWS box runs, as Enter would run it
// (homerFinishRuns), so this twin steps aside rather than install the scripts twice.
function JawsAndSilent(): Boolean;
begin
  Result := HaveJaws and WizardSilent and not homerDefaults();
end;

function HaveNvda(): Boolean;
begin
  Result := GetNvdaPath('') <> '';
end;


{ The browser profile lives under the user's local application data folder,     }
{ never under the installation folder, because this installer requires          }
{ administrator rights and a standard user could not then write to the profile. }

{ Whether a manifest was written by the CURRENT approach rather than the old one.

  THE MANIFEST ALONE IS NOT THE MARK, AND TREATING IT AS ONE ASKED THE SAME
  QUESTION ON EVERY INSTALL. Both approaches write homerViewChain.manifest --
  the old one to record what it changed in default.jkm and MyExtensions, the
  current one to record the two files it writes for the browser. So the test
  "a manifest exists" was true immediately after a successful install, and the
  next install offered to remove scripts that were already the new ones. He
  confirmed it repeatedly and it kept coming back, which is exactly what a
  question with an answer that changes nothing looks like.

  WHAT DISTINGUISHES THEM IS A LINE INSIDE. The current chainJawsScripts
  records which browser the folder was set up for, as "browser|msedge" or
  whatever that browser's settings are called. The old one never wrote such a
  line, because there was no browser to record: the keys went into the default
  key map. So the presence of that line means the manifest is current, and its
  absence means it is not.

  A manifest that cannot be read is treated as CURRENT, so a file this cannot
  open never produces a prompt to remove something that may not be there. The
  cost of being wrong that way is a stale key map; the cost of being wrong the
  other way is asking the same question at every install forever. }
function manifestIsCurrent(sPath: String): Boolean;
var
  lLines: TArrayOfString;
  iLine: Integer;
begin
  Result := True;
  if not LoadStringsFromFile(sPath, lLines) then
    Exit;
  for iLine := 0 to GetArrayLength(lLines) - 1 do
  begin
    if Pos('browser|', Trim(lLines[iLine])) = 1 then
      Exit;
  end;
  Result := False;
end;

{ Every JAWS settings folder that an EARLIER HomerView wrote into, and no
  folder that this one wrote into. See manifestIsCurrent above for how the
  two are told apart, and why asking only whether the manifest exists was
  wrong. }
function foldersWithOldScripts(): String;
var
  sRoot, sVersions, sYear, sLanguages, sLanguage, sFound: String;
  oYear, oLanguage: TFindRec;
begin
  Result := '';
  sRoot := ExpandConstant('{userappdata}\Freedom Scientific\JAWS');
  if not DirExists(sRoot) then
    Exit;
  sVersions := AddBackslash(sRoot);
  if FindFirst(sVersions + '*', oYear) then
  try
    repeat
      if (oYear.Attributes and FILE_ATTRIBUTE_DIRECTORY) = 0 then Continue;
      if (oYear.Name = '.') or (oYear.Name = '..') then Continue;
      sYear := sVersions + oYear.Name + '\Settings';
      if not DirExists(sYear) then Continue;
      sLanguages := AddBackslash(sYear);
      if FindFirst(sLanguages + '*', oLanguage) then
      try
        repeat
          if (oLanguage.Attributes and FILE_ATTRIBUTE_DIRECTORY) = 0 then Continue;
          if (oLanguage.Name = '.') or (oLanguage.Name = '..') then Continue;
          sLanguage := sLanguages + oLanguage.Name;
          sFound := sLanguage + '\homerViewChain.manifest';
          if FileExists(sFound) and (not manifestIsCurrent(sFound)) then
            Result := Result + '  JAWS ' + oYear.Name + #13#10;
        until not FindNext(oLanguage);
      finally
        FindClose(oLanguage);
      end;
    until not FindNext(oYear);
  finally
    FindClose(oYear);
  end;
end;

{ Set by InitializeSetup when an older HomerView is found and the reader
  agrees to replace it. DECLARED HERE, ABOVE EVERYTHING THAT READS IT:
  Pascal Script resolves a name only if it has already been seen, and the
  compiler said so plainly -- "Unknown identifier bRemoveOldScripts" --
  when this sat in the var block further down. }
var
  bRemoveOldScripts: Boolean;

{ Whether InitializeSetup found an older HomerView and the reader agreed to
  replace it. A Check function is how a [Run] entry asks a question of the
  code, and this one keeps the removal step out of the way entirely on a
  machine that has never had HomerView. }
function RemovingOldScripts(): Boolean;
begin
  Result := bRemoveOldScripts;
end;

function InitializeSetup(): Boolean;
{ /DEFAULT IS ENTER ON EVERY SCREEN (kit 1.377.0, 4 December 2026): setup /default starts itself again silently
   (homerStartForDefaults), and that run takes every default box, shows the Results box and then starts the program,
   as the Homer Suite installer's /silent /default does for each app. }
var
  sFolders: String;
begin
  Result := True;
  if homerStartForDefaults() then begin Result := False; exit; end;
  iPandoc := homerAdd('Pandoc', 'JohnMacFarlane.Pandoc', 'pandoc',
    '{commonpf}\Pandoc\pandoc.exe', 'reads ebooks and Markdown', 'Pandoc');

  { THE TWO APPROACHES MUST NOT BE MIXED, WHICH IS WHY THIS CAN CANCEL.
    An earlier HomerView put its keys in default.jkm, where they applied in
    every program with a virtual cursor -- Control+O in an Outlook message ran
    HomerView's Open Document. This release puts them in Edge's own key map
    instead, where they exist only in the browser.
    LEAVING BOTH IN PLACE WOULD GIVE THE READER TWO BINDINGS FOR EVERY KEY and
    no way to tell which answered. So the old set is removed first, and if that
    is not wanted, NOTHING IS INSTALLED. }
  sFolders := foldersWithOldScripts();
  if sFolders = '' then
    Exit;
  if MsgBox('HomerView has been installed here before, using an older method'
      + ' that added its keys to the JAWS default scripts:' + #13#10 + #13#10
      + sFolders + #13#10
      + 'This version puts those keys in Edge''s own scripts instead, so they'
      + ' work in the browser and nowhere else.' + #13#10 + #13#10
      + 'The older scripts will be removed first. Nothing else in your JAWS'
      + ' settings is changed, and the removal can be undone from the'
      + ' uninstaller.' + #13#10 + #13#10
      + 'Choose OK to remove them and continue, or Cancel to stop and leave'
      + ' this computer as it is.',
      mbConfirmation, MB_OKCANCEL) <> IDOK then
  begin
    Result := False;
    Exit;
  end;
  bRemoveOldScripts := True;
end;

{ ---------------------------------------------------------------------------
  WHAT THE INSTALLER ACTUALLY DID.

  The JAWS step used to end at a console prompt: a wall of output and a key to
  press before Setup could finish. A sighted reader skims that; a screen reader
  user has to hunt through it, and it stops the installer dead either way.

  So the window is gone and this takes its place -- ONE message box, read
  properly by a screen reader, saying where things went, which optional steps
  ran, and how they turned out.

  EVERY LINE IS AN OBSERVED FACT, not a checkbox that was marked. A marked box
  says what was ASKED FOR; the folder on disk and the result file say what
  HAPPENED, and those differ often enough to matter -- most of all for the NVDA
  add-on, which silently does nothing when NVDA is not running.
  --------------------------------------------------------------------------- }

var
  bInstalled: Boolean;

{ The JAWS scripts' and NVDA add-on's boxes are the kit's (10 October 2026), asked through installJawsScripts.cmd. }
var
  gsTicked: String;


{ THE RESULTS BOX REPORTS WHAT WAS MARKED: where HomerView is and where the logs
  are, then one line for each box marked on the finish page. The captions are
  written down when Finish is pressed, before any of those steps run. }
function NextButtonClick(iCurPageID: Integer): Boolean;
var
  i: Integer;
  lsLines: TArrayOfString;
begin
  Result := True;
  if iCurPageID <> wpFinished then Exit;
  homerNoteTicked();
  gsTicked := '';
  SetArrayLength(lsLines, 0);
  for i := 0 to WizardForm.RunList.Items.Count - 1 do
    if WizardForm.RunList.Checked[i] then
    begin
      gsTicked := gsTicked + WizardForm.RunList.ItemCaption[i] + #10;
      SetArrayLength(lsLines, GetArrayLength(lsLines) + 1);
      lsLines[GetArrayLength(lsLines) - 1] := WizardForm.RunList.ItemCaption[i];
    end;
  ForceDirectories(ExpandConstant('{localappdata}\HomerView\logs'));
  SaveStringsToFile(ExpandConstant('{localappdata}\HomerView\logs\HomerView_ticked.txt'), lsLines, False);
end;

procedure CurStepChanged(iCurStep: TSetupStep);
begin
  { DeinitializeSetup runs whenever Setup exits, INCLUDING WHEN THE USER
    CANCELS. Announcing "HomerView is installed" to somebody who has just
    backed out would be a plain lie, so the summary is shown only if the files
    were actually copied. }
  if iCurStep = ssPostInstall then
  begin
    bInstalled := True;
  //  EVERY VERB BEFORE THE CHECKBOXES (22 November 2026): the kit's homerProbeAll asks the screen readers and every
  //  component now, with the progress bar still showing, so the finish page's Install, Update and Reinstall are known
  //  before it appears and nothing is checked after it.
  homerProbeAll(True);
  end;
end;

function NvdaIsRunning(): Boolean;
var
  iResult: Integer;
begin
  Result := False;
  if Exec(ExpandConstant('{cmd}'),
          '/c tasklist /fi "imagename eq nvda.exe" | find /i "nvda.exe"',
          '', SW_HIDE, ewWaitUntilTerminated, iResult) then
    Result := (iResult = 0);
end;

function AddonIsInstalled(): Boolean;
var
  sAddons: String;
begin
  { NVDA copies an add-on in as <name>.pendingInstall until it restarts, so
    both spellings count as installed. }
  sAddons := ExpandConstant('{userappdata}\nvda\addons\');
  Result := DirExists(sAddons + 'homerView')
         or DirExists(sAddons + 'homerView.pendingInstall');
end;


{ Inno's own record joins the consolidated HomerView_setup.log, so there is ONE
  file to read and one file to send. }
procedure appendSetupLog(sFolder: string);
var
  lBanner, lSetupLines: TArrayOfString;
  sSnapshot: string;
begin
  { Inno STILL HOLDS ITS LOG OPEN FOR WRITING while this runs, and the
    line-reading function is refused a file somebody is writing. A raw file copy
    shares happily with the writer, so the log is snapshotted first and the
    snapshot is read. The last line or two of the session are not in it, which
    is the price of reading a log before it closes. }
  sSnapshot := ExpandConstant('{tmp}\innoLogSnapshot.txt');
  if not CopyFile(ExpandConstant('{log}'), sSnapshot, False) then
    Exit;
  if not LoadStringsFromFile(sSnapshot, lSetupLines) then
    Exit;
  SetArrayLength(lBanner, 2);
  lBanner[0] := '';
  lBanner[1] := '==== HomerView installer (Inno Setup)  '
    + GetDateTimeString('yyyy/mm/dd hh:nn:ss', '-', ':') + ' ====';
  SaveStringsToFile(AddBackslash(sFolder) + 'HomerView_setup.log', lBanner, True);
  SaveStringsToFile(AddBackslash(sFolder) + 'HomerView_setup.log', lSetupLines, True);
end;

{ What the installer already knows, handed to the summary so ONE box tells the
  whole story instead of two telling halves. }
procedure saveResultsForSummary(sFolder: string; sText: string);
var
  lsLines: TArrayOfString;
begin
  SetArrayLength(lsLines, 1);
  lsLines[0] := sText;
  SaveStringsToFile(AddBackslash(sFolder) + 'HomerView_setup_results.txt', lsLines, False);
end;

{ The single Results box: always shown, always last.
  WHY IT IS A SEPARATE PROGRAM. The finish page's checkboxes run AFTER this
  code has had its last say, so the disposition of each one is not known here.
  Setup launches the summary WITHOUT WAITING, so the box appears once every
  step has finished and closing it is the last thing that happens. }
procedure showResultsSummary(sFolder: string);
var
  iResult: Integer;
  oWait: TExecWait;
begin
  { WAITING IN A SILENT RUN (4 December 2026): the Homer Suite installer runs this setup with /silent /default and goes
    on to its own Results box when this setup ends; without waiting, the two boxes were open at once. With screens,
    setup still does not wait, as above. }
  if WizardSilent then oWait := ewWaitUntilTerminated else oWait := ewNoWait;
  try
    { AS THE PERSON, NOT THE ADMINISTRATOR (2 November 2026): the helper now starts HomerView after its box, and a
      program started from an elevated process runs elevated, with the wrong profile's settings. }
    ExecAsOriginalUser(ExpandConstant('{cmd}'),
      '/c ""' + ExpandConstant('{app}\scripts\summarizeSetup.cmd') + '" "' + sFolder + '""',
      ExpandConstant('{app}'), SW_HIDE, oWait, iResult);
  except
  end;
end;

procedure DeinitializeSetup();
var
  sBreak, sLogFolder, sMessage: String;
begin
  { DeinitializeSetup RUNS WHENEVER SETUP EXITS, INCLUDING ON CANCEL.
    Announcing success to somebody who has just backed out would be a plain
    lie. And there is nobody to read a box in a silent installation, where it
    would wait for ever for a click no script can give. }
  { A SILENT /DEFAULT RUN SHOWS ITS RESULTS (4 December 2026, kit 1.377.0): homerResultsShown is true with screens,
    and in a /silent /default run, which a person is watching; the launch that follows the box comes with it. }
  if (not bInstalled) or not homerResultsShown() then
    Exit;
  sBreak := #13#10;

  { The logs folder, under this user's application data. A file in C:\temp used
    to carry this path up from the non-elevated script; that file is gone, and
    with it a stray file outside the program's own folders and a second copy of
    a fact that had already fallen out of step once. }
  sLogFolder := ExpandConstant('{localappdata}\HomerView\logs');
  ForceDirectories(sLogFolder);

  // Where it is; the marked boxes are reported by summarizeSetup, which runs
  // after them. pandoc runs here from its own outcome line.
  sMessage := 'HomerView {#AppVersion} is installed in ' + ExpandConstant('{app}') + '.' + sBreak + sBreak;
  if homerOutcomeLine(iPandoc) <> '' then
    sMessage := sMessage + '  ' + homerOutcomeLine(iPandoc) + sBreak;

  appendSetupLog(sLogFolder);
  saveResultsForSummary(sLogFolder, sMessage);
  showResultsSummary(sLogFolder);
end;
