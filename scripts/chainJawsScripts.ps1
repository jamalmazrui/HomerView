# chainJawsScripts.ps1 -- bind HomerView's keys inside the browser, and
# nowhere else.
#
# Compiling HomerView.jsb into a JAWS settings folder does not make JAWS run
# it. JAWS loads the script file NAMED AFTER THE EXECUTABLE, plus the default
# file, and nothing else. Nothing on the machine is called HomerView.exe, so
# HomerView.jsb sat there being loaded by nobody.
#
# WHAT THIS WRITES, AND IT IS THE WHOLE LIST: two files named after the
# browser, in the user settings folder.
#
#   <browser>.jss   Uses the factory browser scripts first, when JAWS ships
#                   any, then HomerView.jsb. The documentation calls this
#                   LAYERING: anything not overridden is inherited, so
#                   everything Vispero provides still works.
#   <browser>.jkm   [Common Keys] for the nine that must work in the address
#                   bar and in forms mode, [Virtual Keys] for the thirty-nine
#                   that act on a page. Both sections are inside the browser's
#                   own file, so both are scoped to the browser.
#
# NOTHING OUTSIDE THE BROWSER IS TOUCHED. No user default.jss, no user
# default.jkm, no MyExtensions. That is a change from every release before
# this one, and it is worth saying why each of those went.
#
#   default.jkm held nine keys, and [Virtual Keys] there applies WHEREVER A
#   VIRTUAL CURSOR IS ACTIVE -- an Outlook message, a Word document and a PDF
#   all get one. Control+O in Outlook was running HomerView's Open Document.
#
#   MyExtensions was how the scripts were reached globally, which they no
#   longer need to be, since the browser's own script file Uses HomerView.jsb
#   directly.
#
#   default.jss was read and sometimes rewritten so the chain would reach
#   MyExtensions. That file is JAWS's entire interface to Windows, and getting
#   it wrong is the failure that needs Narrator started to recover from.
#
# THE ONE KEY THAT CANNOT BE SCOPED TO THE BROWSER is the one that starts it.
# That is a Windows shortcut key, Alt+Control+Shift+H, set on a desktop shortcut by
# the installer. It runs HomerView.exe, which reconnects and raises the window
# or starts the browser, so it involves no screen reader at all -- which is
# why the same shortcut serves JAWS and NVDA.
#
# ANY CHROMIUM BROWSER, not only Edge. Which one comes from HomerView.inix, or
# from -sBrowserExe, and JAWS's own ConfigNames.ini says what its script set
# is called. Changing the setting clears the previous browser's files before
# writing the new ones, because two browsers each claiming Control+O is worse
# than either.
#
# Everything it changes is backed up first, everything it does is recorded in
# a manifest beside the scripts, and -bUndo puts it all back.
#
# Writes chainJawsScripts.log beside itself.

param(
    [switch] $bUndo,
    # Handed over by installJawsScripts so both write to the same file. Run by
    # hand it picks its own, named the same way.
    [string] $pathLogFile = "",
    # WHICH BROWSER THE KEYS ARE BOUND IN, as the executable file name --
    # msedge.exe, chrome.exe, brave.exe, vivaldi.exe. Left empty it is read
    # from HomerView.inix, and failing that it is Edge, which is what every
    # installation before this one used.
    #
    # It is a parameter as well as a setting because changing the browser has
    # to rewrite the key maps, and the settings command needs to name the
    # browser it is rewriting them for rather than depend on the file it has
    # just written being read back correctly.
    [string] $sBrowserExe = ""
)

$ErrorActionPreference = "Continue"

# THIS SCRIPT LIVES IN scripts\, and the project is one level up. Since
# 26 September 2026 every HomerView tool script sits in scripts\ beside the
# kit's, as the kit lays a project out -- in the project folder and in the
# installation alike. $pathHere is where its sibling scripts are;
# $pathRoot is the project or installation, where exec\, scripts\jaws,
# help\ and the rest are found. A copy run from a flat older layout, not
# in a folder called scripts, treats its own folder as both.
$pathHere = Split-Path -Parent $MyInvocation.MyCommand.Path
$pathRoot = if ((Split-Path -Leaf $pathHere) -ieq "scripts") { Split-Path -Parent $pathHere } else { $pathHere }
# The same file the installer is writing, when it says so. Run on its own it
# starts one of its own, named the same way.
$pathLog = $pathLogFile
if (-not $pathLog) {
    $pathLog = Join-Path $env:LOCALAPPDATA ("HomerView\logs\HomerView-jawsScripts-{0:yyyyMMdd-HHmmss}.log" -f (Get-Date))
}
try { New-Item -ItemType Directory -Force -Path (Split-Path $pathLog) | Out-Null } catch { }

# The comment that marks our own lines in somebody else's file. Anything
# between this and the end of our block is ours to remove and nothing else is.
$sMarker = "; Added by HomerView"


# THE ONE PLACE THE BROWSER IS DECIDED, and it is a file both sides read.
#
# HomerView.inix in the local application data folder is where the add-on
# keeps preferences, so the setting lives there rather than in a second store
# of this script's own. A second store is how two halves of one program come
# to disagree about which browser they are driving.
#
# The value wanted is browserPath, a full path to the executable, because that
# is what actually launches. The executable's file name is derived from it,
# because that is what JAWS names a script set after. Deriving one from the
# other means they cannot disagree either.
function chosenBrowserExe {
    param([string] $sGiven)

    if ($sGiven) {
        writeLog "  browser: $sGiven, given on the command line"
        return [System.IO.Path]::GetFileName($sGiven)
    }
    $pathInix = Join-Path $env:LOCALAPPDATA "HomerView\HomerView.inix"
    if (Test-Path $pathInix) {
        foreach ($sLine in (Get-Content $pathInix -ErrorAction SilentlyContinue)) {
            if ($sLine -match '^\s*browserPath\s*=\s*(.+?)\s*$') {
                $sPath = $Matches[1]
                if ($sPath) {
                    writeLog "  browser: $sPath, from HomerView.inix"
                    return [System.IO.Path]::GetFileName($sPath)
                }
            }
        }
        writeLog "  HomerView.inix is here but names no browser, so Edge is assumed"
    } else {
        writeLog "  no HomerView.inix yet, so Edge is assumed"
    }
    return "msedge.exe"
}

# activeBrowserExes: CHOOSE ACTIVE BROWSERS (22 October 2026, stage 5 of the Homer plan). HomerView's
# keys are bound in the browser it drives and in every browser named by activeBrowsers in
# HomerView.inix, a comma-separated list of executable names (chrome.exe, brave.exe), so changing
# the driven browser needs no reinstall. This is safe now that the helper routes a page command
# only to HomerView's own session (verified-session routing): in any other window of an active
# browser, the key goes on to the browser. The driven browser comes first.
function activeBrowserExes {
    param([string] $sChosen)
    $lExes = @($sChosen)
    $pathInix = Join-Path $env:LOCALAPPDATA "HomerView\HomerView.inix"
    if (Test-Path $pathInix) {
        foreach ($sLine in (Get-Content $pathInix -ErrorAction SilentlyContinue)) {
            if ($sLine -match '^\s*activeBrowsers\s*=\s*(.*?)\s*$') {
                foreach ($sOne in ($Matches[1] -split ',')) {
                    $sName = [System.IO.Path]::GetFileName($sOne.Trim())
                    if ($sName -and -not ($lExes | Where-Object { $_ -ieq $sName })) { $lExes += $sName }
                }
            }
        }
    }
    # EVERY INSTALLED CHROMIUM BROWSER, NOT ONE CHOSEN (2 November 2026). HomerView's keys act only in a window of
    # HomerView's own browser profile -- in any other window the helper answers 3 and the key goes to the browser --
    # so binding them in Edge, Chrome, Brave and Vivaldi at once costs nothing and makes the choice of browser a
    # question of which one HomerView launches, not of which one JAWS knows. Firefox is not Chromium and is never
    # included. HomerView.inix may say chromiumBrowsers = chosen to go back to the chosen browser alone.
    $bAll = $true
    if (Test-Path $pathInix) {
        foreach ($sLine in (Get-Content $pathInix -ErrorAction SilentlyContinue)) {
            if ($sLine -match '^\s*chromiumBrowsers\s*=\s*chosen\s*$') { $bAll = $false }
        }
    }
    if ($bAll) {
        foreach ($sName in @("brave.exe", "chrome.exe", "msedge.exe", "vivaldi.exe")) {
            $bFound = $false
            foreach ($sHive in @("HKLM:", "HKCU:")) {
                if (Test-Path "$sHive\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\$sName") { $bFound = $true }
            }
            if ($bFound -and -not ($lExes | Where-Object { $_ -ieq $sName })) {
                $lExes += $sName
                writeLog "  $sName is installed, so HomerView's keys are bound in it too"
            }
        }
    }
    writeLog ("  active browsers: " + ($lExes -join ", "))
    return ,$lExes
}

