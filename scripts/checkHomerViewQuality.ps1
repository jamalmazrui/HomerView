# checkHomerViewQuality.ps1 -- fifteen quality checks for the HomerView JAWS port.
#
# READ-ONLY. It reads jaws\HomerView.jss, jaws\HomerView.jkm, jaws\HomerView.jsd
# and HomerView.cs, and writes nothing but its own log beside this script. It
# cannot damage a build.
#
# Each check reports WHAT IT FOUND before it judges. A check that only says
# "passed" is the project's own recurring fault wearing the uniform of a
# solution: it tells you the step ran, not that it worked.
#
# The eleventh check in the notes -- nothing used before it is defined -- is
# not here. It already lives in checkJawsScripts.ps1, and two implementations
# of one rule eventually disagree.
#
# Regexes are single quoted because PowerShell interpolates $ and ` inside
# double quotes. That is the language requiring a form, not a style choice.

param (
    [string] $sRoot = "",
    [switch] $bChild
)

$ErrorActionPreference = "Continue"

$script:iFail = 0
$script:sLogFile = ""

function writeLog {
    param ([string] $sText)
    Write-Host $sText
    if ($script:sLogFile -ne "") {
        try { Add-Content -LiteralPath $script:sLogFile -Value $sText -Encoding UTF8 } catch { }
    }
}

function reportFail {
    param ([string] $sText)
    $script:iFail = $script:iFail + 1
    writeLog ("  FAIL  " + $sText)
}

function reportNote {
    param ([string] $sText)
    writeLog ("        " + $sText)
}

function readText {
    param ([string] $sPath)
    if (-not (Test-Path -LiteralPath $sPath)) { return $null }
    try { return (Get-Content -LiteralPath $sPath -Raw -Encoding UTF8) } catch { return $null }
}

function textLines {
    param ([string] $sText)
    if ($null -eq $sText) { return @() }
    return ($sText -split '\r?\n')
}

function literalsIn {
    param ([string] $sText)
    $lFound = New-Object System.Collections.ArrayList
    foreach ($oMatch in ([regex]'"((?:[^"\\]|\\.)*)"').Matches($sText)) {
        [void] $lFound.Add($oMatch.Groups[1].Value)
    }
    # The comma keeps this a list. Without it PowerShell unrolls a
    # one-element collection into a bare string, and indexing a string
    # hands back a single character -- which is exactly how check 4 came to
    # compare every command against the letter L.
    return ,$lFound
}

function stripLiterals {
    param ([string] $sText)
    return ($sText -replace '"(?:[^"\\]|\\.)*"', '""')
}

function normalKey {
    param ([string] $sKey)
    if ($null -eq $sKey) { return "" }
    return ($sKey -replace '\s', '').ToLower()
}

function looksLikeKey {
    param ([string] $sText)
    return ($sText -match '^(Alt\+|Control\+|Shift\+|JAWSKey\+|F\d|Insert\+)')
}

function scriptNames {
    param ([string[]] $aLines)
    $lNames = New-Object System.Collections.ArrayList
    foreach ($sLine in $aLines) {
        if ($sLine -match '^\s*Script\s+(\w+)\s*\(') { [void] $lNames.Add($Matches[1]) }
    }
    return ,$lNames
}

function functionNames {
    param ([string[]] $aLines)
    $lNames = New-Object System.Collections.ArrayList
    foreach ($sLine in $aLines) {
        if ($sLine -match '^\s*\w+\s+Function\s+(\w+)\s*\(') { [void] $lNames.Add($Matches[1]) }
    }
    return ,$lNames
}

function keyMapEntries {
    param ([string[]] $aLines)
    $lEntries = New-Object System.Collections.ArrayList
    $sSection = ""
    foreach ($sLine in $aLines) {
        $sTrim = $sLine.Trim()
        if ($sTrim -eq "" -or $sTrim.StartsWith(";")) { continue }
        if ($sTrim -match '^\[(.+)\]$') { $sSection = $Matches[1]; continue }
        if ($sTrim -match '^([^=]+)=(.*)$') {
            $sScript = $Matches[2].Trim()
            if ($sScript -eq "") { continue }
            [void] $lEntries.Add([pscustomobject] @{
                Section = $sSection
                Key     = $Matches[1].Trim()
                Script  = $sScript
            })
        }
    }
    return ,$lEntries
}

function scriptBlock {
    param ([string[]] $aLines, [string] $sName)
    $iStart = -1
    $iEnd = -1
    for ($i = 0; $i -lt $aLines.Count; $i++) {
        if ($iStart -lt 0) {
            if ($aLines[$i] -match ('^\s*Script\s+' + [regex]::Escape($sName) + '\s*\(')) { $iStart = $i }
            continue
        }
        if ($aLines[$i] -match '^\s*EndScript') { $iEnd = $i; break }
    }
    if ($iStart -lt 0) { return @() }
    if ($iEnd -lt 0) { $iEnd = $aLines.Count - 1 }
    return $aLines[$iStart..$iEnd]
}

function bigVariables {
    param ([string[]] $aLines)
    # A variable is page sized if it is built up by concatenation with itself,
    # or filled from anything that can return a whole page.
    $lBig = New-Object System.Collections.ArrayList
    for ($i = 0; $i -lt $aLines.Count; $i++) {
        if ($aLines[$i] -match '^\s*Let\s+(s\w+)\s*=\s*\1\s*\+') {
            if (-not $lBig.Contains($Matches[1])) { [void] $lBig.Add($Matches[1]) }
            continue
        }
        if (-not ($aLines[$i] -match '^\s*Let\s+(s\w+)\s*=(.*)$')) { continue }
        $sName = $Matches[1]
        $sTail = $Matches[2]
        $j = $i
        while ($j + 1 -lt $aLines.Count -and $aLines[$j + 1].Trim().StartsWith("+")) {
            $j = $j + 1
            $sTail = $sTail + $aLines[$j]
        }
        if ($sTail -match '\b(runScript|GetDocumentXML|GetElementXML|FileToString|hVCallBridge)\s*\(') {
            if (-not $lBig.Contains($sName)) { [void] $lBig.Add($sName) }
        }
    }
    return ,$lBig
}

function menuEntries {
    param ([string[]] $aMenu)
    # ONE TABLE NOW. Each row is "display<tab>script", rows separated by
    # character 7, and the dialog's row number picks the script. There is no
    # pairing to recover and no matching to verify: the correspondence is
    # inside each row. What is still worth checking is that every script named
    # in the table exists, and that the display halves are well formed.
    $lItems = New-Object System.Collections.ArrayList
    $lPairs = New-Object System.Collections.ArrayList
    $sJoined = ""
    for ($i = 0; $i -lt $aMenu.Count; $i++) {
        if (-not ($aMenu[$i] -match '^\s*Let\s+sTable\s*=\s*"')) { continue }
        $sRun = $aMenu[$i]
        $j = $i
        while ($j + 1 -lt $aMenu.Count -and $aMenu[$j + 1].Trim().StartsWith("+")) {
            $j = $j + 1
            $sRun = $sRun + $aMenu[$j]
        }
        $sJoined = $sRun
        break
    }
    foreach ($sLit in (literalsIn $sJoined)) {
        foreach ($sPart in ($sLit -split '\\7')) {
            $sRow = $sPart.Trim()
            if ($sRow.Length -lt 8) { continue }
            $lFields = $sRow -split '\\t'
            if ($lFields.Count -lt 2) {
                reportFail ("menu row has no script after the tab: " + $sRow)
                continue
            }
            [void] $lItems.Add($lFields[0].Trim())
            [void] $lPairs.Add([pscustomobject] @{
                Text = $lFields[0].Trim(); Script = $lFields[1].Trim() })
        }
    }
    return [pscustomobject] @{ Items = $lItems; Pairs = $lPairs }
}

function checkOne {
    param ($lScripts, $lKeys)
    writeLog "CHECK 1  every Script named in the .jkm exists in the .jss, and back"
    reportNote ("scripts in the .jss (" + $lScripts.Count + "): " + ($lScripts -join ", "))
    reportNote ("keys in the .jkm: " + $lKeys.Count)
    foreach ($oEntry in $lKeys) {
        if ($lScripts -notcontains $oEntry.Script) {
            reportFail ("[" + $oEntry.Section + "] " + $oEntry.Key + " names " + $oEntry.Script + ", which is not a Script in the .jss")
        }
    }
    $lBound = @($lKeys | ForEach-Object { $_.Script })
    foreach ($sName in $lScripts) {
        if ($lBound -notcontains $sName) { reportNote ($sName + " has no key, so it must be menu only") }
    }
}

