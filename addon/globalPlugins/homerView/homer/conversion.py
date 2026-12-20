"""conversion.py -- convert a file from one type to another, the one Homer way.

Every Homer program that converts a file calls this, not Pandoc or Office
directly. The routes are in conversions.inix, which C#'s Conversion.cs
reads too, so a route is decided once for both languages. Only approved
components: Pandoc, NuGet and PyPI packages, and Tesseract; Microsoft Office,
by COM, only as the last resort. No other converting program is looked for.

    convert(sSource, sTarget, dOptions=None)   -> dict: path, route, engine, ms
    toText(sSource)                            -> str, by the quickest route
    plan(sSource, sTargetType)                 -> the route that would be used, and why
    engineAvailable(sEngine)                   -> bool

sTarget is a path, or just a type such as "md", which writes beside the source.
Each conversion is logged with its route, its steps and its time.
"""
import glob
import html
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET

try:
    import inix
except ImportError:
    inix = None
try:
    import log as homerLog
except ImportError:
    homerLog = None

sTableName = "conversions.inix"
# NO CONSOLE WINDOWS (kit 1.88.6): a tool started from a windowed program -- NVDA, which runs HomerView
# -- would flash a console over the user's work, so every tool runs without one.
iNoWindow = getattr(subprocess, "CREATE_NO_WINDOW", 0)
iTimeoutSeconds = 600


def say(sText):
    if homerLog:
        try: homerLog.info("conversion: " + sText)
        except Exception: pass


# ---------- the table ----------

def tablePath():
    """conversions.inix beside this module, or in the folder above it (the kit's exec)."""
    sHere = os.path.dirname(os.path.abspath(__file__))
    for sDir in (sHere, os.path.dirname(sHere)):
        sPath = os.path.join(sDir, sTableName)
        if os.path.isfile(sPath): return sPath
    raise FileNotFoundError("no %s beside %s or above it" % (sTableName, sHere))


def loadTable():
    """{source type: {target type: [route, ...]}}, a route being [(engine, handsOnType), ...].

    Sections are named <source>2<target> (kit 1.74.0), e.g. [pdf2txt], each with a
    ways= line listing its routes best first, the same file C#'s Conversion.cs reads.
    """
    dRaw = inix.readInix(tablePath())
    dTable = {}
    for sName, dSection in dRaw.items():
        oMatch = re.match(r"^([a-z0-9]+?)2([a-z0-9]+)$", sName.strip().lower())
        if not oMatch or not isinstance(dSection, dict): continue
        sWays = next((v for k, v in dSection.items() if k.lower() == "ways"), "")
        lRoutes = []
        for sRoute in sWays.split(","):
            if not sRoute.strip(): continue
            lSteps = []
            for sStep in sRoute.split(">"):
                sEngine, _, sHands = sStep.strip().partition(":")
                lSteps.append((sEngine.strip().lower(), sHands.strip().lower()))
            lRoutes.append(lSteps)
        dTable.setdefault(oMatch.group(1), {})[oMatch.group(2)] = lRoutes
    return dTable


def typeOf(sPath):
    """The type by extension, as Conversion.cs's typeOf: .html is .htm and .markdown is .md (1.90.0), so a
    Python app and a C# app take the same route for the same file. A bare type ("pdf") is its own type."""
    sType = os.path.splitext(sPath)[1] if "." in sPath else sPath
    sType = sType.lstrip(".").lower()
    if sType == "html": return "htm"
    if sType == "markdown": return "md"
    return sType


# ---------- inix tables in any Markdown file (1.452.0) ----------
#
# The twin of InixTable.expandMarkdownText in exec\CSharp\Inix.cs, rule for rule, so a Python app and a C# app make
# the same table from the same file; scripts\testReportTemplate proves both on the same cases. A fenced block whose
# info string is exactly "inix" holds records, one section each, and becomes a Markdown table (a grid table when a
# cell spans lines); a [Global] section beside records may set caption and fields. Fences open and close as
# CommonMark says, so a block inside another fence is left as written; a block left open is left as written too, and
# named in lsExpandProblems.

lsExpandProblems = []
reInixFence = re.compile(r"(?im)^[ \t]*(```+|~~~+)[ \t]*inix[ \t]*\r?$")


def hasInixBlock(sText):
    return bool(reInixFence.search(sText or ""))


def fenceOpens(sLine):
    """(character, length, info string) for a line that opens a fence, else None."""
    sTrim = (sLine or "").lstrip(" \t")
    if len(sTrim) < 3 or sTrim[0] not in "`~": return None
    i = 0
    while i < len(sTrim) and sTrim[i] == sTrim[0]: i += 1
    if i < 3: return None
    sInfo = sTrim[i:]
    if sTrim[0] == "`" and "`" in sInfo: return None
    return (sTrim[0], i, sInfo)


def fenceCloses(sLine, cFence, iLength):
    sTrim = (sLine or "").strip(" \t")
    return len(sTrim) >= iLength and all(c == cFence for c in sTrim)