function writeLog {
    param([string] $sMessage)
    $sStamped = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $sMessage
    Write-Host $sStamped
    try { Add-Content -Path $pathLog -Value $sStamped -Encoding UTF8 } catch { }
}

try { Add-Content -Path $pathLog -Value "" -Encoding UTF8 } catch {
    Write-Host "The log could not be started at $pathLog : $($_.Exception.Message)"
}

# KEYS JAWS ALREADY USES, NAMED BEFORE ANY ARE TAKEN (2 November 2026). Every HomerView key is looked up in JAWS's
# own key maps for this browser and in default.jkm, shared and user, both sections, and each one JAWS already binds is
# logged with JAWS's script, so a key HomerView takes from the reader is a choice on record, never an accident. The
# factory key maps and ConfigNames.ini are copied beside the log as well, so they can be read without the machine.
function auditKeys {
    param([string] $pathUser, [string] $pathShared, [string] $sConfigBase, [string] $sVersion)
    $dJaws = @{}
    foreach ($pathMap in @((Join-Path $pathShared "$sConfigBase.jkm"), (Join-Path $pathShared "default.jkm"), (Join-Path $pathUser "default.jkm"))) {
        if (-not (Test-Path $pathMap)) { continue }
        $sSection = ""
        foreach ($sLine in (Get-Content $pathMap -ErrorAction SilentlyContinue)) {
            if ($sLine -match '^\s*\[(.+)\]\s*$') { $sSection = $Matches[1]; continue }
            if ($sLine -match '^\s*([^;=][^=]*?)\s*=\s*(\S+)\s*$') {
                $sKey = ($Matches[1] -replace '\s', '').ToLower() -replace 'insert\+', 'jawskey+'
                if ($Matches[2] -like "hV*") { continue }
                if (-not $dJaws.ContainsKey($sKey)) { $dJaws[$sKey] = "$($Matches[2]) in $(Split-Path $pathMap -Leaf) [$sSection]" }
            }
        }
    }
    $iTaken = 0
    foreach ($sPair in ($lCommonKeys + $lPageKeys)) {
        $sKey = (($sPair -split '=', 2)[0] -replace '\s', '').ToLower()
        if ($dJaws.ContainsKey($sKey)) {
            $iTaken += 1
            writeLog "      KEY TAKEN FROM JAWS: $sPair -- JAWS binds $($dJaws[$sKey])"
        }
    }
    writeLog "      $iTaken of HomerView's $(($lCommonKeys + $lPageKeys).Count) keys are keys JAWS itself binds here"
    try {
        $pathCopies = Join-Path (Split-Path -Parent $pathLog) "jaws-$sVersion"
        New-Item -ItemType Directory -Force -Path $pathCopies | Out-Null
        foreach ($pathOne in @((Join-Path $pathShared "$sConfigBase.jkm"), (Join-Path $pathShared "default.jkm"), (Join-Path $pathShared "ConfigNames.ini"), (Join-Path $pathUser "ConfigNames.ini"))) {
            if (Test-Path $pathOne) { Copy-Item -LiteralPath $pathOne -Destination (Join-Path $pathCopies ((Split-Path (Split-Path $pathOne -Parent) -Leaf) + "-" + (Split-Path $pathOne -Leaf))) -Force }
        }
        writeLog "      JAWS's own key maps for review were copied to $pathCopies"
    } catch { writeLog "      the key maps could not be copied for review: $_" }
}

# Adds lines inside a named section of an ini-style file, rather than at the
# end of it. A key map is sectioned, so a line appended to the bottom lands in
# whichever section happens to be last and is never read as a common key.
# addToSections: every section's block placed in one reading and one writing of the key map (18 November 2026).
# Each section used to be its own read and write, and in JAWS 2025's Chrome.jkm on 17 November the second, for
# [Virtual Keys], left the file without the ten [Common Keys] lines the first had just written, though the other
# three versions kept them. One pass leaves no second rewrite to undo the first. $lPairs holds pairs of a section
# header and its lines.
function addToSections {
    param([string] $pathFile, [object[]] $lPairs)

    $lLines = @(Get-Content $pathFile)
    $lAllNew = @()
    foreach ($oPair in $lPairs) { $lAllNew += $oPair[1] }
    $lLines = @(displaceTaken $lLines $lAllNew)
    foreach ($oPair in $lPairs) { $lLines = @(placeBlock $lLines $oPair[0] $oPair[1]) }
    Set-Content -Path $pathFile -Value $lLines -Encoding UTF8
}

function displaceTaken {
    param([string[]] $lLines, [string[]] $lNewLines)
    # ANY OTHER BINDING FOR A KEY WE TAKE IS REMOVED FIRST.
    #
    # JAWSKey+L was written into [Common Keys], read back correctly, and still
    # did nothing when pressed. A key map that binds one key twice does not
    # error; one of them simply wins, and which one is not something to guess
    # at from outside. Our line is the one the user asked for, so anything else
    # binding the same key goes -- and is LOGGED, because taking a binding away
    # from somebody silently is worse than the fault it fixes.
    $lTake = @()
    foreach ($sNew in $lNewLines) { $lTake += ($sNew -split "=")[0].Trim().ToLower() }
    $lKept = @()
    foreach ($sLine in $lLines) {
        $sKey = ($sLine -split "=")[0].Trim().ToLower()
        if ($sLine -notmatch "=" -or $sLine.Trim().StartsWith(";")) { $lKept += $sLine; continue }
        if ($lTake -contains $sKey) {
            writeLog "      displaced an existing binding: $($sLine.Trim())"
            continue
        }
        $lKept += $sLine
    }
    return ,$lKept
}

function placeBlock {
    param([string[]] $lLines, [string] $sSection, [string[]] $lNewLines)

    $iSection = -1
    for ($i = 0; $i -lt $lLines.Count; $i++) {
        if ($lLines[$i].Trim().TrimStart([char]0xFEFF) -eq $sSection) { $iSection = $i; break }
    }
    $lBlock = @($sMarker) + $lNewLines + @("$sMarker ends")
    if ($iSection -lt 0) {
        writeLog "      the file has no $sSection section, so one is added"
        $lOut = $lLines + @("", $sSection) + $lBlock
    } else {
        $lOut = @()
        if ($iSection -gt 0) { $lOut += $lLines[0..$iSection] } else { $lOut += $lLines[0] }
        $lOut += $lBlock
        if ($iSection -lt ($lLines.Count - 1)) { $lOut += $lLines[($iSection + 1)..($lLines.Count - 1)] }
    }
    return ,$lOut
}

# Takes our block back out, leaving whatever was there before it untouched.
function removeOurBlock {
    param([string] $pathFile)

    $lLines = @(Get-Content $pathFile)
    $lOut = @()
    $bInside = $false
    $iRemoved = 0
    foreach ($sLine in $lLines) {
        if ($sLine.Trim() -eq $sMarker) { $bInside = $true; $iRemoved += 1; continue }
        if ($sLine.Trim() -eq "$sMarker ends") { $bInside = $false; $iRemoved += 1; continue }
        if ($bInside) { $iRemoved += 1; continue }
        $lOut += $sLine
    }
    if ($iRemoved -gt 0) {
        Set-Content -Path $pathFile -Value $lOut -Encoding UTF8
    }
    return $iRemoved
}