function checkTwo {
    param ($oMenu, $lScripts)
    writeLog "CHECK 2  every PerformScript name in the menu exists"
    reportNote ("PerformScript calls in the menu: " + $oMenu.Pairs.Count)
    # SAY WHAT WAS FOUND. Had this been here, one look would have shown the
    # words being matched were single letters rather than command names.
    foreach ($oPair in $oMenu.Pairs) {
        reportNote ("""" + $oPair.Text + """ runs " + $oPair.Script)
    }
    foreach ($oPair in $oMenu.Pairs) {
        if ($lScripts -notcontains $oPair.Script) {
            reportFail ("the menu performs " + $oPair.Script + ", which is not a Script in the .jss")
        }
        if ($oPair.Text -eq "") {
            reportFail ("PerformScript " + $oPair.Script + " has no StringContains text before it")
        }
    }
}

function checkThree {
    param ($oMenu)
    writeLog 'CHECK 3  every menu item reads: name, sentence (Key), with no parentheses when there is no key'
    reportNote ("menu items found: " + $oMenu.Items.Count)
    foreach ($sItem in $oMenu.Items) {
        reportNote ("item: " + $sItem)
        if ($sItem -match '\([^()]*\)\s*:') { reportFail ("a colon follows the key in: " + $sItem); continue }
        if ($sItem -match '\(\s*\)') { reportFail ("empty parentheses in: " + $sItem); continue }
        if (-not ($sItem -match '^([^,]+),\s+(.+?)(\s*\(([^()]+)\))?$')) {
            reportFail ("does not read as name, sentence (Key): " + $sItem)
            continue
        }
        $sName = $Matches[1].Trim()
        $sSentence = $Matches[2].Trim()
        $sKey = $Matches[4]
        if (looksLikeKey $sSentence) {
            reportFail ("the key is bare after a comma; it belongs in parentheses at the end: " + $sItem)
            continue
        }
        if ($sName.Length -gt 40) { reportFail ("the part before the comma is not a command name: " + $sItem) }
        if ($sSentence.Length -lt 15) { reportFail ("the part after the comma is not a descriptive sentence: " + $sItem) }
        if ($null -ne $sKey -and $sKey -ne "" -and -not (looksLikeKey $sKey)) {
            reportFail ("the parenthesised part is not a key: " + $sItem)
        }
    }
}

function checkFour {
    param ($oMenu, $lKeys, [string] $sChain)
    writeLog "CHECK 4  every keyed command is on the menu, and the menu key matches the .jkm"
    $dKeyOf = @{}
    foreach ($oEntry in $lKeys) { $dKeyOf[$oEntry.Script] = $oEntry.Key }
    # Keys bound in the BROWSER'S OWN map are not in the .jkm, which records
    # them only as comments, so the binder is read for those. Without this the
    # menu was compared against an empty entry and every page-level command was
    # reported as showing a key the .jkm did not have -- correctly, for a rule
    # that had not caught up with a third place a key can live.
    if ($sChain) {
        foreach ($sLine in (textLines $sChain)) {
            foreach ($oMatch in ([regex]'"([^"=]+)=(\w+)"').Matches($sLine)) {
                if (-not $dKeyOf.ContainsKey($oMatch.Groups[2].Value)) {
                    $dKeyOf[$oMatch.Groups[2].Value] = $oMatch.Groups[1].Value
                }
            }
        }
    }
    foreach ($oPair in $oMenu.Pairs) {
        $sShown = ""
        # The row IS the pairing now, so there is no item to go looking for:
        # the display half and the script sit in the same row and cannot
        # disagree. All that is left to read off is the key in parentheses.
        if ($oPair.Text -match '\(([^()]+)\)\s*$') { $sShown = $Matches[1] }
        $sReal = ""
        if ($dKeyOf.ContainsKey($oPair.Script)) { $sReal = $dKeyOf[$oPair.Script] }
        if ((normalKey $sShown) -eq (normalKey $sReal)) { continue }
        if ($sShown -eq "") {
            reportFail ($oPair.Script + " is bound to " + $sReal + " but its menu item shows no key in parentheses")
        } elseif ($sReal -eq "") {
            reportFail ($oPair.Script + " has no key in the .jkm but the menu shows " + $sShown)
        } else {
            reportFail ($oPair.Script + ": the menu shows " + $sShown + " but the .jkm binds " + $sReal)
        }
    }
    $lOnMenu = @($oMenu.Pairs | ForEach-Object { $_.Script })
    foreach ($oEntry in $lKeys) {
        # The menu itself is the one command that does not list itself.
        if ($oEntry.Script -eq "hVShowHomerViewMenu") { continue }
        if ($lOnMenu -notcontains $oEntry.Script) {
            reportFail ($oEntry.Script + " is bound to " + $oEntry.Key + " but is not on the Alternate Menu")
        }
    }
}

function checkFive {
    param ([string] $sJsd, $lScripts)
    writeLog "CHECK 5  every .jsd entry names a real script, and every script has an entry"
    if ($null -eq $sJsd) { reportFail "scripts\jaws\HomerView.jsd could not be read"; return }
    $lDoc = New-Object System.Collections.ArrayList
    foreach ($sLine in (textLines $sJsd)) {
        $sTrim = $sLine.Trim()
        if ($sTrim -eq "" -or $sTrim.StartsWith(";")) { continue }
        if ($sTrim -match '^(\w+?)(_Synopsis|_Description)?=') {
            if (-not $lDoc.Contains($Matches[1])) { [void] $lDoc.Add($Matches[1]) }
        }
    }
    reportNote ("documented in the .jsd (" + $lDoc.Count + "): " + ($lDoc -join ", "))
    foreach ($sName in $lDoc) {
        if ($lScripts -notcontains $sName) { reportFail ("the .jsd documents " + $sName + ", which is not a Script in the .jss") }
    }
    foreach ($sName in $lScripts) {
        if ($lDoc -notcontains $sName) { reportFail ($sName + " has no .jsd entry, so the Key Describer says nothing about it") }
    }
}

function checkSix {
    param ([string[]] $aLines)
    writeLog "CHECK 6  no lone backslash inside a string literal"
    reportNote 'a backslash may only precede one of \ " r n t 7 or an apostrophe'
    $iLine = 0
    foreach ($sLine in $aLines) {
        $iLine = $iLine + 1
        if ($sLine.Trim().StartsWith(";")) { continue }
        foreach ($sLit in (literalsIn $sLine)) {
            $i = 0
            while ($i -lt $sLit.Length) {
                if (([string] $sLit[$i]) -ne '\') { $i = $i + 1; continue }
                if ($i + 1 -ge $sLit.Length) {
                    reportFail ("line " + $iLine + ": a literal ends in a backslash")
                    break
                }
                $sNext = [string] $sLit[$i + 1]
                if (-not ('\"rnt7''').Contains($sNext)) {
                    reportFail ("line " + $iLine + ": lone backslash before " + $sNext + " in: " + $sLit)
                }
                $i = $i + 2
            }
        }
    }
}

function checkSeven {
    param ([string[]] $aLines)
    writeLog "CHECK 7  no C-style comment"
    $iLine = 0
    foreach ($sLine in $aLines) {
        $iLine = $iLine + 1
        $sStripped = stripLiterals $sLine
        if ($sStripped -match '/\*' -or $sStripped -match '\*/' -or $sStripped -match '//') {
            reportFail ("line " + $iLine + ": C-style comment: " + $sLine.Trim())
        }
    }
}

function checkEight {
    param ([string[]] $aLines)
    writeLog "CHECK 8  no Null, no Let without an assignment, every declared name carries its own type"
    $iLine = 0
    $bInVar = $false
    foreach ($sLine in $aLines) {
        $iLine = $iLine + 1
        $sTrim = (stripLiterals $sLine).Trim()
        if ($sTrim.StartsWith(";")) { continue }
        if ($sTrim -match '(^|\W)Null(\W|$)') {
            reportFail ("line " + $iLine + ": there is no Null in JSL: " + $sLine.Trim())
        }
        if ($sTrim -match '^Let\b' -and $sTrim -notmatch '=') {
            reportFail ("line " + $iLine + ": Let with no assignment; a bare method call needs no Let: " + $sLine.Trim())
        }
        if ($sTrim -match '^(Var|Globals|Const)\b(.*)$') {
            $bInVar = $true
            $sTrim = $Matches[2].Trim()
        } elseif ($sTrim -match '^(Script|EndScript|EndFunction|Include|Import|Prototype)\b' -or $sTrim -match '\bFunction\b') {
            $bInVar = $false
            continue
        }
        if (-not $bInVar -or $sTrim -eq "") { continue }
        $bMore = $sTrim.EndsWith(",")
        foreach ($sPart in ($sTrim.TrimEnd(",") -split ",")) {
            $sDecl = $sPart.Trim()
            if ($sDecl -eq "" -or $sDecl.Contains("=")) { continue }
            if (-not ($sDecl -match '^\w+\s+\w+$')) {
                reportFail ("line " + $iLine + ": " + $sDecl + " has no type of its own; JSL reads the second name as a type")
                $bInVar = $false
            }
        }
        if (-not $bMore) { $bInVar = $false }
    }
}

function checkTen {
    param ([string[]] $aLines, [string] $sCs)
    writeLog "CHECK 10  every helper command has a case, and every dispatched method is defined"
    if ($null -eq $sCs) { reportFail "HomerView.cs could not be read"; return }
    $lAsked = New-Object System.Collections.ArrayList
    foreach ($sLine in $aLines) {
        foreach ($oMatch in ([regex]'hVCallBridge\s*\(\s*"([^"]+)"').Matches($sLine)) {
            if (-not $lAsked.Contains($oMatch.Groups[1].Value)) { [void] $lAsked.Add($oMatch.Groups[1].Value) }
        }
    }
    $lCases = New-Object System.Collections.ArrayList
    foreach ($oMatch in ([regex]'case\s+"([^"]+)"\s*:').Matches($sCs)) {
        if (-not $lCases.Contains($oMatch.Groups[1].Value)) { [void] $lCases.Add($oMatch.Groups[1].Value) }
    }
    reportNote ("commands the .jss asks for: " + ($lAsked -join ", "))
    reportNote ("cases in HomerView.cs: " + ($lCases -join ", "))
    reportNote "the dispatch lowercases the command, so these are compared without case"
    $lLower = @($lCases | ForEach-Object { $_.ToLower() })
    foreach ($sName in $lAsked) {
        if ($lLower -notcontains $sName.ToLower()) {
            reportFail ("the .jss calls helper command " + $sName + ", which has no case in HomerView.cs")
        }
    }
    $lDefined = New-Object System.Collections.ArrayList
    foreach ($oMatch in ([regex]'(?m)^\s*(?:public|private|internal|static|\s)+[\w<>\[\],]+\s+(\w+)\s*\(').Matches($sCs)) {
        if (-not $lDefined.Contains($oMatch.Groups[1].Value)) { [void] $lDefined.Add($oMatch.Groups[1].Value) }
    }
    reportNote ("methods defined in HomerView.cs: " + $lDefined.Count)
    foreach ($oMatch in ([regex]'sResult\s*=\s*(\w+)\s*\(').Matches($sCs)) {
        $sCalled = $oMatch.Groups[1].Value
        if ($lDefined -notcontains $sCalled) {
            reportFail ("the C# dispatch calls " + $sCalled + "(), which is not defined in HomerView.cs")
        }
    }
}

function checkEleven {
    param ([string[]] $aLines)
    writeLog "CHECK 11  no page-sized argument reaches a command line"
    reportNote "Windows takes about 32,000 characters; beyond that the program is never started at all"
    # hVCallBridge is the one door to the helper, so the protection belongs there
    # rather than at every call site. What this checks is that the door is still
    # shut: that hVCallBridge writes the argument to a file and passes @path. A
    # check that policed each caller instead would have to be argued with every
    # time a caller was added, and would pass the day someone bypassed it.
    $bRouted = $false
    $aBridge = @()
    $iStart = -1
    for ($i = 0; $i -lt $aLines.Count; $i++) {
        if ($iStart -lt 0) {
            if ($aLines[$i] -match '^\s*\w+\s+Function\s+hVCallBridge\s*\(') { $iStart = $i }
            continue
        }
        if ($aLines[$i] -match '^\s*EndFunction') { $aBridge = $aLines[$iStart..$i]; break }
    }
    if ($aBridge.Count -eq 0) {
        reportFail "hVCallBridge was not found in the .jss"
    } else {
        foreach ($sLine in $aBridge) {
            if ($sLine -match 'CreateTextFile' -and -not ($sLine.Trim().StartsWith(";"))) { $bRouted = $true }
        }
        if ($bRouted) {
            reportNote "hVCallBridge writes the argument to a file and passes its path, so no caller can overflow"
        } else {
            reportFail "hVCallBridge passes its argument straight to the command line; it must write a file and pass @path"
        }
    }
    # shellRun goes to a command line directly, with no such door.
    $lBig = bigVariables $aLines
    reportNote ("variables that can hold a whole page: " + ($lBig -join ", "))
    $iLine = 0
    foreach ($sLine in $aLines) {
        $iLine = $iLine + 1
        foreach ($oMatch in ([regex]'shellRun\s*\(([^)]*)').Matches($sLine)) {
            $sArgs = $oMatch.Groups[1].Value
            foreach ($sName in $lBig) {
                if ($sArgs -match ('(^|\W)' + [regex]::Escape($sName) + '(\W|$)')) {
                    reportFail ("line " + $iLine + ": " + $sName + " can hold a whole page and goes straight to a command line through shellRun")
                }
            }
            if ($sArgs -match 'GetDocumentXML|GetElementXML|runScript') {
                reportFail ("line " + $iLine + ": a page-sized call goes straight to a command line through shellRun")
            }
        }
    }
}
function checkTwelve {
    param ([string] $sCs)
    writeLog "CHECK 12  the entry point still carries STAThread, and no attribute is orphaned"
    reportNote "OLE needs a single threaded apartment; an attribute on any other method does not give it one"
    if ($null -eq $sCs) { reportFail "HomerView.cs could not be read"; return }
    $aCs = textLines $sCs
    # An attribute must be immediately followed by the declaration it belongs
    # to. Inserting a method between the two moves the attribute onto the new
    # method, and it still compiles: that is how Main lost STAThread and the
    # clipboard began refusing every call.
    for ($i = 0; $i -lt $aCs.Count; $i++) {
        if (-not ($aCs[$i] -match '^\s*\[\s*(\w+)\s*\]\s*$')) { continue }
        $sAttribute = $Matches[1]
        $sNext = ""
        if ($i + 1 -lt $aCs.Count) { $sNext = $aCs[$i + 1].Trim() }
        if ($sNext -match '^(///|//|/\*)' -or $sNext -eq "") {
            reportFail ("line " + ($i + 1) + ": [" + $sAttribute + "] is followed by a comment or a blank line, so it attaches to whatever comes after that")
            continue
        }
        reportNote ("[" + $sAttribute + "] is attached to: " + $sNext)
        if ($sAttribute -eq "STAThread" -and $sNext -notmatch '\bMain\s*\(') {
            reportFail ("[STAThread] is on " + $sNext + " rather than on Main")
        }
    }
    if ($sCs -notmatch '(?m)^\s*\[STAThread\]') {
        reportFail "HomerView.cs has no [STAThread] at all; the clipboard commands cannot work"
    }
}

function checkThirteen {
    param ([string[]] $aLines, [string] $sCs)
    writeLog "CHECK 13  the two sides agree on how the answer file is written and read"
    reportNote "the helper writes the answer and the scripts read it; a mismatch shows up as an unparsable answer"
    if ($null -eq $sCs) { reportFail "HomerView.cs could not be read"; return }
    # The helper must write UTF-16, because that is the only encoding the
    # FileSystemObject can be asked to read. Written as UTF-8 with a byte order
    # mark, the mark arrived as three visible characters in front of the XML.
    # Scoped to WriteResult. MainContent.htm is deliberately UTF-8 with a mark,
    # because a browser reads that one, so asking the question of the whole file
    # would fail on a correct line.
    $sWrite = ""
    $aCs2 = textLines $sCs
    for ($i = 0; $i -lt $aCs2.Count; $i++) {
        if (-not ($aCs2[$i] -match 'void\s+WriteResult\s*\(')) { continue }
        $iEnd = [Math]::Min($i + 30, $aCs2.Count - 1)
        $sWrite = ($aCs2[$i..$iEnd] -join "`n")
        break
    }
    if ($sWrite -eq "") { reportFail "WriteResult was not found in HomerView.cs" }
    $bWritesUnicode = ($sWrite -match 'new UnicodeEncoding') -and ($sWrite -notmatch 'new UTF8Encoding')
    if ($bWritesUnicode) {
        reportNote "the helper writes the answer file as UTF-16"
    } else {
        reportFail "WriteResult does not write UTF-16; the scripts cannot read what it produces"
    }
    # And the scripts must ask for Unicode when they open it.
    $bReadsUnicode = $false
    foreach ($sLine in $aLines) {
        if ($sLine -match 'OpenTextFile\s*\(\s*sAnswerPath\s*,\s*1\s*,\s*False\s*,\s*-1\s*\)') { $bReadsUnicode = $true }
    }
    if ($bReadsUnicode) {
        reportNote "the scripts open the answer file as Unicode"
    } else {
        reportFail "the .jss opens the answer file without asking for Unicode, so a byte order mark will reach the parser"
    }
    # An argument crossing from the scripting language carries a NUL, and a NUL
    # inside a JavaScript payload is a syntax error the browser cannot locate.
    if ($sCs -match 'Replace\("\\0", ""\)') {
        reportNote "the helper strips NUL characters from the argument it is handed"
    } else {
        reportFail "ReadArgument does not strip NUL characters; a JavaScript payload will fail to parse"
    }
}

function checkTwenty {
    param ([string] $sInstall)
    writeLog "CHECK 20  nothing moves the browser's own script set aside"
    reportNote "JAWS's Edge support lives in the USER settings folder; renaming it removes it, and every reinstall did that again"
    # WHAT THIS IS WRITTEN AGAINST, on 1 September 2026, and it is the worst
    # fault this project has had.
    #
    # installJawsScripts renamed msedge.jsb, msedge.jkm and msedge.jss to
    # .homerViewHeld on every install. That was added because a tester had a
    # stray msedge.jsb that shadowed HomerView's commands, and on his machine
    # it was the right answer. It was the wrong answer everywhere else: those
    # files are JAWS'S OWN EDGE SUPPORT, and moving them aside removed it.
    #
    # The symptom was Control+F in Edge answering "Unknown script call to
    # virtual find", and the same key working perfectly in Chrome -- because
    # nothing here ever touched chrome.*. That difference is what identified it.
    #
    # HomerView does not need it any more either: it used to load from
    # MyExtensions, which is documented never to override an application script
    # file, so a rival Edge set won. It now loads from msedge.jss itself,
    # layered over the factory scripts with a Use line, so the factory set is
    # what it builds on rather than a rival.
    if ($null -eq $sInstall) {
        reportFail "installJawsScripts.ps1 could not be read"
        return
    }
    if ($sInstall -match 'Rename-Item[^\r\n]*homerViewHeld') {
        reportFail "installJawsScripts renames a browser file to .homerViewHeld; that removes JAWS's own browser support"
    } else {
        reportNote "nothing is renamed to .homerViewHeld"
    }
    if ($sInstall -match 'homerViewHeld' -and $sInstall -match 'PUT BACK') {
        reportNote "files an earlier release moved aside are put back"
    } else {
        reportFail "there is no code to put back what an earlier release moved aside, so an upgraded machine stays broken"
    }
}

# CHECK 22 IS RETIRED, AND THE REASON IS WORTH KEEPING. It forbade any C#
# construct newer than version 5, because the build compiled with the
# legacy csc.exe under Microsoft.NET\Framework64, which stops there. On
# 25 September 2026 HomerView moved to compiling against the Homer
# Development Kit's own sources, and those use modern C#, so the rule
# inverted: the COMPILER must be Roslyn, and build.cmd finds or
# installs one. A check that the sources stay old would now fail every
# correct build.


# EVERY INSTALLED JAWS, NEWEST FIRST (5 December 2026). Check 21 named 2026, 2025
# and 2024 and so never looked at JAWS 2027, the one in daily use. The versions
# are read from the registry instead, each with the folder its factory
# default.jss and default.jkm are in, so a new JAWS is checked the day it is
# installed.
function factoryJaws {
    $lFound = New-Object System.Collections.ArrayList
    $lVersions = @()
    try {
        $lVersions = @(Get-ChildItem -Path "HKLM:\Software\Freedom Scientific\JAWS" -ErrorAction Stop |
            ForEach-Object { $_.PSChildName } | Where-Object { $_ -match '^\d{4}$' } |
            Sort-Object -Descending)
    } catch {
    }
    foreach ($sVersion in $lVersions) {
        $sTarget = ""
        try {
            $sTarget = (Get-ItemProperty -Path "HKLM:\Software\Freedom Scientific\JAWS\$sVersion" `
                -Name "Target" -ErrorAction Stop).Target
        } catch {
        }
        $lFolders = @()
        if ($sTarget) {
            $lFolders += @((Join-Path $sTarget "Scripts\enu"), (Join-Path $sTarget "Scripts"), (Join-Path $sTarget "Settings\enu"))
        }
        $lFolders += @((Join-Path $env:ProgramData "Freedom Scientific\JAWS\$sVersion\Scripts\enu"),
            (Join-Path $env:ProgramData "Freedom Scientific\JAWS\$sVersion\Scripts"),
            (Join-Path $env:ProgramData "Freedom Scientific\JAWS\$sVersion\Settings\enu"))
        $sJss = $null
        $sJkm = $null
        foreach ($sFolder in $lFolders) {
            if (-not $sJss -and (Test-Path (Join-Path $sFolder "default.jss"))) { $sJss = Join-Path $sFolder "default.jss" }
            if (-not $sJkm -and (Test-Path (Join-Path $sFolder "default.jkm"))) { $sJkm = Join-Path $sFolder "default.jkm" }
        }
        [void] $lFound.Add([pscustomobject] @{ Version = $sVersion; Jss = $sJss; Jkm = $sJkm })
    }
    return ,$lFound
}

# A factory file in whatever encoding JAWS wrote it: Get-Content without
# -Encoding reads the byte order mark, and some factory files are UTF-16.
function readFactory {
    param ([string] $sPath)
    if (-not $sPath -or -not (Test-Path -LiteralPath $sPath)) { return $null }
    try { return (Get-Content -LiteralPath $sPath -Raw) } catch { return $null }
}

function routineNames {
    param ([string] $sText)
    $setNames = @{}
    if ($null -eq $sText) { return $setNames }
    foreach ($oMatch in ([regex]'(?im)^\s*(script|\w+\s+function|function)\s+(\w+)\s*\(').Matches($sText)) {
        $sKind = if ($oMatch.Groups[1].Value -match '(?i)^script$') { "script" } else { "function" }
        $setNames[$oMatch.Groups[2].Value.ToLower()] = $sKind
    }
    return $setNames
}

# CHECK 22 (5 December 2026, Jamal: "with Control+F, JAWS moves virtual focus to
# the match, as desired, but it no longer says the line ... HomerView should
# never degrade" JAWS). The fault was a built-in called where JAWS's own script
# does the job and speaks; lesson 8 in HomerView.jss. This check makes the rule
# hold: every factory routine HomerView calls -- each PerformScript of a name
# without our hV prefix, and the factory functions named below -- must be
# defined in the factory default.jss of EVERY installed JAWS, or the key that
# runs it does nothing on that version. It also writes each one's definition
# into the log, so its parameters are read from Vispero's file, never guessed.
function checkTwentyTwo {
    param ([string] $sJss)
    writeLog "CHECK 22  every factory routine HomerView calls is in every installed JAWS"
    reportNote "where JAWS has a script for a job, HomerView runs that script rather than the built-in under it, so it never does less than JAWS does on its own key"
    if ($null -eq $sJss) { reportFail "scripts\jaws\HomerView.jss could not be read"; return }
    $lCalled = @()
    foreach ($oMatch in ([regex]'(?im)^\s*PerformScript\s+(\w+)\s*\(').Matches($sJss)) {
        $sName = $oMatch.Groups[1].Value
        if ($sName -notmatch '^hV' -and $lCalled -notcontains $sName) { $lCalled += $sName }
    }
    # Factory FUNCTIONS called by name. A call to one that is missing compiles
    # without complaint (lesson 7), so they are named here to be looked for.
    foreach ($sName in @("DoJAWSFind")) {
        if ($sJss -match ('(?im)^[^;]*\b' + $sName + '\s*\(') -and $lCalled -notcontains $sName) { $lCalled += $sName }
    }
    reportNote ("factory routines called: " + ($lCalled -join ", "))
    # A built-in under a factory script is the fault this check exists for.
    foreach ($sName in @("JAWSFind", "JAWSFindNext", "JAWSFindPrior")) {
        if ($sJss -match ('(?im)^[^;]*Builtin::' + $sName + '\s*\(')) {
            reportFail ("Builtin::$sName is called, which moves in silence; run JAWS's own $sName script instead (lesson 8)")
        }
    }
    $lJaws = factoryJaws
    $lWith = @($lJaws | Where-Object { $_.Jss })
    if ($lWith.Count -eq 0) { reportNote "no factory default.jss could be located, so the calls could not be compared"; return }
    foreach ($oJaws in $lWith) {
        # DEFAULT.JSS AND THE FILES IT USES (5 December 2026, from the first run).
        # default.jsb is built from default.jss and the script files it names in
        # Use lines, so a factory routine may live in one of those: the first
        # run reported SelectTextBetweenMarkedPlaceAndCurrentPosition missing
        # from every version when it was only in another file. Each Use "x.jsb"
        # is followed to x.jss in the same folder, and from there on, once each.
        $sFolder = Split-Path -Parent $oJaws.Jss
        $lQueue = New-Object System.Collections.ArrayList
        [void] $lQueue.Add("default.jss")
        $setRead = @{}
        $sTheirs = ""
        while ($lQueue.Count -gt 0) {
            $sName = $lQueue[0]
            $lQueue.RemoveAt(0)
            if ($setRead.ContainsKey($sName.ToLower())) { continue }
            $setRead[$sName.ToLower()] = $true
            $sPart = readFactory (Join-Path $sFolder $sName)
            if ($null -eq $sPart) { continue }
            $sTheirs = $sTheirs + "`n" + $sPart
            foreach ($oUse in ([regex]'(?im)^\s*use\s+"([^"]+)\.jsb"').Matches($sPart)) {
                [void] $lQueue.Add($oUse.Groups[1].Value + ".jss")
            }
        }
        reportNote ("JAWS " + $oJaws.Version + ": read " + $setRead.Count + " factory script files: " + (($setRead.Keys | Sort-Object) -join ", "))
        $setTheirs = routineNames $sTheirs
        reportNote ("JAWS " + $oJaws.Version + ": " + $setTheirs.Count + " factory routines in " + $oJaws.Jss)
        foreach ($sName in $lCalled) {
            if (-not $setTheirs.ContainsKey($sName.ToLower())) {
                reportFail ("JAWS " + $oJaws.Version + " has no factory routine called " + $sName + ", so the key that runs it would do nothing there")
                continue
            }
            # The definition and its first lines, for the record.
            $oDef = ([regex]('(?ims)^\s*(?:script|\w+\s+function|function)\s+' + $sName + '\s*\(.*?^\s*end(?:script|function)')).Match($sTheirs)
            if ($oDef.Success) {
                $aDef = @($oDef.Value -split '\r?\n')
                $iShow = [Math]::Min($aDef.Count, 30)
                writeLog ("        JAWS " + $oJaws.Version + " " + $sName + ", " + $aDef.Count + " lines; the first " + $iShow + ":")
                for ($i = 0; $i -lt $iShow; $i++) { writeLog ("          | " + $aDef[$i]) }
            }
        }
    }
}

# CHECK 23 (5 December 2026): no HomerView key takes a key JAWS itself binds,
# unless it is listed below with what HomerView does instead. A key HomerView
# binds in the browser hides JAWS's own command on that key there, and that is
# the other way HomerView could do less than JAWS: not by speaking less, but by
# taking a command away. Read from each installed JAWS's factory default.jkm.
# Our [Common Keys] can hide a factory key in any section; our [Virtual Keys]
# hide factory [Virtual Keys], [Quick Navigation Keys] (they are live while the
# virtual cursor is), [Common Keys], [Desktop Keys] and [Laptop Keys] bindings.
function normalKey {
    param ([string] $sKey)
    $lParts = @($sKey.ToLower() -split '\+' | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" })
    $lParts = @($lParts | ForEach-Object {
        switch ($_) { "ctrl" { "control" } "insert" { "jawskey" } "jaws" { "jawskey" } default { $_ } } })
    if ($lParts.Count -le 1) { return ($lParts -join "+") }
    $sLast = $lParts[-1]
    $lMods = @($lParts[0..($lParts.Count - 2)] | Sort-Object)
    return (($lMods + $sLast) -join "+")
}

function checkTwentyThree {
    param ($lKeys)
    writeLog "CHECK 23  no HomerView key hides one of JAWS's own, unless HomerView does the same and more"
    # A key taken on purpose, with what HomerView does instead. Add a line here
    # only with that reason, after reading which factory script the key had.
    $dTakenOnPurpose = @{
        "f3"       = "repeats JAWS's own find with JAWS's own JAWSFindNext, and also repeats HomerView's pattern searches"
        "f3+shift" = "repeats JAWS's own find backward with JAWS's own JAWSFindPrior, and also HomerView's pattern searches"
        "f8"       = "pressed twice runs JAWS's own Select HTML Element, and pressed once starts a selection to finish with Shift+F8"
        "c+control" = "runs JAWS's own CopySelectedTextToClipboard when text is selected, and copies the line under the cursor when nothing is"
        "q+shift"  = "moves to the main region the page declares, as JAWS's Q keys do, and to the probable main content when it declares none; a page has one main region, so the previous one has nowhere to go (Jamal's ruling, kept in chainJawsScripts)"
    }
    $lJaws = factoryJaws
    $lWith = @($lJaws | Where-Object { $_.Jkm })
    if ($lWith.Count -eq 0) { reportNote "no factory default.jkm could be located, so the keys could not be compared"; return }
    # KEYBOARD SECTIONS ONLY, AND LAPTOP ONES AS NOTES (5 December 2026, from
    # the first run). The factory key map also holds braille display sections
    # (HT_ and the like), which are a display's own buttons, not keys a person
    # presses on the keyboard, so they cannot collide with ours. A laptop
    # layout's keys are reported but do not fail the build: they matter only
    # to a reader who chose that layout, and moving a suite key for them is a
    # ruling to make on purpose, not here.
    $reKeyboard = '(?i)^(common|desktop|virtual|quick navigation) keys$'
    $reLaptop = '(?i)^(classic )?laptop keys$'
    foreach ($oJaws in $lWith) {
        $lTheirs = @(keyMapEntries (textLines (readFactory $oJaws.Jkm)) | Where-Object { $_.Section -match $reKeyboard -or $_.Section -match $reLaptop })
        reportNote ("JAWS " + $oJaws.Version + ": " + $lTheirs.Count + " factory bindings in " + $oJaws.Jkm)
        foreach ($oOurs in $lKeys) {
            $sOurKey = normalKey $oOurs.Key
            $lScopes = if ($oOurs.Section -match '(?i)^virtual') { @("virtual keys", "quick navigation keys", "common keys", "desktop keys", "laptop keys") } else { @() }
            foreach ($oTheirs in $lTheirs) {
                if ((normalKey $oTheirs.Key) -ne $sOurKey) { continue }
                if ($lScopes.Count -gt 0 -and $lScopes -notcontains $oTheirs.Section.ToLower()) { continue }
                $sSortedKey = (($sOurKey -split '\+') | Sort-Object) -join "+"
                $sReason = if ($dTakenOnPurpose.ContainsKey($sOurKey)) { $dTakenOnPurpose[$sOurKey] } elseif ($dTakenOnPurpose.ContainsKey($sSortedKey)) { $dTakenOnPurpose[$sSortedKey] } else { "" }
                if ($sReason) {
                    reportNote ($oOurs.Key + " takes JAWS's " + $oTheirs.Script + " [" + $oTheirs.Section + "] on purpose: HomerView " + $sReason)
                } elseif ($oTheirs.Section -match $reLaptop) {
                    reportNote ("LAPTOP LAYOUT: JAWS " + $oJaws.Version + ": " + $oOurs.Key + " runs " + $oOurs.Script + " and hides JAWS's own " + $oTheirs.Script + " [" + $oTheirs.Section + "] for a reader using that layout")
                } else {
                    reportFail ("JAWS " + $oJaws.Version + ": " + $oOurs.Key + " runs " + $oOurs.Script + " and hides JAWS's own " + $oTheirs.Script + " [" + $oTheirs.Section + "]")
                }
            }
        }
    }
}

function checkTwentyOne {
    param ([string] $sJss)
    writeLog "CHECK 21  no HomerView name shadows a factory JAWS script or function"
    reportNote "in JSL a user routine sharing a factory name REPLACES it, and calling that name from inside recurses into itself; Builtin:: escapes that for built-in functions and there is no escape for a factory script"
    # WHY THIS IS WORTH A CHECK AND NOT A CONVENTION.
    #
    # The hV prefix exists so that nothing of ours can shadow a factory
    # routine. That holds today: JAWS 2026's default.jss defines 1,082 scripts
    # and 816 functions and not one begins with hV. It holds only while every
    # name we write keeps the prefix, and the failure is silent: the shadowed
    # factory routine simply stops being reachable, on somebody else's machine,
    # in a program we never tested.
    #
    # Read from the FACTORY default.jss rather than a list kept here, because a
    # list of a thousand names copied into this file would be wrong by the next
    # JAWS release.
    if ($null -eq $sJss) { reportFail "scripts\jaws\HomerView.jss could not be read"; return }
    $lOurs = @()
    foreach ($oMatch in ([regex]'(?im)^\s*(?:script|\w+\s+function)\s+(\w+)\s*\(').Matches($sJss)) {
        [void] ($lOurs += $oMatch.Groups[1].Value)
    }
    $lUnprefixed = @($lOurs | Where-Object { $_ -notmatch '^hV' })
    if ($lUnprefixed.Count -gt 0) {
        foreach ($sName in $lUnprefixed) {
            reportFail ("$sName is defined without the hV prefix, so it may shadow a factory routine")
        }
    } else {
        reportNote ("all " + $lOurs.Count + " scripts and functions carry the hV prefix")
    }

    # And compare against the real factory file where one can be found.
    $sFactory = $null
    $oNewest = @(factoryJaws | Where-Object { $_.Jss }) | Select-Object -First 1
    if ($oNewest) { $sFactory = $oNewest.Jss }
    # SCRIPTS, NOT SETTINGS, AND EVERY VERSION (5 December 2026): factoryJaws looks
    # in the Scripts folders, under the program and in ProgramData, for every JAWS
    # the registry names, newest first, so JAWS 2027 is the one compared here.
    if (-not $sFactory) {
        reportNote "no factory default.jss could be located, so only the prefix was checked"
        return
    }
    $sTheirs = Get-Content $sFactory -Raw
    $setTheirs = @{}
    foreach ($oMatch in ([regex]'(?im)^\s*(?:script|\w+\s+function)\s+(\w+)\s*\(').Matches($sTheirs)) {
        $setTheirs[$oMatch.Groups[1].Value.ToLower()] = $true
    }
    reportNote ("compared against " + $setTheirs.Count + " names in " + $sFactory)
    foreach ($sName in $lOurs) {
        if ($setTheirs.ContainsKey($sName.ToLower())) {
            reportFail ("$sName has the same name as a factory routine, which it would replace")
        }
    }
}

function checkNineteen {
    param ([string] $sChain)
    writeLog "CHECK 19  the browser script file extends a layer that exists"
    reportNote "a user <browser>.jss must Use the factory <browser>.jsb WHERE THERE IS ONE, and default.jsb otherwise; naming its own output points the file at itself"
    # THREE WRONG ANSWERS CAME BEFORE THE RIGHT ONE, and each looked reasonable.
    #
    # First the file named no layer at all, so nothing of JAWS's was loaded
    # behind ours. Then Use "default.jsb", on my guess that the default set was
    # what was missing. Then Use "msedge.jsb", on Kelly at Vispero's rule that a
    # user <app>.jss extends the factory <app>.jsb -- which is correct, and
    # which assumes a factory <app>.jsb exists.
    #
    # FOR EDGE ON THIS MACHINE THERE IS NONE. Copies of the machine-wide folders
    # show default.jkm, default.jss and default.jsd and no msedge.* at all. So
    # msedge.jss named its own compiled output, the file used itself,
    # HomerView.jsb never loaded behind it, and every HomerView key answered
    # "cannot find that script".
    #
    # The rule is kept and the assumption is dropped: look for the factory
    # browser binary, extend it if it is there, extend the default set if it is
    # not. That generalises to any browser without another line.
    if ($null -eq $sChain) {
        reportFail "chainJawsScripts.ps1 could not be read"
        return
    }
    if ($sChain -match 'Test-Path \(Join-Path \$pathShared "\$sConfigBase\.jsb"\)') {
        reportNote "chainJawsScripts looks for a factory browser binary before naming it"
    } else {
        reportFail "chainJawsScripts does not look for a factory browser binary, so it is assuming one exists"
    }
    if ($sChain -match "lJss \+= 'Use ""default\.jsb""'") {
        reportNote "chainJawsScripts falls back to the default set when JAWS ships no browser set"
    } else {
        reportFail "chainJawsScripts has no fallback to default.jsb; with no factory browser set the file would name itself"
    }
    # Ours has to come last, since a later Use overrides an earlier one.
    $iOurs = $sChain.IndexOf("lJss += 'Use ""HomerView.jsb""'")
    $iDefault = $sChain.IndexOf("lJss += 'Use ""default.jsb""'")
    if ($iOurs -ge 0 -and $iDefault -ge 0 -and $iDefault -gt $iOurs) {
        reportFail "the default set is used after HomerView's, so its scripts would override ours"
    }
}

function checkEighteen {
    param ([string] $sCs, [string] $sRoot)
    writeLog "CHECK 18  HomerView calls the kit's classes and carries no copy of them"
    reportNote "HomerView.cs calls into Homer.Web and Homer.InixCodec; a copy of that logic growing back here is the fault this watches for"
    # WHAT THIS IS WRITTEN AGAINST, and it had already happened three times.
    # HomerView.cs had THREE hand-written Content-Disposition parsers and no
    # two of them agreed: one dropped the closing quote, one kept it, none
    # handled the RFC 5987 filename* form. It also carried its own MIME to
    # extension table, and forty lines that edited an .inix file by hand.
    #
    # None of that was a bug on the day it was written. Each one grew because
    # the nearest code did not quite fit and writing five lines was quicker
    # than looking. So the check is not "is this correct" but "is this here at
    # all", which is the only form the question can take.
    # THE SHARED CLASSES ARE THE KIT'S, NOT COPIES HERE. A copy in homer\ is
    # now the fault this looks for: it means somebody has drifted from the
    # kit again, and the build deletes it. What is checked is that the calls
    # into the kit are still made, below.
    foreach ($sName in @("Inix.cs", "Keys.cs", "Web.cs")) {
        if (Test-Path (Join-Path $sRoot "homer\$sName")) {
            reportFail ("homer\" + $sName + " is a local copy; HomerView compiles against C:\HomerDev\CSharp now")
        }
    }
    if ($null -eq $sCs) { reportFail "HomerView.cs could not be read"; return }

    # ASKED AS "IS THE SHARED ONE USED", NOT "IS A DUPLICATE ABSENT".
    #
    # The first draft of this check searched for the text of the things it had
    # just removed, and it FAILED A CORRECT FILE THREE TIMES OVER: on a
    # content type to HUMAN DESCRIPTION map, which is a different table for a
    # different purpose; on the OOXML content types inside the spreadsheet
    # writer, which are part of the file format; and on the words
    # "[Preferences]" inside the comment explaining the change. A checker that
    # cries wolf is worse than none, and this project has said so before.
    #
    # A positive test cannot be fooled that way. If the call is here, the work
    # is being done by the shared class, whatever else the file contains.
    foreach ($oExpected in @(
        @("Web.fileFromDisposition", "reads a Content-Disposition header"),
        @("Web.mimeToExt", "turns a content type into an extension"),
        @("InixCodec.writeValue", "writes a value to the settings file"))) {
        if ($sCs -match [regex]::Escape($oExpected[0])) {
            reportNote ("HomerView.cs calls " + $oExpected[0] + ", which " + $oExpected[1])
        } else {
            reportFail ("HomerView.cs no longer calls " + $oExpected[0] +
                ", so something else now " + $oExpected[1])
        }
    }

    # And one negative, kept because it is precise. A C# switch over content
    # types is the exact shape of the table that was removed, and neither the
    # description map nor the JavaScript injected into the page matches it.
    if ($sCs -match '(?m)^\s*case\s+"application/') {
        reportFail "HomerView.cs has a switch over content types again; Homer.Web.mimeToExt is the shared one"
    }
}

function checkSeventeen {
    param ([string] $sCs, [string] $sBrowsersPy)
    writeLog "CHECK 17  the two browser tables agree"
    reportNote "the same list of browsers is written in Python for NVDA and in C# for JAWS, and neither compiler can see the other"
    # WHY THERE ARE TWO. The JAWS side has no Python, and the NVDA add-on must
    # not depend on the program being installed beside it, since it can be
    # installed on its own from the .nvda-addon file. So each side finds
    # browsers for itself, and two copies of a list is exactly the shape that
    # drifts. This is the standing rule of this project: where two languages
    # agree on something by convention rather than by compilation, write the
    # check.
    if ($null -eq $sCs -or $null -eq $sBrowsersPy) {
        reportFail "one of the two files could not be read"
        return
    }
    $lPython = New-Object System.Collections.ArrayList
    foreach ($oMatch in ([regex]'\("([^"]+)",\s*"([^"]+\.exe)"').Matches($sBrowsersPy)) {
        [void] $lPython.Add($oMatch.Groups[1].Value + " -> " + $oMatch.Groups[2].Value)
    }
    $iStart = $sCs.IndexOf("private static string[,] KnownBrowsers()")
    if ($iStart -lt 0) {
        reportFail "KnownBrowsers was not found in HomerView.cs"
        return
    }
    $iEnd = $sCs.IndexOf("};", $iStart)
    if ($iEnd -lt 0) { $iEnd = $sCs.Length - 1 }
    $sTable = $sCs.Substring($iStart, $iEnd - $iStart)
    $lSharp = New-Object System.Collections.ArrayList
    foreach ($oMatch in ([regex]'\{\s*"([^"]+)",\s*"([^"]+\.exe)"').Matches($sTable)) {
        [void] $lSharp.Add($oMatch.Groups[1].Value + " -> " + $oMatch.Groups[2].Value)
    }
    reportNote ("browsers named in browsers.py: " + $lPython.Count)
    reportNote ("browsers named in HomerView.cs: " + $lSharp.Count)
    if ($lPython.Count -eq 0 -or $lSharp.Count -eq 0) {
        reportFail "one of the two tables came back empty, so they cannot be compared"
        return
    }
    foreach ($sEntry in $lPython) {
        if (-not $lSharp.Contains($sEntry)) {
            reportFail ($sEntry + " is in browsers.py and not in HomerView.cs")
        }
    }
    foreach ($sEntry in $lSharp) {
        if (-not $lPython.Contains($sEntry)) {
            reportFail ($sEntry + " is in HomerView.cs and not in browsers.py")
        }
    }
}

function checkSixteen {
    param ($oMenu)
    writeLog "CHECK 16  no menu command name contains another"
    reportNote "the menu dispatches by matching words, so a name inside another name runs the wrong command"
    # "Check Accessibility with IBM" contained "Check Accessibility", and the
    # axe branch came first, so the IBM item silently ran axe. Reordering the
    # branches would have fixed that one collision and left the next one to be
    # found the same way; names that cannot contain each other cannot collide
    # whatever order the branches are in.
    $lNames = New-Object System.Collections.ArrayList
    foreach ($sItem in $oMenu.Items) {
        if ($sItem -match '^([^,]+),') { [void] $lNames.Add($Matches[1].Trim()) }
    }
    reportNote ("command names on the menu: " + $lNames.Count)
    foreach ($sOne in $lNames) {
        foreach ($sOther in $lNames) {
            if ($sOne -eq $sOther) { continue }
            # A FAMILY STARTS WITH ITS NAME (17 November 2026): the suite names Forward Find, Forward Find at
            # Cursor and Forward Find with Regex as one family, as EdSharp does, and a name that begins another
            # is heard as its family. A name inside another, as Page Folder was inside Show Page Folder in
            # FileDir, still fails.
            if ($sOther.StartsWith($sOne + " ")) { continue }
            if ($sOther.Contains($sOne)) {
                reportFail ("""" + $sOne + """ is inside """ + $sOther + """, so whichever branch comes first will answer for both")
            }
        }
    }
    # The dispatch is by row number now, so a name inside another name can no
    # longer run the wrong command. It is still kept as a check, because two
    # commands whose names contain one another are confusing to hear read out
    # even when the machinery is sound.
}

function checkFourteen {
    param ([string[]] $aLines, [string] $sChain, $lKeys)
    writeLog "CHECK 14  every place a key is written says the same thing"
    reportNote "keys live in three files: scripts\jaws\HomerView.jkm, chainJawsScripts.ps1, and the Hotkey Summary"
    reportNote "chainJawsScripts is the one that actually binds; the .jkm is never read by JAWS at all"
    if ($null -eq $sChain) {
        reportFail "chainJawsScripts.ps1 could not be read, so the bindings could not be checked"
        return
    }
    # The .jkm is kept as the readable home for the key list, but JAWS would
    # need it named after the executable, so nothing loads it. What binds the
    # keys is the block chainJawsScripts writes into the user default.jkm. If
    # those two drift, every check passes and no key works.
    # Section as well as key. They drifted on exactly this: the pair sat in
    # [Common Keys] in the .jkm and in the virtual list in the binder, which
    # is the difference between a key taken on a web page and a key taken from
    # every program on the machine.
    $dChain = @{}
    $dChainSection = @{}
    $sSection = ""
    foreach ($sLine in (textLines $sChain)) {
        # THE SECTION IS WORKED OUT FROM THE VARIABLE NAME, WHICH MEANS
        # RENAMING A VARIABLE BLINDS THIS CHECK. That happened on 31 August
        # 2026: $lVirtualKeys and $lBrowserKeys were removed when both lists
        # moved into the browser's own key map, and the page list was renamed
        # $lPageKeys. Nothing here matched it, so the section stayed on
        # "Common Keys" for the whole file and THIRTY-NINE KEYS WERE REPORTED
        # AS BOUND IN THE WRONG SECTION when every one of them was right.
        #
        # The same trap as the hV rename, which blinded the script checkers
        # until they were taught the new names. ANY CHECKER THAT FINDS THINGS
        # BY NAME HAS TO BE TOLD WHEN A NAME CHANGES, and the failure looks
        # like a fault in the code rather than in the check.
        #
        # The old names are still matched, so this reads an older tree too.
        if ($sLine -match '\$lCommonKeys\s*=') { $sSection = "Common Keys" }
        if ($sLine -match '\$lPageKeys\s*=') { $sSection = "Virtual Keys" }
        if ($sLine -match '\$lVirtualKeys\s*=') { $sSection = "Virtual Keys" }
        # A THIRD HOME FOR A KEY: the browser's own map, msedge.jkm, which
        # chainJawsScripts writes so that a page-level command works in any
        # cursor mode while Edge is in front, and in no other program. The
        # project .jkm records those as comments, so the binder is the
        # authority for them and the .jkm cannot be asked about them.
        if ($sLine -match '\$lBrowserKeys\s*=') { $sSection = "Browser Keys" }
        foreach ($oMatch in ([regex]'"([^"=]+)=(\w+)"').Matches($sLine)) {
            $dChain[$oMatch.Groups[2].Value] = $oMatch.Groups[1].Value
            $dChainSection[$oMatch.Groups[2].Value] = $sSection
        }
    }
    reportNote ("chainJawsScripts binds " + $dChain.Count + " keys")
    $dMap = @{}
    $dMapSection = @{}
    foreach ($oEntry in $lKeys) {
        $dMap[$oEntry.Script] = $oEntry.Key
        $dMapSection[$oEntry.Script] = $oEntry.Section
    }
    foreach ($sScript in $dMap.Keys) {
        if (-not $dChain.ContainsKey($sScript)) {
            reportFail ($sScript + " is in the .jkm on " + $dMap[$sScript] + " but chainJawsScripts binds nothing for it")
        } elseif ((normalKey $dChain[$sScript]) -ne (normalKey $dMap[$sScript]) -and
                  $dChainSection[$sScript] -ne "Browser Keys") {
            # A BROWSER KEY MAY ALSO BE A VIRTUAL KEY, on purpose: while the
            # application key map is unproven the same key stays in
            # [Virtual Keys] as a fallback, so a wrongly-named browser map
            # costs nothing.
            reportFail ($sScript + ": the .jkm says " + $dMap[$sScript] + " but chainJawsScripts binds " + $dChain[$sScript])
        } elseif ($dChainSection[$sScript] -ne $dMapSection[$sScript]) {
            reportFail ($sScript + " is in [" + $dMapSection[$sScript] + "] in the .jkm but chainJawsScripts binds it in [" + $dChainSection[$sScript] + "]")
        }
    }
    $iBrowser = 0
    foreach ($sScript in $dChain.Keys) {
        if ($dChainSection[$sScript] -eq "Browser Keys") { $iBrowser += 1; continue }
        if (-not $dMap.ContainsKey($sScript)) {
            reportFail ("chainJawsScripts binds " + $dChain[$sScript] + " to " + $sScript + ", which is not in the .jkm")
        }
    }
    if ($iBrowser -gt 0) {
        reportNote ($iBrowser.ToString() + " command(s) are bound in the browser's own key map")
    }
    # And the summary the user reads, which is a third copy of the same list.
    $aSummary = scriptBlock $aLines "hVHotKeyHelp"
    if ($aSummary.Count -eq 0) { reportFail "hVHotKeyHelp was not found"; return }
    $lShown = New-Object System.Collections.ArrayList
    foreach ($sLine in $aSummary) {
        foreach ($sLit in (literalsIn $sLine)) {
            if ($sLit -match '^\s{2}((?:Alt|Control|Shift|JAWSKey|F\d)\S*)\s') {
                [void] $lShown.Add($Matches[1])
            }
        }
    }
    reportNote ("the Hotkey Summary lists " + $lShown.Count + " keys: " + ($lShown -join ", "))
    foreach ($sKey in $lShown) {
        $bKnown = $false
        foreach ($sScript in $dChain.Keys) {
            if ((normalKey $dChain[$sScript]) -eq (normalKey $sKey)) { $bKnown = $true }
        }
        if (-not $bKnown) {
            reportFail ("the Hotkey Summary tells the user about " + $sKey + ", which is bound to nothing")
        }
    }
    foreach ($sScript in $dChain.Keys) {
        $bShown = $false
        foreach ($sKey in $lShown) {
            if ((normalKey $dChain[$sScript]) -eq (normalKey $sKey)) { $bShown = $true }
        }
        if (-not $bShown) {
            reportFail ($sScript + " is bound to " + $dChain[$sScript] + " but the Hotkey Summary never mentions it")
        }
    }
}

function checkFifteen {
    param ([string[]] $aLines, $lScripts, $lFuncs)
    writeLog "CHECK 15  every link in the Hotkey Summary names a function that exists"
    reportNote "UserBufferAddLink names its target as TEXT, so the compiler cannot check it and a wrong name simply does nothing"
    $lTargets = New-Object System.Collections.ArrayList
    $lAsked = New-Object System.Collections.ArrayList
    $iLine = 0
    foreach ($sLine in $aLines) {
        $iLine = $iLine + 1
        if ($sLine -notmatch 'UserBufferAddLink') { continue }
        # A CALL CAN SPAN LINES, and the tab list's does. Reading only the line
        # the name appears on found no target at all and said nothing about it,
        # which is the same silence this check exists to prevent. The call is
        # gathered until its brackets balance.
        $sCall = $sLine
        $iDepth = 0
        foreach ($cCharacter in $sCall.ToCharArray()) {
            if ($cCharacter -eq "(") { $iDepth = $iDepth + 1 }
            if ($cCharacter -eq ")") { $iDepth = $iDepth - 1 }
        }
        $iNext = $iLine
        while ($iDepth -gt 0 -and $iNext -lt $aLines.Count) {
            $sCall = $sCall + $aLines[$iNext]
            foreach ($cCharacter in $aLines[$iNext].ToCharArray()) {
                if ($cCharacter -eq "(") { $iDepth = $iDepth + 1 }
                if ($cCharacter -eq ")") { $iDepth = $iDepth - 1 }
            }
            $iNext = $iNext + 1
        }
        $sLine = $sCall
        # THE TARGET IS NOT ALWAYS ONE LITERAL. A link whose target is built by
        # concatenation -- "homerViewTab (\"" + sId + "\")" -- was invisible to
        # the pattern that expected a whole call in one string, so the tab list's
        # links went unchecked the moment they were written. Every literal in the
        # line is examined instead, and one that begins with an identifier and an
        # opening bracket names a function.
        foreach ($sLit in (literalsIn $sLine)) {
            if ($sLit -match '^(\w+)\s*\(') {
                if (-not $lTargets.Contains($Matches[1])) { [void] $lTargets.Add($Matches[1]) }
            }
            if ($sLit -match '^\w+\s*\(\\"(\w+)\\"\)$') {
                [void] $lAsked.Add($Matches[1])
            }
        }
    }
    reportNote ("link targets: " + ($lTargets -join ", "))
    reportNote ("commands offered as links: " + $lAsked.Count)
    if ($lAsked.Count -eq 0) { reportFail "no links were found in the Hotkey Summary"; return }
    foreach ($sName in $lTargets) {
        if ($lFuncs -notcontains $sName) {
            reportFail ("a link calls " + $sName + "(), which is not a Function in the .jss")
        }
    }
    # The link dispatcher is one PerformScriptByName call now, so there is no
    # branch to be missing. What still cannot be checked by the compiler is
    # whether the name names a real script, and that is the whole risk: the
    # name is a string, so a typo is silent.
    foreach ($sName in $lAsked) {
        if ($lScripts -notcontains $sName) {
            reportFail ("a link asks for " + $sName + ", which is not a Script in the .jss")
        }
    }
}

# --- driver ---

# In scripts\ since 26 September 2026: the project is one level up.
if ($sRoot -eq "") {
    $sHere = Split-Path -Parent $MyInvocation.MyCommand.Path
    $sRoot = if ((Split-Path -Leaf $sHere) -ieq "scripts") { Split-Path -Parent $sHere } else { $sHere }
}
# Run on its own it keeps its own log beside itself. Run as a child of
# checkJawsScripts it writes to the console only, and the parent puts every
# line into its own log -- so there is ONE owner of the file and one copy of
# each line. The first version of this handed the child a log path instead;
# the child dutifully wrote its findings to checkJawsScripts.log while the
# parent said "they are listed above" into a different file entirely, and the
# build reported a failure nobody could read.
if ($bChild) {
    $script:sLogFile = ""
} else {
    $script:sLogFile = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "checkHomerViewQuality.log"
    try { Remove-Item -LiteralPath $script:sLogFile -ErrorAction SilentlyContinue } catch { }
}

writeLog ("checkHomerViewQuality, " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss"))
writeLog ("script:            " + $MyInvocation.MyCommand.Path)
writeLog ("root:              " + $sRoot)
writeLog ("log:               " + $script:sLogFile)
writeLog ("PowerShell:        " + $PSVersionTable.PSVersion.ToString())
writeLog ("edition:           " + $PSVersionTable.PSEdition)
writeLog ("Windows:           " + [System.Environment]::OSVersion.VersionString)
writeLog ("64 bit process:    " + [System.Environment]::Is64BitProcess)
writeLog ("culture:           " + (Get-Culture).Name)
writeLog ("working directory: " + (Get-Location).Path)
writeLog ("command line:      " + ([string] $MyInvocation.Line).Trim())
writeLog ""

$sPathJss = Join-Path $sRoot "scripts\jaws\HomerView.jss"
$sPathJkm = Join-Path $sRoot "scripts\jaws\HomerView.jkm"
$sPathJsd = Join-Path $sRoot "scripts\jaws\HomerView.jsd"
$sPathCs  = Join-Path $sRoot "HomerView.cs"
$sPathChain = Join-Path $sRoot "scripts\chainJawsScripts.ps1"

foreach ($sPath in @($sPathJss, $sPathJkm, $sPathJsd, $sPathCs, $sPathChain)) {
    if (Test-Path -LiteralPath $sPath) {
        writeLog ("found   " + $sPath + ", " + (Get-Item -LiteralPath $sPath).Length + " bytes")
    } else {
        writeLog ("MISSING " + $sPath)
    }
}
writeLog ""

$sJss = readText $sPathJss
$sJkm = readText $sPathJkm
$sJsd = readText $sPathJsd
$sCs  = readText $sPathCs
$sChain = readText (Join-Path $sRoot "scripts\chainJawsScripts.ps1")
$sBrowsersPy = readText (Join-Path $sRoot "addon\globalPlugins\homerView\browsers.py")
$sInstall = readText (Join-Path $sRoot "scripts\installJawsScripts.ps1")

if ($null -eq $sJss) {
    writeLog "scripts\jaws\HomerView.jss could not be read, so nothing further can be checked."
    writeLog "Pass the project folder as -sRoot if it is not the folder holding this script."
    exit 1
}

$aJss     = textLines $sJss
$lScripts = scriptNames $aJss
$lFuncs   = functionNames $aJss
$lKeys    = keyMapEntries (textLines $sJkm)
$aMenuBlk = scriptBlock $aJss "hVShowHomerViewMenu"
$oMenu    = menuEntries $aMenuBlk

writeLog ("functions in the .jss (" + $lFuncs.Count + "): " + ($lFuncs -join ", "))
if ($aMenuBlk.Count -eq 0) { reportFail "hVShowHomerViewMenu was not found in the .jss, so checks 2, 3 and 4 have nothing to read" }
writeLog ""

$lChecks = @(
    { checkOne    $lScripts $lKeys },
    { checkTwo    $oMenu $lScripts },
    { checkThree  $oMenu },
    { checkFour   $oMenu $lKeys $sChain },
    { checkFive   $sJsd $lScripts },
    { checkSix    $aJss },
    { checkSeven  $aJss },
    { checkEight  $aJss },
    { checkTen      $aJss $sCs },
    { checkEleven   $aJss },
    { checkTwelve   $sCs },
    { checkThirteen $aJss $sCs },
    { checkFourteen $aJss $sChain $lKeys },
    { checkFifteen  $aJss $lScripts $lFuncs },
    { checkSixteen  $oMenu },
    { checkSeventeen $sCs $sBrowsersPy },
    { checkEighteen $sCs $sRoot },
    { checkNineteen $sChain },
    { checkTwentyOne $sJss },
    { checkTwentyTwo $sJss },
    { checkTwentyThree $lKeys },
    { checkTwenty $sInstall })

foreach ($oCheck in $lChecks) {
    $iBefore = $script:iFail
    try { & $oCheck } catch { reportFail ("the check itself failed: " + $_.Exception.Message) }
    if ($script:iFail -eq $iBefore) { writeLog "        passed" }
    writeLog ""
}

writeLog ("checkHomerViewQuality finished with " + $script:iFail + " problem(s).")
if ($script:iFail -gt 0) { exit 1 }
exit 0