def inixBlockTable(lsLines):
    """An inix block's records as Markdown, as Inix.cs's renderBlock writes them."""
    import inix
    lSections = inix.parseLines(lsLines)
    sCaption, lsWanted, lsFields, ldRows = "", None, [], []
    # Python's reader keeps an implicit Global for comments and blank lines, where C#'s keeps none; only sections that
    # hold a value count, so "Global beside records" means the same in both.
    lSections = [o for o in lSections if any(not p.bLiteral for p in o.lPairs)]
    for oSection in lSections:
        lPairs = [p for p in oSection.lPairs if not p.bLiteral]
        if oSection.sName.lower() == "global" and len(lSections) > 1:
            for p in lPairs:
                if p.sKey.lower() == "caption": sCaption = p.sValue
                if p.sKey.lower() == "fields": lsWanted = [s.strip() for s in re.split(r"[,\n]", p.sValue) if s.strip()]
            continue
        dRow = {}
        for p in lPairs:
            if p.sKey.lower() not in dRow: dRow[p.sKey.lower()] = p.sValue or ""
            if p.sKey.lower() not in [s.lower() for s in lsFields]: lsFields.append(p.sKey)
        ldRows.append(dRow)
    if lsWanted:
        lsOrdered = [s for s in lsWanted if s.lower() in [x.lower() for x in lsFields]]
        if lsOrdered: lsFields = lsOrdered
    if not lsFields: return "\r\n"
    llValues = [[d.get(s.lower(), "") for s in lsFields] for d in ldRows]
    bMultiline = any("\n" in v or "\r" in v for lsRow in llValues for v in lsRow)
    lsOut = [""]
    if bMultiline:
        def cellLines(sValue): return (sValue or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
        lllRows = [[cellLines(s) for s in lsFields]] + [[cellLines(v) for v in lsRow] for lsRow in llValues]
        aWidths = [max(3, max(len(sLine) for llRow in lllRows for sLine in llRow[i])) for i in range(len(lsFields))]
        def rule(cFill): return "+" + "".join(cFill * (w + 2) + "+" for w in aWidths)
        lsOut.append(rule("-"))
        for iRow, llRow in enumerate(lllRows):
            for iLine in range(max(1, max(len(l) for l in llRow))):
                lsOut.append("|" + "".join(" " + (llRow[i][iLine] if iLine < len(llRow[i]) else "").ljust(aWidths[i]) + " |" for i in range(len(lsFields))))
            lsOut.append(rule("=" if iRow == 0 else "-"))
    else:
        def mdRow(lsValues): return "|" + "".join(" " + (v or "").replace("|", "\\|").replace("\r\n", "<br>").replace("\r", "<br>").replace("\n", "<br>") + " |" for v in lsValues)
        lsOut.append(mdRow(lsFields))
        lsOut.append("|" + " --- |" * len(lsFields))
        lsOut += [mdRow(lsRow) for lsRow in llValues]
    if sCaption: lsOut += ["", ": " + sCaption.replace("\r", " ").replace("\n", " ")]
    lsOut.append("")
    return "\r\n".join(lsOut) + "\r\n"


def expandMarkdownText(sText):
    """The Markdown text with each bare inix block made a table; see the notes above."""
    del lsExpandProblems[:]
    lsOut, lsBlock, lsBlockRaw, tFence, iBlockLine = [], None, None, None, 0
    for iLine, sLine in enumerate((sText or "").replace("\r\n", "\n").split("\n")):
        if tFence is None:
            tOpen = fenceOpens(sLine)
            if tOpen:
                tFence = tOpen
                if tOpen[2].strip().lower() == "inix":
                    lsBlock, lsBlockRaw, iBlockLine = [], [sLine], iLine + 1
                    continue
            lsOut.append(sLine + "\r\n")
            continue
        if fenceCloses(sLine, tFence[0], tFence[1]):
            tFence = None
            if lsBlock is not None:
                lsOut.append(inixBlockTable(lsBlock))
                lsBlock = lsBlockRaw = None
                continue
            lsOut.append(sLine + "\r\n")
            continue
        if lsBlock is not None:
            lsBlock.append(sLine); lsBlockRaw.append(sLine)
            continue
        lsOut.append(sLine + "\r\n")
    if lsBlockRaw is not None:
        lsOut += [s + "\r\n" for s in lsBlockRaw]
        lsExpandProblems.append("the inix block opened on line %d is not closed, so it was left as written" % iBlockLine)
    return "".join(lsOut)


# ---------- the engines: present or not ----------

def findProgram(sName, lsWindowsPaths=()):
    """The machine-wide install first, then the PATH, as Conversion.cs does (1.77.2). Asking the PATH first
    picked an old Pandoc 2.19.2 in c:\\bin over the machine-wide 3.12.1 on Jamal's computer, so the same
    conversion could differ between the C# and Python apps."""
    for sPattern in lsWindowsPaths:
        for sPath in glob.glob(os.path.expandvars(sPattern)):
            if os.path.isfile(sPath): return sPath
    sFound = shutil.which(sName)
    return sFound or ""


def programFor(sEngine):
    if sEngine == "pandoc": return findProgram("pandoc", [r"%ProgramFiles%\Pandoc\pandoc.exe", r"%LOCALAPPDATA%\Pandoc\pandoc.exe"])
    if sEngine == "tesseract": return findProgram("tesseract", [r"%ProgramFiles%\Tesseract-OCR\tesseract.exe"])
    # CALIBRE (kit 1.469.0), for KeyLine's help files and Kindle books: its converter is ebook-convert.
    if sEngine == "calibre": return findProgram("ebook-convert", [r"%ProgramFiles%\Calibre2\ebook-convert.exe",
        r"%ProgramFiles(x86)%\Calibre2\ebook-convert.exe", r"%LOCALAPPDATA%\Programs\Calibre2\ebook-convert.exe"])
    if sEngine == "edge": return findProgram("msedge", [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe", r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"])
    return ""


def engineAvailable(sEngine):
    if sEngine in ("copy", "json", "markdown", "page", "records", "sqlite", "table", "transcript", "zipxml"): return True
    if sEngine in ("calibre", "edge", "pandoc"): return bool(programFor(sEngine))
    if sEngine == "ocr":
        try: import pypdfium2
        except ImportError: return False
        return bool(programFor("tesseract"))
    if sEngine == "pdftext":
        try: import pypdf; return True
        except ImportError: return False
    if sEngine == "pdfstructure":
        try: import pdfminer.high_level; return True
        except ImportError: return False
    if sEngine == "officecom":
        if os.name != "nt": return False
        try: import win32com.client; return True
        except ImportError: return False
    return False


# ---------- planning ----------

def plan(sSource, sTargetType):
    """(route, lsSkipped): the first route whose engines are all present, and why each earlier one was passed over."""
    sFrom = typeOf(sSource); sTo = sTargetType.lstrip(".").lower()
    lRoutes = loadTable().get(sFrom, {}).get(sTo)
    if not lRoutes: return None, ["no route from %s to %s in %s" % (sFrom or "a file with no type", sTo, sTableName)]
    lsSkipped = []
    for lSteps in lRoutes:
        lsMissing = [sEngine for sEngine, _ in lSteps if not engineAvailable(sEngine)]
        if not lsMissing: return lSteps, lsSkipped
        lsSkipped.append("%s: %s not present" % (" > ".join(e for e, _ in lSteps), ", ".join(lsMissing)))
    return None, lsSkipped


# ---------- running each engine: (source path, target type, output path) ----------

def run(lsCommand, sWhat, sWorkDir=None):
    oDone = subprocess.run(lsCommand, capture_output=True, timeout=iTimeoutSeconds, creationflags=iNoWindow, cwd=sWorkDir or None)
    if oDone.returncode != 0:
        raise RuntimeError("%s failed (exit %d): %s" % (sWhat, oDone.returncode, oDone.stderr.decode("utf-8", "replace")[:400]))


def engineCopy(sSource, sTo, sOut):
    shutil.copyfile(sSource, sOut)


dPandocWriter = {"md": "markdown", "htm": "html5", "html": "html5", "txt": "plain", "docx": "docx", "epub": "epub",
                   "odt": "odt", "pptx": "pptx", "rtf": "rtf"}
dPandocReader = {"htm": "html", "md": "markdown", "txt": "markdown", "docx": "docx", "epub": "epub", "odt": "odt", "rtf": "rtf", "html": "html"}


sInixFilterLua = r'''--[[ homerInix.lua -- a Pandoc Lua filter: a fenced block of Homer inix records becomes a table.

WHY (kit 1.469.0, 13 December 2026). Jamal's rule: Pandoc's document model is Homer's common schema, extended only in
ways Pandoc itself supports, and through Pandoc's official interfaces wherever possible. Homer lets any Markdown file
hold a table as records in a fenced block whose info string is inix, one [section] per row and name = value pairs for
its cells. Until now only the kit's own pre-processor (InixTable.expandMarkdownText in Inix.cs, expandMarkdownText in
conversion.py) understood it, so a person running Pandoc alone got a code block. This filter teaches Pandoc the same
rule through its Lua filter interface, so

    pandoc -L homerInix.lua report.md -o report.docx

makes the same table the kit makes. The kit passes it to every Pandoc run it starts; a file the pre-processor has
already expanded has no inix block left, so the two never both act.

THE RULE, as the pre-processor's:
  - a CodeBlock whose classes are exactly inix holds the records;
  - [Section] starts a record; [] or [RecordN] numbers it; [;...] is skipped; ; and # start comments;
  - name = value; a value of ` or """ or { opens a fenced value closed by the same token (} for {), and an empty value
    runs on until a line that is a section, a name = value or a comment;
  - a value in double quotes loses them;
  - [Global] beside records may set caption, and fields, the columns to show in order;
  - the columns are every name in the order first met, the first value of a name in a record wins, case aside;
  - each cell is read as Markdown, so a link or emphasis in a value works as it does in the pre-processor's table.
]]

local function trim(s)
  return (s:gsub("^%s+", ""):gsub("%s+$", ""))
end

local function isPairLine(sLine)
  local iEq = sLine:find("=", 1, true)
  return iEq ~= nil and iEq > 1
end

local function endsPlainValue(sLine)
  local sTrim = trim(sLine)
  if sTrim:sub(1, 1) == "[" and sTrim:sub(-1) == "]" then return true end
  if sTrim:sub(1, 1) == ";" then return true end
  return isPairLine(sLine) and not sTrim:match("^#")
end

local function parseRecords(sText)
  local lsLines = {}
  for sLine in (sText .. "\n"):gmatch("(.-)\r?\n") do lsLines[#lsLines + 1] = sLine end
  local lSections = { { sName = "Global", lPairs = {} } }
  local bSkip, iRecord, i = false, 0, 1
  while i <= #lsLines do
    local sLine = lsLines[i]
    local sTrim = trim(sLine)
    if sTrim:sub(1, 1) == "[" and sTrim:sub(-1) == "]" and #sTrim >= 2 then
      local sInner = trim(sTrim:sub(2, -2))
      bSkip = sInner:sub(1, 1) == ";"
      if not bSkip then
        if sInner == "" then iRecord = iRecord + 1; sInner = "Record" .. iRecord
        elseif sInner:lower():match("^record") then iRecord = iRecord + 1 end
        lSections[#lSections + 1] = { sName = sInner, lPairs = {} }
      end
      i = i + 1
    elseif bSkip or sTrim == "" or sTrim:sub(1, 1) == ";" or sTrim:sub(1, 1) == "#" or not isPairLine(sLine) then
      i = i + 1
    else
      local iEq = sLine:find("=", 1, true)
      local sKey, sValue = trim(sLine:sub(1, iEq - 1)), trim(sLine:sub(iEq + 1))
      i = i + 1
      if sValue == "`" or sValue == '"""' or sValue == "{" then
        local sClose = sValue == "{" and "}" or sValue
        local lsBody = {}
        while i <= #lsLines and trim(lsLines[i]) ~= sClose do lsBody[#lsBody + 1] = lsLines[i]; i = i + 1 end
        i = i + 1
        sValue = table.concat(lsBody, "\n")
      elseif sValue == "" then
        local lsBody = {}
        while i <= #lsLines and not endsPlainValue(lsLines[i]) do lsBody[#lsBody + 1] = lsLines[i]; i = i + 1 end
        while #lsBody > 0 and trim(lsBody[#lsBody]) == "" do lsBody[#lsBody] = nil end
        sValue = table.concat(lsBody, "\n")
      elseif #sValue >= 2 and sValue:sub(1, 1) == '"' and sValue:sub(-1) == '"' then
        sValue = sValue:sub(2, -2)
      end
      local lPairs = lSections[#lSections].lPairs
      lPairs[#lPairs + 1] = { sKey = sKey, sValue = sValue }
    end
  end
  local lKept = {}
  for _, oSection in ipairs(lSections) do if #oSection.lPairs > 0 then lKept[#lKept + 1] = oSection end end
  return lKept
end

local function cellBlocks(sValue)
  if sValue == nil or sValue == "" then return {} end
  local lBlocks = pandoc.read(sValue, "markdown").blocks
  if #lBlocks == 1 and lBlocks[1].t == "Para" then return { pandoc.Plain(lBlocks[1].content) } end
  return lBlocks
end

function CodeBlock(oBlock)
  if #oBlock.classes ~= 1 or oBlock.classes[1]:lower() ~= "inix" then return nil end
  local lSections = parseRecords(oBlock.text)
  local sCaption, lsWanted, lsFields, dSeen, ldRows = "", nil, {}, {}, {}
  for _, oSection in ipairs(lSections) do
    if oSection.sName:lower() == "global" and #lSections > 1 then
      for _, oPair in ipairs(oSection.lPairs) do
        if oPair.sKey:lower() == "caption" then sCaption = oPair.sValue end
        if oPair.sKey:lower() == "fields" then
          lsWanted = {}
          for sField in oPair.sValue:gmatch("[^,\n]+") do if trim(sField) ~= "" then lsWanted[#lsWanted + 1] = trim(sField) end end
        end
      end
    else
      local dRow = {}
      for _, oPair in ipairs(oSection.lPairs) do
        local sLower = oPair.sKey:lower()
        if dRow[sLower] == nil then dRow[sLower] = oPair.sValue end
        if not dSeen[sLower] then dSeen[sLower] = true; lsFields[#lsFields + 1] = oPair.sKey end
      end
      ldRows[#ldRows + 1] = dRow
    end
  end
  if lsWanted then
    local lsOrdered = {}
    for _, sField in ipairs(lsWanted) do if dSeen[sField:lower()] then lsOrdered[#lsOrdered + 1] = sField end end
    if #lsOrdered > 0 then lsFields = lsOrdered end
  end
  if #lsFields == 0 then return {} end
  local lHeaders, lAligns, lWidths, lRows = {}, {}, {}, {}
  for _, sField in ipairs(lsFields) do
    lHeaders[#lHeaders + 1] = cellBlocks(sField)
    lAligns[#lAligns + 1] = pandoc.AlignDefault
    lWidths[#lWidths + 1] = 0
  end
  for _, dRow in ipairs(ldRows) do
    local lCells = {}
    for _, sField in ipairs(lsFields) do lCells[#lCells + 1] = cellBlocks(dRow[sField:lower()] or "") end
    lRows[#lRows + 1] = lCells
  end
  local lCaption = sCaption ~= "" and pandoc.read(sCaption, "markdown").blocks[1].content or {}
  local oSimple = pandoc.SimpleTable(lCaption, lAligns, lWidths, lHeaders, lRows)
  return pandoc.utils.from_simple_table(oSimple)
end
'''
sInixFilterPath = None


def inixFilter():
    """exec\\homerInix.lua, written once a run to the temporary folder from sInixFilterLua, the same text as Conversion.cs
    holds (kit 1.469.0); "" when it cannot be written, and Pandoc then runs without it."""
    global sInixFilterPath
    if sInixFilterPath is not None: return sInixFilterPath
    try:
        sPath = os.path.join(tempfile.gettempdir(), "homerInix-%d.lua" % len(sInixFilterLua))
        if not os.path.isfile(sPath) or open(sPath, encoding="utf-8").read() != sInixFilterLua:
            with open(sPath, "w", encoding="utf-8", newline="\n") as oOut: oOut.write(sInixFilterLua)
        sInixFilterPath = sPath
    except OSError:
        sInixFilterPath = ""
    return sInixFilterPath


def enginePandoc(sSource, sTo, sOut):
    lsCommand = [programFor("pandoc"), sSource, "-f", dPandocReader.get(typeOf(sSource), typeOf(sSource)),
                 "-t", dPandocWriter.get(sTo, sTo), "-o", sOut, "--wrap=none"]
    if sTo in ("htm", "html", "docx", "epub", "odt", "rtf"): lsCommand.append("--standalone")
    # Math as MathML (1.77.0), which screen readers read as math; a page without math is unchanged.
    if sTo in ("htm", "html"): lsCommand.append("--mathml")
    # HOMER'S INIX TABLES THROUGH PANDOC'S OWN FILTER INTERFACE (kit 1.469.0), as Conversion.cs's inixFilter.
    sInix = inixFilter()
    if sInix: lsCommand += ["-L", sInix]
    # MARKDOWN'S OWN FOLDER, AND ITS CITATIONS (kit 1.468.0), as Conversion.cs: a Markdown source runs in its own folder,
    # which is on the resource path, so its images and bibliography are found; a citation or a named bibliography adds
    # --citeproc.
    sWorkDir = None
    if typeOf(sSource) == "md":
        sWorkDir = os.path.dirname(os.path.abspath(sSource))
        lsCommand[1] = os.path.abspath(sSource)
        lsCommand[lsCommand.index("-o") + 1] = os.path.abspath(sOut)
        lsCommand.append("--resource-path=" + sWorkDir + os.pathsep + ".")
        try:
            sMarkdown = open(sSource, encoding="utf-8-sig", errors="replace").read()
            if re.search(r"(?m)^(bibliography|references)\s*:", sMarkdown) or re.search(r"\[[^\]\r\n]*(?<![\w.])@[A-Za-z0-9_]", sMarkdown):
                lsCommand.append("--citeproc")
        except OSError: pass
    run(lsCommand, "Pandoc", sWorkDir)


# CALIBRE (kit 1.469.0, from KeyLine's chm2htm, calibre2mobi and the rest): a compiled help file, a Kindle or other
# e-book in, or a Kindle book out. ebook-convert names each format by the file's extension, so the output keeps the
# target's own.
def engineCalibre(sSource, sTo, sOut):
    run([programFor("calibre"), os.path.abspath(sSource), os.path.abspath(sOut)], "Calibre")


# TRANSCRIPT (kit 1.469.0, from KeyLine's vtt2txt): captions as reading text. As Conversion.transcriptText does.
def captionSeconds(sStamp):
    """Seconds in a caption time, such as 00:01:02.345, 01:02.345 or the subtitle form 00:01:02,345; -1 if unreadable."""
    oMatch = re.match(r"^(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})$", sStamp.strip())
    if not oMatch: return -1.0
    return int(oMatch.group(1) or 0) * 3600 + int(oMatch.group(2)) * 60 + int(oMatch.group(3)) + int(oMatch.group(4).ljust(3, "0")) / 1000.0


def transcriptText(sText):
    """Plain reading text from WebVTT or SubRip captions: no header, cue numbers, times or tags; a caption repeated by
    rolling captions said once; a new paragraph after a pause of 3 seconds or more, or at a sentence end past 800 characters."""
    lsParagraphs, lsCurrent, lsRecent = [], [], []
    nLastEnd, bSkip, iLength = -1.0, False, 0
    for sRaw in sText.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        sLine = sRaw.strip().lstrip("﻿")
        if not sLine: bSkip = False; continue
        if bSkip: continue
        if sLine.startswith("WEBVTT") or re.match(r"^(Kind|Language):", sLine): continue
        if re.match(r"^(NOTE|STYLE|REGION)\b", sLine): bSkip = True; continue
        if re.match(r"^\d+$", sLine): continue
        if "-->" in sLine:
            lsTimes = sLine.split("-->")
            nStart = captionSeconds(lsTimes[0])
            nEnd = captionSeconds(lsTimes[1].strip().split(" ")[0])
            if lsCurrent and nLastEnd >= 0 and nStart >= 0 and nStart - nLastEnd >= 3:
                lsParagraphs.append(" ".join(lsCurrent)); lsCurrent, iLength = [], 0
            if nEnd >= 0: nLastEnd = nEnd
            continue
        sLine = re.sub(r"<[^>]*>", "", sLine)
        sLine = re.sub(r"\{\\[^}]*\}", "", sLine)
        sLine = re.sub(r"\s+", " ", html.unescape(sLine)).strip()
        if not sLine or sLine in lsRecent: continue
        lsRecent = (lsRecent + [sLine])[-2:]
        lsCurrent.append(sLine); iLength += len(sLine) + 1
        if iLength > 800 and re.search(r"[.!?][\"')\]]*$", sLine):
            lsParagraphs.append(" ".join(lsCurrent)); lsCurrent, iLength = [], 0
    if lsCurrent: lsParagraphs.append(" ".join(lsCurrent))
    return "\n\n".join(lsParagraphs) + ("\n" if lsParagraphs else "")


def engineTranscript(sSource, sTo, sOut):
    with open(sSource, "rb") as oIn: sText = decodeText(oIn.read())
    with open(sOut, "w", encoding="utf-8-sig", newline="\r\n") as oOut: oOut.write(transcriptText(sText))


def enginePdfText(sSource, sTo, sOut):
    import pypdf
    oReader = pypdf.PdfReader(sSource)
    lsPages = [(oPage.extract_text() or "").strip() for oPage in oReader.pages]
    if not any(lsPages): raise RuntimeError("the PDF has no text layer; it needs recognition (ocr)")
    open(sOut, "w", encoding="utf-8-sig", newline="\r\n").write("\n\n".join(lsPages) + "\n")


def joinLines(lsLines):
    """A paragraph's lines as one: a word broken at a line's end by a hyphen is whole again (kit 1.309.0), since
    "refrigera- tor" is read as two words that are not words. A compound that happened to break at its own hyphen
    loses the hyphen, the lesser harm."""
    sText = ""
    for sLine in lsLines:
        if re.search(r"[A-Za-z]-$", sText) and re.match(r"[a-z]", sLine): sText = sText[:-1] + sLine
        else: sText = (sText + " " + sLine) if sText else sLine
    return sText


def enginePdfStructure(sSource, sTo, sOut):
    """Lines with their type sizes; the commonest size is the body, and larger sizes
    become headings, the largest level 1. Nothing is guessed beyond the sizes."""
    from pdfminer.high_level import extract_pages
    from pdfminer.layout import LTTextContainer, LTTextLine, LTChar
    # pdfminer's warnings about a PDF's odd fonts and images went to the console a line each (kit 1.309.0), hundreds for a
    # collection, burying the progress lines; they say nothing a reader of the result needs.
    import logging
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    lLines = []
    for oPage in extract_pages(sSource):
        for oBox in oPage:
            if not isinstance(oBox, LTTextContainer): continue
            for oLine in oBox:
                if not isinstance(oLine, LTTextLine): continue
                sText = oLine.get_text().strip()
                lnSizes = [round(o.size, 1) for o in oLine if isinstance(o, LTChar)]
                if sText and lnSizes: lLines.append((sText, max(set(lnSizes), key=lnSizes.count)))
        lLines.append(("", 0))
    if not any(s for s, _ in lLines): raise RuntimeError("the PDF has no text layer; it needs recognition (ocr)")
    dCount = {}
    for sText, nSize in lLines:
        if nSize: dCount[nSize] = dCount.get(nSize, 0) + len(sText)
    nBody = max(dCount, key=dCount.get)
    lnHeadings = sorted([n for n in dCount if n > nBody + 0.5], reverse=True)[:4]
    lsOut, lsPara = [], []
    def flush():
        if lsPara: lsOut.append(joinLines(lsPara)); lsOut.append(""); lsPara.clear()
    # ONE HEADING, HOWEVER MANY LINES (kit 1.309.0). A heading set in large type often wraps, and each line came out
    # a heading of its own: "## Does it cost anything to become an" and then "## EN?". Lines of one heading size with
    # nothing between them are one heading.
    sLastHeading = ""
    for sText, nSize in lLines:
        if not sText: flush(); continue
        if nSize in lnHeadings and len(sText) < 160:
            sMark = "#" * (lnHeadings.index(nSize) + 1) + " "
            flush()
            if lsOut and lsOut[-1] == "" and len(lsOut) >= 2 and lsOut[-2] == sLastHeading and sLastHeading.startswith(sMark) and not sLastHeading.startswith(sMark + "#"):
                lsOut[-2] = sLastHeading = sLastHeading + " " + sText
            else:
                lsOut.append(sMark + sText); lsOut.append(""); sLastHeading = lsOut[-2]
        elif re.match("^[\u2022\u25aa\u25a0\u25cf\u25e6\uf0b7\u27a2]\\s*\\S", sText):
            # A BULLET STARTS A LIST ITEM (kit 1.309.0): it had run into the paragraph before it, its bullet among the words.
            flush(); lsPara.append("- " + re.sub("^[\u2022\u25aa\u25a0\u25cf\u25e6\uf0b7\u27a2]\\s*", "", sText)); sLastHeading = ""
        else:
            lsPara.append(sText); sLastHeading = ""
    flush()
    open(sOut, "w", encoding="utf-8-sig", newline="\r\n").write("\n".join(lsOut).strip() + "\n")


nOcrScale = 200 / 72   # pages drawn at 200 dots an inch, enough for Tesseract


def engineOcr(sSource, sTo, sOut):
    """A scanned PDF: each page drawn as a picture by pypdfium2, read by Tesseract."""
    import pypdfium2
    sDir = tempfile.mkdtemp(prefix="homerOcr-")
    try:
        oPdf = pypdfium2.PdfDocument(sSource)
        for iPage in range(len(oPdf)):
            oPdf[iPage].render(scale=nOcrScale).to_pil().save(os.path.join(sDir, "page%04d.png" % iPage))
        oPdf.close()
        lsText = []
        for sImage in sorted(glob.glob(os.path.join(sDir, "page*.png"))):
            oDone = subprocess.run([programFor("tesseract"), sImage, "stdout"], capture_output=True, timeout=iTimeoutSeconds, creationflags=iNoWindow)
            lsText.append(oDone.stdout.decode("utf-8", "replace").strip())
        open(sOut, "w", encoding="utf-8-sig", newline="\r\n").write("\n\n".join(lsText) + "\n")
    finally:
        shutil.rmtree(sDir, ignore_errors=True)


sW = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
sA = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
sS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
sTextNamespace = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def zipDocx(oZip, bMarkdown):
    oRoot = ET.fromstring(oZip.read("word/document.xml"))
    lsOut = []
    for oPara in oRoot.iter(sW + "p"):
        sText = "".join(o.text or "" for o in oPara.iter(sW + "t")).strip()
        if not sText: continue
        oStyle = oPara.find(sW + "pPr/" + sW + "pStyle")
        oMatch = re.match(r"(?i)heading\s*(\d)", oStyle.get(sW + "val", "")) if oStyle is not None else None
        lsOut.append(("#" * int(oMatch.group(1)) + " " + sText) if (bMarkdown and oMatch) else sText)
    return lsOut


def xlsxSheets(oZip):
    """Each worksheet as (name, part path), in the workbook's own order.

    BY THE WORKBOOK, NOT THE FILE NAME (1.94.1, from an audit by another AI). The first sheet was taken to be
    sheet1.xml, but a workbook names its sheets in xl/workbook.xml and finds each part through its relationship,
    so a sheet moved, renamed or deleted in Excel read the wrong one. The relationship is followed; a workbook
    without one falls back to sheetN.xml, as before."""
    sR = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    sP = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    lsNames = set(oZip.namelist())
    dTargets = {}
    if "xl/_rels/workbook.xml.rels" in lsNames:
        for oRel in ET.fromstring(oZip.read("xl/_rels/workbook.xml.rels")).iter(sP + "Relationship"):
            sTarget = (oRel.get("Target") or "").replace("\\", "/")
            sTarget = sTarget.lstrip("/") if sTarget.startswith("/") else "xl/" + sTarget
            dTargets[oRel.get("Id")] = sTarget
    lSheets = []
    if "xl/workbook.xml" in lsNames:
        for iSheet, oSheet in enumerate(ET.fromstring(oZip.read("xl/workbook.xml")).iter(sS + "sheet"), 1):
            sPath = dTargets.get(oSheet.get(sR + "id"), "xl/worksheets/sheet%d.xml" % iSheet)
            if sPath in lsNames: lSheets.append((oSheet.get("name") or "Sheet%d" % iSheet, sPath))
    if not lSheets and "xl/worksheets/sheet1.xml" in lsNames: lSheets.append(("Sheet1", "xl/worksheets/sheet1.xml"))
    return lSheets


def xlsxRows(oZip, sPath, lsShared):
    """A worksheet's rows, each cell in its own column: a blank cell keeps its place, so A, blank, C stays three
    cells, not two (1.94.1, from an audit by another AI). Shared strings, inline strings and numbers are read."""
    llRows = []
    for oRow in ET.fromstring(oZip.read(sPath)).iter(sS + "row"):
        lsCells = []
        for oCell in oRow.iter(sS + "c"):
            iColumn = xlsxIndex(oCell.get("r", ""))
            if iColumn < 0: iColumn = len(lsCells)
            while iColumn > len(lsCells): lsCells.append("")
            oValue = oCell.find(sS + "v"); oInline = oCell.find(sS + "is")
            sValue = oValue.text if oValue is not None else ("".join(o.text or "" for o in oInline.iter(sS + "t")) if oInline is not None else "")
            if oCell.get("t") == "s" and sValue: sValue = lsShared[int(sValue)]
            lsCells.append(sValue or "")
        llRows.append(lsCells)
    return llRows


def zipXlsx(oZip, bMarkdown, bCsv=False):
    lsShared = []
    if "xl/sharedStrings.xml" in oZip.namelist():
        for oItem in ET.fromstring(oZip.read("xl/sharedStrings.xml")).iter(sS + "si"):
            lsShared.append("".join(o.text or "" for o in oItem.iter(sS + "t")))
    lsOut = []
    for sName, sPath in xlsxSheets(oZip):
        llRows = xlsxRows(oZip, sPath, lsShared)
        if bCsv:
            import csv, io
            oBuffer = io.StringIO(); csv.writer(oBuffer, lineterminator="\n").writerows(llRows)
            return oBuffer.getvalue().rstrip("\n").split("\n")   # the first sheet, as a comma-separated file
        if bMarkdown:
            lsOut.append("## " + sName); lsOut.append("")
            if llRows:
                iWidth = max(len(r) for r in llRows)
                for i, lsRow in enumerate(llRows):
                    lsOut.append("| " + " | ".join(c.replace("|", "\\|") for c in (lsRow + [""] * iWidth)[:iWidth]).replace("\n", " ") + " |")
                    if i == 0: lsOut.append("|" + "---|" * iWidth)
            lsOut.append("")
        else:
            lsOut.append(sName); lsOut += ["\t".join(r) for r in llRows]; lsOut.append("")
    return lsOut


def zipPptx(oZip, bMarkdown):
    lsSlides = sorted([s for s in oZip.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", s)], key=lambda s: int(re.findall(r"\d+", s)[-1]))
    lsOut = []
    sP = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    for iSlide, sSlide in enumerate(lsSlides, 1):
        oRoot = ET.fromstring(oZip.read(sSlide))
        sTitle, lsBody = "", []
        for oShape in oRoot.iter(sP + "sp"):
            oPh = oShape.find(".//" + sP + "ph")
            lsParas = ["".join(o.text or "" for o in oPara.iter(sA + "t")).strip() for oPara in oShape.iter(sA + "p")]
            lsParas = [s for s in lsParas if s]
            if oPh is not None and oPh.get("type") in ("title", "ctrTitle") and not sTitle: sTitle = " ".join(lsParas)
            else: lsBody += lsParas
        if bMarkdown:
            lsOut.append("## " + (sTitle or "Slide %d" % iSlide)); lsOut.append("")
            lsOut += ["- " + s for s in lsBody]; lsOut.append("")
        else:
            lsOut += ([sTitle] if sTitle else []) + lsBody + [""]
    return lsOut


def zipOdf(oZip, bMarkdown):
    oRoot = ET.fromstring(oZip.read("content.xml"))
    lsOut = []
    for oNode in oRoot.iter():
        if oNode.tag in (sTextNamespace + "p", sTextNamespace + "h"):
            sText = "".join(oNode.itertext()).strip()
            if not sText: continue
            if bMarkdown and oNode.tag == sTextNamespace + "h":
                sText = "#" * int(oNode.get(sTextNamespace + "outline-level", "1")) + " " + sText
            lsOut.append(sText)
    return lsOut


sDraw = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
sPres = "{urn:oasis:names:tc:opendocument:xmlns:presentation:1.0}"


def zipOdp(oZip, bMarkdown):
    """OpenDocument slides: each draw:page is a slide, its title the frame of class title."""
    oRoot = ET.fromstring(oZip.read("content.xml"))
    lsOut = []
    for iSlide, oPage in enumerate(oRoot.iter(sDraw + "page"), 1):
        sTitle, lsBody = "", []
        for oFrame in oPage.iter(sDraw + "frame"):
            lsParas = [s for s in ("".join(o.itertext()).strip() for o in oFrame.iter(sTextNamespace + "p")) if s]
            if oFrame.get(sPres + "class") == "title" and not sTitle: sTitle = " ".join(lsParas)
            else: lsBody += lsParas
        if bMarkdown:
            lsOut.append("## " + (sTitle or "Slide %d" % iSlide)); lsOut.append("")
            lsOut += ["- " + s for s in lsBody]; lsOut.append("")
        else:
            lsOut += ([sTitle] if sTitle else []) + lsBody + [""]
    return lsOut


def engineZipXml(sSource, sTo, sOut):
    sFrom = typeOf(sSource); bMarkdown = (sTo == "md")
    with zipfile.ZipFile(sSource) as oZip:
        if sFrom == "docx": lsOut = zipDocx(oZip, bMarkdown)
        elif sFrom == "xlsx": lsOut = zipXlsx(oZip, bMarkdown, sTo == "csv")
        elif sFrom == "pptx": lsOut = zipPptx(oZip, bMarkdown)
        elif sFrom == "odp": lsOut = zipOdp(oZip, bMarkdown)
        elif sFrom in ("odt", "ods"): lsOut = zipOdf(oZip, bMarkdown)
        else: raise RuntimeError("zipxml does not read .%s" % sFrom)
    sJoin = "\n\n" if (bMarkdown and sFrom in ("docx", "odt")) else "\n"
    open(sOut, "w", encoding="utf-8-sig", newline="\r\n").write(sJoin.join(lsOut).strip() + "\n")


dOfficeFormat = {("word", "doc"): 0, ("word", "docx"): 16, ("word", "odt"): 23, ("word", "pdf"): 17, ("word", "htm"): 10,
                   ("word", "rtf"): 6, ("word", "txt"): 7,
                   ("excel", "xlsx"): 51, ("excel", "csv"): 6, ("excel", "htm"): 44,
                   ("powerpoint", "pptx"): 24, ("powerpoint", "pdf"): 32}


def engineOfficeCom(sSource, sTo, sOut):
    """The last resort: Microsoft Office by COM, Windows only, and logged as such."""
    import win32com.client
    sFrom = typeOf(sSource)
    sApp = "word" if sFrom in ("doc", "docx", "rtf", "odt", "htm", "html", "txt") else ("excel" if sFrom in ("xls", "xlsx", "ods", "csv") else "powerpoint")
    iFormat = dOfficeFormat.get((sApp, sTo))
    if iFormat is None: raise RuntimeError("Office cannot write .%s from .%s here" % (sTo, sFrom))
    say("officecom: the last resort, for %s" % os.path.basename(sSource))
    # OFFICE WRITES ITS OWN NAME (9 October 2026): the engine hands every route a target ending in .part, renamed
    # when the route succeeds. Word saves under exactly that name, but PowerPoint adds the extension of the format
    # it saves, so sample.pdf.part came out as sample.pdf.part.pdf and the rename failed with "cannot find the file
    # specified" -- the kit's pptx > pdf test failed on every build. Office now saves into a folder of its own under
    # a name with the right extension, and the result is moved to the target.
    sOfficeDir = tempfile.mkdtemp(prefix="homerOffice-")
    sFinal = sOut
    sOut = os.path.join(sOfficeDir, "converted." + sTo)
    try:
        engineOfficeComSave(sApp, sSource, sOut, iFormat)
        if not os.path.isfile(sOut):
            lsMade = [s for s in os.listdir(sOfficeDir) if s.lower().startswith("converted")]
            if not lsMade: raise RuntimeError("Office reported success but wrote no file")
            sOut = os.path.join(sOfficeDir, lsMade[0])
        # WORD'S TEXT IN THE HOMER ENCODING (1.76.1): UTF-8 with a byte order mark, whatever Word chose to write.
        if sApp == "word" and sTo == "txt":
            sText = decodeText(open(sOut, "rb").read())
            open(sOut, "w", encoding="utf-8-sig", newline="").write(sText)
        os.replace(sOut, sFinal)
    finally:
        shutil.rmtree(sOfficeDir, ignore_errors=True)


def engineOfficeComSave(sApp, sSource, sOut, iFormat):
    """Opens sSource in the Office application sApp and saves it to sOut in format iFormat."""
    import win32com.client
    if sApp == "word":
        oApp = win32com.client.DispatchEx("Word.Application"); oApp.Visible = False
        try:
            oDoc = oApp.Documents.Open(os.path.abspath(sSource), ReadOnly=True)
            # A tagged PDF (1.91.0): Word's export with structure tags and heading bookmarks, as Conversion.cs.
            if iFormat == 17: oDoc.ExportAsFixedFormat(os.path.abspath(sOut), 17, OpenAfterExport=False, IncludeDocProps=True, CreateBookmarks=1, DocStructureTags=True)
            else: oDoc.SaveAs2(os.path.abspath(sOut), FileFormat=iFormat)
            oDoc.Close(False)
        finally: oApp.Quit()
    elif sApp == "excel":
        oApp = win32com.client.DispatchEx("Excel.Application"); oApp.Visible = False; oApp.DisplayAlerts = False
        try:
            oBook = oApp.Workbooks.Open(os.path.abspath(sSource), ReadOnly=True); oBook.SaveAs(os.path.abspath(sOut), FileFormat=iFormat); oBook.Close(False)
        finally: oApp.Quit()
    else:
        oApp = win32com.client.DispatchEx("PowerPoint.Application")
        try:
            oShow = oApp.Presentations.Open(os.path.abspath(sSource), ReadOnly=True, WithWindow=False); oShow.SaveAs(os.path.abspath(sOut), iFormat); oShow.Close()
        finally: oApp.Quit()


def engineMarkdown(sSource, sTo, sOut):
    """The kit's own writer of Markdown as an accessible web page (1.82.1), as Conversion.cs's markdown
    engine does, line for line: a second way after Pandoc for md2htm and pdf2htm, so a computer without
    Pandoc still gets a page. Headings, paragraphs, bullet and numbered lists, pipe tables, quotes,
    fenced code, rules; inline links, images with their alt text, bold, italic and code; lang and title
    from front matter, else the first heading, else the file name; the body inside main."""
    if sTo not in ("htm", "html"): raise ValueError("the markdown engine writes web pages only")
    sText = decodeText(open(sSource, "rb").read()).replace("\r\n", "\n").replace("\r", "\n")
    lsLines = sText.split("\n")
    sTitle, sLang, iAt = "", "en", 0
    if lsLines and lsLines[0].strip() == "---":
        iAt = 1
        while iAt < len(lsLines) and lsLines[iAt].strip() != "---":
            oMeta = re.match(r'^\s*(title|lang)\s*:\s*"?(.*?)"?\s*$', lsLines[iAt], re.I)
            if oMeta:
                if oMeta.group(1).lower() == "title": sTitle = oMeta.group(2)
                else: sLang = oMeta.group(2)
            iAt += 1
        iAt += 1
    lsBody, lsPara, dList = [], [], {"kind": ""}
    def closeList():
        if dList["kind"]: lsBody.append("</%s>" % dList["kind"]); dList["kind"] = ""
    def flush():
        if lsPara: lsBody.append("<p>" + markdownInline(" ".join(lsPara)) + "</p>"); del lsPara[:]
    i = iAt
    while i < len(lsLines):
        sLine = lsLines[i]; sTrim = sLine.strip()
        if sTrim.startswith("```"):
            flush(); closeList(); lsCode = []; i += 1
            while i < len(lsLines) and not lsLines[i].strip().startswith("```"): lsCode.append(htmlEscape(lsLines[i])); i += 1
            lsBody.append("<pre><code>" + "\r\n".join(lsCode) + "\r\n</code></pre>"); i += 1; continue
        if sTrim == "": flush(); closeList(); i += 1; continue
        oHead = re.match(r"^(#{1,6})\s+(.*?)\s*#*$", sTrim)
        if oHead:
            flush(); closeList(); iLevel = len(oHead.group(1))
            if not sTitle and iLevel == 1: sTitle = re.sub(r"[*_`]", "", oHead.group(2))
            lsBody.append("<h%d>%s</h%d>" % (iLevel, markdownInline(oHead.group(2)), iLevel)); i += 1; continue
        if re.match(r"^(\*\s*\*\s*\*|-\s*-\s*-|_\s*_\s*_)[\s*_-]*$", sTrim): flush(); closeList(); lsBody.append("<hr>"); i += 1; continue
        if sTrim.startswith("|") and i + 1 < len(lsLines) and re.match(r"^\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?$", lsLines[i + 1].strip()):
            flush(); closeList()
            lsBody.append("<table>\r\n<thead><tr>" + "".join('<th scope="col">%s</th>' % markdownInline(c) for c in markdownCells(sTrim)) + "</tr></thead>\r\n<tbody>")
            i += 2
            while i < len(lsLines) and lsLines[i].strip().startswith("|"):
                lsBody.append("<tr>" + "".join("<td>%s</td>" % markdownInline(c) for c in markdownCells(lsLines[i].strip())) + "</tr>"); i += 1
            lsBody.append("</tbody>\r\n</table>"); continue
        oBullet = re.match(r"^\s*[-*+]\s+(.*)$", sLine); oNumber = re.match(r"^\s*\d+[.)]\s+(.*)$", sLine)
        if oBullet or oNumber:
            flush(); sKind = "ul" if oBullet else "ol"
            if dList["kind"] != sKind: closeList(); lsBody.append("<%s>" % sKind); dList["kind"] = sKind
            lsBody.append("<li>" + markdownInline((oBullet or oNumber).group(1)) + "</li>"); i += 1; continue
        if sTrim.startswith(">"): flush(); closeList(); lsBody.append("<blockquote><p>" + markdownInline(sTrim.lstrip(">").strip()) + "</p></blockquote>"); i += 1; continue
        closeList(); lsPara.append(sTrim); i += 1
    flush(); closeList()
    if not sTitle: sTitle = os.path.splitext(os.path.basename(sSource))[0]
    sPage = ('<!DOCTYPE html>\r\n<html lang="%s">\r\n<head>\r\n<meta charset="utf-8">\r\n'
             '<meta name="viewport" content="width=device-width, initial-scale=1">\r\n<title>%s</title>\r\n</head>\r\n<body>\r\n<main>\r\n'
             % (htmlEscape(sLang), htmlEscape(sTitle))) + "".join(s + "\r\n" for s in lsBody) + "</main>\r\n</body>\r\n</html>\r\n"
    open(sOut, "w", encoding="utf-8-sig", newline="").write(sPage)


def markdownCells(sRow):
    s = sRow.strip()
    if s.startswith("|"): s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"): s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def markdownInline(sText):
    """Code spans and escaped characters set aside first, so neither becomes emphasis; then images,
    links, bold and italic -- the order Conversion.cs uses."""
    lsCode, lsEscaped = [], []
    def keepCode(m): lsCode.append(m.group(1)); return "\x01%d\x02" % (len(lsCode) - 1)
    def keepEscaped(m): lsEscaped.append(m.group(1)); return "\x03%d\x04" % (len(lsEscaped) - 1)
    s = re.sub(r"`([^`]+)`", keepCode, sText)
    s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>])", keepEscaped, s)
    s = htmlEscape(s)
    s = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;[^&]*&quot;)?\)', r'<img src="\2" alt="\1">', s)
    s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)(?:\s+&quot;[^&]*&quot;)?\)', r'<a href="\2">\1</a>', s)
    s = re.sub(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", r"<strong>\2</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])", r"<em>\1</em>", s)
    s = re.sub("\x03(\\d+)\x04", lambda m: htmlEscape(lsEscaped[int(m.group(1))]), s)
    s = re.sub("\x01(\\d+)\x02", lambda m: "<code>" + htmlEscape(lsCode[int(m.group(1))]) + "</code>", s)
    return s