function findSharedSettings {
    param([string] $sVersion, [string] $sLanguage)

    # Where "Explore Shared Settings" goes. Looked for rather than assumed,
    # because a wrong guess here would mean creating a user key map from
    # nothing, which is the one outcome this whole script exists to avoid.
    # The registry first, which is how EdSharp's own script installer does it:
    # HKLM\Software\Freedom Scientific\JAWS\<version>\Target is the program
    # folder, and the factory Settings tree sits inside it. Two runs looked in
    # ProgramData, found a Settings\enu folder that was real and empty of
    # everything that matters, and wrote fresh files instead of adding to the
    # factory ones.
    $sTarget = ""
    try {
        $sTarget = (Get-ItemProperty -Path "HKLM:\Software\Freedom Scientific\JAWS\$sVersion" -Name "Target" -ErrorAction Stop).Target
    } catch {
    }
    if ($sTarget) {
        writeLog "    registry Target for JAWS $sVersion : $sTarget"
    } else {
        writeLog "    registry Target for JAWS $sVersion could not be read"
    }
    # SCRIPTS, NOT SETTINGS, AND THAT IS WHERE EVERY SEARCH WENT WRONG.
    #
    # Run after run reported "JAWS ships no msedge.jsb" and an empty shared
    # inventory, and the reason was not that the files are hidden inside the
    # installation: it is that the factory script set lives in a SCRIPTS
    # folder while this looked only in SETTINGS. default.jss, default.jkm and
    # default.jsd are all in ProgramData\Freedom Scientific\JAWS\<version>\
    # Scripts, which is where copies of them were finally taken from on
    # 17 September 2026.
    #
    # Settings is still searched, and first, because ConfigNames.ini really is
    # there. Both are looked in now rather than one being assumed.
    $lCandidates = @()
    if ($sTarget) {
        $lCandidates += (Join-Path $sTarget "Settings\$sLanguage")
        $lCandidates += (Join-Path $sTarget "Settings")
        $lCandidates += (Join-Path $sTarget "Scripts\$sLanguage")
        $lCandidates += (Join-Path $sTarget "Scripts")
    }
    $lCandidates += @(
        (Join-Path $env:ProgramData "Freedom Scientific\JAWS\$sVersion\Scripts\$sLanguage"),
        (Join-Path $env:ProgramData "Freedom Scientific\JAWS\$sVersion\Scripts"),
        (Join-Path ${env:ProgramFiles} "Freedom Scientific\JAWS\$sVersion\Scripts\$sLanguage"),
        (Join-Path ${env:ProgramFiles} "Freedom Scientific\JAWS\$sVersion\Scripts"),
        (Join-Path $env:ProgramData "Freedom Scientific\JAWS\$sVersion\Settings\$sLanguage"),
        (Join-Path ${env:ProgramFiles} "Freedom Scientific\JAWS\$sVersion\Settings\$sLanguage"),
        (Join-Path ${env:ProgramFiles(x86)} "Freedom Scientific\JAWS\$sVersion\Settings\$sLanguage"),
        (Join-Path $env:ProgramData "Freedom Scientific\JAWS\$sVersion\Settings"),
        (Join-Path ${env:ProgramFiles} "Freedom Scientific\JAWS\$sVersion\Settings"),
        (Join-Path ${env:ProgramFiles(x86)} "Freedom Scientific\JAWS\$sVersion\Settings")
    )
    # Every candidate is reported with what was found in it, because two runs
    # have now ended with an empty shared inventory and no way to tell whether
    # the folder was wrong or genuinely bare.
    foreach ($sCandidate in $lCandidates) {
        if (Test-Path $sCandidate) {
            $bHas = Test-Path (Join-Path $sCandidate "default.jkm")
            writeLog "    candidate: $sCandidate -- default.jkm $(if ($bHas) { 'IS' } else { 'is NOT' }) here"
        }
    }
    # The folder that HAS the factory files, not merely the first that exists.
    #
    # Taking the first that existed found C:\ProgramData\...\Settings\enu, which
    # is real and holds none of them, so the inventory came back empty, the
    # factory MyExtensions.jss was never copied, and a fresh one was written
    # over the top of it. Checking that a folder is there is not checking that
    # it is the right folder.
    foreach ($sCandidate in $lCandidates) {
        if (Test-Path (Join-Path $sCandidate "default.jkm")) { return $sCandidate }
    }
    # Nothing had default.jkm in it, so report whichever exists and let the log
    # say plainly that the factory files were not found.
    foreach ($sCandidate in $lCandidates) {
        if (Test-Path $sCandidate) { return $sCandidate }
    }
    return ""
}

function compileFile {
    param([string] $sCompiler, [string] $pathJss)

    $sBase = [System.IO.Path]::GetFileNameWithoutExtension($pathJss)
    $pathJsb = Join-Path (Split-Path -Parent $pathJss) "$sBase.jsb"
    writeLog "      compiling $sBase.jss"
    $sOutput = & $sCompiler $pathJss 2>&1 | Out-String
    foreach ($sLine in ($sOutput -split "`n")) {
        if ($sLine.Trim()) { writeLog "        $($sLine.Trim())" }
    }
    if ($sOutput -match '(?m)^.*\bError:') {
        writeLog "      ERROR: the compiler rejected $sBase.jss. The lines above say where."
        return $false
    }
    if (-not (Test-Path $pathJsb)) {
        writeLog "      ERROR: no $sBase.jsb was produced."
        return $false
    }
    $iSize = (Get-Item $pathJsb).Length
    if ($iSize -lt 100) {
        writeLog "      ERROR: $sBase.jsb is only $iSize bytes, which is too small to be a build."
        return $false
    }
    writeLog "      compiled $sBase.jsb ($iSize bytes)"
    return $true
}

writeLog "chainJawsScripts starting"
writeLog "  script:            $($MyInvocation.MyCommand.Path)"
writeLog "  PowerShell:        $($PSVersionTable.PSVersion)"
writeLog "  platform:          $([System.Environment]::OSVersion.VersionString)"
writeLog "  running as:        $env:USERNAME"
writeLog "  program data:      $env:ProgramData"
writeLog "  undoing:           $bUndo"
writeLog ""