def htmlEscape(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ---------- engine: table, as Table.cs does it (1.86.0) ----------
#
# PYTHON CONVERTS TABLES AS C# DOES: the same five forms -- comma separated, tab separated,
# a Homer inix file, a Markdown table and an Excel workbook -- read and written to the same
# layouts as Table.cs, so a table converts alike in every Homer app, whatever its language.
#   inix: one section a row, named Record1, Record2 and so on, padded to the width of the
#     count; a row's empty values are left out; the Global section is not a row.
#   csv and tsv: a value beginning =, @, a tab or a return, or + or - when not a number, gets a
#     leading apostrophe, so no spreadsheet takes it for a formula; quoted only when it must be.
#   xlsx: the first sheet read; written as a minimal workbook, every value an inline string,
#     so leading zeros stay, within Excel's limits of rows, columns and cell length.

def tableRead(sSource):
    """[fields], [[values]] of the first table in a file of one of the five forms."""
    sType = typeOf(sSource)
    if sType in ("csv", "tsv"):
        import csv, io
        sText = decodeText(open(sSource, "rb").read()).replace("\r\n", "\n").replace("\r", "\n")
        llAll = [r for r in csv.reader(io.StringIO(sText), delimiter="," if sType == "csv" else "\t")]
        llAll = [r for r in llAll if r]
        return (llAll[0], llAll[1:]) if llAll else ([], [])
    if sType == "inix":
        import inix
        lsFields, ldRows = [], []
        for oSection in inix.read(sSource):
            if oSection.sName.lower() == "global": continue
            dRow = oSection.asDictionary()
            for sKey in dRow:
                if sKey.lower() not in [s.lower() for s in lsFields]: lsFields.append(sKey)
            ldRows.append({k.lower(): v for k, v in dRow.items()})
        return lsFields, [[d.get(f.lower(), "") for f in lsFields] for d in ldRows]
    if sType == "md":
        llCells = []
        for sRaw in decodeText(open(sSource, "rb").read()).replace("\r\n", "\n").split("\n"):
            sLine = sRaw.strip()
            if "|" not in sLine:
                if llCells: break
                continue
            if re.match(r"^\|?[\s:\-|]+\|?$", sLine): continue
            # An escaped pipe stays in its cell (1.94.1, from an audit by another AI), as Table.cs reads it.
            llCells.append(markdownCells(sLine))
        if not llCells: raise ValueError("no table was found in this Markdown file")
        return llCells[0], llCells[1:]
    if sType == "xlsx":
        import zipfile
        with zipfile.ZipFile(sSource) as oZip:
            lsShared = []
            if "xl/sharedStrings.xml" in oZip.namelist():
                for oItem in ET.fromstring(oZip.read("xl/sharedStrings.xml")).iter(sS + "si"):
                    lsShared.append("".join(o.text or "" for o in oItem.iter(sS + "t")))
            lSheets = xlsxSheets(oZip)
            if not lSheets: raise ValueError("no worksheet was found in this workbook")
            llRows = xlsxRows(oZip, lSheets[0][1], lsShared)   # the workbook's first sheet
        llRows = [r for r in llRows if any(c != "" for c in r)]
        return (llRows[0], llRows[1:]) if llRows else ([], [])
    raise ValueError("the table engine reads csv, tsv, inix, md and xlsx, not " + sType)


def xlsxIndex(sReference):
    """The zero-based column of a cell reference such as C7; -1 when there is none."""
    iColumn = 0
    for sChar in sReference:
        if not sChar.isalpha(): break
        iColumn = iColumn * 26 + (ord(sChar.upper()) - 64)
    return iColumn - 1


def xlsxColumn(iColumn):
    sColumn = ""
    iColumn += 1
    while iColumn > 0:
        iColumn, iRest = divmod(iColumn - 1, 26)
        sColumn = chr(65 + iRest) + sColumn
    return sColumn


def separatedValue(sValue, sSeparator):
    if sValue:
        try:
            float(sValue); bNumber = True
        except ValueError:
            bNumber = False
        if sValue[0] in "=@\t\r" or (sValue[0] in "+-" and not bNumber): sValue = "'" + sValue
    if sSeparator in sValue or '"' in sValue or "\n" in sValue or "\r" in sValue:
        sValue = '"' + sValue.replace('"', '""') + '"'
    return sValue


def tableWrite(sOut, sTo, lsFields, llRows):
    llRows = [(list(r) + [""] * len(lsFields))[:len(lsFields)] for r in llRows]
    if sTo in ("csv", "tsv"):
        sSep = "," if sTo == "csv" else "\t"
        sText = "".join(sSep.join(separatedValue(v, sSep) for v in r) + "\r\n" for r in [lsFields] + llRows)
        open(sOut, "w", encoding="utf-8-sig", newline="").write(sText)
    elif sTo in ("md", "txt"):
        def mdRow(lsValues): return "|" + "".join(" " + (v or "").replace("|", "\\|").replace("\r\n", " ").replace("\n", " ").replace("\r", " ") + " |" for v in lsValues) + "\r\n"
        open(sOut, "w", encoding="utf-8-sig", newline="").write(mdRow(lsFields) + mdRow(["---"] * len(lsFields)) + "".join(mdRow(r) for r in llRows))
    elif sTo == "inix":
        import inix
        iWidth = len(str(len(llRows))) if llRows else 1
        lSections = []
        for i, lsRow in enumerate(llRows):
            oSection = inix.Section("Record" + str(i + 1).zfill(iWidth))
            for sField, sValue in zip(lsFields, lsRow):
                if sValue != "": oSection.set(sField, sValue)
            if i < len(llRows) - 1: oSection.lPairs.append(inix.Pair(sRaw=""))
            lSections.append(oSection)
        inix.write(sOut, lSections)
    elif sTo == "xlsx":
        if len(llRows) + 1 > 1048576 or len(lsFields) > 16384: raise ValueError("the table is larger than Excel allows")
        import zipfile
        from xml.sax.saxutils import escape
        lsXml = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                 '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
        for iRow, lsRow in enumerate([lsFields] + llRows, 1):
            lsXml.append('<row r="%d">' % iRow)
            for iCol, sValue in enumerate(lsRow):
                if sValue == "": continue
                if len(sValue) > 32767: raise ValueError("a value is longer than an Excel cell holds")
                lsXml.append('<c r="%s%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (xlsxColumn(iCol), iRow, escape(sValue)))
            lsXml.append("</row>")
        lsXml.append("</sheetData></worksheet>")
        with zipfile.ZipFile(sOut, "w", zipfile.ZIP_DEFLATED) as oZip:
            oZip.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
            oZip.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            oZip.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>')
            oZip.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
            oZip.writestr("xl/worksheets/sheet1.xml", "".join(lsXml))
    elif sTo in ("docx", "epub", "htm", "html", "odt", "rtf"):
        # As Table.cs does (its aViaPandoc): the table as Markdown, then Pandoc to the document.
        sMd = sOut + ".table.md"
        try:
            tableWrite(sMd, "md", lsFields, llRows)
            enginePandoc(sMd, sTo, sOut)
        finally:
            try: os.remove(sMd)
            except OSError: pass
    else:
        raise ValueError("the table engine writes csv, tsv, inix, md, txt, xlsx, and through Pandoc docx, epub, htm, odt and rtf; not " + sTo)


# ---------- a Markdown file as a workbook (1.453.0, 12 December 2026) ----------
#
# The twin of Table.markdownWorkbook in exec\CSharp\Table.cs, rule for rule: each pipe table
# becomes a worksheet named by the heading above it; a plain number (42, -3.5, 0.25, not 02134
# or 1,234) is written as a number; a cell starting with = is a formula only when the front
# matter says formulas: yes, so a Markdown file made from someone else's PDF or page on the way
# to a workbook keeps such a cell as text; front matter, fenced code and tables inside fences
# are skipped; the header row is always text. Why: EdSharp's Workbook template, and Jamal's wish
# to promote EdSharp's Office output -- a workbook whose numbers are text is not worth promoting.

reWorkbookNumber = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+)?$")


def isSeparatorRow(sLine):
    s = (sLine or "").strip()
    return "-" in s and "|" in s and bool(re.match(r"^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$", s))


def sheetName(sHeading, iSheet, setUsed):
    s = re.sub(r"[*_`]", "", sHeading or "")
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"[\[\]:*?/\\]", " ", s)
    s = re.sub(r"\s+", " ", s).strip().strip("'")
    if len(s) > 31: s = s[:31].strip()
    if not s: s = "Sheet%d" % iSheet
    sName, iCopy = s, 2
    while sName.lower() in setUsed:
        sSuffix = " %d" % iCopy
        sName = (s[:31 - len(sSuffix)].strip() if len(s) + len(sSuffix) > 31 else s) + sSuffix
        iCopy += 1
    setUsed.add(sName.lower())
    return sName


def markdownSheets(sText):
    """([(sheet name, rows)], formulas allowed) for a Markdown text, as Table.markdownSheets reads it."""
    lsLines = (sText or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    bFormulas, i = False, 0
    while i < len(lsLines) and not lsLines[i].strip(): i += 1
    if i < len(lsLines) and lsLines[i].strip() == "---":
        i += 1
        while i < len(lsLines):
            sMeta = lsLines[i].strip()
            if sMeta in ("---", "..."): i += 1; break
            if re.match(r"""^formulas\s*:\s*['"]?(yes|true|on)['"]?\s*$""", sMeta, re.I): bFormulas = True
            i += 1
    lSheets, sHeading, tFence, setUsed = [], "", None, set()
    while i < len(lsLines):
        sLine = lsLines[i]
        if tFence:
            if fenceCloses(sLine, tFence[0], tFence[1]): tFence = None
            i += 1; continue
        tOpen = fenceOpens(sLine)
        if tOpen: tFence = tOpen; i += 1; continue
        oHeading = re.match(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$", sLine)
        if oHeading: sHeading = oHeading.group(1); i += 1; continue
        if "|" not in sLine or i + 1 >= len(lsLines) or not isSeparatorRow(lsLines[i + 1]): i += 1; continue
        llRows = [markdownCells(sLine)]
        i += 2
        while i < len(lsLines) and lsLines[i].strip() and "|" in lsLines[i]:
            llRows.append(markdownCells(lsLines[i])); i += 1
        lSheets.append((sheetName(sHeading, len(lSheets) + 1, setUsed), llRows))
    return lSheets, bFormulas


def markdownWorkbook(sSource, sOut):
    import zipfile
    from xml.sax.saxutils import escape
    lSheets, bFormulas = markdownSheets(decodeText(open(sSource, "rb").read()))
    if not lSheets: raise ValueError("no table was found in " + os.path.basename(sSource))
    sNs = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    sRelNs = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    def attr(s): return escape(s, {'"': "&quot;", "'": "&apos;"})
    with zipfile.ZipFile(sOut, "w", zipfile.ZIP_DEFLATED) as oZip:
        oZip.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                      + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i for i in range(1, len(lSheets) + 1)) + "</Types>")
        oZip.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/></Relationships>' % sRelNs)
        oZip.writestr("xl/workbook.xml", '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets>%s</workbook>' % (sNs, sRelNs,
                      "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (attr(sName), i, i) for i, (sName, llRows) in enumerate(lSheets, 1)),
                      '<calcPr fullCalcOnLoad="1"/>' if bFormulas else ""))
        oZip.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>'
                      % "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, sRelNs, i) for i in range(1, len(lSheets) + 1)))
        for iSheet, (sName, llRows) in enumerate(lSheets, 1):
            if len(llRows) > 1048576: raise ValueError("the table %s is larger than Excel allows" % sName)
            lsXml = ['<worksheet xmlns="%s"><sheetData>' % sNs]
            for iRow, lsRow in enumerate(llRows, 1):
                lsXml.append('<row r="%d">' % iRow)
                for iCol, sValue in enumerate(lsRow):
                    sValue = sValue or ""
                    if not sValue: continue
                    if len(sValue) > 32767: raise ValueError("a value is longer than an Excel cell holds")
                    sRef = "%s%d" % (xlsxColumn(iCol), iRow)
                    if iRow > 1 and reWorkbookNumber.match(sValue): lsXml.append('<c r="%s"><v>%s</v></c>' % (sRef, sValue))
                    elif iRow > 1 and bFormulas and len(sValue) > 1 and sValue[0] == "=": lsXml.append('<c r="%s"><f>%s</f></c>' % (sRef, attr(sValue[1:])))
                    else: lsXml.append('<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (sRef, attr(sValue)))
                lsXml.append("</row>")
            lsXml.append("</sheetData></worksheet>")
            oZip.writestr("xl/worksheets/sheet%d.xml" % iSheet, "".join(lsXml))


def engineTable(sSource, sTo, sOut):
    # A Markdown file to a workbook: every table its own sheet (1.453.0; markdownWorkbook says why).
    if typeOf(sSource) == "md" and sTo == "xlsx": return markdownWorkbook(sSource, sOut)
    lsFields, llRows = tableRead(sSource)
    if not lsFields: raise ValueError("no table was found in " + os.path.basename(sSource))
    tableWrite(sOut, sTo, lsFields, llRows)


# ---------- the Homer web page, as ConversionPage.cs makes it (1.87.1) ----------
#
# 2htm's page form, ported line for line from ConversionPage.cs, so a Python app's pages are
# the same as a C# app's: the base stylesheet, a head with title, language and Dublin Core,
# one H1, main labelled by it, headings moved under it, images inlined or removed. Engines
# page (htm to htm or txt) and json (json to htm or txt), and pageFinish, which convert runs
# on every page another engine made.

sPageCss = "html{font-size:100%}body{font-family:sans-serif;max-width:80ch;margin:1em auto;padding:0 1em;line-height:1.6;color:#000;text-align:left}p{margin:1em 0}h1,h2,h3,h4,h5,h6{line-height:1.3;margin-top:1.5em}a{color:#00529b;text-decoration:underline}a:hover,a:focus{text-decoration:underline;text-decoration-thickness:2px}*:focus{outline:3px solid #00529b;outline-offset:2px}.visually-hidden{position:absolute !important;clip:rect(1px,1px,1px,1px);width:1px;height:1px;overflow:hidden;white-space:nowrap}table{border-collapse:collapse;margin:1em 0}th,td{border:1px solid #595959;padding:.4em .6em;text-align:left;vertical-align:top}th{background:#e8e8e8}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}caption{caption-side:top;font-weight:bold;text-align:left;padding:.25em 0;font-size:1.05em}nav ol{list-style:decimal;padding-left:2em}figure{margin:1em 0}img{max-width:100%;height:auto}aside.slide-notes{border-left:4px solid #595959;padding-left:1em;margin:1em 0}.byline{font-style:italic;color:#333;margin:0 0 1em 0}p.subtitle{font-style:italic;color:#333;margin:0 0 1em 0}pre{background:#f4f4f4;border:1px solid #595959;padding:.5em;overflow-x:auto;font-family:monospace;white-space:pre-wrap;word-break:break-word}code{font-family:monospace;background:#f4f4f4;padding:0 .2em;border:1px solid #d0d0d0}pre code{background:transparent;border:0;padding:0}.json-value{font-family:monospace}.json-value.num{color:#004d00}.json-value.str::before{content:'\"'}.json-value.str::after{content:'\"'}.json-value.null,.json-value.bool{font-style:italic}dl.json-obj{margin-left:1.5em;border-left:2px solid #d0d0d0;padding-left:1em}ol.json-arr{margin-left:1.5em}"
bStripImages = False


def pageEscape(sIn):
    return (sIn or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def pageHtmlToText(sHtml):
    s = re.sub(r"<[^>]+>", "", sHtml)
    return s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " ")


def pageExtractMeta(sHtml):
    d = {}
    oTitle = re.search(r"<title[^>]*>(?P<t>.*?)</title>", sHtml, re.S | re.I)
    if oTitle and pageHtmlToText(oTitle.group("t")).strip(): d["title"] = pageHtmlToText(oTitle.group("t")).strip()
    oLang = re.search(r"""<html[^>]+lang\s*=\s*['"]?(?P<l>[A-Za-z\-]+)""", sHtml, re.I)
    if oLang: d["language"] = oLang.group("l")
    for oMeta in re.finditer(r"<meta\s+(?P<a>[^>]*)>", sHtml, re.I):
        def attr(sName):
            m = re.search(sName + r"""\s*=\s*(?:"(?P<v>[^"]*)"|'(?P<w>[^']*)'|(?P<x>[^\s>]+))""", oMeta.group("a"), re.I)
            return (m.group("v") or m.group("w") or m.group("x") or "") if m else ""
        sName, sContent = attr("name").lower(), attr("content")
        if not sName or not sContent.strip(): continue
        if sName in ("author", "description", "keywords"): d[sName] = sContent
        for sDc, sKey in (("dc.title", "title"), ("dc.creator", "author"), ("dc.subject", "subject"), ("dc.description", "description"), ("dc.language", "language")):
            if sName == sDc and sKey not in d: d[sKey] = sContent
    return d


def pageDate(sIso):
    return sIso[:sIso.index("T")] if sIso and sIso.find("T") > 0 else sIso


def pageHead(dMeta, sDocTitle=None):
    sLang = dMeta.get("language") or "en"
    sTitle = dMeta.get("title") or "Converted document"
    if dMeta.get("subtitle"): sTitle += ": " + dMeta["subtitle"]
    sDocTitle = sDocTitle or sTitle
    lsOut = ["<!DOCTYPE html>", '<html lang="%s">' % pageEscape(sLang), "<head>", '<meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">', '<meta name="generator" content="Homer">',
             "<title>%s</title>" % pageEscape(sTitle)]
    for sKey in ("author", "description", "keywords"):
        if dMeta.get(sKey, "").strip(): lsOut.append('<meta name="%s" content="%s">' % (sKey, pageEscape(dMeta[sKey])))
    for sDc, sKey in (("DC.title", "title"), ("DC.creator", "author"), ("DC.subject", "subject"), ("DC.description", "description"),
                      ("DC.date.created", "created"), ("DC.date.modified", "modified"), ("DC.language", "language")):
        if dMeta.get(sKey, "").strip(): lsOut.append('<meta name="%s" content="%s">' % (sDc, pageEscape(dMeta[sKey])))
    lsOut += ["<style>" + sPageCss + "</style>", "</head>", "<body>", '<h1 id="doc-title">%s</h1>' % pageEscape(sDocTitle)]
    bAuthor, bCreated = bool(dMeta.get("author", "").strip()), bool(dMeta.get("created", "").strip())
    if bAuthor or bCreated:
        sLine = '<p class="byline">'
        if bAuthor: sLine += "By " + pageEscape(dMeta["author"]) + (" \u2014 " if bCreated else "")
        if bCreated: sLine += '<time datetime="%s">%s</time>' % (pageEscape(dMeta["created"]), pageEscape(pageDate(dMeta["created"])))
        lsOut.append(sLine + "</p>")
    for sKey, sLabel in (("subject", "Subject"), ("description", "Description"), ("keywords", "Keywords")):
        if dMeta.get(sKey, "").strip(): lsOut.append("<p>%s: %s.</p>" % (pageEscape(sLabel), pageEscape(dMeta[sKey])))
    if dMeta.get("modified", "").strip():
        lsOut.append('<p>Last modified: <time datetime="%s">%s</time>.</p>' % (pageEscape(dMeta["modified"]), pageEscape(pageDate(dMeta["modified"]))))
    return "\r\n".join(lsOut) + "\r\n"


def pageShiftHeadings(sFragment, iTargetMin):
    lsLevels = [int(m.group(2)) for m in re.finditer(r"<(/?)h([1-6])([^>]*)>", sFragment, re.I)]
    if not lsLevels: return sFragment
    iShift = iTargetMin - min(lsLevels)
    def shift(m): return "<%sh%d%s>" % (m.group(1), min(6, max(iTargetMin, int(m.group(2)) + iShift)), m.group(3))
    return re.sub(r"<(/?)h([1-6])([^>]*)>", shift, sFragment, flags=re.I)


def pageImages(sFragment, sBaseDir):
    import base64, urllib.parse
    dMime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".bmp": "image/bmp", ".svg": "image/svg+xml", ".webp": "image/webp"}
    def one(m):
        sTag = m.group(0)
        if bStripImages: return ""
        oSrc = re.search(r"""\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)')""", sTag, re.I)
        if not oSrc: return ""
        sRel = oSrc.group(1) if oSrc.group(1) is not None else oSrc.group(2)
        if not sRel.strip(): return ""
        if sRel.lower().startswith("data:"): return sTag
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+\-.]*:", sRel): return ""
        sFull = os.path.join(sBaseDir, urllib.parse.unquote(sRel))
        sMime = dMime.get(os.path.splitext(sFull)[1].lower())
        if not os.path.isfile(sFull) or not sMime: return ""
        sData = "data:%s;base64,%s" % (sMime, base64.b64encode(open(sFull, "rb").read()).decode("ascii"))
        return sTag[:oSrc.start()] + 'src="%s"' % sData + sTag[oSrc.end():]
    return re.sub(r"<img\b[^>]*>", one, sFragment, flags=re.I)


def pageBody(sHtml):
    m = re.search(r"<body[^>]*>(?P<b>.*?)</body>", sHtml, re.S | re.I)
    sBody = m.group("b") if m else sHtml
    for sPattern in (r"<style.*?</style>", r"<script.*?</script>", r"<!--.*?-->"):
        sBody = re.sub(sPattern, "", sBody, flags=re.S | re.I)
    return sBody


def pageBlocksToText(sHtml):
    s = re.sub(r"<figure\b[^>]*>.*?</figure>", "", sHtml, flags=re.S | re.I)
    sBreak = "\ue000"
    s = re.sub(r"<br\s*/?>", sBreak, s, flags=re.I)
    s = re.sub(r"</(p|div|blockquote|pre|section|article|header|footer|nav|aside|figcaption)\s*>", sBreak * 2, s, flags=re.I)
    s = re.sub(r"</(li|dt|dd|tr)\s*>", sBreak, s, flags=re.I)
    s = re.sub(r"</(h[1-6])\s*>", sBreak * 2, s, flags=re.I)
    s = re.sub(r"<(h[1-6])\b[^>]*>", sBreak, s, flags=re.I)
    s = re.sub(r"<li\b[^>]*>", sBreak + "- ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&#39;", "'"), ("&nbsp;", " "),
                 ("&mdash;", "\u2014"), ("&ndash;", "\u2013"), ("&hellip;", "\u2026")):
        s = s.replace(a, b)
    s = re.sub(r"&#(\d+);", lambda m: chr(int(m.group(1))) if 0 < int(m.group(1)) <= 0x10FFFF else m.group(0), s)
    s = re.sub(r"[ \t\r\n\f\v]+", " ", s)
    s = re.sub(sBreak + "+", lambda m: "\n\n" if len(m.group(0)) >= 2 else "\n", s)
    lsOut, bSaw, iBlank = [], False, 0
    for sLine in s.split("\n"):
        t = sLine.strip()
        if not t:
            if bSaw: iBlank += 1
            continue
        if iBlank > 0: lsOut.append("")
        lsOut.append(t); bSaw = True; iBlank = 0
    return "\r\n".join(lsOut) + ("\r\n" if lsOut else "")


def pageHtml(sIn, sOut):
    sRaw = decodeText(open(sIn, "rb").read())
    dMeta = pageExtractMeta(sRaw)
    if not dMeta.get("title", "").strip(): dMeta["title"] = os.path.splitext(os.path.basename(sIn))[0]
    sBody = pageShiftHeadings(pageImages(pageBody(sRaw), os.path.dirname(sIn)), 2)
    open(sOut, "w", encoding="utf-8", newline="").write(pageHead(dMeta) + '<main aria-labelledby="doc-title">\r\n' + sBody + "\r\n</main>\r\n</body>\r\n</html>\r\n")


class JsonObject(list):
    """A JSON object's pairs, in order, told apart from an array."""


def pageJsonValue(v, lsOut):
    if v is None: lsOut.append('<span class="json-value null">null</span>')
    elif isinstance(v, bool): lsOut.append('<span class="json-value bool">%s</span>' % ("true" if v else "false"))
    elif isinstance(v, (int, float)): lsOut.append('<span class="json-value num">%s</span>' % pageEscape(repr(v)))
    elif isinstance(v, str): lsOut.append('<span class="json-value str">%s</span>' % pageEscape(v))
    elif isinstance(v, list) and not isinstance(v, JsonObject):
        if not v: lsOut.append('<span class="json-value">[] <em>(empty array)</em></span>'); return
        lsOut.append('<ol class="json-arr">')
        for x in v: lsOut.append("<li>"); pageJsonValue(x, lsOut); lsOut.append("</li>")
        lsOut.append("</ol>")
    else:
        if not v: lsOut.append('<span class="json-value">{} <em>(empty object)</em></span>'); return
        lsOut.append('<dl class="json-obj">')
        for k, x in v: lsOut.append("<dt>%s:</dt>" % pageEscape(k)); lsOut.append("<dd>"); pageJsonValue(x, lsOut); lsOut.append("</dd>")
        lsOut.append("</dl>")


def engineJson(sSource, sTo, sOut):
    import json
    if sTo == "txt": shutil.copyfile(sSource, sOut); return
    sJson = decodeText(open(sSource, "rb").read())
    dMeta = {"title": os.path.splitext(os.path.basename(sSource))[0]}
    lsOut = []
    try:
        pageJsonValue(json.loads(sJson, object_pairs_hook=JsonObject), lsOut)
        sMain = "\r\n".join(lsOut)
    except ValueError as oError:
        sMain = "<h2>Parse error</h2>\r\n<p>%s</p>\r\n<h2>Raw content</h2>\r\n<pre>%s</pre>" % (pageEscape(str(oError)), pageEscape(sJson))
    open(sOut, "w", encoding="utf-8", newline="").write(pageHead(dMeta) + '<main aria-labelledby="doc-title">\r\n' + sMain + "\r\n</main>\r\n</body>\r\n</html>\r\n")


def enginePage(sSource, sTo, sOut):
    if sTo == "txt": open(sOut, "w", encoding="utf-8-sig", newline="").write(pageBlocksToText(pageBody(decodeText(open(sSource, "rb").read()))))
    else: pageHtml(sSource, sOut)


def pageFinish(sPath):
    """A page another engine made, put in the Homer form in place; the body's first H1 becomes its title first."""
    sWork = sPath + ".homerpage.htm"
    try:
        sHtml = decodeText(open(sPath, "rb").read())
        oH1 = re.search(r"<h1\b[^>]*>(?P<t>.*?)</h1>", sHtml, re.S | re.I)
        if oH1:
            sTitle = re.sub(r"<[^>]+>", "", oH1.group("t")).strip()
            if sTitle:
                import html as htmlLib
                sHtml = sHtml[:oH1.start()] + sHtml[oH1.end():]
                sTag = "<title>" + pageEscape(htmlLib.unescape(sTitle)) + "</title>"
                if re.search(r"<title[^>]*>.*?</title>", sHtml, re.S | re.I): sHtml = re.sub(r"<title[^>]*>.*?</title>", lambda m: sTag, sHtml, count=1, flags=re.S | re.I)
                else: sHtml = re.sub(r"<head[^>]*>", lambda m: m.group(0) + sTag, sHtml, count=1, flags=re.I)
        open(sWork, "w", encoding="utf-8", newline="").write(sHtml)
        pageHtml(sWork, sPath)
    finally:
        try: os.remove(sWork)
        except OSError: pass


# THE SQLITE ENGINE (1.90.0): the same script, word for word, as Conversion.cs's sSqliteScript; the kit's build
# fails if the two ever differ. A table to an SQLite database, or a database to Markdown.
sSqliteScript = r'''import csv, io, os, re, sqlite3, sys
sIn, sOut = sys.argv[1], sys.argv[2]
# A DATABASE IN DBDO'S FORM (kit 1.91.0, the homer-db skill): a plural lower-case table named for the
# file, <singular>_id, added and edited, the data fields, notes, tags, url, look, prime and marked in
# that order, the edited and maps triggers, a unique prime index, and DbDo's defs and maps (no views table, retired 4 November 2026).
lsTypes = ['BLOB', 'INTEGER', 'NUMERIC', 'REAL', 'TEXT', 'BLOBDOCX', 'BLOBEPUB', 'BLOBGIF', 'BLOBJPG', 'BLOBM4A', 'BLOBMP3', 'BLOBMP4', 'BLOBOGG', 'BLOBPDF', 'BLOBPNG', 'BLOBPPTX', 'BLOBWAV', 'BLOBWEBM', 'BLOBWEBP', 'BLOBXLSX', 'BLOBZIP', 'INTEGERBOOL', 'TEXTCSV', 'TEXTDATE', 'TEXTDATETIME', 'TEXTDBDO', 'TEXTEMAIL', 'TEXTHTML', 'TEXTICS', 'TEXTINIX', 'TEXTJSCRIPT', 'TEXTJSON', 'TEXTLINE', 'TEXTM3U', 'TEXTMARKDOWN', 'TEXTMEMO', 'TEXTPATH', 'TEXTPHONE', 'TEXTSQL', 'TEXTSRT', 'TEXTSVG', 'TEXTTIME', 'TEXTTSV', 'TEXTURL', 'TEXTVCAL', 'TEXTVCARD', 'TEXTVTT', 'TEXTXML']  # Homer.ColumnTypes, 5 November 2026
lsKinds = ['affiliated_with', 'located_at', 'member_of', 'part_of', 'related_to']
lsHousekeeping = ['added', 'edited', 'look', 'prime', 'marked']
dIrregular = {'people': 'person', 'children': 'child', 'criteria': 'criterion', 'men': 'man', 'women': 'woman', 'data': 'data'}
def decode(ab):
    for sCodec in ('utf-8-sig', 'cp1252'):
        try: return ab.decode(sCodec)
        except UnicodeDecodeError: pass
    return ab.decode('utf-8', 'replace')
def cell(v):
    return ('' if v is None else str(v)).replace('|', '\\|').replace('\r', ' ').replace('\n', ' ')
def snake(s):
    s = re.sub(r'[^0-9a-z]+', '_', re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', s.strip()).lower()).strip('_')
    return ('f_' + s) if s[:1].isdigit() else s
def plural(s):
    if s in dIrregular or s.endswith('s') and not s.endswith('ss'): return s
    if s.endswith('y') and s[-2:-1] not in ('a', 'e', 'i', 'o', 'u'): return s[:-1] + 'ies'
    if s.endswith(('x', 'ch', 'sh', 'ss', 'z')): return s + 'es'
    return s + 's'
def singular(s):
    if s in dIrregular: return dIrregular[s]
    if s.endswith('ies'): return s[:-3] + 'y'
    if s.endswith(('ches', 'shes', 'xes', 'sses', 'zes')): return s[:-2]
    if s.endswith('s') and not s.endswith('ss'): return s[:-1]
    return s
def q(s):
    return '"' + s.replace('"', '""') + '"'
def joined(lsFields, sJoin, bSkipBlank):
    if not bSkipBlank: return " || '|' || ".join("coalesce(CAST(%s AS TEXT),'')" % q(s) for s in lsFields)
    return "rtrim(" + " || ".join("iif(%s IS NOT NULL AND length(CAST(%s AS TEXT))>0, CAST(%s AS TEXT) || ' | ', '')" % (q(s), q(s), q(s)) for s in lsFields) + ", ' | ')"
def kind(lsValues):
    lsFilled = [v for v in lsValues if v.strip()]
    if any('\n' in v for v in lsFilled): return 'TEXTMEMO'
    if lsFilled and all(re.match(r'^-?\d{1,15}$', v.strip()) for v in lsFilled): return 'INTEGER'
    if lsFilled and all(re.match(r'^-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$', v.strip()) for v in lsFilled): return 'REAL'
    return 'TEXTLINE'
def standardTable(oDb, sTable, lsData, dTypes, lsLook, bMaps):
    sId = singular(sTable) + '_id'
    lsColumns = [q(sId) + ' INTEGER PRIMARY KEY AUTOINCREMENT', 'added TEXTDATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP', 'edited TEXTDATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP']
    lsColumns += [q(s) + ' ' + dTypes.get(s, 'TEXTLINE') for s in lsData]
    # notes, tags, url (24 November 2026): the standard order after the data fields. The prime leaves out id columns,
    # which differ for every record or between databases, when any other field is left.
    lsColumns += ['notes TEXTMARKDOWN', 'tags TEXTMEMO', 'url TEXTURL']
    lsPrime = [s for s in lsData if not (s.lower() == 'id' or s.lower().endswith('_id'))] or lsData
    lsColumns += ['look TEXT GENERATED ALWAYS AS (%s) STORED' % joined(lsLook, ' | ', True), 'prime TEXT GENERATED ALWAYS AS (%s) STORED' % joined(lsPrime, '|', False), 'marked INTEGERBOOL NOT NULL DEFAULT 0']
    oDb.execute('CREATE TABLE %s (%s)' % (q(sTable), ', '.join(lsColumns)))
    lsWatched = lsData + ['notes', 'tags']
    oDb.execute('CREATE TRIGGER %s AFTER UPDATE OF %s ON %s FOR EACH ROW WHEN %s BEGIN UPDATE %s SET edited = CURRENT_TIMESTAMP WHERE %s = NEW.%s; END'
        % (q('trg_' + sTable + '_edited'), ', '.join(q(s) for s in lsWatched), q(sTable), ' OR '.join('OLD.%s IS NOT NEW.%s' % (q(s), q(s)) for s in lsWatched), q(sTable), q(sId), q(sId)))
    oDb.execute('CREATE UNIQUE INDEX %s ON %s (prime)' % (q('idx_' + sTable + '_prime'), q(sTable)))
    if bMaps:
        oDb.execute("CREATE TRIGGER %s AFTER UPDATE ON %s FOR EACH ROW WHEN OLD.prime IS NOT NEW.prime BEGIN UPDATE maps SET prime1 = NEW.prime WHERE tbl1 = '%s' AND prime1 = OLD.prime; UPDATE maps SET prime2 = NEW.prime WHERE tbl2 = '%s' AND prime2 = OLD.prime; END"
            % (q('trg_' + sTable + '_maps'), q(sTable), sTable, sTable))
        oDb.execute("CREATE TRIGGER %s AFTER DELETE ON %s FOR EACH ROW BEGIN DELETE FROM maps WHERE (tbl1 = '%s' AND prime1 = OLD.prime) OR (tbl2 = '%s' AND prime2 = OLD.prime); END"
            % (q('trg_' + sTable + '_maps_delete'), q(sTable), sTable, sTable))
if open(sIn, 'rb').read(16) != b'SQLite format 3\x00':
    llAll = [r for r in csv.reader(io.StringIO(decode(open(sIn, 'rb').read())))]
    llAll = [r for r in llAll if any(v.strip() for v in r)]
    if not llAll: raise SystemExit('the table is empty')
    sTable = plural(snake(os.path.basename(sOut).split('.')[0]) or 'record')
    if sTable in ('defs', 'maps'): sTable = 'user_' + sTable
    lsReserved = lsHousekeeping + [singular(sTable) + '_id']
    lsFields = []
    for i, sField in enumerate(llAll[0]):
        sField = snake(sField) or 'column_%d' % (i + 1)
        if sField in lsReserved: sField += '_value'
        while sField in lsFields: sField += '_'
        lsFields.append(sField)
    iWidth = len(lsFields)
    llRows = [(list(r) + [''] * iWidth)[:iWidth] for r in llAll[1:]]
    lsData = [s for s in lsFields if s not in ('url', 'notes', 'tags')]
    if not lsData: raise SystemExit('the table has no field but url, notes and tags')
    dTypes = {s: kind([r[i] for r in llRows]) for i, s in enumerate(lsFields)}
    if os.path.exists(sOut): os.remove(sOut)
    oDb = sqlite3.connect(sOut)
    oDb.execute('CREATE TABLE defs (def_id INTEGER PRIMARY KEY AUTOINCREMENT, added TEXTDATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, edited TEXTDATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, '
        'tbl TEXTLINE, fld TEXTLINE, val TEXTLINE, ordinal INTEGER, descrip TEXTMEMO, pattern TEXTLINE, src TEXTLINE, notes TEXTMARKDOWN, tags TEXTMEMO, url TEXTURL, '
        "look TEXT GENERATED ALWAYS AS (rtrim(iif(tbl IS NOT NULL AND length(tbl)>0, tbl || ' | ', '') || iif(fld IS NOT NULL AND length(fld)>0, fld || ' | ', '') || iif(val IS NOT NULL AND length(val)>0, val || ' | ', ''), ' | ')) STORED, "
        "prime TEXT GENERATED ALWAYS AS (coalesce(src,'') || '|' || coalesce(tbl,'') || '|' || coalesce(fld,'') || '|' || coalesce(val,'')) STORED, marked INTEGERBOOL NOT NULL DEFAULT 0)")
    oDb.execute('CREATE UNIQUE INDEX idx_defs_prime ON defs (prime)')
    oDb.execute('CREATE TABLE maps (map_id INTEGER PRIMARY KEY AUTOINCREMENT, added TEXTDATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, edited TEXTDATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, '
        'tbl1 TEXTLINE, prime1 TEXTLINE, kind TEXTLINE, tbl2 TEXTLINE, prime2 TEXTLINE, notes TEXTMARKDOWN, tags TEXTMEMO, '
        "look TEXT GENERATED ALWAYS AS (coalesce(tbl1,'') || ' ' || coalesce(prime1,'') || ' | ' || coalesce(kind,'') || ' | ' || coalesce(tbl2,'') || ' ' || coalesce(prime2,'')) STORED, "
        "prime TEXT GENERATED ALWAYS AS (coalesce(tbl1,'') || '|' || coalesce(prime1,'') || '|' || coalesce(kind,'') || '|' || coalesce(tbl2,'') || '|' || coalesce(prime2,'')) STORED, marked INTEGERBOOL NOT NULL DEFAULT 0)")
    oDb.execute('CREATE UNIQUE INDEX idx_maps_prime ON maps (prime)')
    oDb.execute('CREATE INDEX idx_maps_1 ON maps (tbl1, prime1)')
    oDb.execute('CREATE INDEX idx_maps_2 ON maps (tbl2, prime2)')
    for sOwn, sOwnId, lsOwn in (('defs', 'def_id', ['tbl', 'fld', 'val', 'ordinal', 'descrip', 'pattern', 'src', 'notes', 'tags', 'url']), ('maps', 'map_id', ['tbl1', 'prime1', 'kind', 'tbl2', 'prime2', 'notes', 'tags'])):
        oDb.execute('CREATE TRIGGER %s AFTER UPDATE OF %s ON %s FOR EACH ROW WHEN %s BEGIN UPDATE %s SET edited = CURRENT_TIMESTAMP WHERE %s = NEW.%s; END'
            % (q('trg_' + sOwn + '_edited'), ', '.join(lsOwn), sOwn, ' OR '.join('OLD.%s IS NOT NEW.%s' % (s, s) for s in lsOwn), sOwn, sOwnId, sOwnId))
    lsSeeds = [('DbDo', '*', 'type', s) for s in lsTypes] + [('DbDo', 'maps', 'kind', s) for s in lsKinds]
    for sTbl, sFld in sorted(set((t, f) for _, t, f, _ in lsSeeds)):
        lsVals = sorted(v for _, t, f, v in lsSeeds if t == sTbl and f == sFld)
        oDb.executemany('INSERT INTO defs (src, tbl, fld, val, ordinal) VALUES (?, ?, ?, ?, ?)', [('DbDo', sTbl, sFld, v, i + 1) for i, v in enumerate(lsVals)])
    standardTable(oDb, sTable, lsData, dTypes, lsData[:3], True)
    iSkipped = 0
    for r in llRows:
        dRow = dict(zip(lsFields, r))
        lsCols = lsData + [s for s in ('url', 'notes', 'tags') if s in lsFields]
        lsVals = [None if not dRow[s].strip() else (int(dRow[s]) if dTypes[s] == 'INTEGER' else float(dRow[s]) if dTypes[s] == 'REAL' else dRow[s]) for s in lsCols]
        oCur = oDb.execute('INSERT OR IGNORE INTO %s (%s) VALUES (%s)' % (q(sTable), ', '.join(q(s) for s in lsCols), ', '.join('?' * len(lsCols))), lsVals)
        if oCur.rowcount == 0: iSkipped += 1
    oDb.commit()
    oDb.close()
    print('%s: %d %s in table %s%s' % (os.path.basename(sOut), len(llRows) - iSkipped, 'record' if len(llRows) - iSkipped == 1 else 'records', sTable,
        '; %d duplicate %s left out' % (iSkipped, 'row' if iSkipped == 1 else 'rows') if iSkipped else ''))
else:
    oDb = sqlite3.connect('file:' + os.path.abspath(sIn).replace('\\', '/') + '?mode=ro', uri=True)
    lsOut = ['# ' + os.path.splitext(os.path.basename(sIn))[0], '']
    for (sTable,) in oDb.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name COLLATE NOCASE"):
        # DbDo's own tables are kept off every list, as DbDo keeps them.
        if sTable in ('defs', 'maps'): continue
        oCursor = oDb.execute('SELECT * FROM %s' % q(sTable))
        lsFields = [d[0] for d in oCursor.description]
        llRows = oCursor.fetchall()
        # A DbDo table gives its data: not its id, its times, look, prime or marked, nor url, notes or tags left empty.
        bDbDo = 'prime' in lsFields and 'look' in lsFields
        lsKeep = [i for i, s in enumerate(lsFields) if not bDbDo or (s not in lsHousekeeping and s != singular(sTable) + '_id'
            and not (s in ('url', 'notes', 'tags') and not any(r[i] not in (None, '') for r in llRows)))]
        lsOut += ['## ' + sTable, '', '| ' + ' | '.join(cell(lsFields[i]) for i in lsKeep) + ' |', '|' + ' --- |' * len(lsKeep)]
        lsOut += ['| ' + ' | '.join(cell(r[i]) for i in lsKeep) + ' |' for r in llRows]
        lsOut.append('')
    oDb.close()
    open(sOut, 'w', encoding='utf-8-sig', newline='\r\n').write('\n'.join(lsOut))
'''