$pathJawsRoot = Join-Path $env:APPDATA "Freedom Scientific\JAWS"
if (-not (Test-Path $pathJawsRoot)) {
    writeLog "JAWS is not installed for this user, so there is nothing to do."
    exit 0
}
$lVersions = @(Get-ChildItem -Path $pathJawsRoot -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^\d{4}(\.\d+)?$' })
if ($lVersions.Count -eq 0) {
    writeLog "No JAWS version folders were found under $pathJawsRoot."
    exit 0
}
writeLog "JAWS versions found: $(($lVersions | ForEach-Object { $_.Name }) -join ', ')"
writeLog ""

# The launch command works from anywhere, because before HomerView runs there
# is no browser window to be in. The rest are browser commands and are bound in
# the browser's own key map.
$lCommonKeys = @(
    # THE SCREEN READER MODIFIER IS GONE FROM ALL BUT NOTHING, AND ON PURPOSE.
    #
    # These used to be Alt+JAWSKey+letter, which is three keys for a command and
    # a different three on NVDA, where the same command was Alt+NVDA+letter. The
    # modifier was there because these keys used to live in default.jkm and had
    # to be safe in EVERY program on the machine. They live in the browser's own
    # key map now, so the only things they can collide with are the browser, the
    # page, and each other.
    #
    # ALT+SHIFT+LETTER RATHER THAN ALT+LETTER, AND THIS IS THE WHOLE ANALYSIS.
    # Chromium fires an HTML ACCESSKEY on Alt+letter. It does NOT on
    # Alt+Shift+letter. These are [Common Keys], so they fire in the address bar
    # and inside form fields too -- which is exactly where a page's accesskeys
    # are most likely to exist and most likely to be wanted. Alt+Shift keeps the
    # mnemonic letter and takes nothing from the page.
    #
    # WHAT EDGE ITSELF CLAIMS, from Microsoft's current list: Alt alone, Alt+D,
    # Alt+E, Alt+F, Alt+Left, Alt+Right, Alt+Home, Alt+F4, Alt+Shift+B,
    # Alt+Shift+I and Alt+Shift+T. Nothing else with Alt. JAWS, NVDA and Windows
    # claim nothing at all on Alt+letter or Alt+function key.
    #
    # ONE DELIBERATE OVERRIDE: Alt+Shift+B is Edge's "focus the first item in
    # the favorites bar". HomerView's browser runs on a profile of its own with
    # no favorites bar worth focusing, the key is scoped to that window alone,
    # and B is the only mnemonic Choose Browser has. Taken knowingly.
    #
    # TWO CANNOT BE SPELLED, AND WERE RENAMED RATHER THAN GIVEN AN ARBITRARY
    # LETTER. "Check Accessibility with IBM" became "with Equal Access", which
    # is IBM's own name for the engine and what the NVDA side already called it,
    # so E is a real mnemonic. "Diagnostics" became "Report Diagnostics",
    # because D was already Dismiss Dialog's only letter and R is a word in the
    # command rather than a letter picked from the middle of one.
    #
    # ALT+F10 IS THE ONE THAT IS NOT A LETTER, and F10 is the menu key in
    # Windows, which is a stronger association than any letter in "Alternate
    # Menu" would be. Free of Edge, Windows, JAWS, NVDA and HomerView, and a
    # function key can never be an accesskey.
    #
    # LAUNCH KEEPS THREE MODIFIERS ON PURPOSE. Alt+Control+Shift+H is the
    # Windows shortcut key on the desktop icon, so binding the same key here
    # means one key to learn rather than two, and it still works if that icon is
    # ever deleted.
    "Alt+Control+Shift+H=hVLaunchHomerView",
    "Alt+F10=hVShowHomerViewMenu",
    "Alt+Shift+A=hVCheckAccessibility",
    "Alt+Shift+B=hVChooseBrowser",
    "Alt+Shift+C=hVFindContacts",
    "Alt+Shift+D=hVDismissDialog",
    # EDIT SETTINGS ON ALT+SHIFT+E (19 October 2026), the Homer suite's key for
    # it in every app; it was Alt+Shift+S. Check with Equal Access, which had
    # Alt+Shift+E here, is offered by Check Accessibility, as on NVDA.
    "Alt+Shift+E=hVOpenSettings",
    # HOTKEY SUMMARY HAS NO KEY (24 November 2026), as in every Homer app; the Alternate Menu runs it by name.
    # COPY LOG ON CONTROL+F12 (19 December 2026), the key every Homer app uses for it; it was Alt+Shift+L.
    "Control+F12=hVCopyLogToClipboard",
    "Alt+Shift+R=hVSayDiagnostics"
)


# WHAT EDGE'S SETTINGS ARE ACTUALLY CALLED, discovered rather than assumed.
#
# I assumed "msedge" and was wrong, and the evidence was in this script's own
# log all along: it probes for default, MyExtensions and msedge files and
# reported NOTHING for msedge, in either settings folder. A key map named
# msedge.jkm sits where JAWS never looks.
#
# JAWS+Q in the browser says what is really going on:
#
#   "Microsoft Edge with Chromium settings are used in the msedge.dll
#    application. The configuration name is wikipedia."
#
# Two facts there. THE APPLICATION IS msedge.DLL, not the exe. And its
# SETTINGS ALIAS is "Microsoft Edge with Chromium" -- that is the base name
# JAWS loads configuration files under, exactly as Appendix D describes for
# Internet Explorer: take the executable name, look it up in ConfigNames.ini,
# and load every file beginning with the alias found there.
#
# ("wikipedia" is a third layer again: JAWS 17 and later load a DOMAIN script
# set on top of the application's when a matching site is open. Not something
# to write to, but worth knowing it is there, because a domain key map would
# take precedence over ours on that site.)
#
# So the alias is looked up rather than hard-coded, because it can differ by
# JAWS version and language. ConfigNames.ini first, in the user folder then
# the shared one; then any existing Edge key map in either folder; and only
# then the name JAWS reported here, as a last resort.
function browserConfigName {
    param([string] $pathUser, [string] $pathShared, [string] $sExeBase)

    # WHAT THE BROWSER'S SETTINGS ARE ACTUALLY CALLED, discovered rather than
    # assumed. I assumed "msedge" once and was wrong, and the evidence was in
    # this script's own log all along: it probed for msedge files and reported
    # nothing, in either settings folder. A key map named msedge.jkm sits where
    # JAWS never looks.
    #
    # JAWS+Q in the browser says what is going on:
    #
    #   "Microsoft Edge with Chromium settings are used in the msedge.dll
    #    application. The configuration name is wikipedia."
    #
    # Two facts there. THE APPLICATION IS msedge.DLL, not the exe. And its
    # settings alias is "Microsoft Edge with Chromium" -- the base name JAWS
    # loads configuration files under. The rule, from Appendix D: take the
    # executable name, look it up in ConfigNames.ini, and load every file
    # beginning with the alias found there.
    #
    # ("wikipedia" is a third layer again: JAWS 17 and later load a DOMAIN
    # script set named after the site. Nothing here uses that.)
    #
    # THE LAST RESORT IS THE EXECUTABLE NAME ITSELF, which is what JAWS uses
    # when ConfigNames.ini has no entry -- so it is the documented answer
    # rather than a guess. It is NOT default.jkm. Falling back to the default
    # key map would put the keys in every program with a virtual cursor, which
    # is the whole thing this design exists to stop; better a key map JAWS may
    # not read than a key that fires in Outlook.
    foreach ($pathWhere in @($pathUser, $pathShared)) {
        if (-not $pathWhere) { continue }
        $pathIni = Join-Path $pathWhere "ConfigNames.ini"
        if (-not (Test-Path $pathIni)) { continue }
        foreach ($sLine in (Get-Content $pathIni)) {
            if ($sLine -match "^\s*$([regex]::Escape($sExeBase))\s*=\s*(.+?)\s*$") {
                writeLog "    ConfigNames.ini in $pathWhere says $sExeBase is '$($Matches[1])'"
                return $Matches[1]
            }
        }
    }
    foreach ($pathWhere in @($pathUser, $pathShared)) {
        if (-not $pathWhere) { continue }
        $oFound = Get-ChildItem -Path $pathWhere -Filter "*$sExeBase*.jkm" -File -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($oFound) {
            $sName = [System.IO.Path]::GetFileNameWithoutExtension($oFound.Name)
            writeLog "    found an existing key map, so the settings name is '$sName'"
            return $sName
        }
    }
    writeLog "    ConfigNames.ini has no entry for $sExeBase, so JAWS uses the executable"
    writeLog "    name itself and so do we: '$sExeBase'"
    return $sExeBase
}


# THE PAGE KEYS, WHICH GO IN [Virtual Keys] OF THE BROWSER'S OWN KEY MAP.
#
# NO ALT+CONTROL ANYWHERE IN THIS LIST, AND THAT IS A STANDING HOMER RULE
# RATHER THAN A HOMERVIEW ONE. Windows reserves Alt+Control+key, and
# Alt+Control+Shift+key, for the shortcut key on a .lnk file. Every Homer tool
# that wants a key reachable from anywhere takes one of those, so no Homer
# program may spend one on an ordinary binding: doing so would quietly take a
# slot away from a desktop shortcut, and the collision shows up as the wrong
# program opening with nothing to explain it. That is how Alt+Control+H turned
# out to belong to HomerScribe.
#
# Session Log moved off Alt+Control+F1 for that reason and is Control+Shift+L,
# L for Log, beside Alt+Shift+L which puts the log on the clipboard. Edge uses
# Control+Shift+L for paste and go, which is address bar work; this binding is
# in [Virtual Keys] and exists only while the virtual cursor is active, so the
# two never meet.
#
# Launch is the one exception and is not one: Alt+Control+Shift+H IS the
# desktop shortcut's key, so binding the same key here spends nothing and
# means one key to learn rather than two.
#
# Two lists, and the split is by WHEN THE KEY IS SAFE rather than by what the
# command does. [Virtual Keys] applies only while the virtual cursor is
# active, so a plain letter here cannot type itself into a form field or the
# address bar. Shift+Q is taken at his decision: a page has one main region,
# so the native meaning of Shift+Q, the PREVIOUS one, has nowhere to go.
#
# Both lists now live in the browser's key map, so both are scoped to the
# browser. Two empty lists that used to sit here -- one for keys the
# application key map could not resolve, one for keys still in default.jkm --
# are gone with the approach that needed them.
$lPageKeys = @(
    # SAY YIELD ON NVDA'S KEY (2 November 2026). It was on the JAWS menu only; NVDA has it on Alt+Y, which nothing in
    # Edge, Windows or JAWS claims. Say Address takes NO key here: JAWS+A is JAWS's own address bar command, and
    # HomerView must leave every JAWS and NVDA key in Edge working. The address command stays on the menu, and NVDA,
    # which has no such key of its own, has it on Alt+A. Yield Structure stays on the menu: its NVDA key, Alt+Shift+Y,
    # is JAWS's table cell up in the laptop layout (KeyOwnership.inix).
    "Alt+Y=hVSayYield",
    "Control+Shift+L=hVOpenSessionLog",
    "Alt+F1=hVShowAbout",
    "Alt+M=hVSayMetadata",
    "Alt+N=hVListNames",
    "Alt+Shift+F1=hVOpenQuickStart",
    "Alt+Shift+P=hVCopyPageLinks",
    "Alt+Shift+W=hVDownloadFiles",
    "Alt+R=hVRecentPages",
    "Control+F11=hVElevateVersion",
    "Alt+Shift+F8=hVGoToSelectionStart",
    "Alt+F3=hVFindWordAtCursor",
    "Alt+Shift+F3=hVFindWordAtCursorBackwards",
    "Alt+Shift+F=hVOpenPageFolder",
    "Control+F=hVFindForwards",
    "Control+F1=hVKeyDescriber",
    "Control+F8=hVCopyAll",
    "Control+O=hVOpenDocument",
    "Control+S=hVSavePage",
    "Control+Shift+E=hVExtractByPattern",
    "Control+Shift+Y=hVYieldByPattern",
    "Control+Shift+F1=hVShowHistory",
    # THE HOMER SUITE'S KEYS (19 December 2026): F4 Current Windows and Control+Shift+F4 Close All but Current
    # Window, as with NVDA; Alt+F12 Play Tutorials and Control+Shift+Backslash the page folder in FileDir, as in
    # every Homer app.
    "Shift+F4=hVSayTabNames",
    "F4=hVListTabs",
    "Control+Shift+F4=hVTabCloseOthers",
    "Alt+F12=hVPlayTutorials",
    "Control+Shift+Backslash=hVShowPageFolderInFileDir",
    "Shift+F9=hVExtractMainContent",
    "Alt+Apostrophe=hVSayClipboard",
    "Alt+C=hVCopyAppend",
    "Alt+F8=hVReadAll",
    "Alt+L=hVDescribeLinkTarget",
    "Alt+Shift+Apostrophe=hVClearClipboard",
    "Control+Apostrophe=hVSaveClipboard",
    "Control+C=hVCopySelection",
    "F8=hVStartSelection",
    "Shift+F8=hVCompleteSelection",
    "Control+Shift+Apostrophe=hVAppendClipboard",
    "Shift+Q=hVMoveToProbableMain",
    "Control+F3=hVFindByPattern",
    "Control+Shift+F=hVFindBackwards",
    "Control+Shift+F3=hVFindByPatternBackwards",
    "F3=hVFindNext",
    "Shift+F3=hVFindPrevious"
)

$iDone = 0
$iSkipped = 0
$iFailed = 0

# DECIDED ONCE, BEFORE THE LOOP, so every settings folder is set up for the
# same browser. Reading the setting per folder would let a file changed while
# this runs leave two JAWS versions pointing at different browsers.
$sBrowserExe = chosenBrowserExe $sBrowserExe
$lBrowserExes = activeBrowserExes $sBrowserExe
writeLog ""

foreach ($folderVersion in $lVersions) {
    $sVersion = $folderVersion.Name
    writeLog "JAWS $sVersion"

    $lCompilers = @(
        (Join-Path ${env:ProgramFiles} "Freedom Scientific\JAWS\$sVersion\scompile.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Freedom Scientific\JAWS\$sVersion\scompile.exe")
    )
    $sCompiler = $lCompilers | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $sCompiler) {
        writeLog "  scompile.exe for JAWS $sVersion was not found, so this version is skipped."
        writeLog ""
        $iSkipped += 1
        continue
    }

    $lSettings = @(Get-ChildItem -Path (Join-Path $folderVersion.FullName "Settings") -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^[A-Za-z]{3}$' })
    if ($lSettings.Count -eq 0) {
        writeLog "  no settings folder, so skipping this version"
        writeLog ""
        $iSkipped += 1
        continue
    }

    foreach ($folderLanguage in $lSettings) {
        $pathUser = $folderLanguage.FullName
        $sLanguage = $folderLanguage.Name
        $pathShared = findSharedSettings $sVersion $sLanguage
        writeLog "  user settings:   $pathUser"
        if ($pathShared) {
            writeLog "  shared settings: $pathShared"
        } else {
            writeLog "  shared settings: NOT FOUND"
        }

        # What is already there, recorded before anything is changed. This
        # answers on its own the question of whether another script set has
        # been here first, and what the browser's files are really called.
        writeLog "  what is already in place:"
        foreach ($sBase in @("default", "MyExtensions", "msedge",
                             "Microsoft Edge with Chromium", "chrome",
                             "Google Chrome", "brave", "vivaldi")) {
            foreach ($sWhere in @("user", "shared")) {
                $pathWhere = if ($sWhere -eq "user") { $pathUser } else { $pathShared }
                if (-not $pathWhere) { continue }
                $lFound = @(Get-ChildItem -Path $pathWhere -Filter "$sBase.*" -File -ErrorAction SilentlyContinue |
                    Where-Object { $_.Extension -match '^\.(jss|jsb|jkm|jsd)$' } |
                    ForEach-Object { $_.Name })
                if ($lFound.Count -gt 0) {
                    writeLog "    $sWhere : $($lFound -join ', ')"
                }
            }
        }

        $pathManifest = Join-Path $pathUser "homerViewChain.manifest"

        # ---------------------------------------------------------------- undo
        if ($bUndo) {
            if (-not (Test-Path $pathManifest)) {
                writeLog "  nothing was recorded as done here, so there is nothing to undo"
                writeLog ""
                continue
            }
            foreach ($sEntry in (Get-Content $pathManifest)) {
                $lParts = $sEntry -split "\|", 2
                if ($lParts.Count -lt 2) { continue }
                $sAction = $lParts[0]
                $sName = $lParts[1]
                # A record of WHICH BROWSER this folder was set up for,
                # not a file. It is read on the way in, to clear a
                # previous browser when the setting has changed.
                if ($sAction -eq "browser") { continue }
                $pathFile = Join-Path $pathUser $sName
                if ($sAction -eq "created") {
                    # THE MANIFEST SAYS WE MADE IT; THE FILE SAYS WHETHER IT
                    # STILL IS. A source file that no longer carries our marker
                    # has been replaced since -- on 1 September 2026 by JAWS's
                    # own msedge.jss, put back after an earlier release had
                    # moved it aside. Deleting that on the strength of a stale
                    # manifest line would take out the factory Edge scripts,
                    # which is the fault this release exists to undo. Our block
                    # comes out of it instead.
                    $bStillOurs = $true
                    if (($pathFile -like "*.jss") -and (Test-Path $pathFile)) {
                        $bStillOurs = ((Get-Content $pathFile -Raw) -match [regex]::Escape($sMarker))
                    }
                    if (-not $bStillOurs) {
                        $iOut = removeOurBlock $pathFile
                        writeLog "    $sName is no longer ours, so it was left in place"
                        writeLog "      ($iOut line(s) of ours taken back out of it)"
                        continue
                    }
                    foreach ($sExtension in @("", ".jsb")) {
                        $pathGone = if ($sExtension) { [System.IO.Path]::ChangeExtension($pathFile, "jsb") } else { $pathFile }
                        if (Test-Path $pathGone) {
                            Remove-Item $pathGone -Force
                            writeLog "    removed $(Split-Path $pathGone -Leaf), which we created"
                        }
                    }
                } elseif ($sAction -eq "edited") {
                    # OUR LINES OUT, NOT THE BACKUP IN (8 October 2026, from an audit by
                    # another AI): copying the backup back over the file undid every edit
                    # made to it since the install. A file that still carries our marker
                    # loses only our block; a missing one comes back from the backup; one
                    # replaced since is left alone, with the backup kept beside it.
                    $pathBackup = "$pathFile.homerViewBackup"
                    if (Test-Path $pathFile) {
                        if ((Get-Content $pathFile -Raw) -match [regex]::Escape($sMarker)) {
                            $iOut = removeOurBlock $pathFile
                            writeLog "    took $iOut of our lines back out of $sName, keeping any other change made to it"
                            if (Test-Path $pathBackup) { Remove-Item $pathBackup -Force }
                        } else {
                            writeLog "    $sName no longer carries our lines, so it was left as it is"
                            if (Test-Path $pathBackup) { writeLog "      (the backup taken before the install is kept: $(Split-Path $pathBackup -Leaf))" }
                        }
                    } elseif (Test-Path $pathBackup) {
                        Copy-Item $pathBackup $pathFile -Force
                        Remove-Item $pathBackup -Force
                        writeLog "    restored $sName, which was missing, from the backup taken before it was changed"
                    }
                    # A SOURCE FILE PUT BACK IS STILL THE OLD BINARY UNTIL
                    # IT IS COMPILED. Restoring somebody's .jss and leaving
                    # our .jsb beside it would undo the file and not the
                    # behaviour, which is the worse half to leave done.
                    if ((Test-Path $pathFile) -and $sName -like "*.jss") {
                        $null = compileFile $sCompiler $pathFile
                    }
                }
            }
            # MyExtensions is not written any more, but an installation made
            # by a release that did write it still has to be put back.
            $pathMine = Join-Path $pathUser "MyExtensions.jss"
            if (Test-Path $pathMine) { $null = compileFile $sCompiler $pathMine }
            Remove-Item $pathManifest -Force
            writeLog "  undone. Restart JAWS for it to take effect."
            writeLog ""
            $iDone += 1
            continue
        }

        # ------------------------------------------------------------- install
        $lManifest = @()
        if (Test-Path $pathManifest) {
            writeLog "  this folder has been done already; it is being redone from the manifest"
            $lManifest = @(Get-Content $pathManifest)
        }

        $pathHomerJsb = Join-Path $pathUser "HomerView.jsb"
        if (-not (Test-Path $pathHomerJsb)) {
            writeLog "  ERROR: HomerView.jsb is not here. Run the HomerView installer first,"
            writeLog "         with the JAWS box marked, then run this again."
            writeLog ""
            $iFailed += 1
            continue
        }

        # --- THE BROWSER'S OWN SCRIPT SET AND KEY MAP ----------------------
        #
        # THIS IS THE WHOLE OF WHAT HOMERVIEW WRITES INTO A JAWS SETTINGS
        # FOLDER, AND THAT IS THE POINT. Two files named after the browser,
        # plus HomerView.jsb which the installer already put here. No user
        # default.jss, no user default.jkm, no MyExtensions. HomerView changes
        # no default script and no default key map, and that sentence is only
        # worth writing down while it is exactly true.
        #
        # WHAT IT REPLACED, so the reason survives. The keys used to live in
        # default.jkm: nine carrying the JAWS modifier in [Common Keys], and
        # the rest in [Virtual Keys]. [Virtual Keys] there applies WHEREVER A
        # VIRTUAL CURSOR IS ACTIVE, which is not only a browser -- an Outlook
        # message, a Word document and a PDF all get one, and Control+O in
        # Outlook was running HomerView's Open Document. The scripts were
        # reached through MyExtensions, which the factory default.jss chains,
        # so the default chain had to be understood and sometimes rewritten on
        # every machine.
        #
        # Keys in the browser's own key map simply do not exist elsewhere. No
        # guard, no passing the key back, and no guessing what JAWS would have
        # done with it.
        #
        # THE TWO SECTIONS STILL MEAN DIFFERENT THINGS, and both are now inside
        # one file, so both are scoped to the browser:
        #
        #   [Common Keys]  -- any cursor mode in this browser. The nine that
        #                     have to work in the address bar and in forms
        #                     mode: launching, the menu, hotkey help, the
        #                     accessibility scans, the log, diagnostics.
        #   [Virtual Keys] -- only while the virtual cursor is active. The
        #                     thirty-nine that act on a page, several of which
        #                     are plain letters and would type themselves in a
        #                     form field.
        #
        # THE ONE KEY THAT CANNOT LIVE HERE is launching, when the browser is
        # not running or not in front. That is now a Windows shortcut key,
        # Alt+Control+Shift+H, on a desktop shortcut the installer creates. It runs
        # HomerView.exe, which reconnects and raises the window or starts the
        # browser, so it needs no screen reader at all -- which is why one
        # shortcut serves JAWS and NVDA alike.
        # A BROWSER THAT IS NO LONGER ACTIVE HAS TO BE CLEARED FIRST: its key map would still
        # hold keys answering to scripts it no longer loads. The manifest records each browser
        # this folder was done for ("browser|<name>"), so the question is asked, not assumed.
        $lConfigBases = @()
        foreach ($sOneExe in $lBrowserExes) {
            $lConfigBases += browserConfigName $pathUser $pathShared ([System.IO.Path]::GetFileNameWithoutExtension($sOneExe))
        }
        $lPreviousBases = @()
        foreach ($sLine in $lManifest) {
            if ($sLine -match '^browser\|(.+)$') { $lPreviousBases += $Matches[1] }
        }
        foreach ($sPreviousBase in $lPreviousBases) {
            if ($lConfigBases | Where-Object { $_ -ieq $sPreviousBase }) { continue }
            writeLog "  this folder was set up for $sPreviousBase, which is no longer an active browser"
            foreach ($sSuffix in @("jkm", "jss", "jsb")) {
                $pathOld = Join-Path $pathUser "$sPreviousBase.$sSuffix"
                if (-not (Test-Path $pathOld)) { continue }
                if ($lManifest -contains "created|$sPreviousBase.$sSuffix") {
                    Remove-Item $pathOld -Force -ErrorAction SilentlyContinue
                    writeLog "    removed $sPreviousBase.$sSuffix, which we created"
                } elseif ($sSuffix -eq "jkm") {
                    $iOut = removeOurBlock $pathOld
                    writeLog "    took $iOut of our lines back out of $sPreviousBase.jkm"
                }
            }
            $lManifest = @($lManifest | Where-Object { $_ -notlike "*|$sPreviousBase.*" -and $_ -ne "browser|$sPreviousBase" })
        }
        $iFolderMissing = 0
        # EACH ACTIVE BROWSER, the same steps as when there was only one.
        foreach ($sBrowserExe in $lBrowserExes) {
        writeLog "  browser $sBrowserExe"
        $sBrowserBase = [System.IO.Path]::GetFileNameWithoutExtension($sBrowserExe)
        $sConfigBase = browserConfigName $pathUser $pathShared $sBrowserBase
        $pathBrowserJss = Join-Path $pathUser "$sConfigBase.jss"
        $pathBrowserJkm = Join-Path $pathUser "$sConfigBase.jkm"

        # THE SCRIPT FILE, WHICH LAYERS RATHER THAN REPLACES. The scripting
        # documentation's own word for it: "when one script set is loaded on
        # top of another such that scripts in the set loaded later supersede
        # scripts loaded in an earlier set. Scripts which are not overridden in
        # a set loaded later are INHERITED from a set loaded earlier." So the
        # user file Uses the factory browser binary first, when JAWS ships one,
        # and HomerView.jsb second. Everything Vispero provides still works and
        # ours is added on top.
        #
        # WRITTEN ONLY IF ABSENT, so a file somebody else made is never
        # overwritten.
        # Whether JAWS ships a script set for this browser at all. Asked once,
        # here, because both the repair below and the file written after it
        # need the answer, and asking twice is how two answers appear.
        $sFactoryJsbSeen = ""
        if ($pathShared -and (Test-Path (Join-Path $pathShared "$sConfigBase.jsb"))) {
            $sFactoryJsbSeen = Join-Path $pathShared "$sConfigBase.jsb"
        }
        # THE ANCHOR IS THE BROWSER'S OWN NAME (2 November 2026, the third and settled fix). Doug Lee's chaining
        # convention, used by his scripts for Visual Studio Code, Teams and Slack and spelled out in his Common Script
        # Elements: a chain file in the user folder named for the program begins with Use "<that name>.jsb", which loads
        # JAWS's FACTORY copy of the same name, then Uses each added set, then a filler function. An earlier release
        # judged that first line a self-reference, because on that machine JAWS shipped no Edge script set at all; there
        # the line really had nothing to load. JAWS 2025 ships Edge's own key map, msedge.jkm, and so its own script
        # set; with no Use of it, JAWS+A still pointed at AddressBar and nothing defined it ("unknown script call to:
        # addressbar"). Two guesses at a substitute layer, Virtual and then Chrome, failed the same way. So: when JAWS
        # ships any factory file under this name -- key map, documentation, source or binary -- the factory set exists
        # and the chain file Uses it first. Only when JAWS ships nothing under the name is default.jsb the layer.
        # WHERE JAWS KEEPS ITS OWN FILES, per the JAWS scripting manual ("Localization: JAWS Folder Restructure") and
        # Doug Lee's getSharedPath in JAWSUtil.vbs: key maps and documentation in Scripts\<language>, compiled .jsb
        # files and their sources one level up in Scripts itself. Every earlier search looked only in Scripts\enu, which
        # is why a factory msedge.jsb was never seen.
        $sLayer = "default"
        $lFactoryFolders = @()
        if ($pathShared) {
            $lFactoryFolders += $pathShared
            $lFactoryFolders += (Split-Path -Parent $pathShared)
            $lFactoryFolders += ((Split-Path -Parent $pathShared) -replace '\\Scripts$', '\Settings') + "\" + (Split-Path -Leaf $pathShared)
        }
        foreach ($pathFactory in $lFactoryFolders) {
            foreach ($sExtension in @("jsb", "jkm", "jsd", "jss")) {
                $pathFound = Join-Path $pathFactory "$sConfigBase.$sExtension"
                if (Test-Path $pathFound) {
                    writeLog "      JAWS ships $pathFound"
                    if ($sLayer -ieq "default") {
                        $sLayer = $sConfigBase
                        if (-not $sFactoryJsbSeen) { $sFactoryJsbSeen = $pathFound }
                    }
                    # What JAWS's own source for this browser builds on, read rather than guessed.
                    if ($sExtension -eq "jss") {
                        foreach ($oUse in ([regex]'(?im)^\s*use\s+"([^"]+)"').Matches((Get-Content $pathFound -Raw))) { writeLog "        it Uses $($oUse.Groups[1].Value)" }
                    }
                }
            }
        }
        if ($sLayer -ine "default") { writeLog "      so the factory $sConfigBase set exists and the chain file Uses it first, as Doug Lee's chain files do" }
        writeLog "      the layer under HomerView is $sLayer.jsb"
        auditKeys $pathUser $pathShared $sConfigBase $sVersion

        # A FILE OF OURS FROM EITHER RELEASE THAT GOT THE Use LINE WRONG IS
        # DELETED HERE, so the branch below writes a correct one. Two releases
        # got it wrong in different ways: one wrote no Use but ours, the next
        # wrote Use "default.jsb". The right line names the BROWSER's own jsb.
        #
        # Done before the "does it exist" test rather than inside the "it
        # exists" branch, because deleting it there would leave the folder with
        # no script file at all and the run would report a failure it caused.
        #
        # JUDGED BY OUR MARKER IN THE FILE, not by the manifest, which can say
        # "created" about a file that has since been replaced by somebody
        # else's. A factory file never carries the marker.
        if (Test-Path $pathBrowserJss) {
            $sCheck = Get-Content $pathBrowserJss -Raw
            # A FILE OF OURS THAT NAMES NO LAYER AT ALL, OR NAMES ITSELF.
            # Three releases got this wrong in three ways: none at all, then
            # default.jsb where a browser set existed, then the browser's own
            # name where none existed, which pointed the file at itself.
            # Either correct line is accepted; anything else is rewritten.
            # HomerView.jsb IS NOT A LAYER, IT IS US.
            #
            # The first version of this test asked whether the file named any
            # .jsb at all, and every file of ours names HomerView.jsb. So the
            # test was true of exactly the files it was written to catch, the
            # repair never fired, and the install reported "already here and
            # already uses HomerView.jsb" about a file with no layer under it.
            #
            # A layer is a Use line naming something that is NOT ours -- and
            # not this browser's own name either, unless JAWS really ships a
            # binary by that name, because otherwise the file is naming its
            # own compiled output.
            $bLayered = $false
            foreach ($oUse in ([regex]'(?im)^\s*use\s+"([^"]+)\.jsb"').Matches($sCheck)) {
                $sNamed = $oUse.Groups[1].Value
                if ($sNamed -ieq "HomerView") { continue }
                if (($sNamed -ieq $sConfigBase) -and (-not $sFactoryJsbSeen)) { continue }
                $bLayered = $true
            }
            # A file of ours over the wrong layer is rewritten too: one that Uses default.jsb where a factory set
            # documents the browser's own keys cut those keys off (JAWS+A, 2 November 2026).
            if (($sCheck -match [regex]::Escape($sMarker)) -and $bLayered -and ($sCheck -notmatch ('(?im)^\s*use\s+"' + [regex]::Escape($sLayer) + '\.jsb"'))) {
                writeLog "    $sConfigBase.jss is ours but does not use $sLayer.jsb; rewriting it"
                $bLayered = $false
            }
            if (($sCheck -match [regex]::Escape($sMarker)) -and (-not $bLayered)) {
                writeLog "    $sConfigBase.jss is ours and does not use $sConfigBase.jsb; rewriting it"
                writeLog "      (that is what made Control+F answer 'unknown script call')"
                Remove-Item $pathBrowserJss -Force -ErrorAction SilentlyContinue
            }
        }
        $bScriptsOk = $false
        # Only worth saying. JAWS keeps its script binaries inside its own
        # installation, not in a settings folder, so not finding one here
        # proves nothing -- and acting on that absence is what cost the Edge
        # script set.
        if ($pathShared -and (Test-Path (Join-Path $pathShared "$sConfigBase.jsb"))) {
            writeLog "    a $sConfigBase.jsb is in the shared settings folder as well"
        }
        if (-not (Test-Path $pathBrowserJss)) {
            $lJss = @($sMarker)
            # WHICH LAYER TO EXTEND, DECIDED BY LOOKING RATHER THAN ASSUMED.
            #
            # Kelly at Vispero gave the rule: a user <app>.jss should Use the
            # FACTORY <app>.jsb, so the application's own scripts are extended
            # rather than replaced. That is right wherever a factory application
            # script set exists.
            #
            # FOR EDGE ON THIS MACHINE THERE IS NONE. Copies of the machine-wide
            # folders show default.jkm, default.jss and default.jsd and NO
            # msedge.* of any kind. Edge runs on the default set alone.
            #
            # SO WRITING Use "msedge.jsb" POINTED THE FILE AT ITSELF. msedge.jss
            # compiles to msedge.jsb; naming that file inside it is a
            # self-reference, HomerView.jsb never loaded behind it, and every
            # HomerView key answered "cannot find that script" -- worse than the
            # one key that started the hunt.
            #
            # The rule is kept and the assumption is dropped: extend the factory
            # browser set WHEN THERE IS ONE, and the default set otherwise. That
            # also generalises to Chrome, Brave and Vivaldi without another line,
            # since the same question is asked about whichever browser is chosen.
            # DOUG LEE'S CHAIN-MANAGER FORMAT (2 November 2026), from JAWSUtil.vbs, his reference implementation since
            # 2009: the header line, the base Use line that loads JAWS's own set of the same name, each member's Use
            # line with its priority as a comment, and a filler function. Written this way, his installers and ours
            # recognize the file as a chain and add to it rather than replace it, so HomerView can share Edge's chain
            # with any other script set that follows the convention. HomerView takes the default priority, 5.
            $lJss = @("; JAWS Script Chain Manager File - DO NOT EDIT UNLESS YOU KNOW WHAT YOU'RE DOING", $sMarker, "")
            $sFactoryJsb = $sFactoryJsbSeen
            If ($sFactoryJsb) {
                $lJss += "use `"$sConfigBase.jsb`""
                writeLog "    extending the factory $sConfigBase set found at $sFactoryJsb"
            } else {
                $lJss += 'use "default.jsb"'
                writeLog "    JAWS ships nothing under the name $sConfigBase, so the default set is the layer to extend"
            }
            $lJss += 'use "HomerView.jsb"  ; 5'
            $lJss += ""
            $lJss += "void function filler()"
            $lJss += "; Filler to make some JAWS versions compile this file successfully."
            $lJss += "return"
            $lJss += "endFunction"
            Set-Content -Path $pathBrowserJss -Value $lJss -Encoding UTF8
            writeLog "    wrote $sConfigBase.jss, layering HomerView over the browser's own scripts"
            $lManifest += "created|$sConfigBase.jss"
            $bScriptsOk = compileFile $sCompiler $pathBrowserJss
        } else {
            $sExisting = Get-Content $pathBrowserJss -Raw
            if ($sExisting -match '(?im)^\s*use\s+"HomerView\.jsb"') {
                writeLog "    $sConfigBase.jss is already here and already uses HomerView.jsb"
                $bScriptsOk = $true
            } else {
                # SOMEBODY ELSE'S FILE, AND IT STAYS THEIRS. One Use line is
                # added inside our own marked block, which -bUndo takes out
                # again, rather than the file being replaced.
                if (-not (Test-Path "$pathBrowserJss.homerViewBackup")) {
                    Copy-Item $pathBrowserJss "$pathBrowserJss.homerViewBackup" -Force
                    writeLog "    backed up $sConfigBase.jss before adding one line to it"
                }
                $null = removeOurBlock $pathBrowserJss
                $lTheirs = @(Get-Content $pathBrowserJss)
                $iLastUse = -1
                for ($i = 0; $i -lt $lTheirs.Count; $i++) {
                    if ($lTheirs[$i] -match '(?i)^\s*use\s+"') { $iLastUse = $i }
                }
                $lBlock = @($sMarker, 'Use "HomerView.jsb"', "$sMarker ends")
                if ($iLastUse -lt 0) {
                    $lTheirs = $lBlock + $lTheirs
                } else {
                    $lTheirs = $lTheirs[0..$iLastUse] + $lBlock + $lTheirs[($iLastUse + 1)..($lTheirs.Count - 1)]
                }
                Set-Content -Path $pathBrowserJss -Value $lTheirs -Encoding UTF8
                writeLog "    added Use HomerView.jsb to the $sConfigBase.jss that was already here"
                $lManifest += "edited|$sConfigBase.jss"
                $bScriptsOk = compileFile $sCompiler $pathBrowserJss
            }
        }

        if (-not $bScriptsOk) {
            writeLog "  ERROR: $sConfigBase.jss did not compile, so no key is bound here."
            writeLog "         Binding keys to scripts that cannot load would give silent"
            writeLog "         failures, which is worse than none."
            $iFailed += 1
            writeLog ""
            continue
        }

        # --- the key map ---------------------------------------------------
        #
        # THE COPY IS THE POINT when JAWS ships one. A user key map can be used
        # in place of the factory one rather than alongside it, so a file
        # holding only our keys could cost every binding the factory file
        # provides. Starting from a copy cannot.
        if (-not (Test-Path $pathBrowserJkm)) {
            $sSharedJkm = ""
            if ($pathShared) {
                $sTry = Join-Path $pathShared "$sConfigBase.jkm"
                if (Test-Path $sTry) { $sSharedJkm = $sTry }
            }
            if ($sSharedJkm) {
                Copy-Item $sSharedJkm $pathBrowserJkm -Force
                writeLog "    copied the factory $sConfigBase.jkm into the user folder, so nothing is lost"
            } else {
                Set-Content -Path $pathBrowserJkm -Value @("[Common Keys]", "", "[Virtual Keys]") -Encoding UTF8
                writeLog "    JAWS ships no $sConfigBase.jkm, so a new one was started"
            }
            $lManifest += "created|$sConfigBase.jkm"
        } else {
            if (-not (Test-Path "$pathBrowserJkm.homerViewBackup")) {
                Copy-Item $pathBrowserJkm "$pathBrowserJkm.homerViewBackup" -Force
                writeLog "    backed up $sConfigBase.jkm before changing it"
            }
            # EVERY BLOCK OF OURS COMES OUT ONCE, BEFORE ANY GOES BACK IN.
            # removeOurBlock works on the whole file rather than on one
            # section, and calling it inside the loop below took out the
            # section that had just been written.
            $iOld = removeOurBlock $pathBrowserJkm
            if ($iOld -gt 0) { writeLog "    removed $iOld line(s) written by an earlier release" }
            if ($lManifest -notcontains "created|$sConfigBase.jkm") {
                $lManifest += "edited|$sConfigBase.jkm"
            }
        }

        $lSectionPairs = @(,@("[Common Keys]", $lCommonKeys)) + @(,@("[Virtual Keys]", $lPageKeys))
        addToSections $pathBrowserJkm $lSectionPairs
        foreach ($sPair in $lSectionPairs) { writeLog "    added $($sPair[1].Count) key(s) to $($sPair[0]) in $sConfigBase.jkm" }
        writeLog "      these work only while the browser has focus, and nowhere else"
        $lManifest += "browser|$sConfigBase"

        # AND THE SCRIPT FILE READ BACK, NOT ASSUMED.
        #
        # The keys have been read back from the key map for weeks, on the rule
        # that a count of lines written records an action while reading the
        # file records an outcome. The script file had no such check, and on
        # 17 September 2026 that cost a whole install: the run reported
        # "msedge.jss is already here and already uses HomerView.jsb" and was
        # perfectly correct, about a file with no layer under it at all.
        #
        # So the file is opened afterwards and its Use lines are logged. A file
        # naming nothing but ours is a folder that will answer "cannot find
        # that script" to every key, and it is counted as a failure here rather
        # than discovered by pressing a key tomorrow.
        if (Test-Path $pathBrowserJss) {
            $sFinalJss = Get-Content $pathBrowserJss -Raw
            $bLayerFound = $false
            foreach ($oUse in ([regex]'(?im)^\s*use\s+"([^"]+)\.jsb"').Matches($sFinalJss)) {
                $sNamed = $oUse.Groups[1].Value
                writeLog "    $sConfigBase.jss uses $sNamed.jsb"
                if ($sNamed -ieq "HomerView") { continue }
                if (($sNamed -ieq $sConfigBase) -and (-not $sFactoryJsbSeen)) {
                    writeLog "      WARNING: that is this file's own output, so it names itself"
                    continue
                }
                $bLayerFound = $true
            }
            if (-not $bLayerFound) {
                writeLog "    ERROR: $sConfigBase.jss names no layer under HomerView.jsb, so nothing"
                writeLog "           of JAWS is loaded for this browser and every key will answer"
                writeLog "           that the script cannot be found."
                $iFailed += 1
                writeLog ""
                continue
            }
        }

        # What is in the file now, not what was written to it.
        #
        # Every step in this script once reported success while the launch key
        # was being deleted by the next step. A count of lines added is a
        # record of an action; reading the key back is a record of an outcome,
        # and only one of those is worth logging.
        $lAllKeys = $lCommonKeys + $lPageKeys
        $iMissing = 0
        if (Test-Path $pathBrowserJkm) {
            $sFinal = Get-Content $pathBrowserJkm -Raw
            foreach ($sKey in $lAllKeys) {
                if (-not $sFinal.Contains($sKey)) {
                    writeLog "    ERROR: $sKey is not in $sConfigBase.jkm after writing it"
                    $iMissing += 1
                }
            }
        } else {
            writeLog "    ERROR: $sConfigBase.jkm is not there at all after writing it"
            $iMissing += 1
        }
        # THE USER'S OWN KEY MAP, KEPT FOR REVIEW WHEN A KEY IS MISSING (18 November 2026): only JAWS's shipped copies
        # were kept, so the 2025 failure could not be read from the logs.
        if ($iMissing -gt 0 -and (Test-Path $pathBrowserJkm)) {
            try {
                $pathKeep = Join-Path (Split-Path -Parent $pathLog) ("jaws-" + $sVersion)
                New-Item -ItemType Directory -Force -Path $pathKeep | Out-Null
                Copy-Item -LiteralPath $pathBrowserJkm -Destination (Join-Path $pathKeep ("user-" + $sConfigBase + ".jkm")) -Force
                $lHeaders = @(Get-Content $pathBrowserJkm | Where-Object { $_.Trim().StartsWith("[") -or $_.Trim().StartsWith([char]0xFEFF + "[") })
                writeLog "      its sections now: $($lHeaders -join ', '); the file is kept as $pathKeep\user-$sConfigBase.jkm"
            } catch { writeLog "      the user key map could not be kept for review: $_" }
        }

        $iFolderMissing += $iMissing
        }

        # AND THE OTHER HALF OF THE PROMISE, CHECKED RATHER THAN ASSERTED.
        # Nothing of ours should be in the default key map, including anything
        # an older release put there. Saying so in the log every run is what
        # keeps the claim honest.
        $pathDefaultJkm = Join-Path $pathUser "default.jkm"
        if (Test-Path $pathDefaultJkm) {
            $sDefault = Get-Content $pathDefaultJkm -Raw
            $iOurs = 0
            foreach ($sKey in $lAllKeys) {
                $sScript = ($sKey -split "=")[1]
                if ($sDefault -match [regex]::Escape($sScript)) { $iOurs += 1 }
            }
            if ($iOurs -gt 0) {
                writeLog "    NOTE: the user default.jkm still names $iOurs HomerView script(s),"
                writeLog "          left by a release before this one. Run -bUndo with that"
                writeLog "          release, or remove those lines by hand."
            } else {
                writeLog "    the user default.jkm names nothing of HomerView's, as intended"
            }
        } else {
            writeLog "    there is no user default.jkm here, which is how HomerView leaves it"
        }

        if ($iFolderMissing -gt 0) {
            $iFailed += 1
        } else {
            writeLog "    all $($lAllKeys.Count) keys read back correctly for $($lBrowserExes.Count) browser(s)"
            $iDone += 1
        }


        if ($lManifest.Count -gt 0) {
            Set-Content -Path $pathManifest -Value ($lManifest | Select-Object -Unique) -Encoding UTF8
        }
        writeLog ""
    }
}

writeLog "Finished. $iDone folders done, $iSkipped skipped, $iFailed with a problem."
if ($iFailed -gt 0) {
    writeLog "Read the lines above. Nothing that failed was left half done."
    exit 1
}
if (-not $bUndo) {
    writeLog "RESTART JAWS. Then press Alt+Control+Shift+H, which is a Windows shortcut"
    writeLog "key on the HomerView desktop icon and works whatever has focus."
    writeLog "Every other key works while the browser is in front: Alt+F10"
    writeLog "for every command and its key."
    writeLog "With HomerView's browser focused, Insert+Q says which scripts are loaded."
    writeLog "Nothing outside the browser was changed: no default.jss, no default.jkm,"
    writeLog "no MyExtensions. To put back what was written: chainJawsScripts -bUndo"
}
exit 0