# THE RECORDS ENGINE (1.93.0): the same script, word for word, as Conversion.cs's sRecordsScript; the kit's build fails if
# the two ever differ. Contact cards, calendars, playlists, feed lists and subtitles to and from a table.
sRecordsScript = r'''import csv, datetime, io, os, re, sys, uuid
import xml.etree.ElementTree as ET
sIn, sOut = sys.argv[1], sys.argv[2]
sOutType = os.path.splitext(sOut[:-5] if sOut.lower().endswith('.part') else sOut)[1].lstrip('.').lower()
sInType = os.path.splitext(sIn)[1].lstrip('.').lower()
dColumns = {'vcf': ['Name', 'Prefix', 'Given', 'Middle', 'Family', 'Organization', 'Title', 'Email', 'Phone', 'Mobile', 'Address', 'Web', 'Birthday', 'Note'],
            'ics': ['Summary', 'Start', 'End', 'Location', 'Description', 'Web', 'Organizer', 'Repeats', 'Id'],
            'playlist': ['Title', 'Location', 'Seconds'],
            'opml': ['Title', 'Feed', 'Site', 'Group'],
            'subtitles': ['Start', 'End', 'Text']}
dKind = {'vcf': 'vcf', 'ics': 'ics', 'vcs': 'ics', 'm3u': 'playlist', 'm3u8': 'playlist', 'pls': 'playlist', 'xspf': 'playlist',
         'wpl': 'playlist', 'asx': 'playlist', 'opml': 'opml', 'srt': 'subtitles', 'vtt': 'subtitles'}
dAliases = {'name': 'Name', 'full name': 'Name', 'fn': 'Name', 'display name': 'Name', 'first name': 'Given', 'given name': 'Given',
            'last name': 'Family', 'surname': 'Family', 'family name': 'Family', 'company': 'Organization', 'org': 'Organization',
            'job title': 'Title', 'e-mail': 'Email', 'email address': 'Email', 'telephone': 'Phone', 'phone number': 'Phone',
            'cell': 'Mobile', 'mobile phone': 'Mobile', 'url': 'Web', 'website': 'Web', 'link': 'Web', 'notes': 'Note',
            'subject': 'Summary', 'event': 'Summary', 'starts': 'Start', 'begin': 'Start', 'ends': 'End', 'finish': 'End',
            'where': 'Location', 'details': 'Description', 'rrule': 'Repeats', 'uid': 'Id', 'file': 'Location', 'path': 'Location',
            'duration': 'Seconds', 'length': 'Seconds', 'xmlurl': 'Feed', 'feed url': 'Feed', 'htmlurl': 'Site', 'category': 'Group',
            'from': 'Start', 'to': 'End', 'caption': 'Text', 'line': 'Text',
            # DbDo's field names, underscores read as spaces (1.354.0): ContactTrail's contacts and RadioTrail's stations.
            'middle name': 'Middle', 'enterprise': 'Organization', 'employer': 'Organization', 'job': 'Title',
            'business email': 'Email', 'personal email': 'Email', 'office phone': 'Phone', 'home phone': 'Phone',
            'wireless phone': 'Mobile', 'date of birth': 'Birthday', 'stream url': 'Location', 'honorific': 'Prefix'}
def base(s):
    return re.split(r'[\\/]', s.rstrip('/\\'))[-1] or s
def seconds(n):
    return str(int(n)) if float(n) == int(float(n)) else str(n)
def decode(ab):
    for sCodec in ('utf-8-sig', 'cp1252'):
        try: return ab.decode(sCodec)
        except UnicodeDecodeError: pass
    return ab.decode('utf-8', 'replace')
def unfold(sText):
    # vCard and iCalendar fold long lines: a line starting with a space or tab continues the one before.
    return re.sub(r'\r?\n[ \t]', '', sText.replace('\r\n', '\n'))
def unescape(s):
    return re.sub(r'\\([nN,;\\])', lambda m: '\n' if m.group(1) in 'nN' else m.group(1), s)
def escape(s):
    return s.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\r\n', '\n').replace('\n', '\\n')
def fold(sLine):
    lParts = []
    while len(sLine.encode('utf-8')) > 75:
        i = 75
        while len(sLine[:i].encode('utf-8')) > 75: i -= 1
        lParts.append(sLine[:i]); sLine = ' ' + sLine[i:]
    lParts.append(sLine)
    return '\r\n'.join(lParts)
def properties(sBlock):
    """[(name, params, value)] for each line of one BEGIN/END block."""
    lOut = []
    for sLine in sBlock.split('\n'):
        oLine = re.match(r'^([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)?)((?:;[^:]*)?):(.*)$', sLine)
        if not oLine: continue
        sName = oLine.group(1).split('.')[-1].upper()
        lOut.append((sName, oLine.group(2), oLine.group(3)))
    return lOut
def icsTime(sValue, sParams):
    """2026-10-24 19:00, with Z kept as UTC and a TZID named; a date alone stays a date."""
    o = re.match(r'^(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})?(Z)?)?$', sValue.strip())
    if not o: return sValue.strip()
    s = '%s-%s-%s' % o.group(1, 2, 3)
    if o.group(4): s += ' %s:%s' % (o.group(4), o.group(5)) + (' UTC' if o.group(7) else '')
    oZone = re.search(r'(?i)TZID=([^;:]+)', sParams)
    if oZone and o.group(4) and not o.group(7): s += ' ' + oZone.group(1)
    return s
def icsValue(sText, bEnd=False):
    """An iCalendar date or time from 2026-10-24 or 2026-10-24 19:00 [UTC]; the property's parameters with it."""
    o = re.match(r'^\s*(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2})(?::\d{2})?\s*(UTC|Z|[A-Za-z_]+(?:/[A-Za-z_+-]+)+)?)?\s*$', sText or '')
    if not o: return '', ''
    sDate = '%s%s%s' % o.group(1, 2, 3)
    if not o.group(4): return ';VALUE=DATE', sDate
    sTime = sDate + 'T%02d%s00' % (int(o.group(4)), o.group(5))
    if o.group(6) in ('UTC', 'Z'): return '', sTime + 'Z'
    return (';TZID=' + o.group(6) if o.group(6) else ''), sTime
def readRecords():
    sText = decode(open(sIn, 'rb').read())
    sKind = dKind[sInType]
    lRows = []
    if sKind == 'vcf':
        for sCard in re.findall(r'(?ims)^BEGIN:VCARD\s*$(.*?)^END:VCARD\s*$', unfold(sText)):
            d = {c: '' for c in dColumns['vcf']}
            lEmails, lPhones = [], []
            for sName, sParams, sValue in properties(sCard):
                sValue = unescape(sValue)
                if sName == 'FN': d['Name'] = sValue
                elif sName == 'N':
                    lN = (sValue.split(';') + [''] * 5)[:5]
                    d['Family'], d['Given'], d['Middle'], d['Prefix'] = lN[0], lN[1], lN[2], lN[3]
                elif sName == 'ORG': d['Organization'] = sValue.replace(';', ', ').strip(', ')
                elif sName == 'TITLE': d['Title'] = sValue
                elif sName == 'EMAIL': lEmails.append(sValue)
                elif sName == 'TEL':
                    if re.search(r'(?i)CELL|MOBILE', sParams) and not d['Mobile']: d['Mobile'] = sValue
                    else: lPhones.append(sValue)
                elif sName == 'ADR': d['Address'] = ', '.join(p for p in sValue.split(';') if p.strip())
                elif sName == 'URL': d['Web'] = sValue
                elif sName == 'BDAY': d['Birthday'] = icsTime(sValue.replace('-', ''), '') if re.match(r'^\d{4}-?\d{2}-?\d{2}$', sValue) else sValue
                elif sName == 'NOTE': d['Note'] = sValue
            d['Email'], d['Phone'] = '; '.join(lEmails), '; '.join(lPhones)
            if not d['Name']: d['Name'] = (d['Given'] + ' ' + d['Family']).strip() or d['Organization']
            lRows.append(d)
    elif sKind == 'ics':
        for sEvent in re.findall(r'(?ims)^BEGIN:VEVENT\s*$(.*?)^END:VEVENT\s*$', unfold(sText)):
            d = {c: '' for c in dColumns['ics']}
            for sName, sParams, sValue in properties(sEvent):
                if sName == 'SUMMARY': d['Summary'] = unescape(sValue)
                elif sName == 'DTSTART': d['Start'] = icsTime(sValue, sParams)
                elif sName == 'DTEND': d['End'] = icsTime(sValue, sParams)
                elif sName == 'LOCATION': d['Location'] = unescape(sValue)
                elif sName == 'DESCRIPTION': d['Description'] = unescape(sValue)
                elif sName == 'URL': d['Web'] = sValue
                elif sName == 'ORGANIZER': d['Organizer'] = re.sub(r'(?i)^mailto:', '', sValue)
                elif sName == 'RRULE': d['Repeats'] = sValue
                elif sName == 'UID': d['Id'] = sValue
            lRows.append(d)
    elif sKind == 'playlist':
        if sInType in ('m3u', 'm3u8'):
            # A .m3u8 is either a playlist or an HLS stream manifest, which share a first line (from QUILL's
            # playlist_formats.py): segment and stream tags mean a manifest, whose entries are seconds of one stream.
            if re.search(r'(?m)^#EXT-X-(?:TARGETDURATION|MEDIA-SEQUENCE|STREAM-INF|ENDLIST)', sText): raise SystemExit('this .m3u8 is a streaming manifest, not a playlist')
            sTitle, sSeconds = '', ''
            for sLine in sText.replace('\r\n', '\n').split('\n'):
                sLine = sLine.strip()
                oInf = re.match(r'^#EXTINF:\s*(-?[\d.]+)[^,]*,(.*)$', sLine)
                if oInf: sSeconds, sTitle = oInf.group(1), oInf.group(2).strip(); continue
                if not sLine or sLine.startswith('#'): continue
                lRows.append({'Title': sTitle or base(sLine), 'Location': sLine, 'Seconds': '' if sSeconds in ('', '-1') else sSeconds})
                sTitle, sSeconds = '', ''
        elif sInType == 'pls':
            dEntries = {}
            for oLine in re.finditer(r'(?im)^(File|Title|Length)(\d+)\s*=\s*(.*)$', sText):
                dEntries.setdefault(int(oLine.group(2)), {})[oLine.group(1).lower()] = oLine.group(3).strip()
            for i in sorted(dEntries):
                d = dEntries[i]
                if d.get('file'): lRows.append({'Title': d.get('title', '') or base(d['file']), 'Location': d['file'], 'Seconds': '' if d.get('length', '') in ('', '-1') else d['length']})
        else:
            oRoot = ET.fromstring(re.sub(r'(?is)<!DOCTYPE[^>]*>', '', sText).encode('utf-8'))
            def local(e): return e.tag.split('}')[-1].lower()
            for oItem in oRoot.iter():
                sTag = local(oItem)
                if sTag == 'track':
                    d = {local(c): (c.text or '').strip() for c in oItem}
                    if d.get('location'): lRows.append({'Title': d.get('title', '') or base(d['location']), 'Location': d['location'], 'Seconds': seconds(int(d['duration']) / 1000) if d.get('duration', '').isdigit() else ''})
                elif sTag == 'media' and oItem.get('src'): lRows.append({'Title': base(oItem.get('src')), 'Location': oItem.get('src'), 'Seconds': ''})
                elif sTag == 'entry':
                    sRef = next((c.get('href') or c.get('HREF') for c in oItem if local(c) == 'ref'), '')
                    sName = next(((c.text or '').strip() for c in oItem if local(c) == 'title'), '')
                    if sRef: lRows.append({'Title': sName or base(sRef), 'Location': sRef, 'Seconds': ''})
    elif sKind == 'opml':
        oRoot = ET.fromstring(re.sub(r'(?is)<!DOCTYPE[^>]*>', '', sText).encode('utf-8'))
        def walk(oNode, sGroup):
            for oChild in oNode:
                if oChild.tag.split('}')[-1].lower() != 'outline': continue
                sName = oChild.get('title') or oChild.get('text') or ''
                if oChild.get('xmlUrl'): lRows.append({'Title': sName, 'Feed': oChild.get('xmlUrl', ''), 'Site': oChild.get('htmlUrl', ''), 'Group': sGroup})
                walk(oChild, sName if not oChild.get('xmlUrl') else sGroup)
        oBody = next((e for e in oRoot if e.tag.split('}')[-1].lower() == 'body'), oRoot)
        walk(oBody, '')
    elif sKind == 'subtitles':
        sBody = re.sub(r'(?s)^\ufeff?WEBVTT[^\n]*\n', '', sText.replace('\r\n', '\n'))
        for sCue in re.split(r'\n\s*\n', sBody):
            oTimes = re.search(r'(\d{1,2}:)?(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{1,2}:)?(\d{2}):(\d{2})[,.](\d{3})', sCue)
            if not oTimes: continue
            def stamp(lGroups): return '%02d:%s:%s.%s' % (int((lGroups[0] or '0:')[:-1]), lGroups[1], lGroups[2], lGroups[3])
            lText = [s for s in sCue.split('\n')[sCue.split('\n').index(next(l for l in sCue.split('\n') if '-->' in l)) + 1:] if s.strip()]
            lRows.append({'Start': stamp(oTimes.groups()[:4]), 'End': stamp(oTimes.groups()[4:]), 'Text': re.sub(r'<[^>]+>', '', ' '.join(lText)).strip()})
    return dColumns[sKind], lRows
def readTable():
    lAll = [r for r in csv.reader(io.StringIO(decode(open(sIn, 'rb').read()))) if any(c.strip() for c in r)]
    if not lAll: raise SystemExit('the table is empty')
    lRaw = [h.strip().lower().replace('_', ' ') for h in lAll[0]]
    # A TABLE WITH BOTH title AND job (1.354.0), as DbDo's contact pattern has, keeps the person's job in job, so its
    # title is the honorific (Dr., Ms.), which a card writes before the given name.
    dHere = dict(dAliases)
    if 'job' in lRaw: dHere['title'] = 'Prefix'
    lHeads = [dHere.get(h, s.strip()) for h, s in zip(lRaw, lAll[0])]
    lKnown = {c.lower(): c for l in dColumns.values() for c in l}
    lHeads = [lKnown.get(h.lower(), h) for h in lHeads]
    lRows = []
    for r in lAll[1:]:
        d = {}
        for sHead, sValue in zip(lHeads, (r + [''] * len(lHeads))[:len(lHeads)]):
            sValue = sValue.strip()
            # Two columns for one part (business and personal email): both kept, a blank never replacing a value.
            if d.get(sHead) and sValue and sHead in ('Email', 'Phone'): d[sHead] += '; ' + sValue
            elif sValue or sHead not in d: d[sHead] = d.get(sHead) or sValue
        lRows.append(d)
    return lRows
def writeRecords(lRows):
    sKind = dKind[sOutType]
    lOut = []
    sStamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    if sKind == 'vcf':
        for d in lRows:
            sName = d.get('Name', '') or (d.get('Given', '') + ' ' + d.get('Family', '')).strip() or d.get('Organization', '')
            if not sName: continue
            lCard = ['BEGIN:VCARD', 'VERSION:3.0', 'FN:' + escape(sName), 'N:' + escape(d.get('Family', '')) + ';' + escape(d.get('Given', '')) + ';' + escape(d.get('Middle', '')) + ';' + escape(d.get('Prefix', '')) + ';']
            if not d.get('Address'):
                # An address kept in parts, as DbDo's contact pattern keeps it, is one line on the card.
                sCityLine = ' '.join(s for s in (d.get('city', ''), d.get('state', ''), d.get('zip', '')) if s.strip())
                d['Address'] = ', '.join(s.strip() for s in (d.get('address1', ''), d.get('address2', ''), sCityLine, d.get('nation', '')) if s.strip())
            if d.get('Organization'): lCard.append('ORG:' + escape(d['Organization']))
            if d.get('Title'): lCard.append('TITLE:' + escape(d['Title']))
            lCard += ['EMAIL;TYPE=INTERNET:' + s.strip() for s in d.get('Email', '').split(';') if s.strip()]
            lCard += ['TEL;TYPE=VOICE:' + s.strip() for s in d.get('Phone', '').split(';') if s.strip()]
            if d.get('Mobile'): lCard.append('TEL;TYPE=CELL:' + d['Mobile'].strip())
            if d.get('Address'): lCard.append('ADR;TYPE=HOME:;;' + escape(d['Address']) + ';;;;')
            if d.get('Web'): lCard.append('URL:' + d['Web'].strip())
            if d.get('Birthday'): lCard.append('BDAY:' + d['Birthday'].strip())
            if d.get('Note'): lCard.append('NOTE:' + escape(d['Note']))
            lOut += [fold(s) for s in lCard + ['END:VCARD']]
    elif sKind == 'ics':
        lOut = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Homer Tools//HomerDev conversion//EN', 'CALSCALE:GREGORIAN']
        for d in lRows:
            sStartParams, sStart = icsValue(d.get('Start', ''))
            if not sStart: continue
            lEvent = ['BEGIN:VEVENT', 'UID:' + (d.get('Id', '').strip() or str(uuid.uuid4()) + '@homer'), 'DTSTAMP:' + sStamp, 'DTSTART' + sStartParams + ':' + sStart]
            sEndParams, sEnd = icsValue(d.get('End', ''))
            if sEnd: lEvent.append('DTEND' + sEndParams + ':' + sEnd)
            lEvent.append('SUMMARY:' + escape(d.get('Summary', '') or '(no title)'))
            if d.get('Location'): lEvent.append('LOCATION:' + escape(d['Location']))
            if d.get('Description'): lEvent.append('DESCRIPTION:' + escape(d['Description']))
            if d.get('Web'): lEvent.append('URL:' + d['Web'].strip())
            if d.get('Organizer'): lEvent.append('ORGANIZER:mailto:' + d['Organizer'].strip())
            if d.get('Repeats'): lEvent.append('RRULE:' + d['Repeats'].strip())
            lOut += [fold(s) for s in lEvent + ['END:VEVENT']]
        lOut.append('END:VCALENDAR')
    elif sKind == 'playlist':
        lEntries = [d for d in lRows if d.get('Location', '').strip()]
        if sOutType in ('m3u', 'm3u8'):
            lOut = ['#EXTM3U']
            for d in lEntries: lOut += ['#EXTINF:%s,%s' % (int(float(d['Seconds'])) if re.match(r'^[\d.]+$', d.get('Seconds', '')) else -1, d.get('Title', '') or d.get('Name', '')), d['Location']]
        elif sOutType == 'pls':
            lOut = ['[playlist]']
            for i, d in enumerate(lEntries, 1):
                lOut += ['File%d=%s' % (i, d['Location']), 'Title%d=%s' % (i, d.get('Title', '') or d.get('Name', '')), 'Length%d=%s' % (i, int(float(d['Seconds'])) if re.match(r'^[\d.]+$', d.get('Seconds', '')) else -1)]
            lOut += ['NumberOfEntries=%d' % len(lEntries), 'Version=2']
        else:
            oList = ET.Element('playlist', {'version': '1', 'xmlns': 'http://xspf.org/ns/0/'}); oTracks = ET.SubElement(oList, 'trackList')
            for d in lEntries:
                oTrack = ET.SubElement(oTracks, 'track'); ET.SubElement(oTrack, 'location').text = d['Location']
                if d.get('Title'): ET.SubElement(oTrack, 'title').text = d['Title']
                if re.match(r'^[\d.]+$', d.get('Seconds', '')): ET.SubElement(oTrack, 'duration').text = str(int(float(d['Seconds']) * 1000))
            lOut = ['<?xml version="1.0" encoding="UTF-8"?>', ET.tostring(oList, encoding='unicode')]
    elif sKind == 'opml':
        oOpml = ET.Element('opml', {'version': '2.0'}); ET.SubElement(ET.SubElement(oOpml, 'head'), 'title').text = re.sub(r'\.homer-staging(-\d+)?$', '', os.path.splitext(os.path.basename(sOut[:-5] if sOut.lower().endswith('.part') else sOut))[0])
        oBody = ET.SubElement(oOpml, 'body'); dGroups = {}
        for d in lRows:
            if not d.get('Feed', '').strip(): continue
            oParent = oBody
            if d.get('Group'):
                if d['Group'] not in dGroups: dGroups[d['Group']] = ET.SubElement(oBody, 'outline', {'text': d['Group'], 'title': d['Group']})
                oParent = dGroups[d['Group']]
            ET.SubElement(oParent, 'outline', {'type': 'rss', 'text': d.get('Title', ''), 'title': d.get('Title', ''), 'xmlUrl': d['Feed'], 'htmlUrl': d.get('Site', '')})
        lOut = ['<?xml version="1.0" encoding="UTF-8"?>', ET.tostring(oOpml, encoding='unicode')]
    elif sKind == 'subtitles':
        def stamp(s, sMark):
            o = re.match(r'^(?:(\d{1,2}):)?(\d{2}):(\d{2})(?:[.,](\d{1,3}))?$', s.strip())
            return '%02d:%s:%s%s%s' % (int(o.group(1) or 0), o.group(2), o.group(3), sMark, (o.group(4) or '0').ljust(3, '0')) if o else ''
        lCues = [d for d in lRows if stamp(d.get('Start', ''), ',') and stamp(d.get('End', ''), ',')]
        lOut = ['WEBVTT', ''] if sOutType == 'vtt' else []
        sMark = '.' if sOutType == 'vtt' else ','
        for i, d in enumerate(lCues, 1):
            lOut += ([str(i)] if sOutType == 'srt' else []) + [stamp(d['Start'], sMark) + ' --> ' + stamp(d['End'], sMark), d.get('Text', ''), '']
    return lOut
if sOutType == 'csv':
    if sInType not in dKind: raise SystemExit('records cannot read .' + sInType)
    lHeads, lRows = readRecords()
    oBuffer = io.StringIO(); oWriter = csv.writer(oBuffer, lineterminator='\r\n'); oWriter.writerow(lHeads)
    for d in lRows: oWriter.writerow([d.get(h, '') for h in lHeads])
    open(sOut, 'w', encoding='utf-8-sig', newline='').write(oBuffer.getvalue())
    print('%d %s' % (len(lRows), 'record' if len(lRows) == 1 else 'records'))
else:
    if sOutType not in dKind: raise SystemExit('records cannot write .' + sOutType)
    lOut = writeRecords(readTable())
    open(sOut, 'w', encoding='utf-8', newline='').write('\r\n'.join(lOut) + '\r\n')
'''


def engineRecords(sSource, sTo, sOut):
    """Run sRecordsScript, as Conversion.cs does, with the Python running this module."""
    sScript = os.path.join(tempfile.mkdtemp(prefix="homerRecords-"), "records.py")
    try:
        open(sScript, "w", encoding="utf-8").write(sRecordsScript)
        run([sys.executable, sScript, sSource, sOut], "records")
    finally:
        shutil.rmtree(os.path.dirname(sScript), ignore_errors=True)


def engineSqlite(sSource, sTo, sOut):
    """Run sSqliteScript, as Conversion.cs does, with the Python running this module."""
    sScript = os.path.join(tempfile.mkdtemp(prefix="homerSqlite-"), "sqlite.py")
    try:
        open(sScript, "w", encoding="utf-8").write(sSqliteScript)
        run([sys.executable, sScript, sSource, sOut], "SQLite")
    finally:
        shutil.rmtree(os.path.dirname(sScript), ignore_errors=True)


def engineEdge(sSource, sTo, sOut):
    """A PDF from a web page by Microsoft Edge (1.90.0), as Conversion.cs's edge engine: headless, a fresh
    profile of its own so it never joins the person's open Edge, no header or footer, a tagged PDF with an
    outline where Edge makes one."""
    if typeOf(sSource) != "htm": raise ValueError("Edge prints only a web page to PDF")
    sEdge = programFor("edge")
    if not sEdge: raise RuntimeError("Microsoft Edge is not installed")
    sProfile = tempfile.mkdtemp(prefix="HomerEdgePdf_")
    sTarget = os.path.abspath(sOut)
    try:
        if os.path.exists(sTarget): os.remove(sTarget)
        sUrl = pathlib.Path(os.path.abspath(sSource)).as_uri()
        lsCommand = [sEdge, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                     "--user-data-dir=" + sProfile, "--no-pdf-header-footer", "--generate-pdf-document-outline", "--export-tagged-pdf",
                     "--print-to-pdf=" + sTarget, sUrl]
        try: run(lsCommand, "Edge")
        except Exception as oError: say("Edge reported a problem: %s" % oError)
        if not os.path.isfile(sTarget) or os.path.getsize(sTarget) < 5: raise RuntimeError("Edge wrote no PDF")
        with open(sTarget, "rb") as oIn:
            if oIn.read(4) != b"%PDF": raise RuntimeError("Edge wrote something that is not a PDF")
    finally:
        shutil.rmtree(sProfile, ignore_errors=True)


dEngines = {"calibre": engineCalibre, "transcript": engineTranscript, "copy": engineCopy, "edge": engineEdge, "records": engineRecords, "sqlite": engineSqlite, "markdown": engineMarkdown, "ocr": engineOcr, "officecom": engineOfficeCom,
              "json": engineJson, "page": enginePage, "pandoc": enginePandoc, "table": engineTable, "pdfstructure": enginePdfStructure, "pdftext": enginePdfText, "zipxml": engineZipXml}


# ---------- converting ----------

# ---------- the media half, as ConversionMedia.cs does it (1.86.0) ----------
#
# PYTHON CONVERTS MEDIA AS C# DOES, with the same tools called the same way:
#   audio or video -> a document, and video -> described audio: the media script below (1.219.0),
#     the same in both languages: Whisper for what is said, with its times; for a video, Ollama's
#     local vision model for each scene, in time order with the speech; for described audio, each
#     description spoken in a pause made at the end of a sentence. No other Homer app is needed.
#   a document -> audio: its text spoken by Windows' own speech synthesis, through PowerShell,
#     encoded by ffmpeg; -> video: the same speech over a plain black picture.
#   audio or video -> audio or video: ffmpeg.

lsAudioSources = ["aac", "aif", "aiff", "flac", "m4a", "mp3", "ogg", "opus", "wav", "wma"]
lsVideoSources = ["3gp", "avi", "flv", "m2ts", "m4v", "mkv", "mov", "mp4", "mpeg", "mpg", "ogv", "ts", "webm", "wmv"]
lsTranscriptTargets = ["doc", "docx", "epub", "htm", "md", "odt", "pdf", "rtf", "txt"]
lsSpeechAudioTargets = ["flac", "m4a", "mp3", "ogg", "opus", "wav"]
lsSpeechVideoTargets = ["mkv", "mov", "mp4", "webm"]
lsWhisperModels = ["ggml-small.bin", "ggml-small.en.bin", "ggml-base.bin", "ggml-base.en.bin", "ggml-medium.bin", "ggml-large-v3-turbo.bin"]


def mediaCategory(sPath):
    sType = typeOf(sPath)
    return "audio" if sType in lsAudioSources else ("video" if sType in lsVideoSources else "")


def ffmpegProgram():
    try:
        import media
        return media.findInstalled("ffmpeg") or ""
    except Exception:
        return shutil.which("ffmpeg") or ""


def mediaSeconds(sPath):
    """A recording's length in seconds, read from its own header by ffprobe (or ffmpeg when ffprobe is not beside it)
    in about a second, without playing it; 0.0 when it cannot be told (kit 1.469.47, 19 December 2026). DbDo's
    TechTraining build began hearing a recording its directory gave no length for, an hour or more of sound, with a
    minute of its time left, and said nothing for minutes. A job that knows the length can decide, and say, first."""
    sFfmpeg = ffmpegProgram()
    if not sFfmpeg or not os.path.isfile(sPath): return 0.0
    iNoWindow = 0x08000000 if os.name == "nt" else 0
    sProbe = os.path.join(os.path.dirname(sFfmpeg), "ffprobe" + (".exe" if sFfmpeg.lower().endswith(".exe") else ""))
    try:
        if os.path.isfile(sProbe):
            oDone = subprocess.run([sProbe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", sPath],
                                   capture_output=True, text=True, errors="replace", timeout=60, creationflags=iNoWindow)
            return max(0.0, float((oDone.stdout or "").strip().splitlines()[0]))
    except Exception:
        pass
    try:
        oDone = subprocess.run([sFfmpeg, "-hide_banner", "-nostdin", "-i", sPath], capture_output=True, text=True, errors="replace", timeout=60, creationflags=iNoWindow)
        oMatch = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", oDone.stderr or "")
        if oMatch: return int(oMatch.group(1)) * 3600 + int(oMatch.group(2)) * 60 + float(oMatch.group(3))
    except Exception:
        pass
    return 0.0


def whisperProgram():
    sPath = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Whisper", "whisper-cli.exe")
    return sPath if os.path.isfile(sPath) else (shutil.which("whisper-cli") or "")


def whisperModel():
    sProgram = whisperProgram()
    if not sProgram: return ""
    sDir = os.path.dirname(sProgram)
    for sName in lsWhisperModels:
        if os.path.isfile(os.path.join(sDir, sName)): return os.path.join(sDir, sName)
    for sPath in sorted(glob.glob(os.path.join(sDir, "ggml-*.bin"))):
        if "silero" not in os.path.basename(sPath).lower(): return sPath
    return ""


def homerProgram(sApp):
    """Another Homer app's program, as Paths.homerProgram finds it; "" when it is not installed."""
    for sRoot in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        if not sRoot: continue
        for sTry in (os.path.join(sRoot, sApp, "exec", sApp + ".exe"), os.path.join(sRoot, sApp, sApp + ".exe")):
            if os.path.isfile(sTry): return sTry
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + sApp + ".exe") as oKey:
            sValue = winreg.QueryValue(oKey, None).strip('"')
            if os.path.isfile(sValue): return sValue
    except Exception:
        pass
    return ""


def openInHomerApp(sApp, sPath):
    """Start another Homer app on a path, as SuiteCommands.openInHomerApp does in C# (1.243.0). Each MDI app is a
    single instance, so a running copy is handed the path. Returns (True, "Opening in <App>") or (False, a sentence to
    say), and shows nothing itself, so a Python host such as HomerView speaks the answer its own way."""
    sExe = homerProgram(sApp)
    if not sExe:
        return False, "%s is not installed on this computer. The HomerDev dialog lists every Homer project and can install it." % sApp
    try:
        subprocess.Popen([sExe, sPath], cwd=os.path.dirname(sExe), close_fds=True)
    except Exception as oError:
        return False, "%s could not be started: %s" % (sApp, oError)
    return True, "Opening in %s" % sApp


def runTool(lsCommand, sWhat, iMinutes):
    try: oDone = subprocess.run(lsCommand, capture_output=True, text=True, errors="replace", timeout=iMinutes * 60, creationflags=iNoWindow)
    except FileNotFoundError: raise RuntimeError("%s could not be started: %s was not found" % (sWhat, os.path.basename(lsCommand[0])))
    except subprocess.TimeoutExpired: raise RuntimeError("%s took longer than %d minutes and was stopped" % (sWhat, iMinutes))
    if oDone.returncode != 0: raise RuntimeError("%s failed (exit code %d): %s" % (sWhat, oDone.returncode, (oDone.stderr or oDone.stdout).strip()[-300:]))
    return oDone.stdout


def textCanBeSpoken(sSource):
    sType = typeOf(sSource)
    if sType in ("txt", "md"): return True
    dTable = loadTable()
    return bool(dTable.get(sType, {}).get("txt") or dTable.get(sType, {}).get("md"))


def mediaCan(sSource, sTo):
    sCategory = mediaCategory(sSource)
    if sCategory and sTo in lsTranscriptTargets: return True
    if sCategory and sTo in lsAudioSources + lsVideoSources: return sCategory == "video" or sTo in lsAudioSources
    if not sCategory and sTo in lsSpeechAudioTargets + lsSpeechVideoTargets: return textCanBeSpoken(sSource)
    return False


# THE MEDIA AND PDF SCRIPTS (1.219.0): HomerScribe's transcribing and describing, and the PDF finishing the
# Matterhorn Protocol asks for, as two Python scripts every Homer app runs -- this module and Conversion.cs hold each
# word for word, and the kit's build fails if they differ, as for the SQLite and records scripts.
sMediaScript = r'''import base64, glob, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
# THE MEDIA SCRIPT (kit 1.219.0, the author's request of 12 November 2026): what HomerScribe did, now the kit's, so
# BatCon and every Homer app transcribe and describe with no other Homer app installed. Both languages run THIS SAME
# SCRIPT, held word for word in conversion.py and Conversion.cs as sMediaScript; the kit's build fails if they differ.
#   python <script> <source> <target>
#   sound to a text target: the transcript, as Markdown, paragraphs by pause, a time heading every five minutes
#   video to a text target:  what is said and what is seen, in time order, a heading at each scene, as Markdown
#   video to a sound target: the sound with each scene's description spoken in a pause made for it -- extended
#                            description, so the programme is never talked over -- at the end of a sentence
# A text target is written as Markdown at the target's path; the caller turns it into .docx, .htm, .pdf and the rest
# by the kit's own conversion, so every transcript is as accessible as anything else the kit makes.
# Tools, all machine-wide and approved: ffmpeg; Whisper (whisper-cli) for speech; Ollama's local vision model for
# pictures, over its local web interface, never its command; Windows speech for the spoken descriptions.
lsAudio = ['aac', 'aif', 'aiff', 'flac', 'm4a', 'mp3', 'ogg', 'opus', 'wav', 'wma']
lsVideo = ['3gp', 'avi', 'flv', 'm2ts', 'm4v', 'mkv', 'mov', 'mp4', 'mpeg', 'mpg', 'ogv', 'ts', 'webm', 'wmv']
lsVisionModels = ['qwen2.5vl', 'gemma3', 'llama3.2-vision', 'llava', 'minicpm-v', 'moondream']
iNoWindow = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
sOllama = 'http://127.0.0.1:11434'


def note(sText):
    sys.stderr.write(time.strftime('%H:%M:%S ') + sText + '\n'); sys.stderr.flush()


def tool(lsCommand, iMinutes):
    oDone = subprocess.run(lsCommand, capture_output=True, text=True, errors='replace', timeout=iMinutes * 60, creationflags=iNoWindow)
    if oDone.returncode != 0: raise RuntimeError('%s failed (exit code %d): %s' % (os.path.basename(lsCommand[0]), oDone.returncode, (oDone.stderr or oDone.stdout).strip()[-300:]))
    return (oDone.stdout or '') + (oDone.stderr or '')


def findProgram(sName, lsPlaces):
    for sPath in lsPlaces:
        if sPath and os.path.isfile(sPath): return sPath
    return shutil.which(sName) or ''


def ffmpegPath():
    sFiles, sLocal = os.environ.get('ProgramFiles', r'C:\Program Files'), os.environ.get('LOCALAPPDATA', '')
    return findProgram('ffmpeg', [os.path.join(sFiles, 'ffmpeg', 'bin', 'ffmpeg.exe'), os.path.join(sLocal, 'Microsoft', 'WinGet', 'Links', 'ffmpeg.exe')])


def userWhisperDir():
    """WHISPER MODELS WITHOUT ADMINISTRATOR RIGHTS (kit 1.469.45, 19 December 2026). Whisper itself lives in Program
    Files, where a model can be added only with administrator rights, so a bulk job's faster model never arrived: DbDo's
    TechTraining build asked for base and found only large-v3-turbo and small, and heard four recordings an hour while
    530 waited. A model may also live here, in the person's own app data, where any Homer script may put one."""
    return os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'Homer', 'Whisper')


def ensureWhisperModel(sName, fnLog=None):
    """The path of ggml-<sName>.bin, fetched from whisper.cpp's own model collection into userWhisperDir when no copy
    is installed; '' when it could not be had. sName as whisper.cpp names it: base.en, small, large-v3-turbo-q5_0."""
    fnLog = fnLog or (lambda sText: None)
    sFile = 'ggml-%s.bin' % sName
    for sDir in (os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), 'Whisper'), userWhisperDir()):
        if os.path.isfile(os.path.join(sDir, sFile)) and os.path.getsize(os.path.join(sDir, sFile)) > 1000000:
            return os.path.join(sDir, sFile)
    sDir = userWhisperDir()
    sPath, sUrl = os.path.join(sDir, sFile), 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/' + sFile
    try:
        os.makedirs(sDir, exist_ok=True)
        fnLog('Whisper model %s: not installed; fetching %s into %s' % (sName, sUrl, sDir))
        oRequest = urllib.request.Request(sUrl, headers={'User-Agent': 'HomerDev conversion'})
        with urllib.request.urlopen(oRequest, timeout=120) as oResponse, open(sPath + '.part', 'wb') as fOut: shutil.copyfileobj(oResponse, fOut, 1024 * 1024)
        if os.path.getsize(sPath + '.part') < 1000000: raise RuntimeError('only %d bytes came' % os.path.getsize(sPath + '.part'))
        os.replace(sPath + '.part', sPath)
        fnLog('Whisper model %s: %s bytes, in %s' % (sName, '{:,}'.format(os.path.getsize(sPath)), sPath))
        return sPath
    except Exception as oError:
        fnLog('Whisper model %s could not be fetched: %s' % (sName, oError))
        try: os.remove(sPath + '.part')
        except OSError: pass
        return ''


def whisperPaths():
    sProgram = findProgram('whisper-cli', [os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), 'Whisper', 'whisper-cli.exe')])
    if not sProgram: return '', ''
    lsModels = [s for s in sorted(glob.glob(os.path.join(os.path.dirname(sProgram), 'ggml-*.bin'))) + sorted(glob.glob(os.path.join(userWhisperDir(), 'ggml-*.bin')))
                if 'silero' not in os.path.basename(s).lower()]
    lsModels.sort(key=lambda s: (0 if 'large-v3-turbo' in s else 1 if 'large' in s else 2 if 'medium' in s else 3))
    # A FASTER MODEL ON REQUEST (17 December 2026): the large turbo model heard TechTraining's recordings at about their
    # own length, so hundreds of hours were waiting. HomerWhisperModel names a part of a model's file name (base.en,
    # small) that a bulk job may ask for first; when no installed model matches, the usual choice stands.
    sPrefer = os.environ.get('HomerWhisperModel', '').strip().lower()
    lsPreferred = [s for s in lsModels if sPrefer and sPrefer in os.path.basename(s).lower()]
    # A MODEL ASKED FOR AND MISSING IS FETCHED (kit 1.469.45): when HomerWhisperModel names a whole model, such as
    # base.en, and none installed matches, it is fetched once into userWhisperDir; when that fails, the usual choice stands.
    if sPrefer and not lsPreferred and re.fullmatch(r'(tiny|base|small|medium|large)[a-z0-9.\-]*', sPrefer):
        sGot = ensureWhisperModel(sPrefer, note)
        if sGot: lsPreferred = [sGot]
    return sProgram, (lsPreferred[0] if lsPreferred else lsModels[0] if lsModels else '')


def seconds(sClock):
    h, m, s = sClock.replace(',', '.').split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)


def clock(nSeconds):
    i = int(nSeconds); h, m, s = i // 3600, (i % 3600) // 60, i % 60
    return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)


def speech(sSource, sWork):
    """[(start, end, words)] for what is said, by Whisper; [] when nothing is said."""
    sFfmpeg = ffmpegPath()
    if not sFfmpeg: raise RuntimeError('ffmpeg is not installed, and it is what takes the sound out')
    sProgram, sModel = whisperPaths()
    if not sProgram: raise RuntimeError("Whisper is not installed; HomerDev's setup program offers it")
    if not sModel: raise RuntimeError("Whisper has no speech model; run HomerDev's setup program again and leave Whisper marked")
    sWav = os.path.join(sWork, 'sound.wav')
    note('Taking the sound out.')
    tool([sFfmpeg, '-nostdin', '-y', '-i', sSource, '-vn', '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', sWav], 240)
    note('Listening with Whisper; a long recording takes a while.')
    sBase = os.path.join(sWork, 'words')
    tool([sProgram, '-m', sModel, '-f', sWav, '-l', 'auto', '-osrt', '-of', sBase, '-np'], 600)
    sSrt = open(sBase + '.srt', encoding='utf-8', errors='replace').read() if os.path.isfile(sBase + '.srt') else ''
    lOut = []
    for oCue in re.finditer(r'(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)\s*\n(.*?)(?:\n\s*\n|\Z)', sSrt.replace('\r\n', '\n'), re.S):
        sWords = re.sub(r'\s+', ' ', oCue.group(3)).strip()
        if sWords and not re.fullmatch(r'\[[^\]]*\]|\([^)]*\)', sWords): lOut.append((seconds(oCue.group(1)), seconds(oCue.group(2)), sWords))
    note('%d stretches of speech heard.' % len(lOut))
    return lOut


def visionModel():
    try:
        with urllib.request.urlopen(sOllama + '/api/tags', timeout=10) as oResponse: lsNames = [d.get('name', '') for d in json.load(oResponse).get('models', [])]
    except Exception:
        raise RuntimeError("Ollama is not running, and it is what describes pictures; HomerDev's setup program offers it")
    for sWant in lsVisionModels:
        for sName in lsNames:
            if sName == sWant or sName.startswith(sWant + ':'): return sName
    raise RuntimeError('Ollama has no model that sees pictures; one such as %s is needed' % lsVisionModels[0])


def scenes(sSource, sWork):
    """[(time, picture)] at each change of scene, at least one every 30 seconds, never two within 6."""
    sFfmpeg = ffmpegPath()
    sDir = os.path.join(sWork, 'frames'); os.makedirs(sDir, exist_ok=True)
    sSelect = "select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,30)+gt(scene\\,0.3)*gte(t-prev_selected_t\\,6)',scale=768:-2,showinfo"
    note('Finding the scenes.')
    sLog = tool([sFfmpeg, '-nostdin', '-y', '-i', sSource, '-vf', sSelect, '-vsync', 'vfr', '-q:v', '4', os.path.join(sDir, 'f%05d.jpg')], 600)
    lnTimes = [float(s) for s in re.findall(r'pts_time:([\d.]+)', sLog)]
    lsFiles = sorted(glob.glob(os.path.join(sDir, 'f*.jpg')))
    note('%d scenes to look at.' % min(len(lnTimes), len(lsFiles)))
    return list(zip(lnTimes, lsFiles))


def describe(sModel, sPicture, sBefore):
    sPrompt = ('You describe a video for a listener who is blind. In one to three plain sentences, in the present tense, say what '
               'can be seen in this frame that matters: the people, what they do, the setting, and any words shown on screen. '
               'Do not begin with "The image shows" or anything like it. ' + ('Just before, the listener heard: "%s". If nothing '
               'that matters has changed since then, answer only SAME.' % sBefore if sBefore else ''))
    dBody = {'model': sModel, 'prompt': sPrompt, 'images': [base64.b64encode(open(sPicture, 'rb').read()).decode('ascii')], 'stream': False}
    oRequest = urllib.request.Request(sOllama + '/api/generate', data=json.dumps(dBody).encode('utf-8'), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(oRequest, timeout=600) as oResponse: sText = json.load(oResponse).get('response', '').strip()
    sText = re.sub(r'^(?:the |this )?(?:image|picture|frame|scene|screenshot)\s+(?:shows|depicts|displays)\s+', '', sText, flags=re.I)
    return sText[:1].upper() + sText[1:] if sText else ''


def descriptions(sSource, sWork):
    """[(time, words)] for what is seen, a scene that has not changed left out."""
    sModel = visionModel()
    lScenes, lOut, sBefore, nStarted = scenes(sSource, sWork), [], '', time.time()
    for i, (nTime, sPicture) in enumerate(lScenes, 1):
        sText = describe(sModel, sPicture, sBefore)
        if sText and not re.fullmatch(r'same\.?', sText.strip(), re.I): lOut.append((nTime, sText)); sBefore = sText
        if time.time() - nStarted > 10 or i == len(lScenes):
            note('Described %d of %d scenes, %d%%.' % (i, len(lScenes), 100 * i // max(1, len(lScenes)))); nStarted = time.time()
    return lOut


def paragraphs(lSpeech):
    """Speech as paragraphs: a new one after a pause of two seconds or more, or once one runs past 600 characters."""
    lOut, sNow, nEnd = [], '', None
    for nStart, nStop, sWords in lSpeech:
        if sNow and (nStart - nEnd >= 2 or len(sNow) > 600): lOut.append(sNow); sNow = ''
        sNow = (sNow + ' ' + sWords).strip(); nEnd = nStop
    return lOut + ([sNow] if sNow else [])


def transcript(sTitle, lSpeech):
    lsOut = ['# ' + sTitle, '', 'What is said in the recording, as heard by Whisper.', '']
    nLength = lSpeech[-1][1] if lSpeech else 0
    if nLength <= 600:
        lsOut += [s + '\n' for s in paragraphs(lSpeech)]
        return '\n'.join(lsOut)
    for iBlock in range(0, int(nLength // 300) + 1):
        lPart = [t for t in lSpeech if iBlock * 300 <= t[0] < (iBlock + 1) * 300]
        if lPart: lsOut += ['## ' + clock(iBlock * 300), ''] + [s + '\n' for s in paragraphs(lPart)]
    return '\n'.join(lsOut)


def integrated(sTitle, lSpeech, lSeen):
    """What is said and what is seen, in time order: a heading at each described scene, its description, then the
    speech until the next one. Speech before the first scene sits under 0:00."""
    lsOut = ['# ' + sTitle, '', 'What is said and what can be seen, in time order. Each heading is the time a scene begins; '
             '"Seen" is what a vision model saw there, and the paragraphs after it are what is said.', '']
    lnMarks = [0.0] + [t for t, _ in lSeen if t > 0]
    dSeen = dict(lSeen)
    for i, nMark in enumerate(lnMarks):
        nNext = lnMarks[i + 1] if i + 1 < len(lnMarks) else float('inf')
        lPart = [t for t in lSpeech if nMark <= t[0] < nNext]
        sSeen = dSeen.get(nMark, '')
        if not sSeen and not lPart: continue
        lsOut += ['## ' + clock(nMark), '']
        if sSeen: lsOut += ['*Seen:* ' + sSeen, '']
        lsOut += [s + '\n' for s in paragraphs(lPart)]
    return '\n'.join(lsOut)


def speak(sText, sWav):
    sTxt = sWav + '.txt'
    open(sTxt, 'w', encoding='utf-8-sig').write(sText)
    sScript = ("Add-Type -AssemblyName System.Speech; $o = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
               "$o.SetOutputToWaveFile('%s'); $o.Speak([IO.File]::ReadAllText('%s')); $o.SetOutputToNull(); $o.Dispose()"
               % (sWav.replace("'", "''"), sTxt.replace("'", "''")))
    tool(['powershell', '-NoProfile', '-NonInteractive', '-Command', sScript], 5)


def insertionPoints(lSpeech, lSeen):
    """Each description's place: its scene's time, moved to the end of the sentence being spoken there."""
    lOut = []
    for nTime, sText in lSeen:
        for nStart, nStop, _ in lSpeech:
            if nStart < nTime < nStop: nTime = nStop; break
        lOut.append((nTime, sText))
    return sorted(lOut)


def describedSound(sSource, sTarget, lSpeech, lSeen, sWork):
    sFfmpeg = ffmpegPath()
    sAll = os.path.join(sWork, 'all.wav')
    tool([sFfmpeg, '-nostdin', '-y', '-i', sSource, '-vn', '-ar', '44100', '-ac', '2', '-c:a', 'pcm_s16le', sAll], 240)
    lsParts, nFrom = [], 0.0
    for i, (nAt, sText) in enumerate(insertionPoints(lSpeech, lSeen)):
        if nAt > nFrom:
            sPart = os.path.join(sWork, 'part%05d.wav' % (2 * i))
            tool([sFfmpeg, '-nostdin', '-y', '-ss', '%.3f' % nFrom, '-to', '%.3f' % nAt, '-i', sAll, '-c:a', 'pcm_s16le', sPart], 30)
            lsParts.append(sPart)
        sSaid, sSaid2 = os.path.join(sWork, 'said%05d.wav' % i), os.path.join(sWork, 'part%05d.wav' % (2 * i + 1))
        speak(sText, sSaid)
        tool([sFfmpeg, '-nostdin', '-y', '-i', sSaid, '-ar', '44100', '-ac', '2', '-c:a', 'pcm_s16le', sSaid2], 5)
        lsParts.append(sSaid2); nFrom = nAt
    sRest = os.path.join(sWork, 'rest.wav')
    tool([sFfmpeg, '-nostdin', '-y', '-ss', '%.3f' % nFrom, '-i', sAll, '-c:a', 'pcm_s16le', sRest], 30)
    lsParts.append(sRest)
    sList = os.path.join(sWork, 'parts.txt')
    open(sList, 'w', encoding='utf-8').write(''.join("file '%s'\n" % s.replace("'", "'\\''") for s in lsParts))
    note('Joining the sound and %d spoken descriptions.' % len(lSeen))
    tool([sFfmpeg, '-nostdin', '-y', '-f', 'concat', '-safe', '0', '-i', sList, sTarget], 120)


def main():
    sSource, sTarget = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    sFrom, sTo = os.path.splitext(sSource)[1].lower().lstrip('.'), os.path.splitext(sTarget)[1].lower().lstrip('.')
    sTitle = os.path.splitext(os.path.basename(sSource))[0].replace('_', ' ')
    sWork = tempfile.mkdtemp(prefix='homerMedia-')
    try:
        if sFrom in lsVideo and sTo in lsAudio:
            lSpeech = speech(sSource, sWork)
            describedSound(sSource, sTarget, lSpeech, descriptions(sSource, sWork), sWork)
        elif sFrom in lsVideo:
            lSpeech = speech(sSource, sWork)
            try: lSeen = descriptions(sSource, sWork)
            except Exception as oError: note('No descriptions: %s; the transcript alone.' % oError); lSeen = []
            if not lSpeech and not lSeen: raise RuntimeError('nothing was heard or seen')
            open(sTarget, 'w', encoding='utf-8-sig', newline='\r\n').write(integrated(sTitle, lSpeech, lSeen) if lSeen else transcript(sTitle, lSpeech))
        elif sFrom in lsAudio:
            lSpeech = speech(sSource, sWork)
            if not lSpeech: raise RuntimeError('Whisper heard no words')
            open(sTarget, 'w', encoding='utf-8-sig', newline='\r\n').write(transcript(sTitle, lSpeech))
        else:
            raise RuntimeError('%s is neither sound nor video' % os.path.basename(sSource))
    except Exception as oError:
        sys.stderr.write(str(oError) + '\n'); sys.exit(1)
    finally:
        shutil.rmtree(sWork, ignore_errors=True)


if __name__ == '__main__':
    main()
'''

sPdfScript = r'''import os, shutil, sys, tempfile
# THE PDF FINISHING SCRIPT (kit 1.219.0): what the Matterhorn Protocol (PDF/UA) asks that a program can set without
# judgement, set on every PDF a Homer app makes, by both languages, held word for word in conversion.py and
# Conversion.cs as sPdfScript. What it sets, only where missing: the title, and the flag that shows it in place of the
# file's name; the language; the flag saying a tagged PDF is marked; and, on a page with links or form fields, a tab
# order that follows the document's structure. Never the tags themselves: Edge and Word write those, and a structure
# guessed afterwards would be worse than none. Saved incrementally, so the tags and outline stay exactly as written.
#   python <script> <pdf> <title|language>
sPath = sys.argv[1]
sTitle, _, sLanguage = (sys.argv[2] if len(sys.argv) > 2 else '').partition('|')
sTitle = sTitle.strip() or os.path.splitext(os.path.basename(sPath))[0].replace('_', ' ')
sLanguage = sLanguage.strip() or 'en-US'
lsDone = []
try:
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    oDoc = pymupdf.open(sPath)
    iCatalog = oDoc.pdf_catalog()
    dMeta = dict(oDoc.metadata or {})
    if not (dMeta.get('title') or '').strip():
        dMeta['title'] = sTitle; oDoc.set_metadata(dMeta); lsDone.append('title')
    if oDoc.xref_get_key(iCatalog, 'Lang')[0] == 'null':
        oDoc.xref_set_key(iCatalog, 'Lang', pymupdf.get_pdf_str(sLanguage)); lsDone.append('language')
    sKind, sValue = oDoc.xref_get_key(iCatalog, 'ViewerPreferences')
    if 'DisplayDocTitle true' not in sValue.replace('/', ' ').replace('  ', ' '):
        if sKind == 'xref': oDoc.xref_set_key(int(sValue.split()[0]), 'DisplayDocTitle', 'true')
        else: oDoc.xref_set_key(iCatalog, 'ViewerPreferences', '<</DisplayDocTitle true>>')
        lsDone.append('title shown')
    if oDoc.xref_get_key(iCatalog, 'StructTreeRoot')[0] != 'null' and 'Marked true' not in oDoc.xref_get_key(iCatalog, 'MarkInfo')[1].replace('/', ' '):
        oDoc.xref_set_key(iCatalog, 'MarkInfo', '<</Marked true>>'); lsDone.append('marked')
    iTabs = 0
    for oPage in oDoc:
        if oDoc.xref_get_key(oPage.xref, 'Annots')[0] != 'null' and oDoc.xref_get_key(oPage.xref, 'Tabs')[1] != '/S':
            oDoc.xref_set_key(oPage.xref, 'Tabs', '/S'); iTabs += 1
    if iTabs: lsDone.append('tab order on %d page%s' % (iTabs, '' if iTabs == 1 else 's'))
    if lsDone:
        if oDoc.can_save_incrementally(): oDoc.saveIncr()
        else:
            sTemp = sPath + '.finishing.pdf'; oDoc.save(sTemp, garbage=0); oDoc.close(); shutil.move(sTemp, sPath)
except ImportError:
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject
    oReader = PdfReader(sPath)
    oWriter = PdfWriter(clone_from=oReader)
    oRoot = oWriter._root_object
    if not ((oReader.metadata or {}).get('/Title') or '').strip():
        oWriter.add_metadata({'/Title': sTitle}); lsDone.append('title')
    if '/Lang' not in oRoot:
        oRoot[NameObject('/Lang')] = TextStringObject(sLanguage); lsDone.append('language')
    oPrefs = oRoot.get('/ViewerPreferences')
    oPrefs = oPrefs.get_object() if oPrefs is not None else None
    if oPrefs is None or not oPrefs.get('/DisplayDocTitle'):
        if oPrefs is None: oPrefs = DictionaryObject(); oRoot[NameObject('/ViewerPreferences')] = oPrefs
        oPrefs[NameObject('/DisplayDocTitle')] = BooleanObject(True); lsDone.append('title shown')
    if '/StructTreeRoot' in oRoot:
        oMark = oRoot.get('/MarkInfo')
        if oMark is None or not oMark.get_object().get('/Marked'):
            oRoot[NameObject('/MarkInfo')] = DictionaryObject({NameObject('/Marked'): BooleanObject(True)}); lsDone.append('marked')
    iTabs = 0
    for oPage in oWriter.pages:
        if '/Annots' in oPage and oPage.get('/Tabs') != '/S':
            oPage[NameObject('/Tabs')] = NameObject('/S'); iTabs += 1
    if iTabs: lsDone.append('tab order on %d page%s' % (iTabs, '' if iTabs == 1 else 's'))
    if lsDone:
        sTemp = sPath + '.finishing.pdf'
        with open(sTemp, 'wb') as oFile: oWriter.write(oFile)
        shutil.move(sTemp, sPath)
print(', '.join(lsDone))
'''


def runSharedScript(sCode, lsArgs, iMinutes):
    """Runs one of the scripts both languages share: (exit code, output, messages)."""
    sScript = os.path.join(tempfile.gettempdir(), "homerScript_%d_%d.py" % (os.getpid(), int(time.time() * 1000)))
    open(sScript, "w", encoding="utf-8").write(sCode)
    try:
        oDone = subprocess.run([sys.executable, sScript] + lsArgs, capture_output=True, text=True, errors="replace", timeout=iMinutes * 60, creationflags=iNoWindow)
        for sLine in (oDone.stderr or "").splitlines(): say(sLine)
        return oDone.returncode, (oDone.stdout or "").strip(), (oDone.stderr or "").strip()
    finally:
        try: os.remove(sScript)
        except OSError: pass


def mediaScriptTo(sSource, sOut, sTo, sDir):
    """The media script's way: a text target is made as Markdown, then by the kit's own conversion."""
    sMade = os.path.join(sDir, "made.md") if sTo in lsTranscriptTargets else sOut
    iCode, sText, sMessages = runSharedScript(sMediaScript, [sSource, sMade], 600)
    if iCode != 0: raise RuntimeError(sMessages.splitlines()[-1] if sMessages else "the media script failed")
    if sTo in lsTranscriptTargets:
        if sTo in ("md", "txt"): shutil.copyfile(sMade, sOut)
        else: convert(sMade, sOut)
    return True


def finishFromMarkdown(sMd, sOut, sTo, sDir):
    sMdPath = os.path.join(sDir, "made.md")
    open(sMdPath, "w", encoding="utf-8-sig", newline="").write(sMd)
    if sTo in ("md", "txt"): shutil.copyfile(sMdPath, sOut)
    else: convert(sMdPath, sOut)
    return True


def speakTo(sSource, sOut, sTo, sDir):
    sFfmpeg = ffmpegProgram()
    if not sFfmpeg: raise RuntimeError("ffmpeg is not installed, and it is what encodes the speech")
    sType = typeOf(sSource)
    sText = decodeText(open(sSource, "rb").read()) if sType in ("txt", "md") else toText(sSource)
    if sType == "md": sText = re.sub(r"(?m)^#+\s*|[*_`>|]", "", sText)
    if not sText.strip(): raise RuntimeError("the document has no words to speak")
    sTxt, sWav = os.path.join(sDir, "words.txt"), os.path.join(sDir, "speech.wav")
    open(sTxt, "w", encoding="utf-8-sig").write(sText)
    sScript = ("Add-Type -AssemblyName System.Speech; $o = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
               "$o.SetOutputToWaveFile('%s'); $o.Speak([IO.File]::ReadAllText('%s')); $o.SetOutputToNull(); $o.Dispose()"
               % (sWav.replace("'", "''"), sTxt.replace("'", "''")))
    runTool(["powershell", "-NoProfile", "-NonInteractive", "-Command", sScript], "Windows speech synthesis", 120)
    if not os.path.isfile(sWav) or os.path.getsize(sWav) < 1000: raise RuntimeError("Windows speech synthesis made no sound")
    if sTo in lsSpeechVideoTargets:
        lsVideo = ["-c:v", "libvpx-vp9", "-c:a", "libopus"] if sTo == "webm" else ["-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-c:a", "aac"]
        runTool([sFfmpeg, "-nostdin", "-y", "-f", "lavfi", "-i", "color=c=black:s=1280x720:r=1", "-i", sWav, "-shortest"] + lsVideo + [sOut], "ffmpeg", 120)
    else:
        runTool([sFfmpeg, "-nostdin", "-y", "-i", sWav, sOut], "ffmpeg", 120)
    return True


def mediaConvert(sSource, sOut, sTo):
    """The media half's way for this pair, run; "" when the pair is not media's, so the table is tried."""
    sCategory = mediaCategory(sSource)
    sDir = tempfile.mkdtemp(prefix="homerMedia-")
    try:
        # SOUND AND VIDEO TO WORDS, AND VIDEO TO DESCRIBED SOUND (1.219.0), the kit's own, no other Homer app needed:
        # sound to a document is its transcript; video to a document is what is said and seen, in time order; video to
        # sound is the sound with each scene described in a pause made for it. A video that cannot be described still
        # gives its sound, as before, and the reason is logged.
        if sCategory and sTo in lsTranscriptTargets:
            mediaScriptTo(sSource, sOut, sTo, sDir)
            return "transcribe and describe (Whisper and Ollama)" if sCategory == "video" else "transcribe (Whisper)"
        if sCategory == "video" and sTo in lsAudioSources:
            try:
                mediaScriptTo(sSource, sOut, sTo, sDir); return "described sound (Whisper, Ollama and Windows speech)"
            except Exception as oError:
                say("Described sound: %s; the sound alone instead" % oError)
        if not sCategory and sTo in lsSpeechAudioTargets + lsSpeechVideoTargets and textCanBeSpoken(sSource):
            speakTo(sSource, sOut, sTo, sDir); return "speak (Windows)"
        if sCategory and sTo in lsAudioSources + lsVideoSources and (sCategory == "video" or sTo in lsAudioSources):
            sFfmpeg = ffmpegProgram()
            if not sFfmpeg: raise RuntimeError("ffmpeg is not installed")
            runTool([sFfmpeg, "-nostdin", "-y", "-i", sSource] + (["-vn"] if sTo in lsAudioSources else []) + [sOut], "ffmpeg", 240)
            return "ffmpeg"
        return ""
    finally:
        shutil.rmtree(sDir, ignore_errors=True)


def canConvert(sSource, sTarget):
    """Whether convert can make sTarget's type from sSource's: the route table, through a hub, or the media half."""
    sTo = typeOf(sTarget) if (os.path.splitext(sTarget)[1] or "/" in sTarget or os.sep in sTarget) else typeOf(sTarget.lstrip("."))
    return bool(loadTable().get(typeOf(sSource), {}).get(sTo)) or bool(hubFor(typeOf(sSource), sTo)) or mediaCan(sSource, sTo)


# RETIRED TARGETS (1.349.0), as Conversion.cs's aRetiredTargets: the Office 97 formats are read, never offered.
lsRetiredTargets = ["doc", "ppt", "xls"]


def targetsFor(sSource):
    """What a file can become, as extensions, by the same rule as Conversion.cs's targetsFor (1.220.0): the routes the
    table names for its type, and what the media half makes of it; its own type and the retired targets left out.
    Alphabetical."""
    sFrom = typeOf(sSource)
    setOut = set(t for t in loadTable().get(sFrom, {}) if t != sFrom and t not in lsRetiredTargets)
    setOut |= set(t for t in lsTranscriptTargets + lsAudioSources + lsVideoSources + lsSpeechAudioTargets + lsSpeechVideoTargets
                  if t != sFrom and t not in lsRetiredTargets and mediaCan(sSource, t))
    return sorted(setOut)


def targetsForPaths(lsPaths):
    """What EVERY one of several sources can become (1.220.0, "only offer valid conversions"), as Conversion.cs's
    targetsForPaths: one file of each type asked, a target kept only if every type reaches it, the first type's order
    kept; a type with no targets at all is passed over rather than emptying the list."""
    lsOrder, setTypes, bFirst = [], set(), True
    for sPath in lsPaths or []:
        sType = typeOf(sPath)
        if not sType or sType in setTypes: continue
        setTypes.add(sType)
        lsHere = targetsFor(sPath)
        if not lsHere:
            say("targetsForPaths: no target for .%s, so it does not narrow the list" % sType); continue
        if bFirst: lsOrder, bFirst = list(lsHere), False
        else: lsOrder = [t for t in lsOrder if t in lsHere]
    return lsOrder


# THROUGH MARKDOWN (1.90.0), as Conversion.cs does: a pair the table does not name, or whose every way fails,
# goes in two of the table's own steps through Markdown, else a web page. Each step is an ordinary route.
lsHubs = ["md", "htm", "csv"]
setIntermediates = set()


def hubFor(sFrom, sTo):
    """The hub a pair would go through, or "" when it cannot be made that way."""
    if not sFrom or not sTo or sFrom == sTo: return ""
    dTable = loadTable()
    for sHub in lsHubs:
        if sHub in (sFrom, sTo): continue
        if dTable.get(sFrom, {}).get(sHub) and dTable.get(sHub, {}).get(sTo): return sHub
    return ""


def convert(sSource, sTarget, dOptions=None):
    """Convert sSource; sTarget is a path, or a type such as "md" for a file beside the source.
    Returns {path, route, ms, skipped}. Raises with every route's reason when none works."""
    if not os.path.isfile(sSource): raise FileNotFoundError(sSource)
    if os.path.splitext(sTarget)[1] or os.sep in sTarget or "/" in sTarget:
        sOut = sTarget; sTo = typeOf(sTarget)
    else:
        sTo = sTarget.lstrip(".").lower(); sOut = os.path.splitext(sSource)[0] + "." + sTo
    # THE MEDIA HALF FIRST, as Conversion.cs's convert does (1.86.0).
    dtMedia = time.time()
    sMediaWay = mediaConvert(sSource, sOut, sTo)
    if sMediaWay:
        iMs = int((time.time() - dtMedia) * 1000)
        say("%s -> %s by %s in %d ms" % (sSource, sOut, sMediaWay, iMs))
        return {"path": sOut, "route": sMediaWay, "ms": iMs, "skipped": []}
    sTo = typeOf(sTo)
    # INIX TABLES IN ANY MARKDOWN FILE (1.452.0), as Conversion.cs's convert: a .md or .markdown source is
    # expanded first, in a copy with its own name in a folder of its own; a .md file with no inix block goes as it is.
    sExpandDir = ""
    if typeOf(sSource) == "md":
        sText = decodeText(open(sSource, "rb").read())
        bBlocks = hasInixBlock(sText)
        if bBlocks or os.path.splitext(sSource)[1].lower() != ".md":
            sExpandDir = tempfile.mkdtemp(prefix="HomerMarkdown_")
            sCopy = os.path.join(sExpandDir, os.path.splitext(os.path.basename(sSource))[0] + ".md")
            open(sCopy, "w", encoding="utf-8-sig", newline="").write(expandMarkdownText(sText) if bBlocks else sText)
            for sProblem in (lsExpandProblems if bBlocks else []): say("%s: %s" % (os.path.basename(sSource), sProblem))
            sSource = sCopy
    try: return convertSource(sSource, sOut, sTo)
    finally:
        if sExpandDir: shutil.rmtree(sExpandDir, ignore_errors=True)


def convertSource(sSource, sOut, sTo):
    """convert's middle, from an expanded source: the route, else through a hub."""
    sHub = hubFor(typeOf(sSource), sTo)
    lRoutes = loadTable().get(typeOf(sSource), {}).get(sTo)
    if not lRoutes and not sHub and typeOf(sSource) == sTo == "md":
        # .markdown to .md: the expanded copy is the result, as Conversion.cs's text fallback gives it.
        shutil.copyfile(sSource, sOut)
        return {"path": sOut, "route": "inix tables expanded", "ms": 0, "skipped": []}
    if not lRoutes and not sHub: raise ValueError("no route from .%s to .%s" % (typeOf(sSource), sTo))
    sDirect = ""
    if lRoutes:
        try: return convertByRoute(sSource, sOut, sTo, lRoutes)
        except Exception as oError:
            if not sHub: raise
            sDirect = str(oError)
            say("%s: its own route could not, so through %s -- %s" % (os.path.basename(sSource), sHub, sDirect))
    sDir = tempfile.mkdtemp(prefix="homerHub-")
    try:
        sMiddle = os.path.join(sDir, os.path.splitext(os.path.basename(sSource))[0] + "." + sHub)
        setIntermediates.add(os.path.abspath(sMiddle))
        dFirst = convertByRoute(sSource, sMiddle, sHub, loadTable()[typeOf(sSource)][sHub])
        dSecond = convertByRoute(sMiddle, sOut, sTo, loadTable()[sHub][sTo])
        return {"path": sOut, "route": dFirst["route"] + " then " + dSecond["route"] + " (through " + sHub + ")",
                "ms": dFirst["ms"] + dSecond["ms"], "skipped": dFirst["skipped"] + dSecond["skipped"]}
    except Exception as oError:
        raise RuntimeError(("%s; and through %s: %s" % (sDirect, sHub, oError)) if sDirect else str(oError))
    finally:
        setIntermediates.discard(os.path.abspath(sMiddle)) if "sMiddle" in locals() else None
        shutil.rmtree(sDir, ignore_errors=True)


def convertByRoute(sSource, sOut, sTo, lRoutes):
    """One route's ways, best first, the first whose engines are present; the middle of convert."""
    lsTried = []
    for lSteps in lRoutes:
        sName = " > ".join(e for e, _ in lSteps)
        lsMissing = [e for e, _ in lSteps if not engineAvailable(e)]
        if lsMissing: lsTried.append("%s: %s not present" % (sName, ", ".join(lsMissing))); continue
        dtStart = time.time()
        sDir = tempfile.mkdtemp(prefix="homerRoute-")
        sStage = stagingPath(sOut)
        intendFor(sStage, sOut)
        try:
            sCurrent = sSource
            for i, (sEngine, sHands) in enumerate(lSteps):
                sStepTo = sHands if (i < len(lSteps) - 1 and sHands) else sTo
                sStepOut = os.path.join(sDir, "step%d.%s" % (i, sStepTo)) if i < len(lSteps) - 1 else sStage
                dEngines[sEngine](sCurrent, sStepTo, sStepOut)
                sCurrent = sStepOut
            # Every web page in the Homer form (1.87.1), unless page or json made it already.
            if typeOf(sOut) == "htm" and lSteps[-1][0] not in ("page", "json"):
                try: pageFinish(sStage)
                except Exception as oError: say("Page form not applied to %s: %s" % (os.path.basename(sOut), oError))
            # Text in the Homer encoding (1.80.0), as Conversion.cs does: UTF-8 with a byte order mark and CRLF.
            if typeOf(sOut) in ("csv", "htm", "html", "inix", "md", "tsv", "txt"):
                sMade = decodeText(open(sStage, "rb").read()).replace("\r\n", "\n").replace("\r", "\n")
                open(sStage, "w", encoding="utf-8-sig", newline="\r\n").write(sMade)
            # Every file finished for a screen reader, then checked (1.91.0): see finishOutput. The middle file of a
            # two-step conversion is not, since the next step reads it, not a person.
            if os.path.abspath(sOut) not in setIntermediates: finishOutput(sStage)
            # FINISHED, THEN SWAPPED IN (1.94.1, from an audit by another AI). The engine's file replaced the target
            # first and was finished there, so a failure while finishing -- a full disk, an interrupted rewrite --
            # left a changed or partial file under the real name of a conversion that had failed, and the next way
            # was tried over it. Everything now happens to a staging file beside the target, with the target's own
            # extension, and one replace makes it the target only when it is whole.
            os.replace(sStage, sOut)
            iMs = int((time.time() - dtStart) * 1000)
            say("%s -> %s by %s in %d ms" % (sSource, sOut, sName, iMs))
            return {"path": sOut, "route": sName, "ms": iMs, "skipped": lsTried}
        except Exception as oError:
            lsTried.append("%s: %s" % (sName, oError))
            try: os.remove(sStage)
            except OSError: pass
        finally:
            shutil.rmtree(sDir, ignore_errors=True)
            dIntendedNames.pop(os.path.abspath(sStage), None)
    raise RuntimeError("could not convert %s to .%s: %s" % (sSource, sTo, "; ".join(lsTried)))


def decodeText(abText):
    """Text from bytes whose encoding is not promised (1.76.1): the byte order mark first, then UTF-8, then the
    Windows code page. Word's text output was the case that needed it: UTF-16 from some documents and the code
    page from others, so a bullet (0x95) or a UTF-16 mark (0xFF) failed a UTF-8 read."""
    if abText[:2] in (b"\xff\xfe", b"\xfe\xff"): return abText.decode("utf-16")
    if abText[:3] == b"\xef\xbb\xbf": return abText[3:].decode("utf-8", "replace")
    try: return abText.decode("utf-8")
    except UnicodeDecodeError: return abText.decode("cp1252", "replace")


# ---------- accessible output (1.91.0), as Conversion.cs's finishOutput ----------
#
# EVERY FILE A HOMER APP MAKES IS FINISHED FOR A SCREEN READER, THEN CHECKED. Conversion.cs explains each
# step; this is the same, rule for rule, so a Python app's file is finished as a C# app's is. Findings use
# extCheck's rule names. Header names follow the author's xlHeaders.vbs, improved: an empty top-left corner
# no longer hides a two-way table, and a header must be text.

import html as htmlModule
import locale


# THE NAME A FILE IS MADE FOR (1.94.1, from an audit by another AI). A file finished under a staging name -- this
# module's own, or a caller's such as BatCon's -- took its document title from that name. A caller names the final
# path with intendFor, and the title comes from it.
dIntendedNames = {}


def intendFor(sStage, sFinal):
    """Say that the file at sStage is being made to become sFinal, so its title comes from sFinal's name."""
    dIntendedNames[os.path.abspath(sStage)] = os.path.abspath(sFinal)


def stagingPath(sOut):
    """A free name beside sOut with sOut's own extension, for a file to be finished before it replaces sOut."""
    sRoot, sExt = os.path.splitext(sOut)
    iTry = 0
    while True:
        sStage = "%s.homer-staging%s%s" % (sRoot, "" if iTry == 0 else "-%d" % iTry, sExt)
        if not os.path.exists(sStage): return sStage
        iTry += 1


def documentTitle(sPath):
    for _ in range(5):   # a chain is followed: a caller stages its result, and the route stages that file
        if os.path.abspath(sPath) not in dIntendedNames: break
        sPath = dIntendedNames[os.path.abspath(sPath)]
    sStem = os.path.splitext(os.path.basename(sPath))[0].replace("_", " ").strip()
    return sStem or "Untitled"


def documentLanguage():
    try:
        sName = locale.getlocale()[0] or ""
    except Exception:
        sName = ""
    sName = sName.split(".")[0].replace("_", "-")
    return sName if re.match(r"^[a-z]{2}-[A-Z]{2}$", sName) else "en-US"


def documentAuthor():
    return os.environ.get("USERNAME") or os.environ.get("USER") or ""


def xmlEscape(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def xmlText(s):
    return htmlModule.unescape(s or "")


def readPackage(sPath):
    with zipfile.ZipFile(sPath) as oZip:
        lsOrder = oZip.namelist()
        dParts = {s: oZip.read(s) for s in lsOrder}
    return lsOrder, dParts


def writePackage(sPath, lsOrder, dParts):
    sTemp = sPath + ".finishing"
    with zipfile.ZipFile(sTemp, "w", zipfile.ZIP_DEFLATED) as oZip:
        for sName in lsOrder:
            oZip.writestr(sName, dParts[sName], zipfile.ZIP_STORED if sName == "mimetype" else zipfile.ZIP_DEFLATED)
    os.replace(sTemp, sPath)


def partText(dParts, sName):
    return dParts[sName].decode("utf-8", "replace").lstrip("\ufeff") if sName in dParts else ""


def setPart(dParts, lsOrder, sName, sText):
    if sName not in dParts: lsOrder.append(sName)
    dParts[sName] = sText.encode("utf-8")


def ensureCoreProperties(dParts, lsOrder, sTitle, lsFindings):
    sCore = partText(dParts, "docProps/core.xml")
    if not sCore:
        sCore = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                 'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"></cp:coreProperties>')
        sTypes = partText(dParts, "[Content_Types].xml")
        if "/docProps/core.xml" not in sTypes:
            setPart(dParts, lsOrder, "[Content_Types].xml", sTypes.replace("</Types>", '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>'))
        sRels = partText(dParts, "_rels/.rels")
        if "core-properties" not in sRels:
            setPart(dParts, lsOrder, "_rels/.rels", sRels.replace("</Relationships>", '<Relationship Id="rIdHomerCore" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>'))
    for sTag, sValue, sRule in (("dc:title", sTitle, "MissingDocumentTitle"), ("dc:creator", documentAuthor(), "MissingAuthor"), ("dc:language", documentLanguage(), "MissingDocumentLanguage")):
        oHas = re.search("<" + sTag + r"(?:\s[^>]*)?>(.*?)</" + sTag + ">", sCore, re.S)
        if oHas and xmlText(oHas.group(1)).strip(): continue
        if not sValue: lsFindings.append(sRule + ": left blank, nothing to fill it with"); continue
        sElement = "<%s>%s</%s>" % (sTag, xmlEscape(sValue), sTag)
        if oHas: sCore = sCore[:oHas.start()] + sElement + sCore[oHas.end():]
        else: sCore = re.sub("<" + sTag + r"\s*/>", "", sCore).replace("</cp:coreProperties>", sElement + "</cp:coreProperties>")
        lsFindings.append("%s: fixed, %s set to %s" % (sRule, sTag, sValue))
    setPart(dParts, lsOrder, "docProps/core.xml", sCore)


def finishOffice(sPath, sKind, lsFindings):
    lsOrder, dParts = readPackage(sPath)
    sTitle = ""
    if sKind == "word":
        sBody = partText(dParts, "word/document.xml")
        for oPara in re.finditer(r"<w:p\b.*?</w:p>", sBody, re.S):
            oStyle = re.search(r'<w:pStyle w:val="([^"]+)"', oPara.group(0))
            if not oStyle: continue
            sStyle = oStyle.group(1).lower()
            if sStyle != "title" and not sStyle.startswith("heading"): continue
            sText = "".join(xmlText(m.group(1)) for m in re.finditer(r"<w:t\b[^>]*>(.*?)</w:t>", oPara.group(0), re.S)).strip()
            if sText: sTitle = sText; break
        sTabled = finishWordTables(sBody, lsFindings)
        if sTabled != sBody: setPart(dParts, lsOrder, "word/document.xml", sTabled); sBody = sTabled
        if not re.search(r'<w:pStyle w:val="(?:[Hh]eading|Title)', sBody): lsFindings.append("NoHeadings: the document has no headings, so a screen reader cannot move by them")
        for oPicture in re.finditer(r"<wp:docPr\b[^>]*>", sBody):
            if not re.search(r'\bdescr="[^"]+"', oPicture.group(0)): lsFindings.append("MissingAltText: a picture has no alternative text")
        sStyles = partText(dParts, "word/styles.xml")
        oDefault = re.search(r"<w:rPrDefault>\s*<w:rPr>(.*?)</w:rPr>", sStyles, re.S)
        if oDefault and "<w:lang" not in oDefault.group(1):
            sStyles = sStyles[:oDefault.start(1)] + oDefault.group(1) + '<w:lang w:val="%s"/>' % documentLanguage() + sStyles[oDefault.end(1):]
            setPart(dParts, lsOrder, "word/styles.xml", sStyles)
            lsFindings.append("MissingLanguage: fixed, the default style's language set to " + documentLanguage())
    else:
        for sName in list(lsOrder):
            if not re.match(r"^ppt/slides/slide\d+\.xml$", sName): continue
            sSlide = partText(dParts, sName)
            oTitle = re.search(r'<p:sp>(?:(?!</p:sp>).)*?type="(?:ctrTitle|title)".*?</p:sp>', sSlide, re.S)
            if not oTitle: lsFindings.append("SlideMissingTitle: %s has no title" % os.path.splitext(os.path.basename(sName))[0])
            elif not sTitle: sTitle = "".join(xmlText(m.group(1)) for m in re.finditer(r"<a:t>(.*?)</a:t>", oTitle.group(0), re.S)).strip()
            for oPicture in re.finditer(r"<p:pic>.*?</p:pic>", sSlide, re.S):
                if not re.search(r'<p:cNvPr\b[^>]*\bdescr="[^"]+"', oPicture.group(0)):
                    lsFindings.append("MissingAltText: a picture on %s has no alternative text" % os.path.splitext(os.path.basename(sName))[0])
    ensureCoreProperties(dParts, lsOrder, sTitle or documentTitle(sPath), lsFindings)
    writePackage(sPath, lsOrder, dParts)


def finishEpub(sPath, lsFindings):
    lsOrder, dParts = readPackage(sPath)
    for sName in lsOrder:
        if not sName.lower().endswith(".opf"): continue
        sOpf = partText(dParts, sName); sWas = sOpf
        oTitle = re.search(r"<dc:title\b[^>]*>(.*?)</dc:title>", sOpf, re.S)
        if not oTitle or not xmlText(oTitle.group(1)).strip() or xmlText(oTitle.group(1)).strip().upper() == "UNTITLED":
            # The book's first heading, as a Word file's title is found, else the file's name.
            sBookTitle = ""
            for sPage in lsOrder:
                if not re.search(r"\.x?html?$", sPage, re.I): continue
                oHeading = re.search(r'<h1\b(?![^>]*class="title")[^>]*>(.*?)</h1>', partText(dParts, sPage), re.S | re.I)
                if oHeading:
                    sBookTitle = xmlText(re.sub(r"<[^>]+>", "", oHeading.group(1))).strip()
                    # Pandoc's own title page says UNTITLED when the source had no title, so that heading is no title.
                    if sBookTitle.upper() == "UNTITLED": sBookTitle = ""
                    if sBookTitle: break
            sBookTitle = sBookTitle or documentTitle(sPath)
            sElement = '<dc:title id="epub-title-1">%s</dc:title>' % xmlEscape(sBookTitle)
            sOpf = sOpf[:oTitle.start()] + sElement + sOpf[oTitle.end():] if oTitle else sOpf.replace("</metadata>", sElement + "</metadata>")
            lsFindings.append("MissingTitle: fixed, the book's title set to " + sBookTitle)
        if not re.search(r"<dc:language\b[^>]*>\s*\S", sOpf):
            sOpf = re.sub(r"<dc:language\b[^>]*>\s*</dc:language>|<dc:language\s*/>", "", sOpf).replace("</metadata>", "<dc:language>%s</dc:language></metadata>" % documentLanguage())
            lsFindings.append("MissingLanguage: fixed, the book's language set to " + documentLanguage())
        # EPUB Accessibility 1.1 metadata (1.92.2, from GLOW), as Conversion.cs: added only where there is none.
        if "schema:accessMode" not in sOpf:
            # Pictures are claimed to have text alternatives only when every one has (1.92.4, from MyBooks' buildBooks).
            lsImages = [m for s in lsOrder if re.search(r"\.x?html?$", s, re.I) for m in re.findall(r"<img\b[^>]*>", partText(dParts, s), re.I)]
            bPictures = bool(lsImages)
            bDescribed = bPictures and all(re.search(r'\balt="[^"]*\S[^"]*"', m, re.I) for m in lsImages)
            lsMeta = ['<meta property="schema:accessMode">textual</meta>']
            if bPictures: lsMeta.append('<meta property="schema:accessMode">visual</meta>')
            lsMeta += ['<meta property="schema:accessModeSufficient">%s</meta>' % ("textual,visual" if bPictures and not bDescribed else "textual"), '<meta property="schema:accessibilityFeature">structuralNavigation</meta>']
            if re.search(r'properties="[^"]*\bnav\b', sOpf): lsMeta.append('<meta property="schema:accessibilityFeature">tableOfContents</meta>')
            if bDescribed: lsMeta.append('<meta property="schema:accessibilityFeature">alternativeText</meta>')
            lsMeta += ['<meta property="schema:accessibilityHazard">none</meta>',
                       '<meta property="schema:accessibilitySummary">Made by a Homer program from a document: its text can be read throughout, and its headings and table of contents can be moved by.%s</meta>' % ((" Every picture has a text alternative." if bDescribed else " Some pictures are not yet described in text.") if bPictures else "")]
            sOpf = sOpf.replace("</metadata>", "".join(lsMeta) + "</metadata>")
            lsFindings.append("EpubAccessibilityMetadata: fixed, access modes, features, hazards and a summary added")
        if sOpf != sWas: setPart(dParts, lsOrder, sName, sOpf)
    writePackage(sPath, lsOrder, dParts)


# FROM COMMUNITY-ACCESS'S MARKDOWN SKILLS (1.426.0), as Quality.cs's emoji, introductions and anchors: emoji in a
# heading, as a bullet or in a run; a Mermaid diagram or a table with nothing to introduce it; a link to an anchor
# no heading has, worked out the way Pandoc makes identifiers; and the same link words for two places.
def isEmoji(iCode):
    if 0x1F3FB <= iCode <= 0x1F3FF: return False
    return 0x1F300 <= iCode <= 0x1FAFF or 0x2600 <= iCode <= 0x27BF or 0x1F1E6 <= iCode <= 0x1F1FF


def emojiRun(sText):
    """The longest run of emoji, one for a sequence joined by a zero-width joiner, passing over spaces, variation
    selectors and skin tones."""
    iBest = iRun = 0; bJoined = False
    for sChar in sText:
        iCode = ord(sChar)
        if iCode == 0x200D: bJoined = True; continue
        if iCode in (0xFE0E, 0xFE0F, 0x20) or 0x1F3FB <= iCode <= 0x1F3FF: continue
        if isEmoji(iCode):
            if not bJoined: iRun += 1
            iBest = max(iBest, iRun)
        else: iRun = 0
        bJoined = False
    return iBest


def pandocId(sHeading):
    """The identifier Pandoc gives a heading, before it makes repeats unique."""
    oExplicit = re.search(r"\{#([^\s}]+)[^}]*\}\s*$", sHeading)
    if oExplicit: return oExplicit.group(1)
    sText = re.sub(r"\{[^}]*\}\s*$", "", sHeading)
    sText = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", sText)
    # Pandoc's own reading first: a backslash and letters is a raw TeX command, dropped; smart typography turns
    # ---, -- and ... into dashes and an ellipsis, which the identifier then drops.
    sText = re.sub(r"\\[A-Za-z]+", "", sText).replace("---", "").replace("--", "").replace("...", "")
    sText = re.sub(r"<[^>]+>", "", sText).replace("`", "").replace("*", "").replace("\\", "")
    sText = re.sub(r"(?<!\w)_+|_+(?!\w)", "", sText)
    sId = "".join(c.lower() if (c.isalnum() or c in "_-.") else (" " if c.isspace() else "") for c in sText)
    sId = re.sub(r"\s+", "-", sId.strip())
    sId = re.sub(r"^[^a-zA-ZÀ-￿]+", "", sId) if not sId[:1].isalpha() else sId
    while sId and not sId[0].isalpha(): sId = sId[1:]
    return sId or "section"


def markdownExtras(sText, lsFindings):
    lsLines = sText.split("\n")
    iStart = 0
    if lsLines and lsLines[0].strip() == "---":
        for iAt in range(1, len(lsLines)):
            if lsLines[iAt].strip() in ("---", "..."): iStart = iAt + 1; break
    reFence = re.compile(r"^(`{3,}|~{3,})")
    reSeparator = re.compile(r"^\|?[\s\-:]+(\|[\s\-:]+)+\|?\s*$")

    def previousProse(iAt):
        for iBack in range(iAt - 1, iStart - 1, -1):
            sBack = lsLines[iBack].strip()
            if not sBack or sBack.startswith(("<details", "<summary", "</summary")): continue
            return iBack
        return -1

    def introduces(iAt):
        if iAt < 0: return False
        sBack = lsLines[iAt].strip()
        return not (sBack.startswith(("#", "|")) or reFence.match(sBack) or sBack == "---")

    setIds, dUsed, bFence = set(), {}, False
    for sLine in lsLines[iStart:]:
        sTrim = sLine.strip()
        if reFence.match(sTrim): bFence = not bFence; continue
        if bFence: continue
        for oId in re.finditer(r'\{#([^\s}]+)|\bid="([^"]+)"', sLine): setIds.add(oId.group(1) or oId.group(2))
        oHeading = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", sTrim)
        if not oHeading: continue
        sBase = pandocId(oHeading.group(1))
        if sBase in dUsed: setIds.add("%s-%d" % (sBase, dUsed[sBase])); dUsed[sBase] += 1
        else: setIds.add(sBase); dUsed[sBase] = 1

    dTargets, setReported, bFence, iAt = {}, set(), False, iStart
    while iAt < len(lsLines):
        sLine = lsLines[iAt]; sTrim = sLine.strip(); iLine = iAt + 1
        if reFence.match(sTrim):
            if not bFence and re.match(r"^(`{3,}|~{3,})\s*\{?\s*\.?mermaid\b", sTrim, re.I) and not introduces(previousProse(iAt)):
                lsFindings.append("DiagramWithoutDescription: line %d, a Mermaid diagram has no description before it, so a screen reader meets only its source" % iLine)
            bFence = not bFence; iAt += 1; continue
        if bFence: iAt += 1; continue
        sProse = re.sub(r"`[^`]*`", "", sLine)
        oItem = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.)", sLine)
        if re.match(r"^#{1,6}\s", sTrim) and emojiRun(sProse):
            lsFindings.append("EmojiInHeading: line %d, a heading holds an emoji, whose whole name is spoken at every move by headings" % iLine)
        elif oItem and isEmoji(ord(oItem.group(1))):
            lsFindings.append("EmojiBullet: line %d, a list item begins with an emoji, so its name is spoken before the item's words" % iLine)
        elif emojiRun(sProse) >= 2:
            lsFindings.append("EmojiSequence: line %d, two or more emoji in a row are spoken as a string of names" % iLine)
        for oLink in re.finditer(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)", sProse):
            sWords = re.sub(r"[*_`]", "", oLink.group(1)).strip(); sTarget = oLink.group(2)
            if sTarget.startswith("#") and len(sTarget) > 1 and urllib.parse.unquote(sTarget[1:]) not in setIds:
                lsFindings.append("BrokenAnchorLink: line %d, the link %r points to %s, which no heading has" % (iLine, sWords, sTarget))
            if not sWords or sWords.startswith("!["): continue
            sKey = sWords.lower()
            if sKey in dTargets:
                if dTargets[sKey].lower() != sTarget.lower() and sKey not in setReported:
                    setReported.add(sKey)
                    lsFindings.append("SameLinkTextDifferentTargets: line %d, the link words %r lead to two different places" % (iLine, sWords))
            else: dTargets[sKey] = sTarget
        if sTrim.startswith("|") and iAt + 1 < len(lsLines) and reSeparator.match(lsLines[iAt + 1].strip()) and not (iAt > 0 and lsLines[iAt - 1].strip().startswith("|")):
            iEnd = iAt + 1
            while iEnd + 1 < len(lsLines) and lsLines[iEnd + 1].strip().startswith("|"): iEnd += 1
            iAfter = iEnd + 1
            while iAfter < len(lsLines) and not lsLines[iAfter].strip(): iAfter += 1
            bCaption = iAfter < len(lsLines) and re.match(r"^(Table)?:\s+\S", lsLines[iAfter].strip())
            if not bCaption and not introduces(previousProse(iAt)):
                lsFindings.append("TableWithoutIntroduction: line %d, a table has no sentence before it or caption after it saying what its rows are" % iLine)
            iAt = iEnd + 1; continue
        iAt += 1


def finishMarkdown(sPath, lsFindings):
    sText = decodeText(open(sPath, "rb").read()).replace("\r\n", "\n")
    iLast = 0; bHeading = False
    for oHeading in re.finditer(r"^(#{1,6})[ \t]+\S", sText, re.M):
        iLevel = len(oHeading.group(1))
        if iLast and iLevel > iLast + 1: lsFindings.append("SkippedHeadingLevel: a level %d heading follows a level %d" % (iLevel, iLast))
        iLast = iLevel; bHeading = True
    if not bHeading: lsFindings.append("NoHeadings: the document has no headings, so a screen reader cannot move by them")
    iTop = len(re.findall(r"^#[ \t]+\S", re.sub(r"(?ms)^(```|~~~).*?^\1", "", sText), re.M))
    if iTop > 1: lsFindings.append("MultipleTopHeadings: the document has %d top-level headings; a document has one, its title" % iTop)
    if re.search(r"!\[\s*\]\(", sText): lsFindings.append("MissingAltText: a picture has no alternative text")
    markdownExtras(sText, lsFindings)
    if not sText.startswith("---\n"):
        oFirst = re.search(r"^#[ \t]+(.+)$", sText, re.M)
        sTitle = oFirst.group(1).strip() if oFirst else documentTitle(sPath)
        sText = '---\ntitle: "%s"\nlang: %s\n---\n\n' % (sTitle.replace("\\", "\\\\").replace('"', '\\"'), documentLanguage()) + sText
        open(sPath, "w", encoding="utf-8-sig", newline="\r\n").write(sText)
        lsFindings.append("NoYamlFrontMatter: fixed, title and lang added")


def checkPdfTags(sPath, lsFindings):
    """Whether a PDF carries tags (1.92.0, from IsTagged in KeyLine), as Conversion.cs's checkPdfTags."""
    sBytes = open(sPath, "rb").read().decode("latin-1")
    bTree = "/StructTreeRoot" in sBytes; bMarked = bool(re.search(r"/Marked\s*true", sBytes))
    if not bTree or not bMarked:
        lsFindings.append("UntaggedPdf: no %s was found, so a screen reader may read it as plain text; listen to it to be sure" % ("structure tree" if not bTree else "marked-content flag"))
    if not re.search(r"/Lang\s*\(", sBytes): lsFindings.append("MissingDocumentLanguage: the PDF names no language")
    # A title and bookmarks (1.92.2, from GLOW), as Conversion.cs.
    if not re.search(r"/Title\s*(?:\(\s*[^)\s]|<\s*[0-9A-Fa-f]{4})", sBytes) and not re.search(r"<dc:title>\s*<rdf:Alt>\s*<rdf:li[^>]*>\s*[^<\s]", sBytes):
        lsFindings.append("MissingDocumentTitle: the PDF has no title, so a reader announces its file name")
    if "/Outlines" not in sBytes: lsFindings.append("NoBookmarks: the PDF has no bookmarks to move by its headings")
    # The title shown, and pictures described (1.218.0, from Vispero's guide to testing PDFs): without
    # /DisplayDocTitle true a viewer shows the file's name in place of its title; a figure tag with no /Alt is a
    # picture a screen reader passes over in silence.
    if not re.search(r"/DisplayDocTitle\s*true", sBytes): lsFindings.append("TitleNotDisplayed: the PDF does not ask viewers to show its title in place of its file name")
    iFigures = len(re.findall(r"/S\s*/Figure\b", sBytes)); iAlts = len(re.findall(r"/Alt\s*[(<]", sBytes))
    if iFigures > iAlts: lsFindings.append("FigureWithoutAlt: %d of %d pictures have no alternative text" % (iFigures - iAlts, iFigures))


def checkPage(sPath, lsFindings):
    sHtml = decodeText(open(sPath, "rb").read())
    for oImage in re.finditer(r"<img\b[^>]*>", sHtml, re.I):
        if not re.search(r'\balt="', oImage.group(0), re.I): lsFindings.append("MissingAltText: a picture has no alternative text")
    if not re.search(r'<html\b[^>]*\blang="[^"]+"', sHtml, re.I): lsFindings.append("MissingDocumentLanguage: the page names no language")


def cellPosition(sRef):
    oRef = re.match(r"^\$?([A-Za-z]+)\$?(\d+)$", sRef)
    if not oRef: return None
    iColumn = 0
    for c in oRef.group(1).upper(): iColumn = iColumn * 26 + (ord(c) - ord("A") + 1)
    return int(oRef.group(2)), iColumn


def columnName(iColumn):
    sName = ""
    while iColumn > 0:
        iRest = (iColumn - 1) % 26; sName = chr(ord("A") + iRest) + sName; iColumn = (iColumn - 1) // 26
    return sName


def findRegions(dText):
    """[top, left, bottom, right] rectangles, as Excel's CurrentRegion gives them."""
    lRegions = []; setSeen = set()
    for tStart in dText:
        if tStart in setSeen: continue
        lBox = [tStart[0], tStart[1], tStart[0], tStart[1]]
        lQueue = [tStart]; setSeen.add(tStart)
        while lQueue:
            iRow, iColumn = lQueue.pop()
            lBox = [min(lBox[0], iRow), min(lBox[1], iColumn), max(lBox[2], iRow), max(lBox[3], iColumn)]
            for iDown in (-1, 0, 1):
                for iAcross in (-1, 0, 1):
                    tNear = (iRow + iDown, iColumn + iAcross)
                    if tNear in dText and tNear not in setSeen: setSeen.add(tNear); lQueue.append(tNear)
        lRegions.append(lBox)
    bMerged = True
    while bMerged:
        bMerged = False
        for i in range(len(lRegions)):
            for j in range(i + 1, len(lRegions)):
                a, b = lRegions[i], lRegions[j]
                if a[1] - 1 <= b[3] and b[1] - 1 <= a[3] and a[0] - 1 <= b[2] and b[0] - 1 <= a[2]:
                    lRegions[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del lRegions[j]; bMerged = True; break
            if bMerged: break
    return sorted(lRegions)


def labelsRun(dText, setIsText, iRow, iColumn, iDown, iAcross, iCount):
    if iCount < 1: return False
    setSeen = set()
    for i in range(iCount):
        tKey = (iRow + i * iDown, iColumn + i * iAcross)
        sValue = dText.get(tKey)
        if sValue is None or tKey not in setIsText or sValue.lower() in setSeen: return False
        setSeen.add(sValue.lower())
    return True


def headerStem(lBox, dText, setIsText):
    iTop, iLeft, iBottom, iRight = lBox
    if iBottom - iTop < 1 or iRight - iLeft < 1: return ""
    bCorner = (iTop, iLeft) in dText
    iFirstColumn = iLeft if bCorner else iLeft + 1
    iFirstRow = iTop if bCorner else iTop + 1
    bColumns = labelsRun(dText, setIsText, iTop, iFirstColumn, 0, 1, iRight - iFirstColumn + 1)
    bRows = labelsRun(dText, setIsText, iFirstRow, iLeft, 1, 0, iBottom - iFirstRow + 1)
    return "Title" if bColumns and bRows else "ColumnTitle" if bColumns else "RowTitle" if bRows else ""


# ---- a workbook laid out for reading (1.91.1, from xlFormat.vbs in KeyLine), as Conversion.cs ----
iWidestColumn = 40
sReadingStyles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font><font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top"/></xf>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def addReadingStyles(dParts, lsOrder):
    setPart(dParts, lsOrder, "xl/styles.xml", sReadingStyles)
    sTypes = partText(dParts, "[Content_Types].xml")
    if "/xl/styles.xml" not in sTypes:
        setPart(dParts, lsOrder, "[Content_Types].xml", sTypes.replace("</Types>", '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>'))
    sRels = partText(dParts, "xl/_rels/workbook.xml.rels")
    if '/styles"' not in sRels:
        setPart(dParts, lsOrder, "xl/_rels/workbook.xml.rels", sRels.replace("</Relationships>", '<Relationship Id="rIdHomerStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'))


def layOutSheet(sXml, dText, setHeaderRows):
    dWidest = {}
    for (iRow, iColumn), sValue in dText.items():
        iLongest = max(len(s) for s in sValue.replace("\r", "").split("\n"))
        if iLongest > dWidest.get(iColumn, -1): dWidest[iColumn] = iLongest
    if "<cols>" not in sXml and dWidest:
        sCols = "<cols>" + "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (c, c, min(max(dWidest[c], 6), iWidestColumn) + 2) for c in sorted(dWidest)) + "</cols>"
        iData = sXml.find("<sheetData")
        if iData >= 0: sXml = sXml[:iData] + sCols + sXml[iData:]
    def styled(oCell):
        sAttributes = oCell.group(1)
        oRef = re.search(r'\br="([^"]+)"', sAttributes)
        tPosition = cellPosition(oRef.group(1)) if oRef else None
        if not tPosition or re.search(r'\bs="', sAttributes): return oCell.group(0)
        sStyle = "1" if tPosition[0] in setHeaderRows else "2" if dWidest.get(tPosition[1], 0) > iWidestColumn else ""
        if not sStyle: return oCell.group(0)
        return "<c" + sAttributes + ' s="%s"' % sStyle + oCell.group(0)[2 + len(sAttributes):]
    return re.sub(r"<c\b([^>]*?)(?:/>|>(.*?)</c>)", styled, sXml, flags=re.S)


# ---- tables in a Word file (1.91.1, from docxIt's FormatTables in KeyLine), as Conversion.cs ----
def wordCells(sRow):
    return ["".join(xmlText(t) for t in re.findall(r"<w:t\b[^>]*>(.*?)</w:t>", m, re.S)).strip() for m in re.findall(r"<w:tc>.*?</w:tc>", sRow, re.S)]


def uniqueText(lsValues):
    if not lsValues: return False
    setSeen = set()
    for sValue in lsValues:
        try:
            float(sValue); return False
        except ValueError: pass
        if not sValue or sValue.lower() in setSeen: return False
        setSeen.add(sValue.lower())
    return True


def finishWordTables(sBody, lsFindings):
    lsIds = [int(s) for s in re.findall(r'<w:bookmarkStart\b[^>]*\bw:id="(\d+)"', sBody)]
    dState = {"table": 0, "bookmark": max(lsIds) if lsIds else 0}
    setNames = set(s.lower() for s in re.findall(r'<w:bookmarkStart\b[^>]*\bw:name="([^"]+)"', sBody))
    def finished(oTable):
        dState["table"] += 1; iTable = dState["table"]
        sTable = oTable.group(0)
        lsRows = re.findall(r"<w:tr\b.*?</w:tr>", sTable, re.S)
        if len(lsRows) < 2: return sTable
        bColumns = uniqueText(wordCells(lsRows[0]))
        bRows = uniqueText([(wordCells(r) or [""])[0] for r in lsRows[1:]])
        if not bColumns:
            lsFindings.append("TableMissingHeaderRow: table %d has no first row of distinct headers" % iTable); return sTable
        sRow = lsRows[0]
        if "<w:tblHeader" not in sRow:
            sNewRow = sRow.replace("<w:trPr>", "<w:trPr><w:tblHeader/>", 1) if "<w:trPr>" in sRow else re.sub(r"^<w:tr\b[^>]*>", lambda m: m.group(0) + "<w:trPr><w:tblHeader/></w:trPr>", sRow)
            sTable = sTable.replace(sRow, sNewRow); sRow = sNewRow
            lsFindings.append("TableMissingHeaderRow: fixed, table %d's first row marked as its header row" % iTable)
        sTable = re.sub(r"<w:tblLook\b[^>]*/>", lambda m: m.group(0) if 'w:firstRow="1"' in m.group(0) else re.sub(r'\s*w:firstRow="[^"]*"', "", m.group(0)).replace("<w:tblLook", '<w:tblLook w:firstRow="1"'), sTable)
        if re.search(r'<w:bookmarkStart\b[^>]*\bw:name="(?:Column|Row)?Title', sTable, re.I): return sTable
        sStem = "Title" if bRows else "ColumnTitle"
        iNumber = 1
        while ("%s%02d" % (sStem, iNumber)).lower() in setNames: iNumber += 1
        sName = "%s%02d" % (sStem, iNumber); setNames.add(sName.lower())
        dState["bookmark"] += 1
        oFirstPara = re.search(r"<w:p\b[^>]*>(?:<w:pPr>.*?</w:pPr>)?", sRow, re.S)
        if not oFirstPara: return sTable
        sMarked = sRow[:oFirstPara.end()] + '<w:bookmarkStart w:id="%d" w:name="%s"/><w:bookmarkEnd w:id="%d"/>' % (dState["bookmark"], sName, dState["bookmark"]) + sRow[oFirstPara.end():]
        lsFindings.append("Header names: bookmark %s in table %d" % (sName, iTable))
        return sTable.replace(sRow, sMarked)
    return re.sub(r"<w:tbl>.*?</w:tbl>", finished, sBody, flags=re.S)


def finishXlsx(sPath, lsFindings):
    lsOrder, dParts = readPackage(sPath)
    sBook = partText(dParts, "xl/workbook.xml")
    # A workbook with no styles of its own is laid out for reading, as xlFormat did; any other is left as formatted.
    bFresh = "xl/styles.xml" not in dParts
    if bFresh: addReadingStyles(dParts, lsOrder)
    sBookRels = partText(dParts, "xl/_rels/workbook.xml.rels")
    lsShared = ["".join(xmlText(t) for t in re.findall(r"<t\b[^>]*>(.*?)</t>", m, re.S)) for m in re.findall(r"<si>(.*?)</si>", partText(dParts, "xl/sharedStrings.xml"), re.S)]
    setNames = set(); setNamedCells = set()
    for sAttrs, sRef in re.findall(r"<definedName\b([^>]*)>(.*?)</definedName>", sBook, re.S):
        oName = re.search(r'\bname="([^"]+)"', sAttrs)
        if oName: setNames.add(oName.group(1).lower())
        setNamedCells.add(xmlText(sRef).replace("'", "").strip().lower())
    lsSheets = re.findall(r"<sheet\b[^>]*/>", sBook)
    lsNewNames = []
    for sSheetTag in lsSheets:
        sSheetName = xmlText(re.search(r'\bname="([^"]*)"', sSheetTag).group(1))
        sRid = re.search(r'\br:id="([^"]*)"', sSheetTag).group(1)
        oRel = re.search(r'<Relationship\b[^>]*\bId="%s"[^>]*>' % re.escape(sRid), sBookRels)
        sTarget = re.search(r'\bTarget="([^"]*)"', oRel.group(0)).group(1) if oRel else ""
        sPart = sTarget.lstrip("/") if sTarget.startswith("/") else "xl/" + sTarget
        sXml = partText(dParts, sPart)
        if not sXml: continue
        if len(lsSheets) == 1 and re.match(r"^(Sheet\d*|Data)$", sSheetName) and "<f" not in sXml and not setNames:
            sNewName = re.sub(r"[\[\]:*?/\\]", " ", documentTitle(sPath)).strip()[:31].strip()
            if sNewName and sNewName != sSheetName:
                sBook = sBook.replace(sSheetTag, sSheetTag.replace('name="%s"' % xmlEscape(sSheetName), 'name="%s"' % xmlEscape(sNewName)))
                lsFindings.append("DefaultSheetName: fixed, %s renamed %s" % (sSheetName, sNewName)); sSheetName = sNewName
        if "<mergeCell " in sXml: lsFindings.append("MergedCells: %s has merged cells, which screen readers announce poorly" % sSheetName)
        dText = {}; setIsText = set()
        for sAttrs, sInner in re.findall(r"<c\b([^>]*?)(?:/>|>(.*?)</c>)", sXml, re.S):
            dAttrs = dict(re.findall(r'\b([A-Za-z:]+)="([^"]*)"', sAttrs))
            sRef, sType = dAttrs.get("r", ""), dAttrs.get("t", "")
            if not sRef or not sInner: continue
            if sType == "inlineStr": sValue = "".join(xmlText(t) for t in re.findall(r"<t\b[^>]*>(.*?)</t>", sInner, re.S))
            else:
                oV = re.search(r"<v>(.*?)</v>", sInner, re.S)
                if not oV: continue
                sValue = xmlText(oV.group(1))
                if sType == "s": sValue = lsShared[int(sValue)] if sValue.isdigit() and int(sValue) < len(lsShared) else ""
            if not sValue.strip(): continue
            tPosition = cellPosition(sRef)
            if not tPosition: continue
            dText[tPosition] = sValue.strip()
            if sType in ("s", "inlineStr", "str"): setIsText.add(tPosition)
        bFrozen = "<pane " in sXml
        setHeaderRows = set()
        for lBox in findRegions(dText):
            sStem = headerStem(lBox, dText, setIsText)
            if sStem in ("ColumnTitle", "Title"): setHeaderRows.add(lBox[0])
            if sStem in ("", "RowTitle"):
                iBlank = sum(1 for c in range(lBox[1] + 1, lBox[3] + 1) if (lBox[0], c) not in dText)
                iTextual = sum(1 for c in range(lBox[1] + 1, lBox[3] + 1) if (lBox[0], c) in setIsText)
                if iBlank and iTextual >= iBlank and lBox[2] > lBox[0]:
                    lsFindings.append("BlankOrGenericColumnHeader: %s row %d has %d %s without a header; each was kept" % (sSheetName, lBox[0], iBlank, "column" if iBlank == 1 else "columns"))
            if not sStem: continue
            sCell = "$%s$%d" % (columnName(lBox[1]), lBox[0])
            if (sSheetName + "!" + sCell).lower() in setNamedCells: continue
            iNumber = 1
            while ("%s%02d" % (sStem, iNumber)).lower() in setNames: iNumber += 1
            sName = "%s%02d" % (sStem, iNumber); setNames.add(sName.lower())
            lsNewNames.append('<definedName name="%s">%s</definedName>' % (sName, xmlEscape("'%s'!%s" % (sSheetName.replace("'", "''"), sCell))))
            lsFindings.append("Header names: %s for %s %s%d:%s%d" % (sName, sSheetName, columnName(lBox[1]), lBox[0], columnName(lBox[3]), lBox[2]))
            if not bFrozen:
                iYSplit = lBox[0] if sStem != "RowTitle" else 0
                iXSplit = lBox[1] if sStem != "ColumnTitle" else 0
                sPane = ("<pane" + (' xSplit="%d"' % iXSplit if iXSplit else "") + (' ySplit="%d"' % iYSplit if iYSplit else "")
                         + ' topLeftCell="%s%d" activePane="%s" state="frozen"/>' % (columnName(iXSplit + 1), iYSplit + 1, "bottomRight" if iXSplit and iYSplit else "bottomLeft" if iYSplit else "topRight"))
                oView = re.search(r"<sheetView\b[^>]*?(/?)>", sXml)
                if oView and oView.group(1) == "/": sXml = sXml[:oView.start()] + oView.group(0)[:-2] + ">" + sPane + "</sheetView>" + sXml[oView.end():]
                elif oView: sXml = sXml[:oView.end()] + sPane + sXml[oView.end():]
                else:
                    oBefore = re.search(r"<(?:sheetFormatPr|cols|sheetData)\b", sXml)
                    if oBefore: sXml = sXml[:oBefore.start()] + '<sheetViews><sheetView workbookViewId="0">' + sPane + "</sheetView></sheetViews>" + sXml[oBefore.start():]
                bFrozen = True
                setPart(dParts, lsOrder, sPart, sXml)
        if bFresh:
            sXml = layOutSheet(sXml, dText, setHeaderRows)
            setPart(dParts, lsOrder, sPart, sXml)
    if lsNewNames:
        sNew = "".join(lsNewNames)
        if "</definedNames>" in sBook: sBook = sBook.replace("</definedNames>", sNew + "</definedNames>")
        elif re.search(r"<definedNames\s*/>", sBook): sBook = re.sub(r"<definedNames\s*/>", "<definedNames>" + sNew + "</definedNames>", sBook)
        else: sBook = sBook.replace("</sheets>", "</sheets><definedNames>" + sNew + "</definedNames>")
    setPart(dParts, lsOrder, "xl/workbook.xml", sBook)
    ensureCoreProperties(dParts, lsOrder, documentTitle(sPath), lsFindings)
    writePackage(sPath, lsOrder, dParts)


def finishOutput(sPath):
    """The step every route ends with. Never fails a conversion: a finishing problem is said and logged."""
    sType = typeOf(sPath); lsFindings = []
    try:
        if sType == "xlsx": finishXlsx(sPath, lsFindings)
        elif sType == "docx": finishOffice(sPath, "word", lsFindings)
        elif sType == "pptx": finishOffice(sPath, "ppt", lsFindings)
        elif sType == "epub": finishEpub(sPath, lsFindings)
        elif sType == "md": finishMarkdown(sPath, lsFindings)
        elif sType == "htm": checkPage(sPath, lsFindings)
        elif sType == "pdf":
            # WHAT PDF/UA ASKS THAT NEEDS NO JUDGEMENT IS SET (1.219.0): title shown, language, marked, tab order.
            iCode, sDone, sMessages = runSharedScript(sPdfScript, [sPath, documentTitle(sPath) + "|" + documentLanguage()], 5)
            if iCode == 0 and sDone: lsFindings.append("PdfFinished: fixed, " + sDone)
            elif iCode != 0: lsFindings.append("PdfNotFinished: " + (sMessages.splitlines()[-1] if sMessages else "the PDF script failed"))
            checkPdfTags(sPath, lsFindings)
    except Exception as oError:
        say("Finishing %s for a screen reader failed: %s" % (os.path.basename(sPath), oError))
    for sFinding in lsFindings: say("Quality %s: %s" % (os.path.basename(sPath), sFinding))
    return lsFindings


def toText(sSource):
    """The text of a file, by the quickest route the table offers for plain text."""
    sDir = tempfile.mkdtemp(prefix="homerText-")
    try:
        sOut = os.path.join(sDir, "text.txt")
        convert(sSource, sOut)
        return decodeText(open(sOut, "rb").read())
    finally:
        shutil.rmtree(sDir, ignore_errors=True)
