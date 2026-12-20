// HomerView.cs -- the piece JAWS scripting cannot supply for itself.
//
// The Chrome DevTools Protocol has two halves. Its HTTP half, which lists tabs
// and opens and closes them, JAWS can already reach through MSXML2.XMLHTTP.
// Its WebSocket half, which is every command that reads or acts on a page,
// it cannot: those COM objects were built around 1999 and model HTTP as a
// transaction that finishes, while a WebSocket starts as HTTP and then stops
// being HTTP. There is no way to ask them for the socket instead of the reply.
//
// So this program holds that side. It takes a request, opens the socket, sends,
// waits for the answer, writes it to a file and exits. A JAWS script runs it and
// reads the file.
//
// A process for each command rather than one that stays running. That costs
// perhaps a tenth of a second, which is below noticing for a command somebody
// pressed a key to invoke and is waiting on. What it buys is that nothing has to
// be registered, nothing has to be kept alive, and nothing is left behind if a
// command fails. A resident server would be faster and is worth doing later if
// the difference ever shows.
//
// Built with csc.exe, which ships with the .NET Framework on every Windows
// machine, so the build needs no Visual Studio and no NuGet package.
// ClientWebSocket has been in the framework since 4.5.
//
//   csc /target:exe /out:HomerView.exe HomerView.cs
//
// Usage, with every answer written to the file rather than the console, because
// reading a file is the part JAWS scripting does easily:
//
//   HomerView.exe evaluate  <outputFile> <javaScript>
//   HomerView.exe tabs      <outputFile>
//   HomerView.exe activate  <outputFile> <targetId>
//   HomerView.exe launch    <outputFile> [startUrl]
//
// The output file is UTF-8 with a byte order mark and Windows line breaks, so
// the file reading on the JAWS side gets what it expects.

using Microsoft.Win32;
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.WebSockets;
using System.Runtime.Serialization.Json;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Xml;

namespace Homer
{
    internal static class Helper
    {
        // The port is READ, never chosen.
        //
        // This used to be a fixed 9333 while the NVDA side asked for port 0 and
        // read whichever port Edge actually took out of the DevToolsActivePort
        // file in the profile folder. Both sides use the same profile, so the
        // effect was that this program could not see a browser NVDA had
        // started: it found nothing on 9333, concluded nothing was running, and
        // launched a second Edge into a profile the first one already held.
        //
        // It is also what the project decided years ago and this program had
        // quietly stopped doing: judge readiness by the port file, never by
        // anything else. The process that is started hands off and exits.
        private static int iDebugPort = 0;

        // Where Edge writes the port it took. First line is the port, second is
        // the browser's own WebSocket path.
        private static string PortFilePath()
        {
            return Path.Combine(ProfileFolder(), "DevToolsActivePort");
        }

        /// <summary>
        /// WHAT BELONGS IN %LOCALAPPDATA%\HomerView, DECIDED ON PURPOSE.
        ///
        /// On 17 September 2026 that folder held 861 MB in 9,349 files, and
        /// most of it was there because nothing had ever been told to take it
        /// away. So the contents are now a list rather than an accident:
        ///
        ///   logs\            kept. Every script and this program write there,
        ///                    and a log is worth nothing the day after it is
        ///                    deleted. Rolled by size, not removed.
        ///   EdgeProfile\     kept. Chromium refuses a debugging port on the
        ///                    default profile, so HomerView must have one of
        ///                    its own. Its CACHES are another matter: see
        ///                    below.
        ///   cache\           kept. Fetched libraries such as Readability.js.
        ///                    Small, re-fetchable, and pointless to re-fetch.
        ///   recent.txt       kept. The recent pages list, and it is the
        ///                    reader's, not ours to throw away.
        ///   Start.htm        kept. The start page, in a folder the browser
        ///                    can always read.
        ///   temp\            NOT kept beyond its use. Converted documents
        ///                    land here, and a document read three weeks ago
        ///                    is not going to be read again.
        ///
        /// Anything else is a leftover, most likely from a crash, and this is
        /// where it goes.
        /// </summary>
        /// <summary>
        /// The installation folder: where Start.htm, version.txt, the fetched
        /// engines and chainJawsScripts.cmd live.
        ///
        /// NOT THE FOLDER THE EXE IS IN. Since 26 September 2026 the binary
        /// sits in exec\ beneath the installation, as the kit lays every Homer
        /// app out, so its neighbours are one level up. Six places in this
        /// file used to join a name to the exe's own folder; they all come
        /// here now, and this is the only place that knows about exec\.
        ///
        /// A copy run from somewhere else -- the project root during a build,
        /// say, where the exe is also in exec\ -- resolves the same way. A
        /// copy that is NOT in a folder called exec, which is any installation
        /// made before this date, is treated as flat, so an old layout keeps
        /// working until it is upgraded.
        /// </summary>
        private static string AppFolder()
        {
            string sExeFolder = Path.GetDirectoryName(
                System.Reflection.Assembly.GetExecutingAssembly().Location);
            if (string.Equals(Path.GetFileName(sExeFolder), "exec", StringComparison.OrdinalIgnoreCase))
                return Path.GetDirectoryName(sExeFolder);
            return sExeFolder;
        }

        private static string DataFolder()
        {
            return Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "HomerView");
        }

        /// <summary>
        /// Clear what should not have survived, once per run, before anything
        /// else happens.
        ///
        /// WHY AT STARTUP AND NOT AT EXIT. A program that tidies up as it
        /// closes tidies up only when it closes properly, which is exactly the
        /// case that needed no tidying. The leftovers come from the runs that
        /// did not close properly, so the sweep belongs at the start of the
        /// next one.
        ///
        /// NOTHING IS TOUCHED WHILE THE BROWSER IS RUNNING. Deleting a
        /// Chromium cache under a live browser corrupts the profile, and the
        /// port file is the evidence: if it is there and answers, the browser
        /// is up and the profile is left entirely alone.
        ///
        /// A TEMPORARY FILE AND ITS ENTRY IN THE RECENT LIST GO TOGETHER. The
        /// recent list points at converted documents in temp\, so removing one
        /// without the other leaves a reader choosing a page that no longer
        /// exists. They are done in the same pass for that reason.
        /// </summary>
        private static void TidyDataFolder()
        {
            string sRoot = DataFolder();
            if (!Directory.Exists(sRoot)) return;
            int iDays = 7;
            try
            {
                string sSetting = InixCodec.readValue(SettingsFilePath(), "Preferences", "temporaryDays", "");
                if (sSetting != "") int.TryParse(sSetting, out iDays);
            }
            catch (Exception) { }
            if (iDays < 1) iDays = 1;
            DateTime oCutoff = DateTime.Now.AddDays(-iDays);

            // --- temp\, and the recent list that points into it -------------
            var setGone = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            string sTemp = Path.Combine(sRoot, "temp");
            if (Directory.Exists(sTemp))
            {
                foreach (string sFile in Directory.GetFiles(sTemp))
                {
                    try
                    {
                        if (File.GetLastWriteTime(sFile) >= oCutoff) continue;
                        setGone.Add(Path.GetFileName(sFile));
                        File.Delete(sFile);
                        Log("  removed " + Path.GetFileName(sFile) + ", older than " + iDays + " days");
                    }
                    catch (Exception) { }
                }
            }
            string sRecent = Path.Combine(sRoot, "recent.txt");
            if (File.Exists(sRecent))
            {
                try
                {
                    var lKept = new List<string>();
                    int iDropped = 0;
                    foreach (string sLine in File.ReadAllLines(sRecent))
                    {
                        // Name, tab, address. An entry whose file has gone is
                        // an entry that would fail if it were chosen.
                        string sName = sLine.Split('\t')[0];
                        if (setGone.Contains(sName)) { iDropped += 1; continue; }
                        lKept.Add(sLine);
                    }
                    if (iDropped > 0)
                    {
                        File.WriteAllLines(sRecent, lKept.ToArray(), new UTF8Encoding(true));
                        Log("  dropped " + iDropped + " recent entry(ies) whose file had gone");
                    }
                }
                catch (Exception) { }
            }

            // --- the browser's caches, and only when it is not running ------
            if (ReadPort())
            {
                Log("  the browser is running, so its profile is left alone");
                return;
            }
            // Only the folders Chromium rebuilds from nothing. Never Bookmarks,
            // Preferences, Login Data or anything else the reader would miss.
            string sProfile = ProfileFolder();
            foreach (string sRelative in new string[] {
                @"Default\Cache", @"Default\Code Cache", @"Default\GPUCache",
                @"Default\Service Worker\CacheStorage", @"Default\Service Worker\ScriptCache",
                "GrShaderCache", "ShaderCache", "BrowserMetrics", "component_crx_cache" })
            {
                string sWhere = Path.Combine(sProfile, sRelative);
                if (!Directory.Exists(sWhere)) continue;
                long iBytes = 0;
                try
                {
                    foreach (string sFile in Directory.GetFiles(sWhere, "*", SearchOption.AllDirectories))
                        iBytes += new FileInfo(sFile).Length;
                }
                catch (Exception) { continue; }
                // A budget rather than a broom. A cache doing its job is worth
                // keeping; one that has grown past any use is not.
                if (iBytes < 200L * 1024 * 1024) continue;
                try
                {
                    Directory.Delete(sWhere, true);
                    Log("  cleared " + sRelative + ", which had reached "
                        + (iBytes / (1024 * 1024)) + " MB");
                }
                catch (Exception exception)
                {
                    Log("  " + sRelative + " could not be cleared: " + exception.Message);
                }
            }
        }

        private static string ProfileFolder()
        {
            return Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "HomerView", "EdgeProfile");
        }

        // True when a port was found and stored. Every command calls this
        // before touching the protocol, because without it there is no address
        // to send to.
        private static bool ReadPort()
        {
            try
            {
                string sPortFile = PortFilePath();
                if (!File.Exists(sPortFile))
                    return false;
                foreach (string sLine in File.ReadAllLines(sPortFile))
                {
                    int iPort;
                    if (int.TryParse(sLine.Trim(), out iPort) && iPort > 0)
                    {
                        iDebugPort = iPort;
                        return true;
                    }
                }
            }
            catch (Exception)
            {
            }
            return false;
        }

        // The page NVDA's side writes beside the profile. It is not written
        // here: one program owns that file and it is the one that knows what
        // belongs on it. If it is not there, the browser opens a blank page
        // rather than whatever the profile had queued from last time, which is
        // how a launch came to open a tab for every extension that had been
        // installed.
        /// <summary>
        /// The page a fresh HomerView window opens on.
        ///
        /// Deliberately plain: it exists so the window has something of its own
        /// to show and something for the reading commands to act on, not to be
        /// a home page. Headings, because that is how it will be read.
        /// </summary>
        private static string StartPageText()
        {
            return "<!DOCTYPE html>\r\n"
                + "<html lang=\"en\">\r\n<head>\r\n<meta charset=\"utf-8\">\r\n"
                + "<title>HomerView Start Page</title>\r\n</head>\r\n<body>\r\n"
                + "<h1>HomerView</h1>\r\n"
                + "<p>This window is ready. Open something, or press the menu key "
                + "for every command.</p>\r\n"
                + "<h2>To begin</h2>\r\n<ul>\r\n"
                + "<li>Control+O opens a document: Word, PDF, ebook, spreadsheet "
                + "and more.</li>\r\n"
                + "<li>Alt+F10 opens the Alternate Menu: every command and its key.</li>\r\n"
                + "</ul>\r\n</body>\r\n</html>\r\n";
        }

        private static string StartPageUrl()
        {
            try
            {
                string sFolder = Directory.GetParent(ProfileFolder()).FullName;
                string sStart = Path.Combine(sFolder, "Start.htm");

                // A MACHINE WITH ONLY JAWS ON IT MUST STILL GET A START PAGE.
                //
                // Nothing on this side ever WROTE Start.htm: the NVDA add-on
                // writes it and this only read it, so on a JAWS-only machine
                // the file was never there and the launch fell through to
                // about:blank. A tester saw a blank browser, concluded
                // HomerView had not started, and every page command then had
                // no page to act on.
                //
                // A copy may also be sitting in the logs subfolder, put there
                // by a version whose data folder fell back to the log's parent.
                // It is moved rather than ignored, because it is the page the
                // add-on wrote and it belongs one level up.
                // AND REPLACED WHEN THE INSTALLED ONE IS NEWER, not only when
                // the reader has none.
                //
                // "Copy it if it is missing" left a start page from a previous
                // release in place for ever. On 17 September 2026 that page was
                // still naming J, Shift+J, Y and Alt+Y, keys that had not existed
                // for weeks, and a rebuild and reinstall did not disturb it,
                // because the file was present and that was the whole test.
                //
                // The NVDA add-on refreshes its copy by comparing a version
                // marker. This side has no marker to read, and the file date is
                // the answer it does have: an installer writes a newer file, so
                // a newer file means a newer release.
                bool bReplace = !File.Exists(sStart);
                if (!bReplace)
                {
                    try
                    {
                        string sInstalled = Path.Combine(
                            AppFolder(),
                            "templates", "Start.htm");
                        if (File.Exists(sInstalled) &&
                            File.GetLastWriteTimeUtc(sInstalled) > File.GetLastWriteTimeUtc(sStart))
                        {
                            bReplace = true;
                            Log("  the installed start page is newer, so it replaces the copy");
                        }
                    }
                    catch (Exception) { }
                }
                if (bReplace)
                {
                    string sStray = Path.Combine(sFolder, "logs", "Start.htm");
                    try
                    {
                        if (File.Exists(sStray))
                        {
                            File.Copy(sStray, sStart, true);
                            Log("  moved Start.htm out of the logs folder");
                        }
                        else
                        {
                            // THE SHIPPED COPY FIRST, BECAUSE IT IS THE REAL ONE.
                            //
                            // The start page is a DISTRIBUTED ASSET, built once
                            // from the add-on's own generator and installed
                            // beside this program. Copying it beats composing
                            // one here: a page written in two languages drifts
                            // apart, and the copy carries whatever the add-on
                            // has been taught to put on it.
                            //
                            // The text below stays only as a last resort, for a
                            // machine where the shipped file is missing. Nobody
                            // should ever see it, and if they do, the log says
                            // so.
                            Directory.CreateDirectory(sFolder);
                            string sShipped = Path.Combine(
                                AppFolder(),
                                "templates", "Start.htm");
                            if (File.Exists(sShipped))
                            {
                                File.Copy(sShipped, sStart, true);
                                Log("  copied the start page that was installed with the program");
                            }
                            else
                            {
                                File.WriteAllText(sStart, StartPageText(), new UTF8Encoding(true));
                                Log("  no Start.htm was installed, so a plain one was written");
                            }
                        }
                    }
                    catch (Exception oError)
                    { Log("  the start page could not be written: " + oError.Message); }
                }
                if (File.Exists(sStart))
                    return new Uri(sStart).AbsoluteUri;
            }
            catch (Exception)
            {
            }
            return "about:blank";
        }

        private const int iCallTimeoutSeconds = 20;
        // HOW LONG TO WAIT FOR A CONVERTER, SCALED TO THE FILE.
        //
        // A flat ninety seconds was wrong in both directions. For a small
        // document it is far longer than anyone will sit through: the reader
        // hears "Converting", then silence, and concludes the program has
        // hung -- which is the very impression the timeout exists to prevent.
        // For a very large one it is not generous enough to be worth having.
        //
        // So it scales: a base, plus an allowance for each megabyte, with a
        // ceiling. A 200 kilobyte document gets about twenty seconds and fails
        // fast; a two megabyte PDF gets forty; nothing waits past a minute.
        private const int iConvertBaseSeconds = 18;
        private const int iConvertSecondsPerMegabyte = 11;
        private const int iConvertCeilingSeconds = 60;

        private static int ConvertBudget(string sPath)
        {
            long iBytes = 0;
            try { iBytes = new FileInfo(sPath).Length; }
            catch (Exception) { }
            int iSeconds = iConvertBaseSeconds
                + (int) (iBytes / (1024 * 1024) * iConvertSecondsPerMegabyte);
            if (iSeconds > iConvertCeilingSeconds) iSeconds = iConvertCeilingSeconds;
            return iSeconds;
        }

        // --- The log ---------------------------------------------------------
        //
        // This program had no log of its own. It was asked for and not done,
        // and every failure of it so far has had to be inferred from the answer
        // file or from what the browser did afterwards. Every command a JAWS
        // user gives passes through here, so this is the one place that sees
        // the whole of what the JAWS side does.
        //
        // Appended, never replaced: one command is one process, so a log that
        // started fresh each run would only ever hold the last thing that
        // happened, which is never the thing you want to read.
        //
        // Beside the NVDA side's own logs, so one folder holds both.
        private static string sLogFile = null;

        // The newest HomerView session log in the folder.
        //
        // One process per command means this cannot own the session: the
        // scripts do, and they name the file. Appending to the newest is how
        // this joins the session they started rather than starting a dozen of
        // its own. When nothing is there — the bridge run by hand, before JAWS
        // has loaded anything — it starts one, so a command line test is
        // recorded too.
        private static string LogFilePath()
        {
            if (sLogFile != null)
                return sLogFile;
            string sFolder = Path.Combine(
                Directory.GetParent(ProfileFolder()).FullName, "logs");
            try
            {
                Directory.CreateDirectory(sFolder);
                // The session's own log, HomerView-yyyyMMdd-HHmmss.log, which the JAWS scripts start (11 October
                // 2026); before that, one HomerViewJAWS file named at install time took every session.
                var lFiles = new DirectoryInfo(sFolder).GetFiles("HomerView-*.log");
                FileInfo newest = null;
                foreach (FileInfo file in lFiles)
                {
                    // A script's log, such as the installer's HomerView-jawsScripts-..., is not a session's.
                    if (file.Name.IndexOf("-jawsScripts-", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                    if (newest == null || file.LastWriteTime > newest.LastWriteTime)
                        newest = file;
                }
                if (newest != null)
                {
                    sLogFile = newest.FullName;
                    return sLogFile;
                }
            }
            catch (Exception)
            {
            }
            // NOTHING IS STARTED HERE.
            //
            // This program is always run by something that owns a log already:
            // the scripts, the installer, or the build, which keeps its own.
            // When it started one anyway, the build's test of this program left
            // a file in the user's folder that had nothing to do with any
            // session, and an afternoon produced three logs where one was
            // wanted. Silence is the right answer when there is nobody to
            // write to.
            sLogFile = "";
            return sLogFile;
        }

        // Never throws. A program that fell over while writing its log would be
        // the least useful failure available.
        private static void Log(string sMessage)
        {
            try
            {
                string sPath = LogFilePath();
                if (sPath == "")
                    return;
                File.AppendAllText(sPath,
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + sMessage +
                    Environment.NewLine, new UTF8Encoding(false));
            }
            catch (Exception)
            {
            }
        }

        // Long JavaScript in a log is a wall to scroll past, and the first
        // eighty characters say which command it was.
        private static string Abbreviate(string sText, int iLimit)
        {
            if (sText == null)
                return "";
            sText = sText.Replace("\r", " ").Replace("\n", " ");
            return sText.Length <= iLimit ? sText : sText.Substring(0, iLimit) + "...";
        }

        // Single threaded apartment, because the clipboard requires one.
        //
        // This is the whole reason the clipboard commands are here rather than
        // in the scripts: neither Windows Script Host nor the FileSystemObject
        // can put a file on the clipboard, and PowerShell will not do it either
        // without being started with -STA, which is the sort of detail that
        // fails silently in a hidden console. A program can simply declare it.
        /// <summary>
        /// An argument beginning with @ names a file holding the real one.
        ///
        /// Windows stops at about 32,000 characters on a command line, and it
        /// does not stop with an error: the program is never started, so the
        /// caller reads whatever the last command left in the answer file and
        /// reports a success that never happened. The scripts therefore hand
        /// every argument over in a file, and this reads it back.
        ///
        /// The file is deleted whether or not reading it worked, because the
        /// next command would otherwise find it and could not tell the
        /// difference. A literal argument is still accepted unchanged, so the
        /// program can be driven by hand from a command prompt.
        /// </summary>
        private static string ReadArgument(string sArgument)
        {
            if (sArgument == null || !sArgument.StartsWith("@"))
                return sArgument ?? "";
            string sPath = sArgument.Substring(1);
            string sText = "";
            try
            {
                // No encoding is named, so the byte order mark decides. The
                // scripts write UTF-16, which is what the FileSystemObject
                // produces when asked for Unicode.
                sText = File.ReadAllText(sPath);
                // SANITISE AT THE BOUNDARY. The scripting language hands its
                // strings to the FileSystemObject through COM, and a NUL and
                // sometimes a byte order mark arrive with them. A NUL inside
                // JavaScript source is a syntax error, and the browser cannot
                // say which character it objected to. Rather than reason about
                // COM string marshalling, refuse to carry what no argument
                // should ever contain.
                sText = sText.Replace("\0", "").TrimStart('\uFEFF');
                Log("  argument read from " + sPath + ", "
                    + sText.Length.ToString() + " characters");
            }
            catch (Exception oError)
            {
                Log("  the argument file could not be read: " + oError.Message);
                return "";
            }
            finally
            {
                try { File.Delete(sPath); } catch { }
            }
            return sText;
        }

        // STAThread belongs to the ENTRY POINT and nothing else. It was
        // separated from Main by an inserted method once; the clipboard then
        // refused every call, because OLE needs a single threaded apartment
        // and an attribute on some other method does not give it one.
        [STAThread]
        private static int Main(string[] lArguments)
        {
            if (lArguments.Length < 1)
            {
                Console.Error.WriteLine("Usage: HomerView <command> [outputFile] [argument]");
                return 2;
            }

            string sCommand = lArguments[0].ToLowerInvariant();

            // ONCE PER RUN, BEFORE ANYTHING ELSE. Cheap when there is
            // nothing to do, and it is the only moment at which the
            // leftovers of a run that crashed are certainly not in use.
            try { TidyDataFolder(); }
            catch (Exception exception) { Log("Tidying raised: " + exception.Message); }

            // THE ANSWER FILE IS OPTIONAL NOW, BECAUSE OF THE DESKTOP
            // SHORTCUT. The JAWS scripts always pass one: they run this
            // program and then read what it wrote, so the path has to be
            // theirs. The shortcut passes nothing but "launch", because a
            // .lnk cannot usefully name a file nobody will read.
            //
            // A DEFAULT RATHER THAN A REFUSAL, and it goes beside the logs
            // rather than in the temp folder. The answer to a launch is
            // worth finding when the launch did not appear to work, and a
            // folder Windows may clear at any moment is not where to look.
            string sOutputFile;
            if (lArguments.Length > 1)
            {
                sOutputFile = lArguments[1];
            }
            else
            {
                string sLogFolder = Path.Combine(
                    Directory.GetParent(ProfileFolder()).FullName, "logs");
                try { Directory.CreateDirectory(sLogFolder); }
                catch (Exception) { }
                // .XML, NOT .JSON, BECAUSE THAT IS WHAT IT HOLDS. Every answer
                // this program writes is UTF-16 XML, which the JAWS scripts read
                // with hVXmlValue. The first version of this line called it
                // .json, after the answer file the scripts pass in, and a file
                // whose name disagrees with its contents wastes the time of
                // whoever opens it next.
                sOutputFile = Path.Combine(sLogFolder, "HomerViewShortcut.xml");
            }
            string sArgument = lArguments.Length > 2 ? lArguments[2] : "";

            // Written once, and only when this process started the file, so a
            // session begun by the scripts is not interrupted by a second
            // header halfway down.
            Log("--- " + sCommand + " ---");
            Log("  answer file: " + sOutputFile);
            // Resolved after the header so the log reads in the order things
            // happened, and so the argument logged is the real one rather than
            // the path it arrived in.
            sArgument = ReadArgument(sArgument);
            if (sArgument != "")
                Log("  argument:    " + Abbreviate(sArgument, 200));

            try
            {
                string sResult;
                // Every command but launch needs a browser already there, and
                // the port it is on is read from the file it wrote rather than
                // assumed. Saying so plainly beats a connection refused.
                // The commands that need no browser. This program started as a
                // way to reach one, and has become the place where anything
                // the scripting language cannot do is done: the clipboard, a
                // web request, and whatever comes next. A command that needs
                // no browser should not be refused for want of one.
                if (sCommand != "launch" && sCommand != "probe"
                    && sCommand != "clipboardfile" && sCommand != "clipboardtext"
                    && sCommand != "clipboardinfo" && sCommand != "clipboardsay"
                    && sCommand != "clipboardclear" && sCommand != "clipboardtofile"
                    && sCommand != "clipboardadd" && sCommand != "pagefolder"
                    && sCommand != "openpage" && sCommand != "savedialog"
                    && sCommand != "opendialog"
                    // OPENING A DOCUMENT NEEDS NO BROWSER OF OURS EITHER, and
                    // it was refused here for want of one until 8 September
                    // 2026. Look at what it does: pick a file, convert it to a
                    // web page with pandoc or 2htm, show the result. Only the
                    // last step wants a browser, and OpenPage now hands that to
                    // the default one when ours is not running.
                    //
                    // So Control+O keeps working in an ordinary Edge window,
                    // and it is the same result rather than a lesser one: the
                    // conversion is identical and the reader gets the same
                    // structured HTML, in whichever browser they use.
                    && sCommand != "opendocument"
                    // Choosing a browser is exactly what somebody does when
                    // no browser will start, so refusing these for want of
                    // one would refuse the cure along with the symptom.
                    && sCommand != "browsers" && sCommand != "setbrowser"
                    && sCommand != "settingsfile"
                    // THE SUITE'S OWN DIALOGS NEED NO BROWSER (19 December 2026): the Alternate Menu is where somebody
                    // finds Launch HomerView, and the tutorials are for somebody who has not started it yet.
                    && sCommand != "alternatemenu" && sCommand != "playtutorials"
                    && !ReadPort())
                {
                    Log("  no port file, so the browser is not running");
                    WriteResult(sOutputFile,
                        XmlAnswer("{\"error\":\"" + sNeedsHomerView + "\"}"));
                    return 1;
                }
                // VERIFIED-SESSION ROUTING (22 October 2026, stage 5 of the Homer plan). On NVDA a
                // HomerView key acts only in HomerView's own browser; on JAWS it acted in any window
                // of that browser, because JAWS knows a window only by its program's name. So a
                // command that acts on the page in front first asks whether that page is HomerView's:
                // the window in front must belong to a browser started with HomerView's own profile.
                // When it is not, exit code 3 tells the JAWS script to hand the key to the browser,
                // as though HomerView were not there. If the check itself cannot be made, the
                // command goes ahead, so this can never lock anyone out.
                if (Array.IndexOf(aSessionCommands, sCommand) >= 0)
                {
                    string sWhy;
                    if (!ForegroundIsSession(out sWhy))
                    {
                        Log("  " + sWhy + "; the key goes to the browser");
                        WriteResult(sOutputFile, XmlAnswer("{\"error\":\"notHomerView\"}"));
                        return 3;
                    }
                    if (sWhy != "") Log("  " + sWhy);
                }
                switch (sCommand)
                {
                    case "launch":
                        sResult = Launch(sArgument);
                        break;
                    case "tabs":
                        sResult = HttpGet("/json/list");
                        break;
                    case "activate":
                        // WRAPPED, because the protocol answers "Target
                        // activated" in plain text and everything else here
                        // answers in the envelope. Unwrapped it reached the
                        // conversion as a bare word and failed: "Encountered
                        // unexpected character T". The tab HAD been activated;
                        // only the answer was unreadable.
                        sResult = "{\"value\":" + Quote(
                            HttpGet("/json/activate/" + sArgument)) + "}";
                        break;
                    case "evaluate":
                        sResult = Evaluate(sArgument);
                        break;
                    case "tablist":
                        sResult = TabList();
                        break;
                    case "closeothertabs":
                        sResult = CloseOtherTabs();
                        break;
                    case "copilot":
                        sResult = Copilot();
                        break;
                    case "extract":
                        sResult = Extract();
                        break;
                    case "evaluatetext":
                        sResult = EvaluateText(sArgument);
                        break;
                    case "probe":
                        sResult = Probe(sArgument);
                        break;
                    case "clipboardfile":
                        sResult = ClipboardFile(sArgument);
                        break;
                    case "pagenames":
                        sResult = PageNames();
                        break;
                    case "contacts":
                        sResult = ContactSummary();
                        break;
                    case "findmark":
                        sResult = FindMark(sArgument);
                        break;
                    case "countpattern":
                        sResult = CountPattern(sArgument);
                        break;
                    case "extractpattern":
                        sResult = ExtractPattern(sArgument);
                        break;
                    case "downloadscan":
                        sResult = DownloadScan();
                        break;
                    case "downloadlist":
                        sResult = DownloadList(sArgument);
                        break;
                    case "downloadone":
                        sResult = DownloadOne(sArgument);
                        break;
                    // NOT "pagefolder": THAT NAME WAS ALREADY TAKEN, by the
                    // command that RETURNS a page's folder path and creates it.
                    // This one OPENS the folder and creates nothing. Two verbs,
                    // two names.
                    case "openpagefolder":
                        sResult = OpenPageFolder();
                        break;
                    case "alternatemenu":
                        sResult = AlternateMenu(sArgument);
                        break;
                    case "playtutorials":
                        sResult = PlayTutorials();
                        break;
                    case "showpagefolderinfiledir":
                        sResult = ShowPageFolderInFileDir();
                        break;
                    case "opensavedpage":
                        sResult = OpenSavedPage(sArgument);
                        break;
                    case "savedialog":
                        sResult = FileDialog(sArgument, true);
                        break;
                    case "opendialog":
                        sResult = FileDialog(sArgument, false);
                        break;
                    case "opendocument":
                        sResult = OpenDocument(sArgument);
                        break;
                    case "savepage":
                        sResult = SavePage(sArgument);
                        break;
                    case "elevate":
                        sResult = Elevate();
                        break;
                    case "recentlist":
                        sResult = RecentList();
                        break;
                    case "recentadd":
                        sResult = RecentAdd(sArgument);
                        break;
                    case "openpage":
                        sResult = OpenPage(sArgument);
                        break;
                    case "pagetext":
                        sResult = "{\"value\":" + Quote(PageText()) + "}";
                        break;
                    case "axereport":
                        sResult = AxeReport();
                        break;
                    case "axeready":
                        sResult = InjectEngine(sAxeCacheName, lAxeUrls, sAxePresent, 200000)
                            ? "{\"value\":\"ready\"}"
                            : "{\"error\":\"axe could not be downloaded\"}";
                        break;
                    case "ace":
                        sResult = Ace(sArgument);
                        break;
                    case "copyall":
                        sResult = CopyAllText();
                        break;
                    case "pagefolder":
                        sResult = "{\"value\":" + Quote(PageFolder(sArgument)) + "}";
                        break;
                    case "browsers":
                        sResult = "{\"value\":" + Quote(BrowserList()) + "}";
                        break;
                    case "setbrowser":
                        sResult = "{\"value\":" + Quote(SetBrowser(sArgument)) + "}";
                        break;
                    case "settingsfile":
                        sResult = "{\"value\":" + Quote(SettingsFilePath()) + "}";
                        break;
                    case "clipboardadd":
                        sResult = ClipboardAdd(sArgument);
                        break;
                    case "clipboardsay":
                        sResult = ClipboardSay();
                        break;
                    case "clipboardclear":
                        sResult = ClipboardClear();
                        break;
                    case "clipboardtofile":
                        sResult = ClipboardToFile(sArgument);
                        break;
                    case "clipboardinfo":
                        sResult = "{\"value\":" + Quote(ClipboardFormats()) + "}";
                        break;
                    case "clipboardtext":
                        sResult = ClipboardText(sArgument);
                        break;
                    default:
                        sResult = "{\"error\":\"unknown command\"}";
                        break;
                }
                Log("  port:        " + iDebugPort);
                Log("  answer:      " + Abbreviate(sResult, 300));
                if (sCommand != "evaluatetext")
                    sResult = XmlAnswer(sResult);
                WriteResult(sOutputFile, sResult);
                return 0;
            }
            catch (Exception exception)
            {
                // A PORT NOBODY ANSWERS IS A CLOSED BROWSER, NOT A CRASH (2 November 2026). The port file outlives the
                // browser that wrote it, so a command run after HomerView's browser closed met "Unable to connect to
                // the remote server" -- four times that day in the log, with a stack trace, and spoken to the reader
                // in those words. It is said now as what it means.
                System.Net.WebException exceptionWeb = exception as System.Net.WebException;
                if (exceptionWeb != null && exceptionWeb.Status == System.Net.WebExceptionStatus.ConnectFailure)
                {
                    Log("  nothing answers on port " + iDebugPort + ", so HomerView's browser has closed since it wrote its port file");
                    WriteResult(sOutputFile, XmlAnswer("{\"error\":\"" + sNeedsHomerView + "\"}"));
                    return 1;
                }
                // The failure goes in the file too. A JAWS script that finds no
                // file cannot tell a crash from a command still running, and
                // would wait the full timeout to learn nothing.
                Log("  FAILED:      " + exception.GetType().Name + ": " + exception.Message);
                Log("  where:       " + Abbreviate(exception.StackTrace, 400));
                WriteResult(sOutputFile,
                    XmlAnswer("{\"error\":" + Quote(exception.Message) + "}"));
                return 1;
            }
        }

        // --- The browser -----------------------------------------------------

        // Asks a web address what is there, without going to it.
        //
        // WHAT A READER ACTUALLY WANTS is not the status code. A sighted reader
        // hovers a link and sees the domain in the corner, and often that is
        // enough to tell the article from the advertisement, or to notice that
        // "click here" goes somewhere unrelated to what it says. The address is
        // the part a blind reader already has on Alt+U. So this answers the
        // questions the address does not: what is it, how big, does it still
        // exist, where does it really end up, what is it called, what is it
        // about, how long is it to read, and will reading it need an account.
        //
        // This is the same report the NVDA side gives, in the same order, from
        // linkTarget.py. Two halves of one program should not answer the same
        // question differently.
        //
        // Nothing is downloaded whole. A page is read only as far as its head,
        // because knowing that something is a three hundred megabyte archive is
        // exactly the reason not to fetch it.
        private static readonly Dictionary<string, string> dTypeNames =
            new Dictionary<string, string>
        {
            { "application/epub+zip", "EPUB ebook" },
            { "application/json", "JSON data" },
            { "application/msword", "Word document" },
            { "application/pdf", "PDF document" },
            { "application/rtf", "rich text" },
            { "application/vnd.ms-excel", "Excel workbook" },
            { "application/vnd.ms-powerpoint", "PowerPoint presentation" },
            { "application/vnd.openxmlformats-officedocument.presentationml.presentation", "PowerPoint presentation" },
            { "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Excel workbook" },
            { "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Word document" },
            { "application/x-7z-compressed", "7-Zip archive" },
            { "application/zip", "Zip archive" },
            { "audio/mpeg", "MP3 audio" },
            { "image/gif", "GIF image" },
            { "image/jpeg", "JPEG image" },
            { "image/png", "PNG image" },
            { "image/svg+xml", "SVG image" },
            { "text/csv", "comma separated values" },
            { "text/html", "web page" },
            { "text/plain", "plain text" },
            { "video/mp4", "MP4 video" },
        };

        // Hosts whose only purpose is to redirect. Worth naming, because a
        // reader should know the link is not telling them where it goes.
        private static readonly string[] lShorteners =
        {
            "bit.ly", "buff.ly", "cutt.ly", "goo.gl", "is.gd", "lnkd.in",
            "ow.ly", "rebrand.ly", "t.co", "tinyurl.com", "trib.al",
        };

        private const int iReadLimitBytes = 96 * 1024;

        // The link's own words, when the scripts have them, so the report can
        // say when a link's words and the page's title have nothing in common.
        // That mismatch is what a sighted reader catches by hovering.
        private static string sLinkText = "";

        private static string DescribeSize(long iBytes)
        {
            if (iBytes <= 0)
                return "";
            if (iBytes < 1024)
                return iBytes + " bytes";
            if (iBytes < 1024 * 1024)
                return Math.Round(iBytes / 1024.0) + " kilobytes";
            return Math.Round(iBytes / (1024.0 * 1024.0), 1) + " megabytes";
        }

        private static string FirstMatch(string sHtml, params string[] lPatterns)
        {
            foreach (string sPattern in lPatterns)
            {
                Match match = Regex.Match(sHtml, sPattern,
                    RegexOptions.IgnoreCase | RegexOptions.Singleline);
                if (match.Success)
                {
                    string sValue = WebUtility.HtmlDecode(match.Groups[1].Value);
                    sValue = Regex.Replace(sValue, @"\s+", " ").Trim();
                    if (sValue != "")
                        return sValue;
                }
            }
            return "";
        }

        private static string Probe(string sUrl)
        {
            if (string.IsNullOrEmpty(sUrl))
                return "{\"error\":\"No address to look up.\"}";

            // The scripts may send the address and the link's words, separated
            // by a tab, because the words are the half JAWS has and the browser
            // does not.
            int iTab = sUrl.IndexOf('\t');
            if (iTab > 0)
            {
                sLinkText = sUrl.Substring(iTab + 1);
                sUrl = sUrl.Substring(0, iTab);
            }

            var lLines = new List<string>();
            string sHost = "";
            string sScheme = "";
            try
            {
                Uri oAddress = new Uri(sUrl);
                sHost = oAddress.Host.ToLowerInvariant();
                sScheme = oAddress.Scheme.ToLowerInvariant();
            }
            catch (Exception)
            {
                return "{\"error\":\"Not a lookable address\"}";
            }
            // ONLY THE WEB CAN BE ASKED. WebRequest.Create hands back a
            // FileWebRequest for a file address, and the cast to
            // HttpWebRequest threw -- so a link to a local page answered with
            // "Unable to cast object of type System.Net.FileWebRequest", which
            // is a sentence about my program's internals rather than about his
            // link. A local file is a perfectly ordinary thing for a link to
            // point at, and saying so is the whole answer.
            if (sScheme != "http" && sScheme != "https")
            {
                string sWhat = sScheme == "file"
                    ? "That link goes to a file on this computer."
                    : "That link is not a web address, so there is nothing to ask.";
                if (sScheme == "file")
                {
                    try
                    {
                        string sLocal = new Uri(sUrl).LocalPath;
                        sWhat = sWhat + "\r\n\r\n" + sLocal;
                        if (File.Exists(sLocal))
                            sWhat = sWhat + "\r\n" + DescribeSize(new FileInfo(sLocal).Length);
                        else
                            sWhat = sWhat + "\r\nIt is not there.";
                    }
                    catch (Exception) { }
                }
                else
                {
                    sWhat = sWhat + "\r\n\r\n" + sUrl;
                }
                return "{\"value\":" + Quote(sWhat) + "}";
            }

            HttpWebResponse response = null;
            try
            {
                ServicePointManager.SecurityProtocol =
                    SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
                var request = (HttpWebRequest)WebRequest.Create(sUrl);
                request.Method = "GET";
                request.AllowAutoRedirect = true;
                request.MaximumAutomaticRedirections = 8;
                request.Timeout = 15000;
                request.ReadWriteTimeout = 15000;
                request.ReadWriteTimeout = 15000;
                request.Accept = "text/html,application/xhtml+xml,*/*;q=0.8";
                request.UserAgent =
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    + "Chrome/140.0.0.0 Safari/537.36 Edg/140.0.0.0";
                response = (HttpWebResponse)request.GetResponse();
            }
            catch (WebException exception)
            {
                var bad = exception.Response as HttpWebResponse;
                if (bad != null)
                {
                    using (bad)
                    {
                        return Answer(new List<string> {
                            "The link does not work.",
                            "",
                            "The server answered " + (int)bad.StatusCode + ", " + bad.StatusDescription + ".",
                            sUrl });
                    }
                }
                return Answer(new List<string> {
                    "The link could not be reached.", "", exception.Message, sUrl });
            }
            catch (Exception exception)
            {
                return Answer(new List<string> {
                    "The link could not be reached.", "", exception.Message, sUrl });
            }

            try
            {
                string sFinalUrl = response.ResponseUri != null
                    ? response.ResponseUri.ToString() : sUrl;
                string sFinalHost = response.ResponseUri != null
                    ? response.ResponseUri.Host.ToLowerInvariant() : sHost;
                string sType = (response.ContentType ?? "").Split(';')[0].Trim().ToLowerInvariant();
                string sDisposition = response.Headers["Content-Disposition"] ?? "";

                // What kind of thing it is.
                string sWhat = dTypeNames.ContainsKey(sType)
                    ? dTypeNames[sType]
                    : (sType != "" ? sType : "something the server did not name");
                lLines.Add("A " + sWhat);

                string sSize = DescribeSize(response.ContentLength);
                if (sSize != "")
                    lLines.Add("about " + sSize);

                // A file that will be saved rather than shown.
                if (sDisposition.ToLowerInvariant().Contains("attachment"))
                {
                    // Homer.Web parses the header, because there were THREE
                    // hand-written parsers for it in this file and no two of
                    // them agreed. One dropped the closing quote, one kept it,
                    // and none handled the RFC 5987 filename* form that carries
                    // a character set. The shared one handles all of it, and a
                    // fix made there is a fix in every Homer program.
                    string sSaved = Web.fileFromDisposition(sDisposition);
                    if (sSaved != "")
                        lLines.Add("saved as " + sSaved);
                }

                // Where it actually ends up.
                if (sFinalHost != "" && sFinalHost != sHost)
                {
                    lLines.Add("");
                    lLines.Add("It goes to " + sFinalHost + ", not " + sHost + ".");
                }
                foreach (string sShort in lShorteners)
                {
                    if (sHost == sShort)
                    {
                        lLines.Add("The link itself only redirects, so its address said nothing.");
                        break;
                    }
                }

                // For a page, what it is about.
                if (sType == "text/html")
                {
                    string sHtml = ReadSome(response);
                    string sTitle = FirstMatch(sHtml,
                        "<meta[^>]+property=[\"']og:title[\"'][^>]+content=[\"']([^\"']+)",
                        "<meta[^>]+name=[\"']twitter:title[\"'][^>]+content=[\"']([^\"']+)",
                        "<title[^>]*>(.*?)</title>");
                    string sDescription = FirstMatch(sHtml,
                        "<meta[^>]+name=[\"']description[\"'][^>]+content=[\"']([^\"']+)",
                        "<meta[^>]+property=[\"']og:description[\"'][^>]+content=[\"']([^\"']+)");
                    string sSite = FirstMatch(sHtml,
                        "<meta[^>]+property=[\"']og:site_name[\"'][^>]+content=[\"']([^\"']+)");
                    string sAuthor = FirstMatch(sHtml,
                        "<meta[^>]+name=[\"']author[\"'][^>]+content=[\"']([^\"']+)",
                        "<meta[^>]+property=[\"']article:author[\"'][^>]+content=[\"']([^\"']+)");
                    string sPublished = FirstMatch(sHtml,
                        "<meta[^>]+property=[\"']article:published_time[\"'][^>]+content=[\"']([^\"']+)",
                        "<time[^>]+datetime=[\"']([^\"']+)");
                    string sLanguage = FirstMatch(sHtml, "<html[^>]+lang=[\"']([^\"']+)");

                    lLines.Add("");
                    if (sTitle != "")
                        lLines.Add(sTitle);
                    if (sSite != "")
                        lLines.Add("on " + sSite);
                    if (sAuthor != "")
                        lLines.Add("by " + sAuthor);
                    if (sPublished != "")
                        lLines.Add("published " + (sPublished.Length > 10 ? sPublished.Substring(0, 10) : sPublished));
                    if (sDescription != "")
                    {
                        lLines.Add("");
                        lLines.Add(sDescription);
                    }

                    // A rough sense of length, from the visible text. Not exact,
                    // and does not need to be: the question is whether this is a
                    // paragraph or an hour.
                    string sBody = Regex.Replace(sHtml, "<(script|style)[^>]*>.*?</\\1>", " ",
                        RegexOptions.IgnoreCase | RegexOptions.Singleline);
                    sBody = Regex.Replace(sBody, "<[^>]+>", " ");
                    int iWords = Regex.Matches(sBody, "[A-Za-z']+").Count;
                    if (iWords > 200)
                    {
                        int iMinutes = Math.Max(1, (int)Math.Round(iWords / 220.0));
                        lLines.Add("");
                        lLines.Add("Roughly " + iWords + " words, about " + iMinutes + " minutes.");
                    }

                    // Whether reading it will mean signing in, which is worth
                    // knowing before following rather than after.
                    string sLower = sHtml.ToLowerInvariant();
                    foreach (string sWall in new[] {
                        "subscribe to continue", "subscribers only", "paywall",
                        "sign in to continue", "log in to continue",
                        "create a free account", "you have reached your article limit" })
                    {
                        if (sLower.Contains(sWall))
                        {
                            lLines.Add("");
                            lLines.Add("It looks as though reading it needs a subscription or an account.");
                            break;
                        }
                    }

                    if (sLanguage != "" && !sLanguage.ToLowerInvariant().StartsWith("en"))
                        lLines.Add("The page says it is in " + sLanguage + ".");

                    // Does the link say where it goes?
                    string sWords = Regex.Replace(sLinkText ?? "", @"\s+", " ").Trim().ToLowerInvariant();
                    if (sWords.Length > 8 && sTitle != "")
                    {
                        var setWords = new HashSet<string>();
                        foreach (Match m in Regex.Matches(sWords, "[a-z']{4,}"))
                            setWords.Add(m.Value);
                        var setTitle = new HashSet<string>();
                        foreach (Match m in Regex.Matches(sTitle.ToLowerInvariant(), "[a-z']{4,}"))
                            setTitle.Add(m.Value);
                        setWords.IntersectWith(setTitle);
                        if (setWords.Count == 0)
                        {
                            lLines.Add("");
                            lLines.Add("The link's words and the page's title have nothing in common.");
                        }
                    }
                }

                lLines.Add("");
                lLines.Add(sFinalUrl);
            }
            finally
            {
                try { response.Close(); } catch (Exception) { }
            }
            return Answer(lLines);
        }

        // As much of a page as its head needs, and no more.
        private static string ReadSome(HttpWebResponse response)
        {
            try
            {
                using (Stream stream = response.GetResponseStream())
                {
                    var bBuffer = new byte[iReadLimitBytes];
                    int iTotal = 0;
                    while (iTotal < bBuffer.Length)
                    {
                        int iRead = stream.Read(bBuffer, iTotal, bBuffer.Length - iTotal);
                        if (iRead <= 0)
                            break;
                        iTotal += iRead;
                    }
                    return new UTF8Encoding(false).GetString(bBuffer, 0, iTotal);
                }
            }
            catch (Exception)
            {
                return "";
            }
        }

        private static string Answer(List<string> lLines)
        {
            return "{\"value\":" + Quote(string.Join("\r\n", lLines.ToArray())) + "}";
        }

        // Puts a FILE on the clipboard, the way dragging it would, AND its path
        // as text on the same clipboard.
        //
        // Both formats, because a file drop attaches in Outlook and pastes as
        // nothing at all in a plain text box — the copy succeeded and the paste
        // produced an empty line. A data object carries several formats at
        // once, so Control+V now does something whichever window it is pressed
        // in.
        //
        // This lives here rather than in the scripts because the clipboard
        // needs a single threaded apartment, which a program declares and
        // PowerShell has to be told, failing into a hidden console when it is
        // not. Neither Windows Script Host nor the FileSystemObject can put a
        // file on the clipboard at all.
        /// <summary>
        /// What is actually on the clipboard, format by format.
        ///
        /// THE CLIPBOARD FAULT HAS SURVIVED THREE HYPOTHESES because every one
        /// of them was a guess about what FileDir wants, tested by asking a
        /// person to press a key and report a symptom. This turns it into a
        /// measurement: put a file on the clipboard with FileDir, ask this what
        /// is there; do the same with HomerView, ask again; the difference is
        /// the answer.
        ///
        /// The DropEffect is called out separately because it is the one format
        /// a reader can ask for and fail on when it is absent, and FileDir's
        /// clipboard2Path takes a bCut flag that has to come from somewhere.
        /// </summary>
        private static string ClipboardFormats()
        {
            try
            {
                var oData = System.Windows.Forms.Clipboard.GetDataObject();
                if (oData == null)
                    return "nothing at all";
                string[] lFormats = oData.GetFormats();
                if (lFormats == null || lFormats.Length == 0)
                    return "no formats";
                var oText = new StringBuilder();
                oText.Append(lFormats.Length.ToString());
                oText.Append(" formats: ");
                oText.Append(string.Join(", ", lFormats));
                if (System.Windows.Forms.Clipboard.ContainsFileDropList())
                {
                    var lDropped = System.Windows.Forms.Clipboard.GetFileDropList();
                    oText.Append(" | file drop holds ");
                    oText.Append(lDropped.Count.ToString());
                    if (lDropped.Count > 0)
                    {
                        oText.Append(": ");
                        oText.Append(lDropped[0]);
                    }
                }
                else
                {
                    oText.Append(" | NO FILE DROP");
                }
                oText.Append(System.Windows.Forms.Clipboard.ContainsText()
                    ? " | text present" : " | NO TEXT");
                oText.Append(oData.GetDataPresent("Preferred DropEffect")
                    ? " | DropEffect present" : " | NO DROPEFFECT");
                return oText.ToString();
            }
            catch (Exception oError)
            {
                return "could not be read: " + oError.Message;
            }
        }

        /// <summary>
        /// What is on the clipboard, said the way FileDir says it.
        ///
        /// FileDir's menuQueryClipboard announces "Path drop list" and then
        /// each path when there is a file drop, and otherwise reads the text.
        /// Answering the same question differently in two of his own programs
        /// would be a second vocabulary for one idea.
        /// </summary>
        private static string ClipboardSay()
        {
            try
            {
                if (System.Windows.Forms.Clipboard.ContainsFileDropList())
                {
                    var lDropped = System.Windows.Forms.Clipboard.GetFileDropList();
                    if (lDropped.Count > 0)
                    {
                        var oText = new StringBuilder();
                        oText.Append("Path drop list");
                        foreach (string sDropped in lDropped)
                        {
                            oText.Append("\r\n");
                            oText.Append(sDropped);
                        }
                        return "{\"value\":" + Quote(oText.ToString()) + "}";
                    }
                }
                if (System.Windows.Forms.Clipboard.ContainsText())
                    return "{\"value\":" + Quote(
                        System.Windows.Forms.Clipboard.GetText()) + "}";
                return "{\"error\":\"Clipboard empty\"}";
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        private static string ClipboardClear()
        {
            try
            {
                System.Windows.Forms.Clipboard.Clear();
                return "{\"value\":\"Clipboard empty\"}";
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        /// <summary>
        /// Writes the clipboard's text to a file, replacing or adding to it.
        /// The argument is the path; append is asked for by a leading plus.
        /// </summary>
        private static string ClipboardToFile(string sArgument)
        {
            bool bAppend = sArgument.StartsWith("+");
            string sPath = bAppend ? sArgument.Substring(1) : sArgument;
            if (string.IsNullOrEmpty(sPath))
                return "{\"error\":\"No file named\"}";
            try
            {
                if (!System.Windows.Forms.Clipboard.ContainsText())
                    return "{\"error\":\"No text on the clipboard\"}";
                string sText = System.Windows.Forms.Clipboard.GetText();
                string sFolder = Path.GetDirectoryName(sPath);
                if (!string.IsNullOrEmpty(sFolder))
                    Directory.CreateDirectory(sFolder);
                if (bAppend)
                {
                    // A BLANK LINE BETWEEN ENTRIES. Without one an appended
                    // file runs together and the boundary between two things
                    // gathered at different moments is invisible. Only when
                    // there is something before it, so the file does not begin
                    // with an empty line.
                    string sLead = "";
                    if (File.Exists(sPath) && new FileInfo(sPath).Length > 0)
                        sLead = Environment.NewLine;
                    File.AppendAllText(sPath, sLead + sText + Environment.NewLine,
                        new UTF8Encoding(true));
                }
                else
                    File.WriteAllText(sPath, sText, new UTF8Encoding(true));
                var oInfo = new FileInfo(sPath);
                return "{\"value\":" + Quote((bAppend ? "Added to " : "Saved to ")
                    + sPath + ", now " + oInfo.Length.ToString() + " bytes.") + "}";
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        /// <summary>
        /// Adds text to what is already on the clipboard, rather than
        /// replacing it. JSL has CopyToClipboard, which erases first, and no
        /// way to read the clipboard at all, so the append has to happen here.
        /// </summary>
        private static string ClipboardAdd(string sText)
        {
            if (string.IsNullOrEmpty(sText))
                return "{\"error\":\"Nothing to add\"}";
            try
            {
                string sExisting = System.Windows.Forms.Clipboard.ContainsText()
                    ? System.Windows.Forms.Clipboard.GetText() : "";
                string sJoined = sExisting == ""
                    ? sText : sExisting.TrimEnd() + Environment.NewLine + sText;
                System.Windows.Forms.Clipboard.SetText(sJoined);
                Log("  clipboard now holds: " + ClipboardFormats());
                return "{\"value\":" + Quote("Added. The clipboard now holds "
                    + sJoined.Length.ToString() + " characters.") + "}";
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        /// <summary>
        /// A page title turned into a name Windows will actually accept.
        ///
        /// PORTED FROM urlFido's folderNameFromTitle, which follows urlCheck's
        /// rules, because my own version had two latent faults, both the kind
        /// that fire on one page in a hundred: a TRAILING DOT OR SPACE is
        /// illegal at the end of a Windows name, and a RESERVED DEVICE NAME --
        /// CON, PRN, AUX, NUL, COM1 to COM9, LPT1 to LPT9 -- cannot be a file
        /// or folder at all, so an underscore goes in front to defang it.
        ///
        /// His other decisions are kept: original capitalisation and the spaces
        /// between words are PRESERVED rather than flattened into dashes,
        /// because the name is read by a person browsing Downloads.
        /// </summary>
        private static string SafeStem(string sPageTitle)
        {
            string sName = (sPageTitle ?? "").Trim();
            // A percent escape is read aloud one "percent two zero" at a time,
            // so the web's escaping is undone before anything else. Three
            // passes, because a doubly-escaped name (%2520) is common enough on
            // real sites to be worth it.
            for (int i = 0; i < 3 && sName.IndexOf('%') >= 0; i++)
            {
                string sBefore = sName;
                try { sName = Uri.UnescapeDataString(sName); }
                catch (Exception) { break; }
                if (sName == sBefore) break;
            }
            if (sName.Length == 0) sName = "report";
            sName = Regex.Replace(sName, "[<>:\"/\\\\|?*\\x00-\\x1f]", "");
            sName = Regex.Replace(sName, "\\s+", " ").Trim();
            while (sName.EndsWith(".") || sName.EndsWith(" "))
                sName = sName.Substring(0, sName.Length - 1);
            string sCheck = sName.ToUpperInvariant().Split('.')[0];
            foreach (string sReserved in new string[] {
                "CON", "PRN", "AUX", "NUL",
                "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
                "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9" })
            {
                if (sCheck == sReserved) { sName = "_" + sName; break; }
            }
            if (sName.Length == 0) sName = "report";
            if (sName.Length > 70) sName = sName.Substring(0, 70);
            while (sName.EndsWith(".") || sName.EndsWith(" "))
                sName = sName.Substring(0, sName.Length - 1);
            if (sName.Length == 0) sName = "report";
            return sName;
        }

        /// <summary>
        /// The real Downloads folder, read from the shell rather than assumed.
        /// </summary>
        private static string DownloadsFolder()
        {
            string sDownloads = null;
            try
            {
                sDownloads = (string) Microsoft.Win32.Registry.GetValue(
                    "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Shell Folders",
                    "{374DE290-123F-4565-9164-39C4925E467B}", null);
            }
            catch { }
            if (string.IsNullOrEmpty(sDownloads) || !Directory.Exists(sDownloads))
                sDownloads = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                    "Downloads");
            return sDownloads;
        }

        /// <summary>
        /// THE ONE FOLDER FOR THIS PAGE, shared by every command that writes.
        ///
        /// His revised convention, and it is a better one. Everything a page
        /// produces belongs together: the downloads, both accessibility
        /// reports, the extracted article. So there is one folder named after
        /// the page, and each tool names its own files -- IBM.htm, Axe.htm,
        /// Main.htm -- rather than each tool having a folder of its own.
        ///
        /// IT IS NO LONGER EMPTIED. Deleting and recreating it was defensible
        /// when the accessibility results were alone in it, and became data
        /// loss the moment downloads landed there too: seventeen files fetched
        /// at 20:03 were deleted by an accessibility run at 20:04. Each tool
        /// now replaces ITS OWN files by name, which is what "replaced with the
        /// new content" has to mean once the folder is shared.
        /// </summary>
        // --- Which browser HomerView drives ---------------------------------

        /// <summary>
        /// The browsers installed here, one to a line: name, tab, path.
        ///
        /// THIS TABLE IS DUPLICATED IN browsers.py, and the duplication is
        /// deliberate rather than careless. The JAWS side has no Python, and
        /// the NVDA add-on must not depend on this program being installed
        /// beside it, since it can be installed on its own from the .nvda-addon
        /// file. So each side finds browsers for itself.
        ///
        /// Two copies of a list is exactly the shape that drifts, and neither
        /// compiler can see the other, so checkHomerViewQuality compares them.
        /// That is the standing rule in this project: where two languages
        /// agree on something by convention rather than by compilation, write
        /// the check.
        ///
        /// Windows is asked three ways, in order of how much it knows. App
        /// Paths is where a program records where it lives. StartMenuInternet
        /// is where a browser records that it is a browser, and it is
        /// ENUMERABLE, so it finds browsers this table has never heard of.
        /// The usual folders are the last resort.
        ///
        /// NEWLINE SEPARATED, WITH A TAB INSIDE THE LINE, for the reason the
        /// tab lists learned the hard way: a control character is illegal in
        /// XML and a vertical bar appears in real titles and paths. A newline
        /// is one of the three control characters XML allows and cannot occur
        /// in a Windows path.
        /// </summary>
        /// <summary>
        /// WHAT A COMMAND SAYS WHEN IT NEEDS THE HOMERVIEW BROWSER AND THERE
        /// IS NOT ONE.
        ///
        /// Most of HomerView works in any Edge window: the finds, the
        /// selection commands, the menu, the hotkey summary, the
        /// documentation. Those never reach this program at all. What needs a
        /// browser under HomerView's control is anything that asks the PAGE a
        /// question or acts on it, because that travels over the DevTools
        /// protocol and the protocol needs a browser started with a debugging
        /// port on HomerView's own profile.
        ///
        /// SO THE MESSAGE NAMES THE KEY. "Not running. Press the launch key."
        /// told a reader that something was wrong and left them to work out
        /// what to do about it. A message that says which key to press is the
        /// same length and actually helps.
        ///
        /// One string, in one place, so every command says the same thing.
        /// </summary>
        private const string sNeedsHomerView =
            "This needs the HomerView browser. Press Alt+Control+Shift+H.";

        private static string[,] KnownBrowsers()
        {
            return new string[,]
            {
                { "Microsoft Edge", "msedge.exe", "Microsoft\\Edge\\Application" },
                { "Google Chrome", "chrome.exe", "Google\\Chrome\\Application" },
                { "Brave", "brave.exe", "BraveSoftware\\Brave-Browser\\Application" },
                { "Vivaldi", "vivaldi.exe", "Vivaldi\\Application" },
                { "Opera", "opera.exe", "Opera" },
                { "Chromium", "chrome.exe", "Chromium\\Application" },
            };
        }

        private static string AppPathsExecutable(string sExe)
        {
            string sKey = @"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\" + sExe;
            foreach (RegistryKey hive in new RegistryKey[]
                     { Registry.CurrentUser, Registry.LocalMachine })
            {
                try
                {
                    using (RegistryKey key = hive.OpenSubKey(sKey))
                    {
                        if (key == null) continue;
                        string sPath = (key.GetValue("") as string ?? "").Trim('"');
                        if (sPath != "" && File.Exists(sPath)) return sPath;
                    }
                }
                catch (Exception) { }
            }
            return "";
        }

        private static string FolderExecutable(string sExe, string sFolder)
        {
            foreach (string sVariable in new string[]
                     { "PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA" })
            {
                string sRoot = Environment.GetEnvironmentVariable(sVariable);
                if (string.IsNullOrEmpty(sRoot)) continue;
                string sTry = Path.Combine(Path.Combine(sRoot, sFolder), sExe);
                if (File.Exists(sTry)) return sTry;
            }
            return "";
        }

        private static string BrowserList()
        {
            var lLines = new List<string>();
            var setSeen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            string[,] lKnown = KnownBrowsers();
            for (int iRow = 0; iRow < lKnown.GetLength(0); iRow++)
            {
                string sName = lKnown[iRow, 0];
                string sExe = lKnown[iRow, 1];
                string sFolder = lKnown[iRow, 2];
                foreach (string sPath in new string[]
                         { AppPathsExecutable(sExe), FolderExecutable(sExe, sFolder) })
                {
                    if (sPath == "" || setSeen.Contains(sPath)) continue;
                    setSeen.Add(sPath);
                    lLines.Add(sName + "\t" + sPath);
                }
            }
            // Anything Windows calls a browser and this table does not know.
            foreach (RegistryKey hive in new RegistryKey[]
                     { Registry.LocalMachine, Registry.CurrentUser })
            {
                try
                {
                    using (RegistryKey keyRoot =
                           hive.OpenSubKey(@"SOFTWARE\Clients\StartMenuInternet"))
                    {
                        if (keyRoot == null) continue;
                        foreach (string sClient in keyRoot.GetSubKeyNames())
                        {
                            using (RegistryKey keyCommand =
                                   keyRoot.OpenSubKey(sClient + @"\shell\open\command"))
                            {
                                if (keyCommand == null) continue;
                                string sCommand = (keyCommand.GetValue("") as string ?? "").Trim();
                                string sPath = sCommand.StartsWith("\"")
                                    ? sCommand.Substring(1).Split('"')[0]
                                    : sCommand.Split(' ')[0];
                                if (sPath == "" || !File.Exists(sPath)) continue;
                                if (setSeen.Contains(sPath)) continue;
                                setSeen.Add(sPath);
                                lLines.Add(sClient + "\t" + sPath);
                            }
                        }
                    }
                }
                catch (Exception) { }
            }
            Log("  " + lLines.Count + " browser(s) found");
            return string.Join("\n", lLines.ToArray());
        }

        /// <summary>
        /// Where the browser choice is kept, which is the file the add-on
        /// writes. One store, so the two halves cannot disagree about which
        /// browser is in use.
        /// </summary>
        private static string SettingsFilePath()
        {
            // The local tree only (30 September 2026), the same folder the add-on
            // now keeps its settings in.
            string sFolder = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "HomerView");
            try { Directory.CreateDirectory(sFolder); }
            catch (Exception) { }
            return Path.Combine(sFolder, "HomerView.inix");
        }

        /// <summary>
        /// Record the chosen browser, then bind the JAWS keys inside it.
        ///
        /// The value arrives as the name, a tab, and the path, which is a line
        /// straight out of BrowserList, so the caller never has to take one
        /// apart and put it back together.
        ///
        /// EDITED IN PLACE RATHER THAN REWRITTEN. Somebody may have edited
        /// this file by hand, and inix keeps comments, blank lines and
        /// ordering precisely so a file a person has worked on comes back as
        /// they left it. Two values are changed and nothing else moves.
        /// </summary>
        private static string SetBrowser(string sValue)
        {
            string[] lParts = sValue.Split('\t');
            if (lParts.Length < 2 || lParts[1].Trim() == "")
                return "No browser was given.";
            string sName = lParts[0].Trim();
            string sPath = lParts[1].Trim();
            if (!File.Exists(sPath))
                return "There is no program at " + sPath + ".";

            // WRITTEN BY Homer.InixCodec RATHER THAN BY HAND, and the hand
            // written version this replaced is a good argument for the class.
            // It read the whole file, matched two keys by prefix, worked out
            // where [Preferences] began so a value could be inserted under it,
            // and wrote the lot back -- forty lines to change two values, none
            // of it aware of a multi-line value, a quoted key, or a section
            // named in a different case.
            //
            // InixCodec.writeValue does the same job and keeps the file as the
            // reader left it: comments, blank lines and ordering preserved, the
            // changed value changed in place rather than moved to the bottom.
            // It is the same codec the NVDA side uses through inix.py, so both
            // halves of HomerView now read and write this file the same way.
            string sFile = SettingsFilePath();
            if (!InixCodec.writeValue(sFile, "Preferences", "browser", sName) ||
                !InixCodec.writeValue(sFile, "Preferences", "browserPath", sPath))
                return "The settings file could not be written.";
            Log("  the browser is now " + sName + " at " + sPath);

            // AND THE KEYS HAVE TO MOVE WITH IT. JAWS names an application
            // script set after the executable, so the keys HomerView binds
            // live in a file called after whichever browser was chosen. Change
            // the browser and the new one has no HomerView keys while the old
            // one still has all of them. chainJawsScripts does the whole of
            // it, including removing the previous browser's files.
            string sChain = Path.Combine(
                AppFolder(),
                "scripts", "chainJawsScripts.cmd");
            if (!File.Exists(sChain))
            {
                Log("  chainJawsScripts is not installed, so no JAWS key was rebound");
                return sName + " will be used. Close the browser and press Alt+Control+Shift+H.";
            }
            try
            {
                var oStart = new ProcessStartInfo(sChain,
                    "-sBrowserExe " + Quote(Path.GetFileName(sPath)));
                oStart.UseShellExecute = false;
                oStart.CreateNoWindow = true;
                using (Process process = Process.Start(oStart))
                {
                    process.WaitForExit(180000);
                    Log("  chainJawsScripts finished with exit code " + process.ExitCode);
                }
            }
            catch (Exception exception)
            {
                Log("  chainJawsScripts could not be run: " + exception.Message);
                return sName + " will be used, but the JAWS keys could not be rebound.";
            }
            return sName + " will be used. Close the browser, press Alt+Control+Shift+H, "
                 + "and restart JAWS so its keys move to the new browser.";
        }

        private static string PageFolder(string sPageTitle)
        {
            string sFolder = Path.Combine(DownloadsFolder(), SafeStem(sPageTitle));
            Directory.CreateDirectory(sFolder);
            Log("  page folder: " + sFolder);
            return sFolder;
        }

        /// <summary>
        /// Opens a page or a local file in HOMERVIEW'S Edge, not the default
        /// browser.
        ///
        /// The guide used to be opened with cmd /c start, which asks Windows
        /// which program handles .htm. On a machine whose default browser is
        /// Firefox, the HomerView guide opened in Firefox — where not one
        /// HomerView command works, because there is no debugging connection
        /// to it. Anything HomerView opens belongs in HomerView's browser.
        ///
        /// A local path is turned into a file address first, because
        /// Target.createTarget wants a URL.
        /// </summary>
        private static string OpenPage(string sTarget)
        {
            if (string.IsNullOrEmpty(sTarget))
                return "{\"error\":\"Nothing named\"}";
            string sUrl = sTarget;
            if (!sUrl.Contains("://"))
            {
                if (!File.Exists(sUrl) && !Directory.Exists(sUrl))
                    return "{\"error\":" + Quote("There is nothing at " + sUrl) + "}";
                sUrl = new Uri(Path.GetFullPath(sUrl)).AbsoluteUri;
            }
            if (!ReadPort())
            {
                // OPENED IN WHATEVER BROWSER THE USER HAS, RATHER THAN REFUSED.
                //
                // Six commands come through here and all six want the same
                // thing: show the reader a file. The user guide, the history,
                // the developer notes, the quick start, the announcement and
                // the session log. None of them asks the page a question or
                // acts on it, so none of them actually needs the DevTools
                // protocol -- they were reaching for HomerView's browser only
                // because it was the browser to hand.
                //
                // Refusing to show somebody the user guide because a browser
                // is not running is the sort of thing that makes a program
                // feel brittle. Windows opens the file in whatever browser
                // they use, which is what they would have got anyway.
                Log("  no HomerView browser, so opening in the default one");
                try
                {
                    var oOpen = new ProcessStartInfo(sUrl);
                    oOpen.UseShellExecute = true;
                    Process.Start(oOpen);
                    return "{\"value\":\"Opened in your usual browser.\"}";
                }
                catch (Exception exception)
                {
                    Log("  and the default browser refused it: " + exception.Message);
                    return "{\"error\":\"" + sNeedsHomerView + "\"}";
                }
            }
            string sOutcome = OpenInTab(sUrl);
            if (sOutcome.StartsWith("but"))
                return "{\"error\":\"It could not be opened in HomerView.\"}";
            // THE PATH, NOT THE ADDRESS. A file address escapes every space as
            // %20, and a screen reader reads each one as "percent two zero", so
            // a name with four spaces in it arrives as a mouthful of numbers.
            // The path is what a person recognises.
            // RECORDED ONLY ON SUCCESS. A list of pages that failed to open
            // would be worse than no list: every entry an invitation to fail
            // again.
            RecentAdd(Path.GetFileName(sTarget) + "\t" + sUrl);
            return "{\"value\":" + Quote("Opened " + Path.GetFileName(sTarget)) + "}";
        }

        /// <summary>
        /// Every word on the page, for Copy All.
        /// </summary>
        private static string CopyAllText()
        {
            string sText = PageText();
            if (sText == null || sText == "" || sText.StartsWith("ERROR:"))
                return "{\"error\":\"The page's text could not be read.\"}";
            try
            {
                System.Windows.Forms.Clipboard.SetText(sText);
                Log("  clipboard now holds: " + ClipboardFormats());
                return "{\"value\":" + Quote("The whole page is on the clipboard, "
                    + sText.Length.ToString() + " characters.") + "}";
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        // --- The page's own text, and the IBM Equal Access engine ------------

        /// <summary>
        /// THE TEXT OF THE PAGE AS THE BROWSER HAS IT, which is what Control+A
        /// would select — not the virtual view.
        ///
        /// His distinction, and it decides both Copy All and Read All. JAWS's
        /// Say All speaks the VIRTUAL view from the CURSOR onward: close to the
        /// page but not the same, since the virtual view puts a link on a line
        /// of its own among other differences, and it starts wherever the
        /// reader happens to be. Copy All and Read All both take the whole
        /// document from the top, from the DOM, so the two halves of HomerView
        /// and the two screen readers all deliver the same characters.
        /// </summary>
        private static string PageText()
        {
            return EvaluateText(
                "(() => (document.body ? document.body.innerText : \"\"))()");
        }

        private const string sAxeCacheName = "axe.min.js";
        private static readonly string[] lAxeUrls = new string[] {
            "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js",
            "https://cdn.jsdelivr.net/npm/axe-core@4.10.2/axe.min.js",
            "https://unpkg.com/axe-core@4.10.2/axe.min.js" };

        /// <summary>
        /// Fetches an engine once, caches it, and injects it AS SOURCE TEXT.
        ///
        /// WHY THIS EXISTS: the axe command used to build a script element in
        /// the page and point it at a content delivery network. That works on a
        /// file:// page, which has no content security policy, and fails on a
        /// real site that has one — which is why "The testing engine could not
        /// be loaded" appeared on searx.space and never on HomerView's own
        /// start page. The failure looked like a HomerView fault and was a
        /// policy doing its job.
        ///
        /// Injected through Runtime.evaluate the source arrives in the page's
        /// own context through the debugger, so no policy is consulted at all.
        /// Readability and the IBM engine already came in this way; axe was the
        /// last one still knocking at the front door.
        /// </summary>
        private static bool InjectEngine(string sCacheName, string[] lUrls,
            string sPresentTest, int iSmallest)
        {
            if (EvaluateText(sPresentTest) == "yes")
                return true;
            string sCache = Path.Combine(
                Directory.GetParent(ProfileFolder()).FullName, "cache", sCacheName);
            string sSource = "";
            try
            {
                if (File.Exists(sCache) && new FileInfo(sCache).Length > iSmallest)
                    sSource = File.ReadAllText(sCache);
            }
            catch (Exception) { }

            // THE COPY INSTALLED WITH THE PROGRAM, BEFORE THE NETWORK.
            //
            // The engine used to come from a CDN on first use, with the cache
            // filled afterwards. On a machine where that download stalls, the
            // JAWS side sits in shellRun waiting -- and a blocked JSL script
            // blocks ALL of JAWS, so a tester lost speech everywhere for
            // minutes and never got a report.
            //
            // The build now downloads both engines and the installer ships
            // them, so the ordinary case never touches the network at all:
            // cache, then the installed asset, then a CDN only if neither is
            // there. Axe.js and Ace.js sit beside the program.
            if (sSource == "")
            {
                try
                {
                    string sShipped = Path.Combine(
                        AppFolder(),
                        sCacheName == sAxeCacheName ? "Axe.js"
                            : sCacheName == sNlpCacheName ? "Nlp.js" : "Ace.js");
                    if (File.Exists(sShipped) && new FileInfo(sShipped).Length > iSmallest)
                    {
                        sSource = File.ReadAllText(sShipped);
                        Log("  using the engine installed with the program: "
                            + Path.GetFileName(sShipped));
                    }
                }
                catch (Exception oError)
                { Log("  the installed engine could not be read: " + oError.Message); }
            }
            if (sSource == "")
            {
                foreach (string sUrl in lUrls)
                {
                    try
                    {
                        ServicePointManager.SecurityProtocol =
                            SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
                        var request = (HttpWebRequest)WebRequest.Create(sUrl);
                        // TIMEOUT IS NOT THE WHOLE STORY, AND THAT FROZE A
                        // SCREEN READER.
                        //
                        // HttpWebRequest.Timeout covers only getting the first
                        // response; READING THE BODY IS GOVERNED BY
                        // ReadWriteTimeout, WHICH DEFAULTS TO FIVE MINUTES. A
                        // stalled CDN could therefore hold this for minutes,
                        // three sources in a row, while the JAWS side sat in
                        // shellRun WAITING -- and a blocked JSL script blocks
                        // ALL of JAWS, so a tester lost speech everywhere, not
                        // just in HomerView. He heard it come back briefly
                        // between attempts and go again, which is exactly this.
                        //
                        // Ten seconds each. Axe is cached after the first
                        // success, so this cost is paid once on a working
                        // network and never becomes a freeze on a broken one.
                        request.Timeout = 10000;
                        request.ReadWriteTimeout = 10000;
                        request.UserAgent = "HomerView";
                        using (var response = (HttpWebResponse)request.GetResponse())
                        using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                        {
                            string sFetched = reader.ReadToEnd();
                            if (sFetched.Length > iSmallest)
                            {
                                sSource = sFetched;
                                try
                                {
                                    Directory.CreateDirectory(Path.GetDirectoryName(sCache));
                                    File.WriteAllText(sCache, sSource, new UTF8Encoding(false));
                                }
                                catch (Exception) { }
                                Log("  fetched " + sCacheName + " from " + sUrl + ", "
                                    + sSource.Length.ToString() + " characters");
                                break;
                            }
                        }
                    }
                    catch (Exception oError)
                    {
                        Log("  " + sCacheName + " from " + sUrl + " failed: " + oError.Message);
                    }
                }
            }
            if (sSource == "")
                return false;
            EvaluateText(sSource);
            bool bReady = EvaluateText(sPresentTest) == "yes";
            Log("  " + sCacheName + (bReady ? " is loaded in the page" : " did NOT load"));
            return bReady;
        }

        private const string sAxePresent =
            "(() => (typeof axe !== \"undefined\" && !!axe.run) ? \"yes\" : \"no\")()";

        private const string sAceCacheName = "ace.js";
        private static readonly string[] lAceUrls = new string[] {
            "https://unpkg.com/accessibility-checker-engine@latest/ace.js",
            "https://cdn.jsdelivr.net/npm/accessibility-checker-engine@latest/ace.js",
            "https://able.ibm.com/rules/archives/latest/js/ace.js" };

        // The engine reports a level and an outcome as a pair, and turning that
        // into words a reader can act on is most of the work. Same table as
        // ace.py on the NVDA side, so the two report identically.
        private static string AceBucket(string sLevel, string sOutcome)
        {
            string sKey = sLevel + "|" + sOutcome;
            if (sKey == "VIOLATION|FAIL") return "violation";
            if (sKey == "VIOLATION|POTENTIAL") return "needs review";
            if (sKey == "RECOMMENDATION|FAIL") return "recommendation";
            if (sKey == "RECOMMENDATION|POTENTIAL") return "needs review";
            if (sKey == "INFORMATION|MANUAL") return "manual check";
            if (sOutcome == "PASS") return "pass";
            return "other";
        }

        private static string Tidy(string sText)
        {
            if (sText == null) return "";
            return Regex.Replace(sText, "\\s+", " ").Trim();
        }

        private static string EscapeXmlText(string sText)
        {
            return (sText ?? "").Replace("&", "&amp;").Replace("<", "&lt;")
                .Replace(">", "&gt;").Replace("\"", "&quot;").Replace("'", "&apos;");
        }

        private static string ColumnName(int iIndex)
        {
            string sName = "";
            while (iIndex > 0)
            {
                int iRemainder = (iIndex - 1) % 26;
                iIndex = (iIndex - 1) / 26;
                sName = ((char)(65 + iRemainder)).ToString() + sName;
            }
            return sName;
        }

        private static string SheetXml(List<string[]> lRows)
        {
            var oText = new StringBuilder();
            oText.Append("<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>");
            oText.Append("<worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"><sheetData>");
            for (int iRow = 1; iRow <= lRows.Count; iRow++)
            {
                oText.Append("<row r=\"" + iRow.ToString() + "\">");
                string[] lRow = lRows[iRow - 1];
                for (int iColumn = 1; iColumn <= lRow.Length; iColumn++)
                {
                    string sCell = lRow[iColumn - 1] ?? "";
                    if (sCell.Length > 32000) sCell = sCell.Substring(0, 32000);
                    oText.Append("<c r=\"" + ColumnName(iColumn) + iRow.ToString()
                        + "\" t=\"inlineStr\"><is><t xml:space=\"preserve\">");
                    oText.Append(EscapeXmlText(sCell));
                    oText.Append("</t></is></c>");
                }
                oText.Append("</row>");
            }
            oText.Append("</sheetData></worksheet>");
            return oText.ToString();
        }

        /// <summary>
        /// A workbook, written by hand as a zip of XML.
        ///
        /// The same approach exportReport.py takes on the NVDA side, and for
        /// the same reason: an .xlsx is a zip of XML parts, so writing one
        /// needs no library and adds no dependency to a program that must run
        /// from a folder anywhere.
        /// </summary>
        private static void WriteXlsx(string sPath, List<KeyValuePair<string, List<string[]>>> lSheets)
        {
            using (var oFile = new FileStream(sPath, FileMode.Create, FileAccess.Write))
            using (var oZip = new System.IO.Compression.ZipArchive(
                oFile, System.IO.Compression.ZipArchiveMode.Create))
            {
                var oOverrides = new StringBuilder();
                var oWorkbookSheets = new StringBuilder();
                var oRelationships = new StringBuilder();
                for (int i = 1; i <= lSheets.Count; i++)
                {
                    oOverrides.Append("<Override PartName=\"/xl/worksheets/sheet" + i.ToString()
                        + ".xml\" ContentType=\"application/vnd.openxmlformats-officedocument."
                        + "spreadsheetml.worksheet+xml\"/>");
                    string sName = EscapeXmlText(lSheets[i - 1].Key);
                    if (sName.Length > 31) sName = sName.Substring(0, 31);
                    oWorkbookSheets.Append("<sheet name=\"" + sName + "\" sheetId=\"" + i.ToString()
                        + "\" r:id=\"rId" + i.ToString() + "\"/>");
                    oRelationships.Append("<Relationship Id=\"rId" + i.ToString()
                        + "\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/"
                        + "relationships/worksheet\" Target=\"worksheets/sheet" + i.ToString() + ".xml\"/>");
                }
                WriteZipEntry(oZip, "[Content_Types].xml",
                    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
                    + "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
                    + "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
                    + "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
                    + "<Override PartName=\"/xl/workbook.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"/>"
                    + oOverrides.ToString() + "</Types>");
                WriteZipEntry(oZip, "_rels/.rels",
                    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
                    + "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
                    + "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"xl/workbook.xml\"/>"
                    + "</Relationships>");
                WriteZipEntry(oZip, "xl/workbook.xml",
                    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
                    + "<workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" "
                    + "xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\">"
                    + "<sheets>" + oWorkbookSheets.ToString() + "</sheets></workbook>");
                WriteZipEntry(oZip, "xl/_rels/workbook.xml.rels",
                    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
                    + "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
                    + oRelationships.ToString() + "</Relationships>");
                for (int i = 1; i <= lSheets.Count; i++)
                    WriteZipEntry(oZip, "xl/worksheets/sheet" + i.ToString() + ".xml",
                        SheetXml(lSheets[i - 1].Value));
            }
        }

        private static void WriteZipEntry(System.IO.Compression.ZipArchive oZip,
            string sName, string sContent)
        {
            var oEntry = oZip.CreateEntry(sName);
            using (var oStream = oEntry.Open())
            using (var oWriter = new StreamWriter(oStream, new UTF8Encoding(false)))
                oWriter.Write(sContent);
        }

        private static string CsvCell(string sText)
        {
            string sCell = sText ?? "";
            if (sCell.IndexOfAny(new char[] { ',', '"', '\r', '\n' }) < 0)
                return sCell;
            return "\"" + sCell.Replace("\"", "\"\"") + "\"";
        }

        private static void WriteCsv(string sPath, List<string[]> lRows)
        {
            var oText = new StringBuilder();
            foreach (string[] lRow in lRows)
            {
                var lCells = new List<string>();
                foreach (string sCell in lRow) lCells.Add(CsvCell(sCell));
                oText.Append(string.Join(",", lCells.ToArray()));
                oText.Append("\r\n");
            }
            // A byte order mark, because Excel reads a CSV without one as ANSI
            // and turns every accented character into rubbish.
            File.WriteAllText(sPath, oText.ToString(), new UTF8Encoding(true));
        }

        /// <summary>
        /// Runs IBM Equal Access on the focused page and saves every format.
        ///
        /// The folder is his rule: a subdirectory of Downloads named after the
        /// page, replaced wholesale each run, holding the files that belong
        /// together. The HTML report is opened in HomerView's own browser when
        /// it is done, because that is where every other HomerView command
        /// works.
        /// </summary>
        private static string Ace(string sRuleset)
        {
            if (string.IsNullOrEmpty(sRuleset)) sRuleset = "IBM_Accessibility";
            if (!InjectEngine(sAceCacheName, lAceUrls,
                "(() => (typeof ace !== \"undefined\" && !!ace.Checker) ? \"yes\" : \"no\")()",
                100000))
                return "{\"error\":\"IBM Equal Access could not be loaded\"}";

            string sTitle = Tidy(EvaluateText("(() => document.title)()"));
            string sUrl = Tidy(EvaluateText("(() => location.href)()"));
            if (sTitle == "" || sTitle.StartsWith("ERROR:")) sTitle = sUrl;

            // THE REPORT IS REDUCED IN THE BROWSER, NOT SHIPPED WHOLE.
            //
            // This is why the command appeared to hang. It used to evaluate
            // JSON.stringify(report) and bring back the ENTIRE IBM report --
            // every passing result included, which on a large page is tens of
            // thousands of entries and many megabytes. That payload then went
            // through JsonToXml into an XmlDocument, which builds a DOM node
            // for every value in it. The browser was not slow; the parse was,
            // and on a big enough page it would not finish at all.
            //
            // The axe path never had this problem because it already reduces
            // in the browser: it returns the violations and a COUNT of the
            // passes. This now does the same. What comes back is one line per
            // finding and a count of the rest, so the payload is proportional
            // to what a person will read rather than to what the engine
            // examined. No JSON parsing is needed at all on this path.
            //
            // The old code also had NO logging between starting the run and
            // finishing it, so the log could not say which step had stalled.
            // Every step now says what it did and how long it took.
            Log("  IBM engine ready, running the " + sRuleset + " ruleset");
            DateTime oStarted = DateTime.UtcNow;
            // THE SCAN GETS ITS FULL TIME, AND THE SCRIPT STOPS WAITING SOONER.
            //
            // These were briefly matched at 45 seconds so the helper would
            // always answer inside the script's minute. Then he reported that
            // the Washington Post report DID appear -- just long after. Cutting
            // the budget would have turned a slow success into a guaranteed
            // failure on exactly the heavy pages where a report is worth most.
            //
            // So the two limits are deliberately DIFFERENT. The script stops
            // WAITING at a minute and says the report will be saved when it
            // finishes; the helper carries on and writes it. The reader gets
            // their screen reader back and the file still arrives.
            int iWas = iCallBudgetSeconds;
            iCallBudgetSeconds = 120;

            string sReport = EvaluateText(
                "(async () => {"
                + " const checker = new ace.Checker();"
                + " const report = await checker.check(document, [\"" + sRuleset + "\"]);"
                + " const lResults = report.results || [];"
                + " let iPass = 0;"
                + " const lRows = [];"
                + " for (const r of lResults) {"
                + "   const v = r.value || [];"
                + "   const sLevel = String(v[0] || ''), sOutcome = String(v[1] || '');"
                + "   if (sOutcome === 'PASS') { iPass += 1; continue; }"
                + "   const p = r.path || {};"
                + "   lRows.push([sLevel, sOutcome, String(r.ruleId || ''),"
                + "     String(r.message || '').replace(/\\s+/g, ' ').trim(),"
                + "     String(p.dom || p.aria || ''),"
                + "     String(r.snippet || '').replace(/\\s+/g, ' ').trim().slice(0, 400)"
                + "     ].join('\\u0001'));"
                + " }"
                + " return iPass + '\\u0002' + lResults.length + '\\u0002' + lRows.join('\\n');"
                + "})()");
            iCallBudgetSeconds = iWas;
            Log("  the engine answered "
                + (sReport == null ? "nothing" : sReport.Length.ToString() + " characters")
                + " after " + ((int) (DateTime.UtcNow - oStarted).TotalSeconds).ToString()
                + " seconds");
            if (sReport == null || sReport == "" || sReport.StartsWith("ERROR:"))
                return "{\"error\":" + Quote("The IBM engine did not finish on this page. "
                    + Abbreviate(sReport, 200)) + "}";

            string[] lHead = sReport.Split('\u0002');
            if (lHead.Length < 3)
                return "{\"error\":\"IBM answered unexpectedly\"}";
            int iPassed = 0;
            int.TryParse(lHead[0], out iPassed);

            var lRows = new List<string[]>();
            lRows.Add(new string[] { "Kind", "Rule", "Message", "Path", "Snippet" });
            var dBuckets = new Dictionary<string, List<string[]>>();
            var dCounts = new Dictionary<string, int>();
            foreach (string sName in new string[] {
                "violation", "needs review", "recommendation", "manual check", "pass", "other" })
            {
                dBuckets[sName] = new List<string[]>();
                dCounts[sName] = 0;
            }
            dCounts["pass"] = iPassed;

            foreach (string sLine in lHead[2].Split('\n'))
            {
                if (sLine.Trim() == "") continue;
                string[] lField = sLine.Split('\u0001');
                if (lField.Length < 6) continue;
                string sBucket = AceBucket(lField[0], lField[1]);
                if (sBucket == "pass") { dCounts["pass"] = dCounts["pass"] + 1; continue; }
                dCounts[sBucket] = dCounts[sBucket] + 1;
                dBuckets[sBucket].Add(new string[] {
                    sBucket, lField[2], lField[3], lField[4], lField[5] });
            }
            Log("  " + dCounts["violation"].ToString() + " violations, "
                + dCounts["needs review"].ToString() + " to review, "
                + dCounts["recommendation"].ToString() + " recommendations, "
                + dCounts["manual check"].ToString() + " manual, "
                + dCounts["pass"].ToString() + " passed");

            foreach (string sName in new string[] {
                "violation", "needs review", "recommendation", "manual check" })
                foreach (string[] lRow in dBuckets[sName]) lRows.Add(lRow);

            var lSheets = new List<KeyValuePair<string, List<string[]>>>();
            var lSummary = new List<string[]>();
            lSummary.Add(new string[] { "Page", sTitle });
            lSummary.Add(new string[] { "Address", sUrl });
            lSummary.Add(new string[] { "Ruleset", sRuleset });
            lSummary.Add(new string[] { "Tested", DateTime.Now.ToString("yyyy-MM-dd HH:mm") });
            lSummary.Add(new string[] { "", "" });
            foreach (string sName in new string[] {
                "violation", "needs review", "recommendation", "manual check", "pass" })
                lSummary.Add(new string[] { sName, dCounts[sName].ToString() });
            lSheets.Add(new KeyValuePair<string, List<string[]>>("Summary", lSummary));
            foreach (string sName in new string[] {
                "violation", "needs review", "recommendation", "manual check" })
            {
                if (dBuckets[sName].Count == 0) continue;
                var lSheetRows = new List<string[]>();
                lSheetRows.Add(new string[] { "Rule", "Message", "Path", "Snippet" });
                foreach (string[] lRow in dBuckets[sName])
                    lSheetRows.Add(new string[] { lRow[1], lRow[2], lRow[3], lRow[4] });
                string sSheetName = sName.Substring(0, 1).ToUpper() + sName.Substring(1);
                lSheets.Add(new KeyValuePair<string, List<string[]>>(sSheetName, lSheetRows));
            }

            string sFolder = PageFolder(sTitle);
            string sCaptured = CapturePage(sFolder);
            var lWritten = new List<string>();
            string sHtmlPath = Path.Combine(sFolder, "IBM.htm");
            try
            {
                // BUILT FROM THE ROWS, not from the engine's own output.
                // Shipping the whole report back is what made this command
                // appear to hang, so the json here is the same findings the
                // other three formats hold, written as json.
                var oJson = new StringBuilder();
                oJson.Append("{\"page\":" + Quote(sTitle) + ",");
                oJson.Append("\"address\":" + Quote(sUrl) + ",");
                oJson.Append("\"ruleset\":" + Quote(sRuleset) + ",");
                oJson.Append("\"counts\":{");
                bool bFirst = true;
                foreach (string sName in new string[] {
                    "violation", "needs review", "recommendation", "manual check", "pass" })
                {
                    if (!bFirst) oJson.Append(",");
                    bFirst = false;
                    oJson.Append(Quote(sName) + ":" + dCounts[sName].ToString());
                }
                oJson.Append("},\"findings\":[");
                bFirst = true;
                for (int i = 1; i < lRows.Count; i++)
                {
                    if (!bFirst) oJson.Append(",");
                    bFirst = false;
                    oJson.Append("{\"kind\":" + Quote(lRows[i][0])
                        + ",\"rule\":" + Quote(lRows[i][1])
                        + ",\"message\":" + Quote(lRows[i][2])
                        + ",\"path\":" + Quote(lRows[i][3])
                        + ",\"snippet\":" + Quote(lRows[i][4]) + "}");
                }
                oJson.Append("]}");
                File.WriteAllText(Path.Combine(sFolder, "IBM.json"),
                    oJson.ToString(), new UTF8Encoding(true));
                lWritten.Add("IBM.json");
            }
            catch (Exception oError) { Log("  json failed: " + oError.Message); }
            try
            {
                WriteCsv(Path.Combine(sFolder, "IBM.csv"), lRows);
                lWritten.Add("IBM.csv");
                Log("  wrote IBM.csv");
            }
            catch (Exception oError) { Log("  csv failed: " + oError.Message); }
            try
            {
                WriteXlsx(Path.Combine(sFolder, "IBM.xlsx"), lSheets);
                lWritten.Add("IBM.xlsx");
                Log("  wrote IBM.xlsx");
            }
            catch (Exception oError) { Log("  xlsx failed: " + oError.Message); }
            try
            {
                File.WriteAllText(sHtmlPath,
                    AceHtml(sTitle, sUrl, sRuleset, dCounts, dBuckets), new UTF8Encoding(true));
                lWritten.Add("IBM.htm");
                Log("  wrote IBM.htm");
            }
            catch (Exception oError) { Log("  html failed: " + oError.Message); }

            string sOpened = "";
            if (File.Exists(sHtmlPath))
                sOpened = OpenInTab(new Uri(sHtmlPath).AbsoluteUri);

            // ONE SENTENCE, SPOKEN, BECAUSE THE REPORT IS THE ANSWER.
            //
            // This used to return a multi-line summary, which sayOrShow quite
            // correctly put in the Virtual Viewer -- and the viewer takes
            // focus, so the report that had just been opened in a tab was
            // sitting behind a buffer repeating what it says. The detail
            // belongs in the report; what is spoken is only enough to know it
            // worked and roughly what was found.
            var oAnswer = new StringBuilder();
            oAnswer.Append(dCounts["violation"].ToString() + " violations, ");
            oAnswer.Append(dCounts["needs review"].ToString() + " to review, ");
            oAnswer.Append(dCounts["recommendation"].ToString() + " recommendations, ");
            oAnswer.Append(dCounts["pass"].ToString() + " passed. ");
            oAnswer.Append((lWritten.Count + (sCaptured == "" ? 0
                : sCaptured.Split(',').Length)).ToString() + " files in Downloads, ");
            oAnswer.Append(Path.GetFileName(sFolder) + ". ");
            oAnswer.Append(sOpened == "" ? "The report was not opened."
                : "The report is " + sOpened);
            return "{\"value\":" + Quote(oAnswer.ToString()) + "}";
        }

        private static string EscapeJson(string sText)
        {
            return (sText ?? "").Replace("\\", "\\\\").Replace("\"", "\\\"")
                .Replace("\r", " ").Replace("\n", " ");
        }

        private static string AceHtml(string sTitle, string sUrl, string sRuleset,
            Dictionary<string, int> dCounts, Dictionary<string, List<string[]>> dBuckets)
        {
            var oText = new StringBuilder();
            oText.Append("<!DOCTYPE html>\r\n<html lang=\"en\">\r\n<head>\r\n");
            // THE ENGINE'S NAME FIRST, SO JAWSKey+T IDENTIFIES THE TAB.
            // Two reports of the same page both began "Accessibility
            // report", so hearing the title told a reader nothing about
            // WHICH one they were in.
            // NO PAGE TITLE AFTER IT. The reader arrived here FROM that page,
            // so repeating its title only makes JAWSKey+T longer to hear
            // before the part that identifies the tab. The name alone.
            oText.Append("<meta charset=\"utf-8\">\r\n<title>IBM Accessibility Report</title>\r\n</head>\r\n<body>\r\n");
            oText.Append("<h1>Accessibility report</h1>\r\n");
            oText.Append("<p><a href=\"#findings\">Skip to the findings</a></p>\r\n");
            oText.Append("<h2>What was tested</h2>\r\n<ul>\r\n");
            oText.Append("<li>Page: " + EscapeHtml(sTitle) + "</li>\r\n");
            oText.Append("<li>Address: <a href=\"" + EscapeHtml(sUrl) + "\">"
                + EscapeHtml(sUrl) + "</a></li>\r\n");
            oText.Append("<li>Engine: IBM Equal Access, ruleset " + EscapeHtml(sRuleset)
                + ", which folds EN 301 549 and Section 508 in with WCAG</li>\r\n");
            oText.Append("<li>Tested: " + DateTime.Now.ToString("yyyy-MM-dd HH:mm") + "</li>\r\n");
            oText.Append("</ul>\r\n<h2>How much was found</h2>\r\n<ul>\r\n");
            oText.Append("<li>" + dCounts["violation"].ToString()
                + " violations, confirmed failures that need fixing</li>\r\n");
            oText.Append("<li>" + dCounts["needs review"].ToString()
                + " that need review, where a person has to judge</li>\r\n");
            oText.Append("<li>" + dCounts["recommendation"].ToString()
                + " recommendations, not failures but worth improving</li>\r\n");
            oText.Append("<li>" + dCounts["manual check"].ToString()
                + " manual checks, which the engine cannot decide at all</li>\r\n");
            oText.Append("<li>" + dCounts["pass"].ToString() + " passed</li>\r\n</ul>\r\n");
            oText.Append("<h2 id=\"findings\">Findings</h2>\r\n");
            bool bAny = false;
            foreach (string sName in new string[] {
                "violation", "needs review", "recommendation", "manual check" })
            {
                if (dBuckets[sName].Count == 0) continue;
                bAny = true;
                oText.Append("<h3>" + EscapeHtml(sName) + " ("
                    + dBuckets[sName].Count.ToString() + ")</h3>\r\n");
                foreach (string[] lRow in dBuckets[sName])
                {
                    oText.Append("<h4>" + EscapeHtml(lRow[1]) + "</h4>\r\n");
                    oText.Append("<p>" + EscapeHtml(lRow[2]) + "</p>\r\n<ul>\r\n");
                    oText.Append("<li>Where: <code>" + EscapeHtml(lRow[3]) + "</code></li>\r\n");
                    if (lRow[4] != "")
                        oText.Append("<li>Element: <code>" + EscapeHtml(lRow[4]) + "</code></li>\r\n");
                    oText.Append("</ul>\r\n");
                }
            }
            if (!bAny)
                oText.Append("<p>Nothing was found that needs attention.</p>\r\n");
            oText.Append("</body>\r\n</html>\r\n");
            return oText.ToString();
        }

        // --- The axe report, saved and opened ------------------------------

        /// <summary>
        /// Every WCAG success criterion axe can name, with its short name,
        /// conformance level and principle.
        ///
        /// Transcribed mechanically from wcag.py rather than retyped, because a
        /// wrong criterion name in a report is worse than no name: it looks
        /// authoritative and sends a publisher to the wrong place. axe tags a
        /// violation "wcag111" and this turns that into "1.1.1 Non-text
        /// Content, Level A, Perceivable".
        /// </summary>
        private static Dictionary<string, string[]> WcagTable()
        {
            var dWcag = new Dictionary<string, string[]>();
            dWcag["1.1.1"] = new string[] { "Non-text Content", "A", "Perceivable" };
            dWcag["1.2.1"] = new string[] { "Audio-only and Video-only (Prerecorded)", "A", "Perceivable" };
            dWcag["1.2.2"] = new string[] { "Captions (Prerecorded)", "A", "Perceivable" };
            dWcag["1.2.3"] = new string[] { "Audio Description or Media Alternative", "A", "Perceivable" };
            dWcag["1.2.4"] = new string[] { "Captions (Live)", "AA", "Perceivable" };
            dWcag["1.2.5"] = new string[] { "Audio Description (Prerecorded)", "AA", "Perceivable" };
            dWcag["1.2.6"] = new string[] { "Sign Language (Prerecorded)", "AAA", "Perceivable" };
            dWcag["1.2.7"] = new string[] { "Extended Audio Description (Prerecorded)", "AAA", "Perceivable" };
            dWcag["1.2.8"] = new string[] { "Media Alternative (Prerecorded)", "AAA", "Perceivable" };
            dWcag["1.2.9"] = new string[] { "Audio-only (Live)", "AAA", "Perceivable" };
            dWcag["1.3.1"] = new string[] { "Info and Relationships", "A", "Perceivable" };
            dWcag["1.3.2"] = new string[] { "Meaningful Sequence", "A", "Perceivable" };
            dWcag["1.3.3"] = new string[] { "Sensory Characteristics", "A", "Perceivable" };
            dWcag["1.3.4"] = new string[] { "Orientation", "AA", "Perceivable" };
            dWcag["1.3.5"] = new string[] { "Identify Input Purpose", "AA", "Perceivable" };
            dWcag["1.3.6"] = new string[] { "Identify Purpose", "AAA", "Perceivable" };
            dWcag["1.4.1"] = new string[] { "Use of Color", "A", "Perceivable" };
            dWcag["1.4.2"] = new string[] { "Audio Control", "A", "Perceivable" };
            dWcag["1.4.3"] = new string[] { "Contrast (Minimum)", "AA", "Perceivable" };
            dWcag["1.4.4"] = new string[] { "Resize Text", "AA", "Perceivable" };
            dWcag["1.4.5"] = new string[] { "Images of Text", "AA", "Perceivable" };
            dWcag["1.4.6"] = new string[] { "Contrast (Enhanced)", "AAA", "Perceivable" };
            dWcag["1.4.7"] = new string[] { "Low or No Background Audio", "AAA", "Perceivable" };
            dWcag["1.4.8"] = new string[] { "Visual Presentation", "AAA", "Perceivable" };
            dWcag["1.4.9"] = new string[] { "Images of Text (No Exception)", "AAA", "Perceivable" };
            dWcag["1.4.10"] = new string[] { "Reflow", "AA", "Perceivable" };
            dWcag["1.4.11"] = new string[] { "Non-text Contrast", "AA", "Perceivable" };
            dWcag["1.4.12"] = new string[] { "Text Spacing", "AA", "Perceivable" };
            dWcag["1.4.13"] = new string[] { "Content on Hover or Focus", "AA", "Perceivable" };
            dWcag["2.1.1"] = new string[] { "Keyboard", "A", "Operable" };
            dWcag["2.1.2"] = new string[] { "No Keyboard Trap", "A", "Operable" };
            dWcag["2.1.3"] = new string[] { "Keyboard (No Exception)", "AAA", "Operable" };
            dWcag["2.1.4"] = new string[] { "Character Key Shortcuts", "A", "Operable" };
            dWcag["2.2.1"] = new string[] { "Timing Adjustable", "A", "Operable" };
            dWcag["2.2.2"] = new string[] { "Pause, Stop, Hide", "A", "Operable" };
            dWcag["2.2.3"] = new string[] { "No Timing", "AAA", "Operable" };
            dWcag["2.2.4"] = new string[] { "Interruptions", "AAA", "Operable" };
            dWcag["2.2.5"] = new string[] { "Re-authenticating", "AAA", "Operable" };
            dWcag["2.2.6"] = new string[] { "Timeouts", "AAA", "Operable" };
            dWcag["2.3.1"] = new string[] { "Three Flashes or Below Threshold", "A", "Operable" };
            dWcag["2.3.2"] = new string[] { "Three Flashes", "AAA", "Operable" };
            dWcag["2.3.3"] = new string[] { "Animation from Interactions", "AAA", "Operable" };
            dWcag["2.4.1"] = new string[] { "Bypass Blocks", "A", "Operable" };
            dWcag["2.4.2"] = new string[] { "Page Titled", "A", "Operable" };
            dWcag["2.4.3"] = new string[] { "Focus Order", "A", "Operable" };
            dWcag["2.4.4"] = new string[] { "Link Purpose (In Context)", "A", "Operable" };
            dWcag["2.4.5"] = new string[] { "Multiple Ways", "AA", "Operable" };
            dWcag["2.4.6"] = new string[] { "Headings and Labels", "AA", "Operable" };
            dWcag["2.4.7"] = new string[] { "Focus Visible", "AA", "Operable" };
            dWcag["2.4.8"] = new string[] { "Location", "AAA", "Operable" };
            dWcag["2.4.9"] = new string[] { "Link Purpose (Link Only)", "AAA", "Operable" };
            dWcag["2.4.10"] = new string[] { "Section Headings", "AAA", "Operable" };
            dWcag["2.4.11"] = new string[] { "Focus Not Obscured (Minimum)", "AA", "Operable" };
            dWcag["2.4.12"] = new string[] { "Focus Not Obscured (Enhanced)", "AAA", "Operable" };
            dWcag["2.4.13"] = new string[] { "Focus Appearance", "AA", "Operable" };
            dWcag["2.5.1"] = new string[] { "Pointer Gestures", "A", "Operable" };
            dWcag["2.5.2"] = new string[] { "Pointer Cancellation", "A", "Operable" };
            dWcag["2.5.3"] = new string[] { "Label in Name", "A", "Operable" };
            dWcag["2.5.4"] = new string[] { "Motion Actuation", "A", "Operable" };
            dWcag["2.5.5"] = new string[] { "Target Size (Enhanced)", "AAA", "Operable" };
            dWcag["2.5.6"] = new string[] { "Concurrent Input Mechanisms", "AAA", "Operable" };
            dWcag["2.5.7"] = new string[] { "Dragging Movements", "AA", "Operable" };
            dWcag["2.5.8"] = new string[] { "Target Size (Minimum)", "AA", "Operable" };
            dWcag["3.1.1"] = new string[] { "Language of Page", "A", "Understandable" };
            dWcag["3.1.2"] = new string[] { "Language of Parts", "AA", "Understandable" };
            dWcag["3.1.3"] = new string[] { "Unusual Words", "AAA", "Understandable" };
            dWcag["3.1.4"] = new string[] { "Abbreviations", "AAA", "Understandable" };
            dWcag["3.1.5"] = new string[] { "Reading Level", "AAA", "Understandable" };
            dWcag["3.1.6"] = new string[] { "Pronunciation", "AAA", "Understandable" };
            dWcag["3.2.1"] = new string[] { "On Focus", "A", "Understandable" };
            dWcag["3.2.2"] = new string[] { "On Input", "A", "Understandable" };
            dWcag["3.2.3"] = new string[] { "Consistent Navigation", "AA", "Understandable" };
            dWcag["3.2.4"] = new string[] { "Consistent Identification", "AA", "Understandable" };
            dWcag["3.2.5"] = new string[] { "Change on Request", "AAA", "Understandable" };
            dWcag["3.2.6"] = new string[] { "Consistent Help", "A", "Understandable" };
            dWcag["3.3.1"] = new string[] { "Error Identification", "A", "Understandable" };
            dWcag["3.3.2"] = new string[] { "Labels or Instructions", "A", "Understandable" };
            dWcag["3.3.3"] = new string[] { "Error Suggestion", "AA", "Understandable" };
            dWcag["3.3.4"] = new string[] { "Error Prevention (Legal, Financial, Data)", "AA", "Understandable" };
            dWcag["3.3.5"] = new string[] { "Help", "AAA", "Understandable" };
            dWcag["3.3.6"] = new string[] { "Error Prevention (All)", "AAA", "Understandable" };
            dWcag["3.3.7"] = new string[] { "Redundant Entry", "A", "Understandable" };
            dWcag["3.3.8"] = new string[] { "Accessible Authentication (Minimum)", "AA", "Understandable" };
            dWcag["3.3.9"] = new string[] { "Accessible Authentication (Enhanced)", "AAA", "Understandable" };
            dWcag["4.1.1"] = new string[] { "Parsing", "A", "Robust" };
            dWcag["4.1.2"] = new string[] { "Name, Role, Value", "A", "Robust" };
            dWcag["4.1.3"] = new string[] { "Status Messages", "AA", "Robust" };
            return dWcag;
        }

        private static string WcagFromTag(string sTag)
        {
            // axe writes 1.1.1 as wcag111 and 1.4.10 as wcag1410. The first two
            // digits are always one each; whatever follows is the third part.
            Match match = Regex.Match(sTag, "^wcag(\\d)(\\d)(\\d+)$");
            if (!match.Success) return "";
            return match.Groups[1].Value + "." + match.Groups[2].Value + "."
                + match.Groups[3].Value;
        }

        /// <summary>
        /// Runs axe and writes ONE readable file, opened when it is done.
        ///
        /// His rule for this one: a single file, so no folder — Downloads
        /// holding "Axe-&lt;page title&gt;.htm". The shape follows report.py, which
        /// took it from urlCheck: a plain-language summary first, then the
        /// severity breakdown, then each violation with its WCAG criterion
        /// NAMED and its level given, the places it occurs, and the engine's
        /// own explanation of why.
        ///
        /// One thing from urlCheck is deliberately left out, as report.py also
        /// leaves it out: a coloured emoji beside each severity. A screen
        /// reader says "red circle" immediately before the word "critical", so
        /// the severity arrives twice and one of them is noise.
        /// </summary>
        private static string AxeReport()
        {
            if (!InjectEngine(sAxeCacheName, lAxeUrls, sAxePresent, 200000))
                return "{\"error\":\"axe could not be loaded\"}";

            string sTitle = Tidy(EvaluateText("(() => document.title)()"));
            string sUrl = Tidy(EvaluateText("(() => location.href)()"));
            if (sTitle == "" || sTitle.StartsWith("ERROR:")) sTitle = sUrl;

            string sJson = EvaluateText(
                "(async () => { const d = await axe.run(document, {"
                + " runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21aa','best-practice']},"
                + " resultTypes: ['violations','incomplete','passes','inapplicable']});"
                + " return JSON.stringify({violations: d.violations, incomplete: d.incomplete,"
                + " passes: d.passes.length, inapplicable: d.inapplicable.length}); })()");
            if (sJson == null || sJson == "" || sJson.StartsWith("ERROR:"))
                return "{\"error\":\"axe returned nothing\"}";

            string sXml = JsonToXml(sJson);
            if (sXml == null)
                return "{\"error\":\"axe results unreadable\"}";
            var oDocument = new XmlDocument();
            try { oDocument.LoadXml(sXml); }
            catch { return "{\"error\":\"axe results unreadable\"}"; }

            var dWcag = WcagTable();
            var oBody = new StringBuilder();
            var lTopRules = new List<string>();
            var lRuleCounts = new List<KeyValuePair<int, string>>();
            int iViolations = 0;
            int iPlaces = 0;
            int iWeighted = 0;
            int iPageBytes = 0;
            int.TryParse(EvaluateText(
                "(() => String(document.documentElement.outerHTML.length))()"),
                out iPageBytes);
            var dImpact = new Dictionary<string, int>();
            foreach (string sName in new string[] { "critical", "serious", "moderate", "minor" })
                dImpact[sName] = 0;

            foreach (string sGroup in new string[] { "violations", "incomplete" })
            {
                XmlNodeList lItems = oDocument.SelectNodes("/root/" + sGroup + "/item");
                if (lItems.Count == 0) continue;
                oBody.Append("<h2 id=\"" + sGroup + "\">"
                    + (sGroup == "violations" ? "Violations" : "Needing human review")
                    + " (" + lItems.Count.ToString() + ")</h2>\r\n");
                foreach (XmlNode oItem in lItems)
                {
                    XmlNode oImpact = oItem.SelectSingleNode("impact");
                    XmlNode oHelp = oItem.SelectSingleNode("help");
                    XmlNode oId = oItem.SelectSingleNode("id");
                    XmlNode oDescription = oItem.SelectSingleNode("description");
                    XmlNode oHelpUrl = oItem.SelectSingleNode("helpUrl");
                    XmlNodeList lNodes = oItem.SelectNodes("nodes/item");
                    string sImpact = oImpact == null ? "" : oImpact.InnerText;
                    if (sGroup == "violations")
                    {
                        iViolations += 1;
                        iPlaces += lNodes.Count;
                        if (dImpact.ContainsKey(sImpact)) dImpact[sImpact] = dImpact[sImpact] + 1;
                        // urlCheck's weighting: minor 1, moderate 2,
                        // serious 3, critical 4. Best practice and unknown
                        // impact are left out, having no defined severity.
                        int iWeight = 0;
                        if (sImpact == "minor") iWeight = 1;
                        if (sImpact == "moderate") iWeight = 2;
                        if (sImpact == "serious") iWeight = 3;
                        if (sImpact == "critical") iWeight = 4;
                        iWeighted += iWeight * lNodes.Count;
                        lRuleCounts.Add(new KeyValuePair<int, string>(lNodes.Count,
                            EscapeHtml((oId == null ? "" : oId.InnerText) + " - "
                                + (oHelp == null ? "" : oHelp.InnerText))
                                + ": " + lNodes.Count.ToString()
                                + (lNodes.Count == 1 ? " place" : " places")));
                    }
                    oBody.Append("<h3>" + EscapeHtml(oHelp == null ? "" : oHelp.InnerText)
                        + "</h3>\r\n<ul>\r\n");
                    if (sImpact != "")
                        oBody.Append("<li>Impact: " + EscapeHtml(sImpact) + "</li>\r\n");
                    oBody.Append("<li>Places: " + lNodes.Count.ToString() + "</li>\r\n");
                    var lCriteria = new List<string>();
                    foreach (XmlNode oTag in oItem.SelectNodes("tags/item"))
                    {
                        string sNumber = WcagFromTag(oTag.InnerText);
                        if (sNumber == "" || !dWcag.ContainsKey(sNumber)) continue;
                        string[] lFacts = dWcag[sNumber];
                        lCriteria.Add(sNumber + " " + lFacts[0] + ", Level " + lFacts[1]
                            + ", " + lFacts[2]);
                    }
                    if (lCriteria.Count > 0)
                        oBody.Append("<li>WCAG: " + EscapeHtml(
                            string.Join("; ", lCriteria.ToArray())) + "</li>\r\n");
                    else
                        oBody.Append("<li>Best practice, not a WCAG requirement</li>\r\n");
                    if (oDescription != null)
                        oBody.Append("<li>" + EscapeHtml(oDescription.InnerText) + "</li>\r\n");
                    if (oId != null)
                        oBody.Append("<li>Rule: " + EscapeHtml(oId.InnerText) + "</li>\r\n");
                    if (oHelpUrl != null)
                        oBody.Append("<li><a href=\"" + EscapeHtml(oHelpUrl.InnerText)
                            + "\">How to fix it</a></li>\r\n");
                    oBody.Append("</ul>\r\n");
                    int iShown = 0;
                    foreach (XmlNode oNode in lNodes)
                    {
                        if (iShown >= 5) break;
                        iShown += 1;
                        XmlNode oTarget = oNode.SelectSingleNode("target/item");
                        XmlNode oHtml = oNode.SelectSingleNode("html");
                        XmlNode oSummary = oNode.SelectSingleNode("failureSummary");
                        oBody.Append("<h4>Place " + iShown.ToString() + "</h4>\r\n<ul>\r\n");
                        if (oTarget != null)
                            oBody.Append("<li>Selector: <code>"
                                + EscapeHtml(oTarget.InnerText) + "</code></li>\r\n");
                        if (oHtml != null)
                        {
                            string sSnippet = Tidy(oHtml.InnerText);
                            if (sSnippet.Length > 300) sSnippet = sSnippet.Substring(0, 300);
                            oBody.Append("<li>Element: <code>" + EscapeHtml(sSnippet)
                                + "</code></li>\r\n");
                        }
                        if (oSummary != null)
                            oBody.Append("<li>" + EscapeHtml(Tidy(oSummary.InnerText))
                                + "</li>\r\n");
                        oBody.Append("</ul>\r\n");
                    }
                    if (lNodes.Count > iShown)
                        oBody.Append("<p>And " + (lNodes.Count - iShown).ToString()
                            + " more places.</p>\r\n");
                }
            }

            lRuleCounts.Sort(delegate (KeyValuePair<int, string> a,
                KeyValuePair<int, string> b) { return b.Key.CompareTo(a.Key); });
            for (int i = 0; i < lRuleCounts.Count && i < 3; i++)
                lTopRules.Add(lRuleCounts[i].Value);

            XmlNode oPasses = oDocument.SelectSingleNode("/root/passes");
            XmlNode oInapplicable = oDocument.SelectSingleNode("/root/inapplicable");
            var oText = new StringBuilder();
            oText.Append("<!DOCTYPE html>\r\n<html lang=\"en\">\r\n<head>\r\n");
            // THE ENGINE'S NAME FIRST, SO JAWSKey+T IDENTIFIES THE TAB.
            // Two reports of the same page both began "Accessibility
            // report", so hearing the title told a reader nothing about
            // WHICH one they were in.
            // NO PAGE TITLE AFTER IT. The reader arrived here FROM that page,
            // so repeating its title only makes JAWSKey+T longer to hear
            // before the part that identifies the tab. The name alone.
            oText.Append("<meta charset=\"utf-8\">\r\n<title>Axe Accessibility Report</title>\r\n</head>\r\n<body>\r\n<h1>Accessibility report</h1>\r\n");
            oText.Append("<p><a href=\"#violations\">Skip to the violations</a></p>\r\n");
            oText.Append("<h2>In plain words</h2>\r\n<p>");
            if (iViolations == 0)
                oText.Append("Nothing failed automatically. That is not the same as "
                    + "being accessible: an automated engine finds perhaps a third of "
                    + "what a person would.");
            else
                oText.Append("This page has " + iViolations.ToString()
                    + " rules failed, in " + iPlaces.ToString()
                    + " places. An automated engine finds perhaps a third of what a "
                    + "person testing by hand would, so this is a floor rather than a "
                    + "verdict.");
            oText.Append("</p>\r\n<h2>What was tested</h2>\r\n<ul>\r\n");
            oText.Append("<li>Page: " + EscapeHtml(sTitle) + "</li>\r\n");
            oText.Append("<li>Address: <a href=\"" + EscapeHtml(sUrl) + "\">"
                + EscapeHtml(sUrl) + "</a></li>\r\n");
            oText.Append("<li>Engine: Deque axe-core</li>\r\n");
            oText.Append("<li>Standards: WCAG 2.0 A and AA, WCAG 2.1 AA, and best practice</li>\r\n");
            oText.Append("<li>Tested: " + DateTime.Now.ToString("yyyy-MM-dd HH:mm") + "</li>\r\n");
            oText.Append("</ul>\r\n<h2>How much was found</h2>\r\n<ul>\r\n");
            foreach (string sName in new string[] { "critical", "serious", "moderate", "minor" })
                oText.Append("<li>" + dImpact[sName].ToString() + " " + sName + "</li>\r\n");
            if (oPasses != null)
                oText.Append("<li>" + EscapeHtml(oPasses.InnerText) + " kinds of check passed</li>\r\n");
            if (oInapplicable != null)
                oText.Append("<li>" + EscapeHtml(oInapplicable.InnerText)
                    + " kinds of check did not apply to this page</li>\r\n");
            // THE FAILURE RATE, from urlCheck. One comparable number where
            // the counts alone are not: four criticals and four minors both
            // report "4". Weighted faults over the size of the page, so a
            // long page with a few faults does not look worse than a short
            // one riddled with them.
            if (iPageBytes > 0)
            {
                double nRate = 1000.0 * (double) iWeighted / (double) iPageBytes;
                oText.Append("<li>Failure rate: " + nRate.ToString("0.0")
                    + " weighted faults per thousand bytes of page. Lower is "
                    + "better, and it is for comparing this page with itself "
                    + "over time rather than with another site.</li>\r\n");
            }
            oText.Append("</ul>\r\n");
            if (lTopRules.Count > 0)
            {
                oText.Append("<h2>The most common violations</h2>\r\n<ul>\r\n");
                foreach (string sTop in lTopRules)
                    oText.Append("<li>" + sTop + "</li>\r\n");
                oText.Append("</ul>\r\n");
            }
            if (iViolations > 0)
            {
                oText.Append("<h2>Recommended next steps</h2>\r\n<ol>\r\n");
                oText.Append("<li>Start with the critical and serious violations. They have the most effect on people using assistive technology.</li>\r\n");
                oText.Append("<li>Use the selector and element shown with each place to find the exact thing in your code.</li>\r\n");
                oText.Append("<li>Follow the how-to-fix link for each rule, then run this again to confirm the fix.</li>\r\n");
                oText.Append("<li>After the reported violations are fixed, test by hand with a screen reader and with the keyboard alone.</li>\r\n");
                oText.Append("<li>An automated tool finds roughly thirty to forty per cent of accessibility failures. Manual testing and feedback from people who use assistive technology are needed for the rest.</li>\r\n");
                oText.Append("</ol>\r\n");
            }
            oText.Append(oBody.ToString());
            oText.Append("</body>\r\n</html>\r\n");

            // The same folder as everything else this page produced, with a
            // name that says which engine wrote it.
            string sFolder = PageFolder(sTitle);
            string sCaptured = CapturePage(sFolder);
            string sName2 = "Axe.htm";
            string sPath = Path.Combine(sFolder, sName2);
            try
            {
                File.WriteAllText(sPath, oText.ToString(), new UTF8Encoding(true));
                // The engine's own findings beside the report, for anyone who
                // wants to do something else with them.
                File.WriteAllText(Path.Combine(sFolder, "Axe.json"), sJson,
                    new UTF8Encoding(true));
                Log("  wrote Axe.htm and Axe.json");
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote("The report could not be saved: "
                    + oError.Message) + "}";
            }
            Log("  wrote " + sPath + ", " + new FileInfo(sPath).Length.ToString() + " bytes");
            string sOpened = OpenInTab(new Uri(sPath).AbsoluteUri);
            return "{\"value\":" + Quote(iViolations.ToString()
                + " rules failed, in " + iPlaces.ToString() + " places. Saved as "
                + sName2 + (sCaptured == "" ? "" : " with " + sCaptured)
                + " in " + Path.GetFileName(sFolder)
                + ". The report is " + sOpened) + "}";
        }

        // --- File dialogs and converters -------------------------------------

        /// <summary>
        /// THE OLD WINDOWS FILE DIALOG, ON PURPOSE.
        ///
        /// .NET's OpenFileDialog and SaveFileDialog show the Vista-era Common
        /// Item Dialog by default. AutoUpgradeEnabled = false brings back the
        /// classic GetOpenFileName one, which is what a screen reader user
        /// actually wants here: a plain list, a real folder tree, and Tab
        /// order that goes where you expect. The modern dialog is prettier and
        /// harder to navigate without sight, and this is his call, not mine.
        ///
        /// Marked STAThread already, which the dialogs require.
        /// </summary>
        private static string FileDialog(string sArgument, bool bSave)
        {
            // Argument is title, then filter, then the path to start at, tab
            // separated. Any of them may be empty.
            string[] lParts = (sArgument ?? "").Split('\t');
            string sTitle = lParts.Length > 0 ? lParts[0] : "";
            string sFilter = lParts.Length > 1 ? lParts[1] : "";
            string sStart = lParts.Length > 2 ? lParts[2] : "";
            if (sTitle == "") sTitle = bSave ? "Save as" : "Open";
            if (sFilter == "") sFilter = "All files|*.*";

            try
            {
                using (var oDialog = bSave
                    ? (System.Windows.Forms.FileDialog) new System.Windows.Forms.SaveFileDialog()
                    : (System.Windows.Forms.FileDialog) new System.Windows.Forms.OpenFileDialog())
                {
                    oDialog.AutoUpgradeEnabled = false;
                    oDialog.Title = sTitle;
                    oDialog.Filter = sFilter;
                    oDialog.RestoreDirectory = true;

                    // THE NAME COMES FROM THE PAGE, AND THE EXTENSION FROM THE
                    // TYPE HE PICKS.
                    //
                    // Save Page offered an EMPTY name box: the script sent a
                    // title and a filter and nothing else, so there was nothing
                    // to disappear -- it was never filled in. Choosing Markdown
                    // then left him typing a whole path by hand.
                    //
                    // A name with NO EXTENSION plus AddExtension is what makes
                    // the file type do the work: Windows appends the extension
                    // of the SELECTED filter when the typed name has none. Pick
                    // Markdown and the page's own title comes back as .md.
                    if (bSave)
                    {
                        oDialog.AddExtension = true;
                        Match matchFirst = Regex.Match(sFilter, "\\*\\.(\\w+)");
                        if (matchFirst.Success)
                            ((System.Windows.Forms.SaveFileDialog) oDialog).DefaultExt =
                                matchFirst.Groups[1].Value;
                        if (sStart == "")
                        {
                            // THE TITLE IS A CONVENIENCE, NEVER A CONDITION (2 November 2026): when the browser could
                            // not be reached the exception escaped to the catch below and no dialog appeared at all.
                            string sTitleNow = "";
                            try { sTitleNow = Tidy(EvaluateText("(() => document.title)()")); }
                            catch (Exception exceptionTitle) { Log("  the page title could not be read, so the name box starts empty: " + exceptionTitle.Message); }
                            if (sTitleNow != "" && !sTitleNow.StartsWith("ERROR:"))
                            {
                                sStart = Path.Combine(DownloadsFolder(), SafeStem(sTitleNow));
                                Log("  the name box starts as " + Path.GetFileName(sStart));
                            }
                        }
                    }
                    if (sStart != "")
                    {
                        try
                        {
                            string sFolder = Path.GetDirectoryName(sStart);
                            if (!string.IsNullOrEmpty(sFolder) && Directory.Exists(sFolder))
                                oDialog.InitialDirectory = sFolder;
                            // WITHOUT the extension for a save, so the chosen
                            // file type supplies it. With it for an open, where
                            // the name is a real file.
                            oDialog.FileName = bSave
                                ? Path.GetFileNameWithoutExtension(sStart)
                                : Path.GetFileName(sStart);
                        }
                        catch (Exception) { }
                    }
                    var oSave = oDialog as System.Windows.Forms.SaveFileDialog;
                    if (oSave != null) oSave.OverwritePrompt = true;
                    // Brought to the front, because a dialog opened by a
                    // program the user did not start can otherwise appear
                    // behind the browser and be announced by nothing.
                    if (oDialog.ShowDialog() != System.Windows.Forms.DialogResult.OK)
                        return "{\"error\":\"Cancelled.\"}";
                    Log("  the dialog chose " + oDialog.FileName);
                    return "{\"value\":" + Quote(oDialog.FileName) + "}";
                }
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        /// <summary>
        /// Runs a converter and comes back, whatever it does.
        ///
        /// THIS DEADLOCKED, AND IT IS THE CLASSIC ONE. It read the whole of the
        /// child's standard output, then the whole of its error output, and
        /// only then waited for it to exit. A pipe holds a few kilobytes; once
        /// the child fills the ERROR pipe it blocks waiting for somebody to
        /// drain it, and we are blocked reading OUTPUT that will never end
        /// because the child cannot proceed. Neither side moves. The
        /// WaitForExit with its two minute timeout is never reached, so the
        /// timeout cannot save anything -- which is exactly what happened to
        /// 2htm on a large PDF: "converting with 2htm.exe" and then silence
        /// with the process still alive.
        ///
        /// Both streams are now drained by the runtime as they arrive, so
        /// neither pipe can fill. And if the child still has not finished
        /// inside the budget it is KILLED rather than waited on for ever,
        /// because the scripts wait for this process and a process that never
        /// exits is a screen reader that never comes back.
        /// </summary>
        private static int RunAndWait(string sProgram, string sArguments,
            int iBudgetSeconds)
        {
            var oStart = new ProcessStartInfo(sProgram, sArguments);
            oStart.UseShellExecute = false;
            oStart.CreateNoWindow = true;
            oStart.RedirectStandardOutput = true;
            oStart.RedirectStandardError = true;
            var oOut = new StringBuilder();
            var oErr = new StringBuilder();
            using (var oProcess = new Process())
            {
                oProcess.StartInfo = oStart;
                oProcess.OutputDataReceived += delegate (object oSender,
                    DataReceivedEventArgs oLine)
                { if (oLine.Data != null) oOut.AppendLine(oLine.Data); };
                oProcess.ErrorDataReceived += delegate (object oSender,
                    DataReceivedEventArgs oLine)
                { if (oLine.Data != null) oErr.AppendLine(oLine.Data); };
                oProcess.Start();
                oProcess.BeginOutputReadLine();
                oProcess.BeginErrorReadLine();
                if (!oProcess.WaitForExit(iBudgetSeconds * 1000))
                {
                    Log("    it did not finish in " + iBudgetSeconds.ToString()
                        + " seconds, so it was stopped");
                    try { oProcess.Kill(); } catch (Exception) { }
                    try { oProcess.WaitForExit(5000); } catch (Exception) { }
                    if (oOut.Length > 0) Log("    " + Abbreviate(oOut.ToString().Trim(), 300));
                    if (oErr.Length > 0) Log("    " + Abbreviate(oErr.ToString().Trim(), 300));
                    return -1;
                }
                if (oOut.Length > 0) Log("    " + Abbreviate(oOut.ToString().Trim(), 300));
                if (oErr.Length > 0) Log("    " + Abbreviate(oErr.ToString().Trim(), 300));
                if (oOut.Length == 0 && oErr.Length == 0)
                    Log("    it printed nothing on either stream");
                Log("    exit code " + oProcess.ExitCode.ToString());
                return oProcess.ExitCode;
            }
        }

        /// <summary>
        /// Turns a document into a temporary web page, and says where it is.
        ///
        /// The browser opens html, text, images and pdf-in-a-viewer on its own;
        /// everything else needs a converter first. The result goes in
        /// HomerView's temp folder rather than beside the original, because the
        /// original may be somewhere the user cannot write and because a
        /// converted copy is not a document anybody meant to keep.
        /// </summary>
        private static string ToWebPage(string sPath)
        {
            if (string.IsNullOrEmpty(sPath) || !File.Exists(sPath))
                return "{\"error\":" + Quote("There is no file at " + sPath) + "}";
            string sExtension = Path.GetExtension(sPath).ToLowerInvariant();
            if (sExtension == ".htm" || sExtension == ".html" || sExtension == ".txt"
                || sExtension == ".xml" || sExtension == ".svg")
                return "{\"value\":" + Quote(sPath) + "}";

            // THE KIT CONVERTS (26 October 2026). HomerView found Pandoc and 2htm itself and ran them in turn; the kit's
            // shared Conversion now does every Homer app's converting, so the kit's check stopped this release on those
            // six lines. Homer.Conversion takes the best way for each pair from exec\conversions.inix, beside this
            // program, falls back through Markdown or a web page when there is no direct way, logs every way it tries,
            // and finishes the page for a screen reader. A type it cannot make a page of is handed to the browser as it
            // is, as before.
            if (!Homer.Conversion.canConvert(sPath, "htm"))
                return "{\"value\":" + Quote(sPath) + "}";

            string sFolder = Path.Combine(
                Directory.GetParent(ProfileFolder()).FullName, "temp");
            Directory.CreateDirectory(sFolder);
            // THE ROOT NAME IS KEPT, EXACTLY. "WCAG in a Book.epub" becomes
            // "WCAG in a Book.htm" and nothing else changes: the name came off
            // a file that already exists, so Windows has already accepted it,
            // and putting it through the page-title sanitiser could only
            // shorten or alter a name the reader chose.
            string sTarget = Path.Combine(sFolder,
                Path.GetFileNameWithoutExtension(sPath) + ".htm");
            try { if (File.Exists(sTarget)) File.Delete(sTarget); }
            catch (Exception) { }

            string sError = "";
            try
            {
                Log("  converting " + sPath + " to " + sTarget + " with the kit's Conversion");
                if (Homer.Conversion.convert(sPath, sTarget, out sError) && File.Exists(sTarget) && new FileInfo(sTarget).Length > 0)
                {
                    Log("  wrote " + sTarget + ", " + new FileInfo(sTarget).Length.ToString() + " bytes");
                    return "{\"value\":" + Quote(sTarget) + "}";
                }
            }
            catch (Exception oError) { sError = oError.Message; }
            Log("  the conversion failed: " + sError);
            return "{\"error\":" + Quote("This " + sExtension.TrimStart('.')
                + " file could not be made into a web page. " + sError) + "}";
        }

        /// <summary>
        /// Opens a document: convert if it needs it, then a HomerView tab.
        /// </summary>
        private static string OpenDocument(string sPath)
        {
            string sConverted = ToWebPage(sPath);
            if (sConverted.StartsWith("{\"error\""))
                return sConverted;
            string sPage = XmlTextFromJson(sConverted);
            if (sPage == "")
                return "{\"error\":\"Conversion gave nothing\"}";
            return OpenPage(sPage);
        }

        // The envelope is built here, so reading a value back out of it should
        // not need the browser or the scripts.
        private static string XmlTextFromJson(string sJson)
        {
            Match match = Regex.Match(sJson, "\"value\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
            return match.Success ? Unescape(match.Groups[1].Value) : "";
        }

        /// <summary>
        /// Saves the page the reader is on, converting when the chosen name
        /// asks for something other than a web page.
        /// </summary>
        private static string SavePage(string sPath)
        {
            if (string.IsNullOrEmpty(sPath))
                return "{\"error\":\"No file named\"}";
            string sHtml = EvaluateText(
                "(() => document.documentElement.outerHTML)()");
            if (sHtml == null || sHtml == "" || sHtml.StartsWith("ERROR:"))
                return "{\"error\":\"Could not read the page\"}";
            string sExtension = Path.GetExtension(sPath).ToLowerInvariant();
            try
            {
                string sFolder = Path.GetDirectoryName(sPath);
                if (!string.IsNullOrEmpty(sFolder)) Directory.CreateDirectory(sFolder);
                if (sExtension == ".htm" || sExtension == ".html")
                {
                    File.WriteAllText(sPath, sHtml, new UTF8Encoding(true));
                    return "{\"value\":" + Quote("Saved " + Path.GetFileName(sPath)) + "}";
                }
                // Anything else goes through the kit's Conversion (26 October 2026),
                // from a temporary copy of the page rather than from the address,
                // so what is saved is the page as read rather than as fetched again.
                string sTemp = Path.Combine(
                    Path.Combine(Directory.GetParent(ProfileFolder()).FullName, "temp"),
                    "SavePage.htm");
                Directory.CreateDirectory(Path.GetDirectoryName(sTemp));
                File.WriteAllText(sTemp, sHtml, new UTF8Encoding(true));
                string sError;
                Log("  saving " + sPath + " from the page with the kit's Conversion");
                if (Homer.Conversion.convert(sTemp, sPath, out sError) && File.Exists(sPath) && new FileInfo(sPath).Length > 0)
                    return "{\"value\":" + Quote("Saved " + Path.GetFileName(sPath)) + "}";
                return "{\"error\":" + Quote("It could not be saved as " + sExtension.TrimStart('.') + ". " + sError) + "}";
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        // --- Web download ----------------------------------------------------

        /// <summary>
        /// WHERE CDP ENDS AND .NET BEGINS, and why the line is drawn there.
        ///
        /// The browser is not asked to download anything. It is asked what it
        /// KNOWS, and .NET makes the request with what it said.
        ///
        /// CDP supplies four things nothing else can: the links on the page
        /// after script has run, the session's COOKIES for that address, the
        /// browser's own USER AGENT, and the address of the page the link sits
        /// on. .NET then issues the request carrying all of it, plus the
        /// Sec-Fetch headers a click would have produced.
        ///
        /// The alternative was letting Edge download through
        /// Browser.setDownloadBehavior. It was rejected: the browser picks the
        /// name, reports failure as a shelf entry rather than an error, offers
        /// no progress a script can read, and its own download prompts can
        /// intervene. Fetching directly gives the Content-Disposition name, the
        /// real HTTP status when something refuses, and a file on disk when the
        /// call returns.
        ///
        /// The headers are the whole trick. Sites gate files on the Referer,
        /// and many inspect Sec-Fetch. A request without them looks like a
        /// scraper and comes back 403 or as a login page rather than the file.
        /// </summary>
        private const string sLinkScript = @"(() => {
    const dMime = {
        ""application/pdf"": ""pdf"", ""application/zip"": ""zip"",
        ""application/epub+zip"": ""epub"", ""application/rtf"": ""rtf"",
        ""application/msword"": ""doc"", ""application/vnd.ms-excel"": ""xls"",
        ""application/vnd.ms-powerpoint"": ""ppt"", ""application/json"": ""json"",
        ""application/vnd.openxmlformats-officedocument.wordprocessingml.document"": ""docx"",
        ""application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"": ""xlsx"",
        ""application/vnd.openxmlformats-officedocument.presentationml.presentation"": ""pptx"",
        ""text/csv"": ""csv"", ""text/plain"": ""txt"", ""text/html"": ""html"",
        ""image/jpeg"": ""jpg"", ""image/png"": ""png"", ""image/gif"": ""gif"",
        ""image/svg+xml"": ""svg"", ""audio/mpeg"": ""mp3"", ""video/mp4"": ""mp4""
    };
    const extensionOf = (sName) => {
        if (!sName) return """";
        const sClean = sName.split(""?"")[0].split(""#"")[0];
        const iDot = sClean.lastIndexOf(""."");
        const iSlash = sClean.lastIndexOf(""/"");
        if (iDot <= iSlash + 1) return """";
        const sExtension = sClean.slice(iDot + 1).toLowerCase();
        return /^[a-z0-9]{1,8}$/.test(sExtension) ? sExtension : """";
    };
    const lOut = [];
    const setSeen = new Set();
    // EVERYTHING THE PAGE POINTS AT, NOT JUST ITS ANCHORS.
    //
    // Anchors alone missed most of what a reader might want: the images, the
    // scripts, the stylesheets, the media. A page of many links reported
    // nothing to download at all.
    for (const el of Array.from(document.querySelectorAll(
            ""a[href], area[href], link[href], img[src], script[src],""
            + "" video[src], audio[src], source[src], iframe[src], embed[src], object[data]""))) {
        let sAbsolute = """";
        const sRaw = el.getAttribute(""href"") || el.getAttribute(""src"")
            || el.getAttribute(""data"") || """";
        if (!sRaw) continue;
        try { sAbsolute = new URL(sRaw, window.location.href).href; }
        catch (error) { continue; }
        if (!sAbsolute.startsWith(""http"")) continue;
        if (setSeen.has(sAbsolute)) continue;
        let sExtension = """";
        const sDownload = el.getAttribute(""download"");
        if (sDownload) sExtension = extensionOf(sDownload);
        if (!sExtension) {
            try { sExtension = extensionOf(new URL(sAbsolute).pathname); }
            catch (error) { sExtension = """"; }
        }
        if (!sExtension) {
            const sType = (el.getAttribute(""type"") || """").toLowerCase().split("";"")[0].trim();
            if (dMime[sType]) sExtension = dMime[sType];
        }
        if (!sExtension && el.hasAttribute(""download"")) sExtension = ""unknown"";
        // NO EXTENSION IS NOT NOTHING. A modern site addresses its pages
        // without one -- /programs/advocacy rather than advocacy.html -- and
        // dropping those left a page of hundreds of links reporting nothing at
        // all. They are kept as ""unknown"" and the helper asks the server what
        // they are with a HEAD request.
        if (!sExtension) sExtension = ""unknown"";
        setSeen.add(sAbsolute);
        lOut.push(sExtension + ""\t"" + sAbsolute + ""\t""
            + (el.textContent || el.getAttribute(""aria-label"") || """").trim().slice(0, 120));
    }
    return lOut.join(""\n"");
})()";

        // Server-side page addresses, never a file worth fetching.
        private static readonly string[] lSkipExtensions = new string[] {
            "asp", "aspx", "cfm", "cgi", "do", "jsp", "php", "pl", "py" };
        // Listed and available by typing, but not filled in for you: page
        // addresses and script assets are numerous and rarely wanted.
        private static readonly string[] lNotByDefault = new string[] {
            "css", "htm", "html", "js", "json", "shtml", "xhtml", "xml" };

        private static string ExtensionName(string sExtension)
        {
            switch (sExtension)
            {
                case "7z": return "7-Zip archive";
                case "csv": return "Comma separated values";
                case "doc": case "docx": return "Word document";
                case "epub": return "EPUB ebook";
                case "exe": return "Windows program";
                case "gif": return "GIF image";
                case "gz": case "tar": case "zip": case "rar": return "Archive";
                case "htm": case "html": return "Web page";
                case "jpg": case "jpeg": return "JPEG image";
                case "json": return "JSON data";
                case "m4a": case "aac": case "flac": case "ogg": case "wav":
                    return "Audio";
                case "m4b": return "M4B audiobook";
                case "md": return "Markdown";
                case "mobi": return "Mobipocket ebook";
                case "mp3": return "MP3 audio";
                case "mp4": case "avi": return "Video";
                case "msi": return "Windows installer";
                case "odp": return "OpenDocument presentation";
                case "ods": return "OpenDocument spreadsheet";
                case "odt": return "OpenDocument text";
                case "pdf": return "PDF document";
                case "png": case "bmp": return "Image";
                case "ppt": case "pptx": return "PowerPoint presentation";
                case "rtf": return "Rich text";
                case "svg": return "SVG image";
                case "txt": return "Plain text";
                case "xls": case "xlsx": return "Excel spreadsheet";
                case "unknown": return "Named by the server";
                default: return "";
            }
        }

        private static bool InList(string[] lList, string sValue)
        {
            foreach (string s in lList) if (s == sValue) return true;
            return false;
        }

        private static List<string[]> DownloadLinks()
        {
            var lLinks = new List<string[]>();
            string sFound = EvaluateText(sLinkScript);
            if (sFound == null || sFound == "" || sFound.StartsWith("ERROR:"))
                return lLinks;
            foreach (string sLine in sFound.Split('\n'))
            {
                string[] lParts = sLine.Split('\t');
                if (lParts.Length < 2) continue;
                if (InList(lSkipExtensions, lParts[0])) continue;
                lLinks.Add(new string[] { lParts[0], lParts[1],
                    lParts.Length > 2 ? lParts[2] : "" });
            }
            NameTheUnknown(lLinks);
            return lLinks;
        }

        /// <summary>
        /// Asks the server what an extensionless address actually is.
        ///
        /// A modern site addresses its pages without an extension, so the page
        /// scan cannot tell a document from an image from an article by
        /// looking. A HEAD request costs no body and the Content-Type header
        /// answers exactly that question.
        ///
        /// BOUNDED, BECAUSE A PAGE CAN CARRY HUNDREDS OF LINKS. Only the
        /// unknown ones are asked, at most iHeadLimit of them, with a short
        /// timeout each: this runs while somebody waits, and a page that needs
        /// two hundred round trips is not worth the wait. Whatever is not
        /// resolved stays "unknown", which is already a kind the reader can
        /// choose -- "Named by the server".
        /// </summary>
        private static void NameTheUnknown(List<string[]> lLinks)
        {
            const int iHeadLimit = 40;
            int iAsked = 0;
            var dSeen = new Dictionary<string, string>();
            foreach (string[] lLink in lLinks)
            {
                if (lLink[0] != "unknown" || iAsked >= iHeadLimit)
                    continue;
                string sType = "";
                if (dSeen.ContainsKey(lLink[1]))
                {
                    sType = dSeen[lLink[1]];
                }
                else
                {
                    iAsked += 1;
                    try
                    {
                        var oRequest = (HttpWebRequest) WebRequest.Create(lLink[1]);
                        oRequest.Method = "HEAD";
                        oRequest.Timeout = 5000;
                        oRequest.ReadWriteTimeout = 5000;
                        oRequest.AllowAutoRedirect = true;
                        // The same agent the page fetcher uses: a server that
                        // refuses an unknown client would answer nothing useful.
                        oRequest.UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HomerView";
                        using (var oReply = (HttpWebResponse) oRequest.GetResponse())
                        {
                            sType = (oReply.ContentType ?? "").ToLowerInvariant();
                            int iSemicolon = sType.IndexOf(';');
                            if (iSemicolon > 0) sType = sType.Substring(0, iSemicolon).Trim();
                            // A server may also name the file outright, which
                            // beats guessing from the type.
                            string sDisposition = oReply.Headers["Content-Disposition"] ?? "";
                            string sNamed = Web.fileFromDisposition(sDisposition);
                            if (sNamed != "")
                            {
                                int iDot = sNamed.LastIndexOf('.');
                                if (iDot > 0 && iDot < sNamed.Length - 1)
                                    sType = "name:" + sNamed.Substring(iDot + 1).ToLowerInvariant();
                            }
                        }
                    }
                    catch (Exception) { sType = ""; }
                    dSeen[lLink[1]] = sType;
                }
                string sExtension = ExtensionForType(sType);
                if (sExtension != "") lLink[0] = sExtension;
            }
            if (iAsked > 0)
                Log("  asked the server about " + iAsked.ToString() + " address(es) with no extension");
        }

        /// <summary>
        /// One content type, turned into the extension a reader would expect.
        /// </summary>
        private static string ExtensionForType(string sType)
        {
            // THE MAP ITSELF IS Homer.Web's, NOT OURS. A content type to file
            // extension table is exactly the sort of thing every Homer program
            // ends up writing again, slightly differently, and then disagreeing
            // about. This one lives in the shared toolkit and is the same list
            // EdSharp and the downloader use, so a type added there is added
            // here without anyone touching this file.
            //
            // ONE THING STAYS LOCAL, because it is not about content types at
            // all. "name:" is HomerView's own convention for an extension the
            // SERVER named outright in a Content-Disposition header, which
            // beats guessing from the type and has no business in a MIME table.
            if (sType == null || sType == "") return "";
            if (sType.StartsWith("name:")) return sType.Substring(5);
            return Web.mimeToExt(sType);
        }

        /// <summary>
        /// What is on the page and what would be fetched by default.
        /// </summary>
        private static string DownloadScan()
        {
            var lLinks = DownloadLinks();
            if (lLinks.Count == 0)
                return "{\"error\":\"No files linked\"}";
            var dCounts = new Dictionary<string, int>();
            foreach (string[] lLink in lLinks)
            {
                if (!dCounts.ContainsKey(lLink[0])) dCounts[lLink[0]] = 0;
                dCounts[lLink[0]] = dCounts[lLink[0]] + 1;
            }
            var lKinds = new List<string>(dCounts.Keys);
            lKinds.Sort();
            var oSummary = new StringBuilder();
            var lDefault = new List<string>();
            foreach (string sKind in lKinds)
            {
                string sWhat = ExtensionName(sKind);
                oSummary.Append(sKind + ": "
                    + (sWhat == "" ? "" : sWhat + ", ")
                    + dCounts[sKind].ToString() + ". ");
                if (!InList(lNotByDefault, sKind)) lDefault.Add(sKind);
            }
            // Summary first, then a tab, then what to fill in for the reader.
            return "{\"value\":" + Quote(oSummary.ToString().Trim()
                + "\t" + string.Join(" ", lDefault.ToArray())) + "}";
        }

        /// <summary>The cookies the browser would send, as a header.</summary>
        private static string CookieHeader(string sUrl)
        {
            try
            {
                string sSocket = FindActivePageSocket();
                if (sSocket == null) return "";
                string sAnswer = SendAndWait(sSocket,
                    "{\"id\":1,\"method\":\"Network.getCookies\",\"params\":{\"urls\":["
                    + Quote(sUrl) + "]}}");
                if (sAnswer == null || !sAnswer.Contains("\"cookies\""))
                {
                    // The domain has to be enabled before it will answer on
                    // some pages. Asking twice is cheaper than never asking.
                    SendAndWait(sSocket, "{\"id\":2,\"method\":\"Network.enable\"}");
                    sAnswer = SendAndWait(sSocket,
                        "{\"id\":3,\"method\":\"Network.getCookies\",\"params\":{\"urls\":["
                        + Quote(sUrl) + "]}}");
                }
                if (sAnswer == null) return "";
                var lPairs = new List<string>();
                foreach (Match match in Regex.Matches(sAnswer,
                    "\\{[^{}]*?\"name\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"[^{}]*?\"value\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"[^{}]*?\\}"))
                {
                    lPairs.Add(Unescape(match.Groups[1].Value) + "="
                        + Unescape(match.Groups[2].Value));
                }
                Log("  the browser reports " + lPairs.Count.ToString() + " cookies for that address");
                return string.Join("; ", lPairs.ToArray());
            }
            catch (Exception oError)
            {
                Log("  cookies could not be read: " + oError.Message);
                return "";
            }
        }

        private static string CleanFileName(string sName, string sExtension)
        {
            string sClean = Uri.UnescapeDataString(sName ?? "").Trim().Trim('.');
            sClean = Regex.Replace(sClean, "[<>:\"/\\\\|?*\\x00-\\x1f]", "_");
            sClean = Regex.Replace(sClean, "\\s+", " ").Trim();
            if (sClean == "") sClean = "download";
            if (sClean.Length > 120) sClean = sClean.Substring(0, 120);
            if (sExtension != "" && sExtension != "unknown"
                && !sClean.ToLowerInvariant().EndsWith("." + sExtension))
                sClean = sClean + "." + sExtension;
            return sClean;
        }

        /// <summary>
        /// The path a download is written to. It REPLACES what is there.
        ///
        /// The other Homer tools number duplicates -- name-001, name-002 -- and
        /// HomerView deliberately does not. HIS REASONING, and it is right for
        /// this program: the folder is named after the page, so a second run on
        /// the same page is a re-fetch of the same things, and a folder filling
        /// up with numbered copies of one report is worse than a folder holding
        /// the current one. It also means the folder name stays the same across
        /// sessions, so a path you learned once keeps working.
        /// </summary>
        private static string TargetIn(string sFolder, string sName)
        {
            return Path.Combine(sFolder, sName);
        }

        /// <summary>
        /// Fetches every link of the kinds asked for, into a folder named after
        /// the page under Downloads.
        ///
        /// The folder is KEPT rather than emptied, unlike the accessibility
        /// results: a download is something a person meant to keep, and a
        /// second run on the same page should add to what is there rather than
        /// throw it away. Names that already exist are numbered as Windows
        /// numbers them.
        /// </summary>
        private static string SessionPath()
        {
            return Path.Combine(Path.GetTempPath(), "HomerViewDownload.txt");
        }

        /// <summary>
        /// True when a link's kind is wanted, or its file name fits a wanted
        /// pattern. lLink is kind, address, text, as DownloadLinks gives it.
        /// </summary>
        private static bool LinkWanted(List<string> lWanted, string[] lLink)
        {
            string sName = "";
            try { sName = Uri.UnescapeDataString(Path.GetFileName(new Uri(lLink[1]).AbsolutePath)); }
            catch (Exception) { sName = ""; }
            if (sName == "" && lLink.Length > 2) sName = lLink[2];
            foreach (string sWanted in lWanted)
            {
                if (sWanted.IndexOfAny(new char[] { '*', '?' }) >= 0)
                {
                    string sPattern = "^" + Regex.Escape(sWanted).Replace("\\*", ".*").Replace("\\?", ".") + "$";
                    if (Regex.IsMatch(sName, sPattern, RegexOptions.IgnoreCase)) return true;
                }
                else if (string.Equals(sWanted, lLink[0], StringComparison.OrdinalIgnoreCase)) return true;
            }
            return false;
        }

        /// <summary>
        /// Chooses the files and remembers everything needed to fetch them.
        ///
        /// urlFido SPEAKS EACH NAME BEFORE IT FETCHES, and success is the
        /// silence that follows. That cannot be done from one call that fetches
        /// everything, so the work is split: this decides what to fetch and
        /// writes the browser's context beside the list, and DownloadOne
        /// fetches a single file. The context is written once because asking
        /// the browser for cookies and its user agent per file would be
        /// seventeen extra round trips to learn what has not changed.
        /// </summary>
        private static string DownloadList(string sWanted)
        {
            var lWanted = new List<string>();
            // NAME PATTERNS, AS urlFido TAKES THEM (18 December 2026): pdf, .pdf
            // and *.pdf are the kind; a word with any other * or ? is a pattern
            // for the file's name, so *report*.pdf takes only the PDFs whose
            // names say report. The NVDA side's parseExtensions does the same.
            foreach (string sPart in Regex.Split(sWanted ?? "", "[\\s,;]+"))
            {
                string sKind = sPart.Trim().ToLowerInvariant();
                if (sKind.StartsWith("*.") && sKind.Substring(2).IndexOfAny(new char[] { '*', '?' }) < 0) sKind = sKind.Substring(2);
                if (sKind.IndexOfAny(new char[] { '*', '?' }) < 0) sKind = sKind.TrimStart('.');
                if (sKind != "") lWanted.Add(sKind);
            }
            if (lWanted.Count == 0)
                return "{\"error\":\"No kinds named\"}";

            var lChosen = new List<string[]>();
            foreach (string[] lLink in DownloadLinks())
                if (LinkWanted(lWanted, lLink)) lChosen.Add(lLink);
            if (lChosen.Count == 0)
                return "{\"error\":\"None of those kinds here\"}";

            string sPageUrl = Tidy(EvaluateText("(() => location.href)()"));
            string sTitle = Tidy(EvaluateText("(() => document.title)()"));
            if (sTitle == "" || sTitle.StartsWith("ERROR:")) sTitle = sPageUrl;
            string sAgent = Tidy(EvaluateText("(() => navigator.userAgent)()"));
            string sCookies = CookieHeader(sPageUrl);
            string sFolder = Path.Combine(DownloadsFolder(), SafeStem(sTitle));
            Directory.CreateDirectory(sFolder);

            var oSession = new StringBuilder();
            oSession.Append(sPageUrl + "\n");
            oSession.Append(sAgent + "\n");
            oSession.Append(sCookies + "\n");
            oSession.Append(sFolder + "\n");
            var oList = new StringBuilder();
            foreach (string[] lLink in lChosen)
            {
                oSession.Append(lLink[0] + "\t" + lLink[1] + "\n");
                // The base name a reader hears before the fetch starts.
                string sName = "";
                try { sName = Path.GetFileName(new Uri(lLink[1]).LocalPath); }
                catch (Exception) { sName = ""; }
                if (sName == "") sName = lLink[2];
                if (sName == "") sName = "a file";
            // NOT A CONTROL CHARACTER. XML FORBIDS THEM AND THE ANSWER IS XML.
            //
            // This joined names with "\a" -- BEL, character 7 -- copying the
            // separator JAWS uses in its own menu strings. But the answer goes
            // through JsonToXml, and XML 1.0 ALLOWS NO CONTROL CHARACTER BELOW
            // SPACE except tab, newline and return. MSXML rejected the whole
            // document, xmlValue returned "" for every field, and Web Download
            // reported "0 fetched, 0 failed" on a page with 17 files waiting.
            //
            // The JSON cleaner did not catch it either: it strips control
            // characters from the JSON TEXT, where this was still the six
            // characters backslash-u-0-0-0-7. It only becomes a real BEL when
            // the JSON is PARSED, which is after that cleaning ran.
            //
            // Vertical bar instead: legal in XML, absent from Windows file
            // names, and split the same way on the other side.
                // Newline here too, for the same reason: a link's text can
                // hold a vertical bar even when a file name cannot.
                if (oList.Length > 0) oList.Append("\n");
                oList.Append(Uri.UnescapeDataString(sName));
            }
            File.WriteAllText(SessionPath(), oSession.ToString(), new UTF8Encoding(false));
            Log("  " + lChosen.Count.ToString() + " files to fetch into " + sFolder);
            return "{\"value\":" + Quote(lChosen.Count.ToString() + "\t"
                + sFolder + "\t" + oList.ToString()) + "}";
        }

        /// <summary>Fetches one file from the remembered list, by number.</summary>
        private static string DownloadOne(string sWhich)
        {
            int iWhich = 0;
            int.TryParse((sWhich ?? "").Trim(), out iWhich);
            if (iWhich < 1) return "{\"error\":\"Which file?\"}";
            string[] lSession;
            try { lSession = File.ReadAllText(SessionPath()).Split('\n'); }
            catch (Exception) { return "{\"error\":\"Download list gone\"}"; }
            if (lSession.Length < 4 + iWhich)
                return "{\"error\":\"There is no file number " + iWhich.ToString() + ".\"}";
            string sPageUrl = lSession[0];
            string sAgent = lSession[1];
            string sCookies = lSession[2];
            string sFolder = lSession[3];
            string[] lLink = lSession[3 + iWhich].Split('\t');
            if (lLink.Length < 2) return "{\"error\":\"That line of the list is unreadable.\"}";
            return FetchOne(lLink[0], lLink[1], sPageUrl, sAgent, sCookies, sFolder);
        }

        /// <summary>
        /// One file, with the request a click would have made.
        /// </summary>
        private static string FetchOne(string sExtension, string sUrl,
            string sPageUrl, string sAgent, string sCookies, string sFolder)
        {
            try
            {
                ServicePointManager.SecurityProtocol =
                    SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
                var oRequest = (HttpWebRequest) WebRequest.Create(sUrl);
                oRequest.Timeout = 25000;
                oRequest.ReadWriteTimeout = 25000;
                oRequest.ReadWriteTimeout = 25000;
                oRequest.AllowAutoRedirect = true;
                oRequest.UserAgent = sAgent != "" ? sAgent
                    : "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HomerView";
                oRequest.Accept = "text/html,application/xhtml+xml,application/xml;q=0.9,"
                    + "image/avif,image/webp,*/*;q=0.8";
                oRequest.Headers.Add("Accept-Language", "en-US,en;q=0.9");
                oRequest.Headers.Add("Upgrade-Insecure-Requests", "1");
                oRequest.Headers.Add("Sec-Fetch-Dest", "document");
                oRequest.Headers.Add("Sec-Fetch-Mode", "navigate");
                oRequest.Headers.Add("Sec-Fetch-User", "?1");
                // THE PAGE'S COOKIES GO ONLY TO THE PAGE'S HOST (8 October 2026, from an
                // audit by another AI): they were read for the page's address, and were
                // sent with every link, to whatever site it named.
                bool bPageHost = false;
                try { bPageHost = sPageUrl != "" && string.Equals(new Uri(sPageUrl).Host, new Uri(sUrl).Host, StringComparison.OrdinalIgnoreCase); }
                catch (Exception) { }
                if (sCookies != "" && bPageHost) oRequest.Headers.Add("Cookie", sCookies);
                if (sPageUrl != "")
                {
                    oRequest.Referer = sPageUrl;
                    try
                    {
                        var oPage = new Uri(sPageUrl);
                        var oFile = new Uri(sUrl);
                        bool bSame = oPage.Host == oFile.Host;
                        oRequest.Headers.Add("Sec-Fetch-Site",
                            bSame ? "same-origin" : "cross-site");
                        if (!bSame)
                            oRequest.Headers.Add("Origin",
                                oPage.Scheme + "://" + oPage.Authority);
                    }
                    catch (Exception) { }
                }
                using (var oResponse = (HttpWebResponse) oRequest.GetResponse())
                {
                    // THE SERVER'S OWN NAME FIRST. Content-Disposition is what
                    // the browser would have saved it as, and on a download
                    // link with no file name in the address it is the only name
                    // there is.
                    string sName = Web.fileFromDisposition(
                        oResponse.Headers["Content-Disposition"]);
                    if (sName == "")
                    {
                        try { sName = Path.GetFileName(new Uri(sUrl).LocalPath); }
                        catch (Exception) { sName = ""; }
                    }
                    string sTarget = TargetIn(sFolder, CleanFileName(sName, sExtension));
                    using (var oIn = oResponse.GetResponseStream())
                    using (var oOut = new FileStream(sTarget, FileMode.Create, FileAccess.Write))
                    {
                        byte[] lBuffer = new byte[65536];
                        int iRead;
                        while ((iRead = oIn.Read(lBuffer, 0, lBuffer.Length)) > 0)
                            oOut.Write(lBuffer, 0, iRead);
                    }
                    long iSize = new FileInfo(sTarget).Length;
                    Log("    " + Path.GetFileName(sTarget) + ", " + iSize.ToString() + " bytes");
                    return "{\"value\":" + Quote(Path.GetFileName(sTarget)
                        + "\t" + iSize.ToString()) + "}";
                }
            }
            catch (WebException oError)
            {
                string sWhy = oError.Message;
                var oBad = oError.Response as HttpWebResponse;
                if (oBad != null)
                    sWhy = ((int) oBad.StatusCode).ToString() + " " + oBad.StatusDescription;
                Log("    FAILED " + sUrl + ": " + sWhy);
                return "{\"error\":" + Quote(sWhy) + "}";
            }
            catch (Exception oError)
            {
                Log("    FAILED " + sUrl + ": " + oError.Message);
                return "{\"error\":" + Quote(oError.Message) + "}";
            }
        }

        // --- Finding, by marking every match ---------------------------------

        /// <summary>
        /// Marks every match in the page and says how many there are.
        ///
        /// THE MARK IS THE WHOLE DESIGN. Searching the virtual buffer from JSL
        /// would mean carrying a position between keystrokes and re-searching
        /// on every Find Again. Instead one pass wraps every match in a span
        /// carrying an attribute of our own, and after that Find Again is just
        /// MoveToTagWithAttribute forwards or backwards -- the same mechanism
        /// Jump to Probable Main already uses, and the same reason: an
        /// attribute is the one thing both the browser and the virtual cursor
        /// can see.
        ///
        /// It also settles "whichever kind of find was used last" for free.
        /// The marks do not remember whether they came from a plain search or
        /// a regular expression, because after marking there is no difference.
        ///
        /// The argument is the mode, a tab, then what to look for. Mode is
        /// "plain" for a case-insensitive substring or "pattern" for a regular
        /// expression.
        /// </summary>
        private static string FindMark(string sArgument)
        {
            string[] lParts = (sArgument ?? "").Split(new char[] { '\t' }, 2);
            if (lParts.Length < 2 || lParts[1] == "")
                return "{\"error\":\"Nothing to look for\"}";
            bool bPattern = lParts[0] == "pattern";
            string sNeedle = lParts[1];

            // The needle crosses into JavaScript as a string literal, so it is
            // quoted by the same routine that quotes everything else.
            string sScript =
                "(() => {"
                + " for (const el of document.querySelectorAll('[data-homerviewfind]')) {"
                + "   const p = el.parentNode;"
                + "   while (el.firstChild) p.insertBefore(el.firstChild, el);"
                + "   p.removeChild(el); p.normalize();"
                + " }"
                + " let oRe;"
                + " try { oRe = " + (bPattern
                    ? "new RegExp(" + Quote(sNeedle) + ", 'gi')"
                    : "new RegExp(" + Quote(sNeedle)
                      + ".replace(/[.*+?^${}()|[\\]\\\\]/g, '\\\\$&'), 'gi')")
                + "; } catch (error) { return 'BAD: ' + error.message; }"
                + " const oWalk = document.createTreeWalker(document.body,"
                + "   NodeFilter.SHOW_TEXT, {"
                + "     acceptNode: (n) => {"
                + "       const sTag = n.parentNode ? n.parentNode.nodeName : '';"
                + "       if (sTag === 'SCRIPT' || sTag === 'STYLE' || sTag === 'NOSCRIPT')"
                + "         return NodeFilter.FILTER_REJECT;"
                + "       return n.nodeValue && n.nodeValue.trim()"
                + "         ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;"
                + "     } });"
                + " const lNodes = [];"
                + " while (oWalk.nextNode()) lNodes.push(oWalk.currentNode);"
                + " let iFound = 0;"
                + " for (const oNode of lNodes) {"
                + "   const sText = oNode.nodeValue;"
                + "   oRe.lastIndex = 0;"
                + "   const lHits = [];"
                + "   let oHit;"
                + "   while ((oHit = oRe.exec(sText)) !== null) {"
                + "     if (oHit[0] === '') { oRe.lastIndex += 1; continue; }"
                + "     lHits.push([oHit.index, oHit[0].length]);"
                + "     if (lHits.length > 500) break;"
                + "   }"
                + "   if (!lHits.length) continue;"
                + "   const oFragment = document.createDocumentFragment();"
                + "   let iAt = 0;"
                + "   for (const [iStart, iLength] of lHits) {"
                + "     if (iStart > iAt)"
                + "       oFragment.appendChild(document.createTextNode(sText.slice(iAt, iStart)));"
                + "     const elMark = document.createElement('span');"
                + "     elMark.setAttribute('data-homerviewfind', '1');"
                + "     elMark.textContent = sText.substr(iStart, iLength);"
                + "     oFragment.appendChild(elMark);"
                + "     iAt = iStart + iLength;"
                + "     iFound += 1;"
                + "   }"
                + "   if (iAt < sText.length)"
                + "     oFragment.appendChild(document.createTextNode(sText.slice(iAt)));"
                + "   oNode.parentNode.replaceChild(oFragment, oNode);"
                + " }"
                + " return String(iFound);"
                + "})()";

            string sAnswer = EvaluateText(sScript);
            if (sAnswer == null || sAnswer.StartsWith("ERROR:"))
                return "{\"error\":\"Could not search\"}";
            if (sAnswer.StartsWith("BAD: "))
                return "{\"error\":" + Quote("That regular expression is not valid. "
                    + sAnswer.Substring(5)) + "}";
            Log("  marked " + sAnswer + " matches for " + Abbreviate(sNeedle, 60));
            return "{\"value\":" + Quote(sAnswer) + "}";
        }

        /// <summary>
        /// Every match of a regular expression, run together for reading.
        ///
        /// His separator: line feed, form feed, line feed, written with CRLF
        /// for Windows, so the matches read as pages rather than as a list and
        /// anything that understands a form feed can page through them.
        /// </summary>
        /// <summary>
        /// How many times a pattern matches, and nothing else.
        ///
        /// EdSharp calls this Yield. It answers "is it worth extracting these?"
        /// before the reader commits to a list, and it is the quickest way to
        /// tell whether a pattern is right: one that yields 0 or 4,000 is
        /// usually a pattern to rewrite.
        ///
        /// Same text as Extract -- the selection when there is one, the page
        /// otherwise -- so the count given is the count an extract would give.
        /// </summary>
        private static string CountPattern(string sNeedle)
        {
            if (string.IsNullOrEmpty(sNeedle))
                return "{\"error\":\"No pattern\"}";
            string sScript = "(() => {"
                + " let oRe;"
                + " try { oRe = new RegExp(" + Quote(sNeedle) + ", 'gi'); }"
                + " catch (error) { return 'BAD: ' + error.message; }"
                + " const sPicked = String(window.getSelection ? window.getSelection() : '');"
                + " const sText = sPicked ? sPicked"
                + "   : (document.body ? document.body.innerText : '');"
                + " let iCount = 0;"
                + " let oHit;"
                + " while ((oHit = oRe.exec(sText)) !== null) {"
                + "   if (oHit[0] === '') { oRe.lastIndex += 1; continue; }"
                + "   iCount += 1;"
                + "   if (iCount > 100000) break;"
                + " }"
                + " return String(iCount);"
                + "})()";
            string sAnswer = EvaluateText(sScript);
            if (sAnswer == null || sAnswer.StartsWith("ERROR:"))
                return "{\"error\":\"Could not search\"}";
            if (sAnswer.StartsWith("BAD: "))
                return "{\"error\":" + Quote("That pattern is not valid. "
                    + sAnswer.Substring(5)) + "}";
            int iCount = 0;
            int.TryParse(sAnswer.Trim(), out iCount);
            Log("  the pattern matched " + iCount.ToString() + " time(s)");
            // SINGULAR WHEN THERE IS ONE. "1 matches" makes a program sound
            // broken, and zero is a real answer worth saying plainly rather
            // than treating as a failure.
            return "{\"value\":" + Quote(iCount.ToString()
                + (iCount == 1 ? " match" : " matches")) + "}";
        }

        private static string ExtractPattern(string sNeedle)
        {
            if (string.IsNullOrEmpty(sNeedle))
                return "{\"error\":\"No pattern\"}";
            string sScript =
                "(() => {"
                + " let oRe;"
                + " try { oRe = new RegExp(" + Quote(sNeedle) + ", 'gi'); }"
                + " catch (error) { return 'BAD: ' + error.message; }"
                // THE SELECTION IF THERE IS ONE, OTHERWISE THE WHOLE PAGE.
                // That is how EdSharp's Extract behaves, and it is what makes
                // the command usable on a long page: select the part you care
                // about first and the matches come only from there.
                + " const sPicked = String(window.getSelection ? window.getSelection() : '');"
                + " const sText = sPicked ? sPicked"
                + "   : (document.body ? document.body.innerText : '');"
                + " const lOut = [];"
                + " let oHit;"
                + " while ((oHit = oRe.exec(sText)) !== null) {"
                + "   if (oHit[0] === '') { oRe.lastIndex += 1; continue; }"
                + "   lOut.push(oHit[0]);"
                + "   if (lOut.length > 2000) break;"
                + " }"
                + " return lOut.join('\\u0001');"
                + "})()";
            string sAnswer = EvaluateText(sScript);
            if (sAnswer == null || sAnswer.StartsWith("ERROR:"))
                return "{\"error\":\"Could not search\"}";
            if (sAnswer.StartsWith("BAD: "))
                return "{\"error\":" + Quote("That regular expression is not valid. "
                    + sAnswer.Substring(5)) + "}";
            if (sAnswer == "")
                return "{\"error\":\"No matches\"}";
            string[] lHits = sAnswer.Split('\u0001');
            // BLANK LINE, THREE HYPHENS, BLANK LINE -- his separator, and it
            // reads aloud as a clear break where a form feed did not. Each
            // match is TRIMMED FIRST: a match that begins or ends with blank
            // lines would otherwise put four blank lines between two entries
            // and bury the rule that divides them.
            var lTrimmed = new List<string>();
            foreach (string sHit in lHits)
            {
                string sClean = sHit.Trim(' ', '\t', '\r', '\n');
                if (sClean != "") lTrimmed.Add(sClean);
            }
            string sJoined = string.Join("\r\n\r\n---\r\n\r\n", lTrimmed.ToArray());
            Log("  extracted " + lTrimmed.Count.ToString() + " matches, "
                + sJoined.Length.ToString() + " characters");
            if (lTrimmed.Count == 0)
                return "{\"error\":\"No match\"}";
            return "{\"value\":" + Quote(lTrimmed.Count.ToString()
                + (lTrimmed.Count == 1 ? " match." : " matches.") + "\r\n\r\n" + sJoined) + "}";
        }

        // --- Who to tell ------------------------------------------------------

        /// <summary>
        /// Finds whatever way there is to contact the people behind a site.
        ///
        /// PORTED FROM AccReporter's buildContactSummary and
        /// extractContactSignals. It was a section inside that extension's
        /// accessibility report; here it is a command of its own, because the
        /// question "who do I tell" is asked at other times than "what is wrong
        /// with this page", and pinning it to one of the checkers would hide it
        /// from anyone who has not just run one.
        ///
        /// Three sources, as AccReporter uses: the page in front of you, the
        /// site's home page (a contact link lives in a footer that an article
        /// may not carry), and a short list of addresses worth trying directly.
        /// The last is why an accessibility statement is usually found at all:
        /// most sites that have one never link to it from an article.
        /// </summary>
        private static readonly string[] lContactPaths = new string[] {
            "/accessibility", "/accessibility-statement",
            "/accessibility-statement.html", "/.well-known/accessibility-statement",
            "/contact", "/contact-us", "/contact.html" };

        private static readonly string[] lSocialHosts = new string[] {
            "bsky.app", "facebook.com", "linkedin.com", "mastodon.social",
            "threads.net", "x.com", "youtube.com", "instagram.com" };

        private static void GatherContacts(string sHtml, string sOrigin,
            List<string> lEmail, List<string> lAccess, List<string> lContact,
            List<string> lSocial)
        {
            if (string.IsNullOrEmpty(sHtml)) return;
            foreach (Match match in Regex.Matches(sHtml,
                "<a\\s[^>]*href=[\"']([^\"']+)[\"'][^>]*>([\\s\\S]*?)</a>",
                RegexOptions.IgnoreCase))
            {
                string sHref = match.Groups[1].Value.Trim();
                string sText = Regex.Replace(match.Groups[2].Value, "<[^>]+>", "")
                    .Trim().ToLowerInvariant();

                if (sHref.StartsWith("mailto:", StringComparison.OrdinalIgnoreCase))
                {
                    string sAddress = sHref.Substring(7).Split('?')[0].Trim();
                    if (sAddress != "" && !lEmail.Contains(sAddress)) lEmail.Add(sAddress);
                    continue;
                }
                if (sHref.StartsWith("tel:", StringComparison.OrdinalIgnoreCase))
                    continue;

                string sAbsolute = sHref;
                if (sHref.StartsWith("/")) sAbsolute = sOrigin + sHref;
                if (!sAbsolute.StartsWith("http")) continue;
                string sLower = sAbsolute.ToLowerInvariant();

                bool bAccess = sText.Contains("accessibility") || sText.Contains("a11y")
                    || sLower.Contains("/accessibility");
                bool bContact = sText.Contains("contact") || sText.Contains("feedback")
                    || sText.Contains("support") || sText.Contains("help desk")
                    || sText.Contains("report a problem");

                if (bAccess)
                {
                    if (!lAccess.Contains(sAbsolute)) lAccess.Add(sAbsolute);
                }
                else if (bContact)
                {
                    if (!lContact.Contains(sAbsolute)) lContact.Add(sAbsolute);
                }
                foreach (string sHost in lSocialHosts)
                {
                    if (sLower.Contains(sHost) && !lSocial.Contains(sAbsolute))
                    {
                        lSocial.Add(sAbsolute);
                        break;
                    }
                }
            }
            // An address written as text rather than linked, which is common on
            // a contact page and invisible to the anchor scan above.
            foreach (Match match in Regex.Matches(sHtml,
                "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}"))
            {
                string sAddress = match.Value;
                if (sAddress.EndsWith(".png") || sAddress.EndsWith(".jpg")) continue;
                if (!lEmail.Contains(sAddress)) lEmail.Add(sAddress);
            }
        }

        private static string FetchText(string sUrl, int iTimeout)
        {
            try
            {
                ServicePointManager.SecurityProtocol =
                    SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
                var oRequest = (HttpWebRequest) WebRequest.Create(sUrl);
                oRequest.Timeout = iTimeout;
                oRequest.ReadWriteTimeout = iTimeout;
                oRequest.UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HomerView";
                using (var oResponse = (HttpWebResponse) oRequest.GetResponse())
                using (var oReader = new StreamReader(oResponse.GetResponseStream()))
                    return oReader.ReadToEnd();
            }
            catch (Exception)
            {
                return "";
            }
        }

        private static bool PathResolves(string sUrl)
        {
            try
            {
                ServicePointManager.SecurityProtocol =
                    SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
                var oRequest = (HttpWebRequest) WebRequest.Create(sUrl);
                oRequest.Method = "HEAD";
                oRequest.Timeout = 5000;
                oRequest.UserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HomerView";
                using (var oResponse = (HttpWebResponse) oRequest.GetResponse())
                    return (int) oResponse.StatusCode < 400;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static string ContactSummary()
        {
            string sPageUrl = Tidy(EvaluateText("(() => location.href)()"));
            if (sPageUrl == "" || sPageUrl.StartsWith("ERROR:"))
                return "{\"error\":\"No page\"}";
            string sOrigin;
            try
            {
                var oUri = new Uri(sPageUrl);
                sOrigin = oUri.Scheme + "://" + oUri.Authority;
            }
            catch (Exception)
            {
                return "{\"error\":\"This page has no address to work from.\"}";
            }

            var lEmail = new List<string>();
            var lAccess = new List<string>();
            var lContact = new List<string>();
            var lSocial = new List<string>();

            // The page in front of you, from the browser, so links that scripts
            // built are included.
            string sThisPage = EvaluateText(
                "(() => document.documentElement.outerHTML)()");
            GatherContacts(sThisPage, sOrigin, lEmail, lAccess, lContact, lSocial);
            Log("  the page itself gave " + lEmail.Count.ToString() + " addresses");

            // The home page, because a contact link lives in a footer that an
            // article may not carry.
            if (!sPageUrl.TrimEnd('/').Equals(sOrigin, StringComparison.OrdinalIgnoreCase))
                GatherContacts(FetchText(sOrigin + "/", 8000), sOrigin,
                    lEmail, lAccess, lContact, lSocial);

            // And the addresses worth trying directly, which is how an
            // accessibility statement is usually found at all.
            string sStatement = "";
            foreach (string sPath in lContactPaths)
            {
                if (PathResolves(sOrigin + sPath))
                {
                    sStatement = sOrigin + sPath;
                    Log("  a statement answers at " + sStatement);
                    break;
                }
            }

            var oText = new StringBuilder();
            oText.Append("Who to tell about " + sOrigin + "\r\n");
            if (sStatement != "")
                oText.Append("\r\nAccessibility statement\r\n" + sStatement + "\r\n");
            if (lEmail.Count > 0)
            {
                oText.Append("\r\nEmail\r\n");
                for (int i = 0; i < lEmail.Count && i < 12; i++)
                    oText.Append(lEmail[i] + "\r\n");
            }
            if (lAccess.Count > 0)
            {
                oText.Append("\r\nAccessibility pages\r\n");
                for (int i = 0; i < lAccess.Count && i < 8; i++)
                    oText.Append(lAccess[i] + "\r\n");
            }
            if (lContact.Count > 0)
            {
                oText.Append("\r\nContact pages\r\n");
                for (int i = 0; i < lContact.Count && i < 8; i++)
                    oText.Append(lContact[i] + "\r\n");
            }
            if (lSocial.Count > 0)
            {
                oText.Append("\r\nSocial media\r\n");
                for (int i = 0; i < lSocial.Count && i < 8; i++)
                    oText.Append(lSocial[i] + "\r\n");
            }
            if (sStatement == "" && lEmail.Count == 0 && lAccess.Count == 0
                && lContact.Count == 0 && lSocial.Count == 0)
                return "{\"error\":" + Quote("No way to contact " + sOrigin
                    + " could be found on this page or its home page.") + "}";
            Log("  " + lEmail.Count.ToString() + " addresses, " + lAccess.Count.ToString()
                + " accessibility pages, " + lContact.Count.ToString() + " contact pages, "
                + lSocial.Count.ToString() + " social");
            return "{\"value\":" + Quote(oText.ToString().TrimEnd()) + "}";
        }

        // --- What a page is about: people, places, dates ---------------------

        private const string sNlpCacheName = "compromise.min.js";
        private static readonly string[] lNlpUrls = new string[] {
            // jsdelivr first: unpkg answered 404 for this exact path on 15
            // August while jsdelivr served it, so the order reflects what was
            // observed rather than habit.
            "https://cdn.jsdelivr.net/npm/compromise@14/builds/compromise.min.js",
            "https://unpkg.com/compromise@latest/builds/compromise.min.js",
            "https://unpkg.com/compromise@14/builds/compromise.min.js" };
        private const string sNlpPresent =
            "(() => (typeof nlp !== \"undefined\") ? \"yes\" : \"no\")()";

        /// <summary>
        /// Every name, place, organisation and date the page mentions.
        ///
        /// The engine is COMPROMISE, a rule-based English parser that carries no
        /// model and makes no network call once it is cached, which is why it
        /// fits the same injection route as axe and the IBM engine.
        ///
        /// IT GUESSES, AND THE REPORT SAYS SO. A rule-based tagger will call a
        /// company a person and miss a name it has never seen. Presented as
        /// fact that would be worse than useless; presented as "what it thinks
        /// it found", it is a way of reading a page that no screen reader
        /// offers -- every name on a long report, every date on a page of
        /// deadlines, in a list you can move through.
        ///
        /// Tags rather than methods (#Person+ rather than .people()) because
        /// the tag names have been stable across compromise's major versions
        /// and the method set has not.
        /// </summary>
        private static string PageNames()
        {
            if (!InjectEngine(sNlpCacheName, lNlpUrls, sNlpPresent, 100000))
                return "{\"error\":\"The language engine could not be loaded\"}";

            string sTitle = Tidy(EvaluateText("(() => document.title)()"));
            string sUrl = Tidy(EvaluateText("(() => location.href)()"));
            if (sTitle == "" || sTitle.StartsWith("ERROR:")) sTitle = sUrl;

            // The page's own text, capped: this is a parser running in the page
            // and a very long document would hold the browser for seconds.
            string sFound = EvaluateText(
                "(() => {"
                + " const sText = (document.body ? document.body.innerText : '').slice(0, 200000);"
                + " if (!sText.trim()) return '';"
                + " const oDoc = nlp(sText);"
                + " const gather = (sTag) => {"
                + "   const lSeen = [];"
                + "   for (const sOne of oDoc.match(sTag).out('array')) {"
                + "     const sClean = String(sOne).replace(/\\s+/g, ' ').trim()"
                + "       .replace(/^[^\\w(]+|[^\\w)]+$/g, '');"
                + "     if (sClean.length < 2 || sClean.length > 80) continue;"
                + "     if (lSeen.indexOf(sClean) < 0) lSeen.push(sClean);"
                + "     if (lSeen.length > 300) break;"
                + "   }"
                + "   return lSeen.join('\\u0001');"
                + " };"
                + " return [gather('#Person+'), gather('#Place+'),"
                + "   gather('#Organization+'), gather('#Date+'),"
                + "   gather('#Money+'), gather('#Percent+')].join('\\u0002');"
                + "})()");
            if (sFound == null || sFound == "" || sFound.StartsWith("ERROR:"))
                return "{\"error\":\"No text\"}";

            string[] lGroups = sFound.Split('\u0002');
            string[] lHeadings = new string[] {
                "People", "Places", "Organisations", "Dates",
                "Amounts of money", "Percentages" };
            var oText = new StringBuilder();
            var oSpoken = new StringBuilder();
            int iTotal = 0;
            oText.Append("<!DOCTYPE html>\r\n<html lang=\"en\">\r\n<head>\r\n");
            // The name alone, like the other generated pages: the page it
            // came from is named in the first list item below anyway.
            oText.Append("<meta charset=\"utf-8\">\r\n<title>Names</title>\r\n</head>\r\n<body>\r\n<h1>What this page mentions</h1>\r\n");
            oText.Append("<ul>\r\n<li>Page: " + EscapeHtml(sTitle) + "</li>\r\n");
            oText.Append("<li>Address: <a href=\"" + EscapeHtml(sUrl) + "\">"
                + EscapeHtml(sUrl) + "</a></li>\r\n");
            oText.Append("<li>Read: " + DateTime.Now.ToString("yyyy-MM-dd HH:mm") + "</li>\r\n");
            oText.Append("</ul>\r\n<p>These were found by a rule-based language "
                + "engine reading the page's text. It guesses. Expect a company "
                + "called a person now and then, and expect it to miss a name it "
                + "has not seen before. It is a starting point rather than an "
                + "index.</p>\r\n");
            for (int i = 0; i < lHeadings.Length; i++)
            {
                string[] lItems = i < lGroups.Length && lGroups[i] != ""
                    ? lGroups[i].Split('\u0001') : new string[0];
                if (lItems.Length == 0) continue;
                iTotal += lItems.Length;
                if (oSpoken.Length > 0) oSpoken.Append(", ");
                oSpoken.Append(lItems.Length.ToString() + " "
                    + lHeadings[i].ToLowerInvariant());
                oText.Append("<h2>" + lHeadings[i] + " ("
                    + lItems.Length.ToString() + ")</h2>\r\n<ul>\r\n");
                foreach (string sItem in lItems)
                    oText.Append("<li>" + EscapeHtml(sItem) + "</li>\r\n");
                oText.Append("</ul>\r\n");
            }
            if (iTotal == 0)
                return "{\"error\":\"No names found\"}";
            oText.Append("</body>\r\n</html>\r\n");

            string sFolder = PageFolder(sTitle);
            string sPath = Path.Combine(sFolder, "Names.htm");
            try
            {
                File.WriteAllText(sPath, oText.ToString(), new UTF8Encoding(true));
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote("It could not be saved: " + oError.Message) + "}";
            }
            Log("  wrote Names.htm, " + iTotal.ToString() + " items");
            string sOpened = OpenInTab(new Uri(sPath).AbsoluteUri);
            return "{\"value\":" + Quote(oSpoken.ToString()
                + ". Saved as Names.htm in " + Path.GetFileName(sFolder)
                + ". The list is " + sOpened) + "}";
        }

        // --- What the page was, when it was tested ---------------------------

        /// <summary>
        /// Saves the page itself beside whatever report was just written.
        ///
        /// THESE USED TO BE THINGS YOU ASKED FOR ONE AT A TIME, from Save Page.
        /// That was the wrong shape. Nobody wants a screenshot of a page for its
        /// own sake; they want it when a report says something is wrong, so
        /// somebody sighted can be shown what was meant. The evidence belongs
        /// with the finding, and it belongs there without being asked for,
        /// because at the moment you are reading the report is the moment it is
        /// too late to go back and capture the page as it then was.
        ///
        /// Four files, four different questions:
        ///
        ///   Page.htm   the markup AFTER script has run, which is what the
        ///              engines actually tested and is not what the server sent
        ///   Page.png   the whole page as a sighted person sees it, for showing
        ///              somebody what a finding refers to
        ///   Page.pdf   the page as it would print, fixed layout, one file to
        ///              attach to a complaint
        ///   Tree.json  the accessibility tree, every node with its role, its
        ///              name, and WHEN IT WAS LEFT OUT, THE REASONS WHY. Nothing
        ///              else here answers why something on screen is absent from
        ///              the reading order.
        ///
        /// Each is written in its own try block. A page that will not print is
        /// no reason to withhold the other three, and printToPDF in particular
        /// is refused by some builds of the browser.
        /// </summary>
        private static string CapturePage(string sFolder)
        {
            var lWritten = new List<string>();
            string sSocket = FindActivePageSocket();
            if (sSocket == null)
            {
                Log("  no page to capture");
                return "";
            }

            try
            {
                string sHtml = EvaluateText("(() => document.documentElement.outerHTML)()");
                if (sHtml != null && sHtml != "" && !sHtml.StartsWith("ERROR:"))
                {
                    if (!sHtml.TrimStart().ToLowerInvariant().StartsWith("<!doctype"))
                        sHtml = "<!doctype html>\r\n" + sHtml;
                    File.WriteAllText(Path.Combine(sFolder, "Page.htm"), sHtml,
                        new UTF8Encoding(true));
                    lWritten.Add("Page.htm");
                    Log("  wrote Page.htm, " + sHtml.Length.ToString() + " characters");
                }
            }
            catch (Exception oError) { Log("  Page.htm failed: " + oError.Message); }

            // The whole page rather than the visible part: a screenshot of
            // whatever happens to be scrolled into view answers a narrower
            // question than the one being asked.
            SaveEncoded(sSocket, "Page.captureScreenshot",
                "{\"format\":\"png\",\"captureBeyondViewport\":true}",
                Path.Combine(sFolder, "Page.png"), lWritten);

            SaveEncoded(sSocket, "Page.printToPDF",
                "{\"printBackground\":true,\"preferCSSPageSize\":true}",
                Path.Combine(sFolder, "Page.pdf"), lWritten);

            try
            {
                // The domain has to be enabled before the tree can be asked
                // for; asking twice is cheaper than never asking.
                SendAndWait(sSocket, "{\"id\":1,\"method\":\"Accessibility.enable\"}");
                string sReply = SendAndWait(sSocket,
                    "{\"id\":1,\"method\":\"Accessibility.getFullAXTree\"}");
                if (sReply != null && sReply.Contains("\"nodes\""))
                {
                    int iStart = sReply.IndexOf("\"result\"");
                    string sTree = iStart < 0 ? sReply : sReply.Substring(iStart + 9).TrimStart(':', ' ');
                    if (sTree.EndsWith("}")) sTree = sTree.Substring(0, sTree.Length - 1);
                    File.WriteAllText(Path.Combine(sFolder, "Tree.json"), sTree,
                        new UTF8Encoding(true));
                    lWritten.Add("Tree.json");
                    // How many nodes were IGNORED is the interesting number, and
                    // it is worth in the log even though the file holds it too.
                    int iNodes = Regex.Matches(sTree, "\"nodeId\"").Count;
                    int iIgnored = Regex.Matches(sTree, "\"ignored\"\\s*:\\s*true").Count;
                    Log("  wrote Tree.json, " + iNodes.ToString() + " nodes, "
                        + iIgnored.ToString() + " of them ignored");
                }
                else
                {
                    Log("  Tree.json failed: the browser returned no tree");
                }
            }
            catch (Exception oError) { Log("  Tree.json failed: " + oError.Message); }

            return string.Join(", ", lWritten.ToArray());
        }

        /// <summary>
        /// Asks the browser for something encoded and writes the bytes out.
        /// Both the image and the PDF arrive as text over the protocol, so a
        /// failure to decode is reported rather than written out as a broken
        /// file.
        /// </summary>
        private static void SaveEncoded(string sSocket, string sMethod,
            string sParams, string sPath, List<string> lWritten)
        {
            int iWas = iCallBudgetSeconds;
            try
            {
                // A full-page image of a long page takes longer than a call
                // that only asks a question.
                // 45 is right HERE: capturing an image is bounded work, not an
                // open-ended analysis, so a long wait means something is wrong
                // rather than merely big.
                iCallBudgetSeconds = 45;
                string sReply = SendAndWait(sSocket,
                    "{\"id\":1,\"method\":\"" + sMethod + "\",\"params\":" + sParams + "}");
                if (sReply == null)
                {
                    Log("  " + Path.GetFileName(sPath) + " failed: no answer");
                    return;
                }
                Match match = Regex.Match(sReply, "\"data\"\\s*:\\s*\"([^\"]*)\"");
                if (!match.Success || match.Groups[1].Value == "")
                {
                    Log("  " + Path.GetFileName(sPath) + " failed: "
                        + Abbreviate(sReply, 200));
                    return;
                }
                File.WriteAllBytes(sPath, Convert.FromBase64String(match.Groups[1].Value));
                lWritten.Add(Path.GetFileName(sPath));
                Log("  wrote " + Path.GetFileName(sPath) + ", "
                    + new FileInfo(sPath).Length.ToString() + " bytes");
            }
            catch (Exception oError)
            {
                Log("  " + Path.GetFileName(sPath) + " failed: " + oError.Message);
            }
            finally
            {
                iCallBudgetSeconds = iWas;
            }
        }

        // --- Bringing the window to the front --------------------------------

        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool SetForegroundWindow(IntPtr hWindow);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWindow, int iCommand);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool IsIconic(IntPtr hWindow);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWindow);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();
        // GetWindowThreadProcessId is declared once, further down, with the window-switching calls.

        // The commands that act on the page in front, and so first make sure it is HomerView's.
        private static readonly string[] aSessionCommands = {
            "axereport", "closeothertabs", "contacts", "copilot", "countpattern", "downloadlist", "downloadone",
            "downloadscan", "evaluate", "evaluatetext", "extract", "extractpattern", "findmark", "pagenames",
            "pagetext", "probe", "savedialog", "savepage", "tablist"
            // savedialog joined on 2 November 2026: Control+S in an ordinary Edge window opened nothing and said
            // nothing, three times, because the dialog first asked HomerView's browser for the page title and no
            // HomerView browser was there. In a window that is not HomerView's, Control+S is the browser's again.
        };

        // ForegroundIsSession: whether the window in front belongs to HomerView's own browser -- a
        // process whose command line names HomerView's profile folder. True, with the reason in sWhy,
        // whenever the question cannot be answered.
        private static bool ForegroundIsSession(out string sWhy)
        {
            sWhy = "";
            try
            {
                uint uProcessId;
                GetWindowThreadProcessId(GetForegroundWindow(), out uProcessId);
                if (uProcessId == 0) { sWhy = "no window is in front, so the command goes ahead"; return true; }
                string sProfile = ProfileFolder().TrimEnd('\\');
                using (System.Management.ManagementObjectSearcher oSearcher = new System.Management.ManagementObjectSearcher(
                    "SELECT CommandLine FROM Win32_Process WHERE ProcessId = " + uProcessId))
                {
                    foreach (System.Management.ManagementObject oProcess in oSearcher.Get())
                    {
                        string sLine = Convert.ToString(oProcess["CommandLine"]) ?? "";
                        if (sLine.IndexOf(sProfile, StringComparison.OrdinalIgnoreCase) >= 0) return true;
                        if (sLine.IndexOf(sProfile.Replace('\\', '/'), StringComparison.OrdinalIgnoreCase) >= 0) return true;
                        sWhy = "the window in front belongs to process " + uProcessId + ", which is not HomerView's browser";
                        return false;
                    }
                }
                sWhy = "process " + uProcessId + " could not be read, so the command goes ahead";
                return true;
            }
            catch (Exception oError)
            {
                sWhy = "the session check failed (" + oError.Message + "), so the command goes ahead";
                return true;
            }
        }
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool BringWindowToTop(IntPtr hWindow);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern bool AttachThreadInput(uint iAttach, uint iAttachTo, bool bAttach);
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWindow, out uint iProcess);
        [System.Runtime.InteropServices.DllImport("kernel32.dll")]
        private static extern uint GetCurrentThreadId();

        private const int iSwRestore = 9;
        private const int iSwShow = 5;

        /// <summary>
        /// Puts the HomerView browser window in front, and means it.
        ///
        /// NOTHING DID THIS BEFORE. Launch reported "connected" and Open
        /// Document reported "opened", both truthfully, while the window stayed
        /// wherever it was -- so a reader pressed the launch key, was told
        /// nothing was wrong, and then had to hunt through Alt+Tab for the
        /// window that had supposedly just been opened for them.
        ///
        /// WINDOWS DOES NOT SIMPLY LET A PROGRAM TAKE THE FOREGROUND. A process
        /// may only do it when it already owns the foreground window, or when
        /// the foreground process hands the right over. The way through is to
        /// ATTACH OUR INPUT QUEUE TO THE FOREGROUND WINDOW'S THREAD, which makes
        /// the two threads share a notion of who is in front, do the raising
        /// while attached, and detach again. Restoring first matters too: a
        /// minimised window cannot be brought forward, and Edge may well have
        /// been minimised.
        ///
        /// The window is found by TITLE, from the page the debugger says is
        /// active, because several Edge windows may be open and only one of
        /// them is ours.
        /// </summary>
        private static bool ActivateWindow(IntPtr hWindow)
        {
            if (hWindow == IntPtr.Zero) return false;
            try
            {
                if (IsIconic(hWindow)) ShowWindow(hWindow, iSwRestore);
                else ShowWindow(hWindow, iSwShow);

                IntPtr hFront = GetForegroundWindow();
                uint iOurs = GetCurrentThreadId();
                uint iTheirProcess;
                uint iTheirs = hFront == IntPtr.Zero
                    ? 0 : GetWindowThreadProcessId(hFront, out iTheirProcess);

                bool bAttached = false;
                if (iTheirs != 0 && iTheirs != iOurs)
                    bAttached = AttachThreadInput(iOurs, iTheirs, true);
                BringWindowToTop(hWindow);
                bool bDone = SetForegroundWindow(hWindow);
                if (bAttached) AttachThreadInput(iOurs, iTheirs, false);

                // One more try after a breath. Edge sometimes creates the
                // window a moment before it is ready to take the foreground,
                // and the second attempt costs a tenth of a second.
                if (!bDone || GetForegroundWindow() != hWindow)
                {
                    Thread.Sleep(120);
                    BringWindowToTop(hWindow);
                    bDone = SetForegroundWindow(hWindow);
                }
                Log("  activation " + (bDone ? "succeeded" : "was refused by Windows"));
                return bDone;
            }
            catch (Exception oError)
            {
                Log("  the window could not be activated: " + oError.Message);
                return false;
            }
        }

        /// <summary>
        /// Brings the HomerView window forward. THE PROTOCOL FIRST.
        ///
        /// I reached for the Windows API before checking what was already
        /// here, and that was the wrong order twice over.
        ///
        /// THE NVDA SIDE ALREADY DOES THIS PROPERLY: Target.activateTarget,
        /// then the window as a fallback. And the protocol is the better tool
        /// for exactly the reasons he warned about. SetForegroundWindow is
        /// governed by a permission rule -- a process may only take the
        /// foreground when it already owns it -- and by timing, since a window
        /// that has just been created will refuse for a moment. The protocol
        /// has neither problem: the browser is being asked to raise its own
        /// window, which it is always entitled to do, and it is asked over a
        /// connection that already exists.
        ///
        /// /json/activate/&lt;id&gt; is documented as bringing a page into the
        /// foreground and answering "Target activated". It is a plain HTTP
        /// request on the debugging port, so it needs no socket and no wait.
        ///
        /// The Windows API stays as a LAST RESORT, for the case the protocol
        /// cannot reach: a MINIMISED window, which Chromium will activate as a
        /// tab without restoring, and a window buried behind another
        /// application. It runs only when the browser is still not in front.
        /// </summary>
        private static bool ActivateBrowser()
        {
            bool bProtocol = false;
            string sTargetId = ActivePageTargetId();
            if (sTargetId != "")
            {
                try
                {
                    string sAnswer = HttpGet("/json/activate/" + sTargetId);
                    bProtocol = sAnswer != null && sAnswer.IndexOf("activated",
                        StringComparison.OrdinalIgnoreCase) >= 0;
                    Log("  the protocol was asked to activate the tab: "
                        + (sAnswer == null ? "no answer" : sAnswer.Trim()));
                }
                catch (Exception oError)
                { Log("  the protocol could not activate the tab: " + oError.Message); }
            }
            else
            {
                Log("  no page target to activate");
            }

            // A MINIMISED WINDOW is the case the protocol leaves undone: the
            // tab becomes the active one inside a window that is still not on
            // screen. Asking for the window state is cheap and settles it.
            try
            {
                string sSocket = FindActivePageSocket();
                if (sSocket != null)
                {
                    string sWindow = SendAndWait(sSocket,
                        "{\"id\":1,\"method\":\"Browser.getWindowForTarget\"}");
                    Match matchId = Regex.Match(sWindow ?? "", "\"windowId\"\\s*:\\s*(\\d+)");
                    bool bMinimised = (sWindow ?? "").Contains("\"minimized\"");
                    if (matchId.Success && bMinimised)
                    {
                        SendAndWait(sSocket,
                            "{\"id\":1,\"method\":\"Browser.setWindowBounds\",\"params\":{"
                            + "\"windowId\":" + matchId.Groups[1].Value
                            + ",\"bounds\":{\"windowState\":\"normal\"}}}");
                        Log("  the window was minimised, so it was restored");
                    }
                }
            }
            catch (Exception oError)
            { Log("  the window state could not be read: " + oError.Message); }

            // Only now, and only if it is still not in front.
            if (bProtocol && BrowserIsInFront()) 
            {
                Log("  the protocol was enough");
                return true;
            }
            return ActivateByWindow();
        }

        /// <summary>
        /// The target id of the page the reader is in, taken from the end of
        /// its debugger socket address, which is where Chromium puts it.
        /// </summary>
        private static string ActivePageTargetId()
        {
            try
            {
                string sSocket = FindActivePageSocket();
                if (sSocket == null) return "";
                int iSlash = sSocket.LastIndexOf('/');
                return iSlash < 0 ? "" : sSocket.Substring(iSlash + 1);
            }
            catch (Exception) { return ""; }
        }

        /// <summary>
        /// Whether an Edge window is the foreground window.
        /// </summary>
        /// <summary>
        /// Whether any Edge process has a window a person could actually see.
        ///
        /// A debugging port that answers is NOT the same as a usable browser:
        /// Edge can go on running with every window closed, and a stale port
        /// file makes that state look like a healthy connection.
        /// </summary>
        /// <summary>
        /// Asks the browser we are already connected to for a new window.
        ///
        /// Target.createTarget takes a newWindow flag, so the window comes
        /// from the running process rather than from a second one that would
        /// only hand off to it and exit.
        /// </summary>
        private static bool OpenWindow(string sStartUrl)
        {
            try
            {
                string sVersion = HttpGet("/json/version");
                Match match = Regex.Match(sVersion,
                    "\"webSocketDebuggerUrl\"\\s*:\\s*\"([^\"]+)\"");
                if (!match.Success) return false;
                string sUrl = string.IsNullOrEmpty(sStartUrl) ? StartPageUrl() : sStartUrl;
                SendAndWait(match.Groups[1].Value,
                    "{\"id\":1,\"method\":\"Target.createTarget\",\"params\":{\"url\":"
                    + Quote(sUrl) + ",\"newWindow\":true}}");
                // Read the outcome rather than the action: a window either
                // exists a moment later or it does not.
                for (int iTry = 0; iTry < 20; iTry++)
                {
                    Thread.Sleep(100);
                    if (BrowserHasWindow())
                    {
                        Log("  the running browser opened a window");
                        return true;
                    }
                }
                return false;
            }
            catch (Exception oError)
            {
                Log("  a window could not be asked for: " + oError.Message);
                return false;
            }
        }

        private static bool BrowserHasWindow()
        {
            try
            {
                foreach (Process oProcess in Process.GetProcessesByName("msedge"))
                    if (oProcess.MainWindowHandle != IntPtr.Zero
                        && IsWindowVisible(oProcess.MainWindowHandle))
                        return true;
            }
            catch (Exception) { }
            return false;
        }

        private static bool BrowserIsInFront()
        {
            try
            {
                IntPtr hFront = GetForegroundWindow();
                if (hFront == IntPtr.Zero) return false;
                uint iProcess;
                GetWindowThreadProcessId(hFront, out iProcess);
                foreach (Process oProcess in Process.GetProcessesByName("msedge"))
                    if ((uint) oProcess.Id == iProcess) return true;
            }
            catch (Exception) { }
            return false;
        }

        /// <summary>
        /// The last resort: find our window by title and raise it ourselves.
        /// Matched by title because several Edge windows may be open and only
        /// one is ours; any OTHER belongs to the reader's own browsing.
        /// </summary>
        private static bool ActivateByWindow()
        {
            string sTitle = "";
            try
            {
                string sTargets = HttpGet("/json/list");
                foreach (Match match in Regex.Matches(sTargets ?? "",
                    "\"title\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\""))
                {
                    string sOne = Unescape(match.Groups[1].Value).Trim();
                    if (sOne != "" && sOne.Length > sTitle.Length) sTitle = sOne;
                }
            }
            catch (Exception) { }

            IntPtr hBest = IntPtr.Zero;
            foreach (Process oProcess in Process.GetProcessesByName("msedge"))
            {
                try
                {
                    IntPtr hWindow = oProcess.MainWindowHandle;
                    if (hWindow == IntPtr.Zero || !IsWindowVisible(hWindow)) continue;
                    string sWindowTitle = oProcess.MainWindowTitle ?? "";
                    if (sTitle != "" && sWindowTitle.StartsWith(sTitle,
                        StringComparison.OrdinalIgnoreCase))
                    {
                        hBest = hWindow;
                        Log("  window matched by title: " + Abbreviate(sWindowTitle, 80));
                        break;
                    }
                    if (hBest == IntPtr.Zero) hBest = hWindow;
                }
                catch (Exception) { }
            }
            if (hBest == IntPtr.Zero)
            {
                Log("  no Edge window was found to raise");
                return false;
            }
            return ActivateWindow(hBest);
        }

        /// <summary>
        /// Opens this page's folder in File Explorer, if it has one.
        ///
        /// PageFolder CREATES the folder, which is right for a tool about to
        /// write into it and wrong here: a command for browsing what was saved
        /// should not conjure an empty folder for a page nothing was ever
        /// saved from. So the path is composed the same way and only opened if
        /// it is already there.
        ///
        /// Explorer needs no special launcher. A directory path handed to the
        /// shell opens in Explorer exactly as it does from the Run dialog, so
        /// UseShellExecute does the whole job and the quoting is the only part
        /// that needs care.
        /// </summary>
        private static string OpenPageFolder()
        {
            string sTitle = Tidy(EvaluateText("(() => document.title)()"));
            if (sTitle == "" || sTitle.StartsWith("ERROR:"))
                return "{\"error\":" + Quote("There is no page to find a folder for.") + "}";
            string sFolder = Path.Combine(DownloadsFolder(), SafeStem(sTitle));
            Log("  page folder: " + sFolder);
            if (!Directory.Exists(sFolder))
                return "{\"value\":" + Quote("Nothing has been saved from this page yet.") + "}";
            try
            {
                var oStart = new ProcessStartInfo(sFolder);
                oStart.UseShellExecute = true;
                Process.Start(oStart);
                return "{\"value\":" + Quote("Opened the folder for " + SafeStem(sTitle)) + "}";
            }
            catch (Exception oError)
            {
                Log("  the folder could not be opened: " + oError.Message);
                return "{\"error\":" + Quote("That folder could not be opened.") + "}";
            }
        }

        // THE ALTERNATE MENU IS THE SUITE'S OWN DIALOG (19 December 2026, Jamal: "I wonder if the alternate-menu should
        // be replaced by an Lbc-based dialog from HomerView.exe, generated dynamically, so that it has all the current
        // context, but also adds the capabilities of the alternate-menu in the other suite apps, such as filtering and
        // ordering"). DbDo, EdSharp and FileDir show SuiteCommands.showAlternateMenu from the kit; so does this, so
        // Alt+F10 is one dialog in all four: Control+F filters, Control+J jumps, F3 repeats, Menu order, Name order and
        // Key order rearrange it, and Shift+F1 on a command says its passage from HomerView's guide.
        //
        // THE SCREEN READER SAYS WHAT APPLIES NOW. JAWS and NVDA each know whether a page is in front, so each writes
        // the commands that apply at this moment and hands them over as the argument, one to a line, fields separated
        // by a tab: the menu group, the name, the keys, the description, and the name of the script that runs it. The
        // answer is that script name, or "" when the dialog was cancelled, and the screen reader runs it once focus is
        // back on the page, so the command acts where the person was.
        // THE FIRST ShowWindow OF A PROCESS OBEYS WHOEVER STARTED IT (19 December 2026). The JAWS scripts start this
        // program with a hidden window style, as they must, and Windows applies that style to the first window this
        // process shows -- which would be the Alternate Menu or the Homer Player, shown hidden and silent. A throwaway
        // window takes that first call, so the dialogs that follow show as they ask to.
        private static void SpendStartupShowStyle()
        {
            try
            {
                using (var oThrowaway = new System.Windows.Forms.Form())
                    ShowWindow(oThrowaway.Handle, 0);
            }
            catch (Exception oError)
            {
                Log("  the startup window style could not be spent: " + oError.Message);
            }
        }

        private static string AlternateMenu(string sTable)
        {
            var lEntries = new List<Homer.AlternateEntry>();
            // Records end at a newline (NVDA) or at character 7 (JAWS, whose menu table already separates its rows
            // that way). JAWS sends its own three fields -- "Name, Description. (Keys)", the script, and where it
            // applies -- and they are taken apart here, so the scripts hand over the very rows they show today.
            foreach (string sLine in (sTable ?? "").Replace("\r\n", "\n").Replace('\a', '\n').Split('\n'))
            {
                string[] aFields = sLine.Split('\t');
                var oEntry = new Homer.AlternateEntry();
                if (aFields.Length >= 5 && aFields[1].Trim() != "")
                {
                    oEntry.sMenu = aFields[0].Trim();
                    oEntry.sName = aFields[1].Trim();
                    oEntry.sKeys = aFields[2].Trim();
                    oEntry.sSummary = aFields[3].Trim();
                    oEntry.oItem = aFields[4].Trim();
                }
                else if (aFields.Length >= 2 && aFields[0].Trim() != "" && aFields[1].Trim() != "")
                {
                    string sLabel = aFields[0].Trim();
                    Match oKeys = Regex.Match(sLabel, @"\s*\(([^()]*)\)\s*$");
                    if (oKeys.Success)
                    {
                        oEntry.sKeys = oKeys.Groups[1].Value.Trim();
                        sLabel = sLabel.Substring(0, oKeys.Index);
                    }
                    int iComma = sLabel.IndexOf(", ");
                    oEntry.sName = (iComma > 0 ? sLabel.Substring(0, iComma) : sLabel).Trim();
                    oEntry.sSummary = iComma > 0 ? sLabel.Substring(iComma + 2).Trim() : "";
                    oEntry.oItem = aFields[1].Trim();
                }
                else
                    continue;
                lEntries.Add(oEntry);
            }
            Log("  Alternate Menu: " + lEntries.Count + " commands offered");
            SpendStartupShowStyle();
            if (lEntries.Count == 0)
                return "{\"error\":" + Quote("No commands were handed to the Alternate Menu.") + "}";
            Homer.AlternateEntry oChosen = Homer.SuiteCommands.showAlternateMenu(null, lEntries);
            string sScript = oChosen == null ? "" : (oChosen.oItem as string ?? "");
            Log("  Alternate Menu chose: " + (oChosen == null ? "nothing (cancelled)" : oChosen.sName + ", which runs " + sScript));
            return "{\"value\":" + Quote(sScript) + "}";
        }

        // PLAY TUTORIALS, ALT+F12, AS IN EVERY HOMER APP (19 December 2026): the walks shipped in help\tutorials open
        // in the Homer Player, paused on the first walk, through the same kit method DbDo, EdSharp and FileDir call.
        private static string PlayTutorials()
        {
            string sHelp = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "help");
            Log("  tutorials from " + sHelp);
            SpendStartupShowStyle();
            if (!Homer.MediaPlayer.playTutorials(null, "HomerView", sHelp))
                return "{\"error\":" + Quote("The tutorials are not installed. They belong in " + Path.Combine(sHelp, "tutorials") + ".") + "}";
            return "{\"value\":\"\"}";
        }

        // HANDING THE PAGE TO ANOTHER HOMER APP (17 November 2026), the JAWS half of NVDA's Page Folder in FileDir
        // and Open Saved Page in EdSharp. The kit's Paths.homerProgram finds the app, as SuiteCommands.openInHomerApp
        // does for DbDo and EdSharp; the bridge has no window to own a message box, so the answer is spoken instead.
        private static string OpenInHomerApp(string sApp, string sPath)
        {
            string sExe = Homer.Paths.homerProgram(sApp);
            if (sExe.Length == 0)
                return "{\"error\":" + Quote(sApp + " is not installed on this computer. The HomerDev dialog lists every Homer project and can install it.") + "}";
            try
            {
                var oStart = new ProcessStartInfo(sExe, "\"" + sPath + "\"");
                oStart.UseShellExecute = false;
                oStart.WorkingDirectory = Path.GetDirectoryName(sExe);
                Process.Start(oStart);
                Log("  open in " + sApp + ": " + sExe + " " + sPath);
                return "{\"value\":" + Quote("Opening in " + sApp) + "}";
            }
            catch (Exception oError)
            {
                Log("  " + sApp + " could not be started: " + oError.Message);
                return "{\"error\":" + Quote(sApp + " could not be started: " + oError.Message) + "}";
            }
        }

        // The page's folder, found as Page Folder finds it and never created, handed to FileDir.
        private static string ShowPageFolderInFileDir()
        {
            string sTitle = Tidy(EvaluateText("(() => document.title)()"));
            if (sTitle == "" || sTitle.StartsWith("ERROR:"))
                return "{\"error\":" + Quote("There is no page to find a folder for.") + "}";
            string sFolder = Path.Combine(DownloadsFolder(), SafeStem(sTitle));
            Log("  page folder for FileDir: " + sFolder);
            if (!Directory.Exists(sFolder))
                return "{\"value\":" + Quote("Nothing has been saved from this page yet.") + "}";
            return OpenInHomerApp("FileDir", sFolder);
        }

        // OPEN SAVED PAGE IN EDSHARP. With a path, that identified copy is opened. Without one, the copies of the page
        // in front are found as NVDA finds them -- Main.htm in the page's folder, and Save Page's web page, Markdown
        // and text copies in Downloads under the page's name -- newest first. One opens at once; several come back as
        // a list, one path per line, for the script to offer; none says how to make one. Nothing is converted.
        private static string OpenSavedPage(string sArgument)
        {
            if (!string.IsNullOrEmpty(sArgument))
            {
                if (!File.Exists(sArgument))
                    return "{\"error\":" + Quote("That copy is no longer there.") + "}";
                return OpenInHomerApp("EdSharp", sArgument);
            }
            string sTitle = Tidy(EvaluateText("(() => document.title)()"));
            if (sTitle == "" || sTitle.StartsWith("ERROR:"))
                return "{\"error\":" + Quote("There is no page to find a copy of.") + "}";
            string sDownloads = DownloadsFolder();
            var lCandidates = new List<string>();
            lCandidates.Add(Path.Combine(Path.Combine(sDownloads, SafeStem(sTitle)), "Main.htm"));
            string sPlain = Regex.Replace(sTitle, "[\\\\/*?:\"<>|]", "");
            if (sPlain.Length > 80) sPlain = sPlain.Substring(0, 80);
            foreach (string sStem in new string[] { SafeStem(sTitle), sPlain })
                foreach (string sExtension in new string[] { ".dom.htm", ".htm", ".html", ".md", ".txt" })
                    lCandidates.Add(Path.Combine(sDownloads, sStem + sExtension));
            var lFound = new List<string>();
            foreach (string sCandidate in lCandidates)
                if (File.Exists(sCandidate) && !lFound.Contains(sCandidate)) lFound.Add(sCandidate);
            lFound.Sort((sA, sB) => File.GetLastWriteTime(sB).CompareTo(File.GetLastWriteTime(sA)));
            Log("  saved copies of the page: " + lFound.Count);
            if (lFound.Count == 0)
                return "{\"value\":" + Quote("Nothing has been saved from this page yet. Save Page, Control+S, or Extract Main Content, Shift+F9, makes a copy first.") + "}";
            if (lFound.Count == 1)
                return OpenInHomerApp("EdSharp", lFound[0]);
            return "{\"list\":" + Quote(string.Join("\n", lFound.ToArray())) + "}";
        }

        private static string ClipboardFile(string sPath)
        {
            if (string.IsNullOrEmpty(sPath))
                return "{\"error\":\"No file named\"}";
            if (!File.Exists(sPath))
                return "{\"error\":" + Quote("There is no file at " + sPath) + "}";
            try
            {
                // PORTED FROM Homer.Util.path2Clipboard, LINE FOR LINE.
                //
                // Three hypotheses failed here before the source was read, and
                // the source explains all three. FileDir's clipboard2Path does
                //     MemoryStream stream = (MemoryStream) data.GetData(
                //         "Preferred DropEffect", true);
                //     byte[] aBytes = new byte[] {(byte) stream.ReadByte(), ...
                // and it does NOT check whether stream is null. A clipboard
                // without a Preferred DropEffect therefore threw a null
                // reference, which is what "Unexpected event" was. The earlier
                // attempt that added text but no DropEffect could not have
                // worked, and the one that dropped the text made EdSharp say
                // "No text", correctly, because EdSharp reads the text format.
                //
                // All three go on together: file drop, DropEffect, and the
                // paths as text. 5 means copy; 2 would mean cut.
                string[] lPaths = new string[] { sPath };
                System.Windows.Forms.IDataObject oData =
                    new System.Windows.Forms.DataObject(
                        System.Windows.Forms.DataFormats.FileDrop, lPaths);
                MemoryStream oEffect = new MemoryStream(4);
                byte[] lEffect = new byte[] { 5, 0, 0, 0 };
                oEffect.Write(lEffect, 0, lEffect.Length);
                oData.SetData("Preferred DropEffect", oEffect);
                oData.SetData(string.Join("\r\n", lPaths).Trim());
                System.Windows.Forms.Clipboard.SetDataObject(oData, true);
                // AND THEN LOOK. This said "The file is on the clipboard"
                // without ever asking whether it was, which is the fault this
                // project keeps making. Reading it back costs nothing and puts
                // the formats in the log, so the next report of "the clipboard
                // is wrong" arrives with evidence instead of a symptom.
                Log("  clipboard now holds: " + ClipboardFormats());
                return "{\"value\":\"File on the clipboard\"}";
            }
            catch (Exception exception)
            {
                return "{\"error\":" + Quote(exception.Message) + "}";
            }
        }

        // Puts plain text on the clipboard. The fallback when a file drop is
        // refused, and useful on its own.
        private static string ClipboardText(string sText)
        {
            if (sText == null)
                sText = "";
            try
            {
                if (sText == "")
                    System.Windows.Forms.Clipboard.Clear();
                else
                    System.Windows.Forms.Clipboard.SetText(sText);
                Log("  clipboard now holds: " + ClipboardFormats());
                return "{\"value\":\"Text on the clipboard\"}";
            }
            catch (Exception exception)
            {
                return "{\"error\":" + Quote(exception.Message) + "}";
            }
        }

        /// <summary>
        /// Throws away the converted documents from previous sessions.
        ///
        /// Every converted file -- an epub, a PDF, a slide deck turned into a
        /// page -- lands in HomerView's temp folder under the name it came in
        /// with. NOTHING EVER REMOVED THEM, so the folder grew for as long as
        /// the program was used, and Windows does not clear it: it is under
        /// LocalAppData, not the system temporary folder.
        ///
        /// A LAUNCH IS THE RIGHT MOMENT. It is the one point where no converted
        /// page can be open in the browser, so nothing in use is taken away.
        /// Only this folder, only files, and a failure is logged and ignored --
        /// a file somebody still has open must not stop the browser starting.
        /// </summary>
        private static void ClearTempFolder()
        {
            try
            {
                string sFolder = Path.Combine(
                    Directory.GetParent(ProfileFolder()).FullName, "temp");
                if (!Directory.Exists(sFolder))
                    return;
                int iGone = 0;
                foreach (string sFile in Directory.GetFiles(sFolder))
                {
                    try { File.Delete(sFile); iGone += 1; }
                    catch (Exception) { }
                }
                if (iGone > 0)
                    Log("  cleared " + iGone.ToString() + " converted file(s) from the temp folder");
            }
            catch (Exception oError)
            { Log("  the temp folder could not be cleared: " + oError.Message); }
        }

        /// <summary>
        /// Fetches the newest release and runs its installer.
        ///
        /// THE SAME ADDRESSES THE NVDA SIDE USES, so both screen readers follow
        /// the same release: releases/latest/download/HomerView_setup.exe, which
        /// always names the current one without anybody editing a version into
        /// a link.
        ///
        /// The version comparison is deliberately simple -- if the tag differs
        /// from what is running, there is something newer. Parsing version
        /// numbers to decide "newer" invites an ordering bug for no gain, since
        /// the latest release IS what the reader wants either way.
        ///
        /// THE INSTALLER IS RUN, NOT SILENTLY APPLIED. It asks its own
        /// questions about which screen reader to set up, and a program that
        /// replaces itself without asking is not one to trust.
        /// </summary>
        /// <summary>
        /// The list of pages recently opened, newest first.
        ///
        /// EdSharp offers recent files on Alt+R and this is the same idea for
        /// pages: having read something, you want it back without retyping an
        /// address or hunting through browser history that holds everything
        /// you have ever visited rather than what HomerView opened.
        ///
        /// A PLAIN TEXT FILE, one entry per line, title then tab then address.
        /// It has to survive the program closing, it is small, and a reader who
        /// wants to see or prune it can open it in any editor.
        /// </summary>
        private static string RecentFile()
        {
            return Path.Combine(
                Directory.GetParent(ProfileFolder()).FullName, "recent.txt");
        }

        private static string RecentAdd(string sEntry)
        {
            // Title and address arrive already joined by a tab.
            if (string.IsNullOrEmpty(sEntry) || !sEntry.Contains("\t"))
                return "{\"value\":\"\"}";
            try
            {
                var lKept = new List<string>();
                lKept.Add(sEntry.Replace("\r", " ").Replace("\n", " "));
                string sAddress = sEntry.Substring(sEntry.IndexOf('\t') + 1);
                if (File.Exists(RecentFile()))
                {
                    foreach (string sLine in File.ReadAllLines(RecentFile()))
                    {
                        // THE SAME PAGE ONLY ONCE, and at the top: a list where
                        // one address fills forty lines is no list at all.
                        if (sLine.Trim() == "" || sLine.EndsWith("\t" + sAddress))
                            continue;
                        lKept.Add(sLine);
                        if (lKept.Count >= 40) break;
                    }
                }
                File.WriteAllLines(RecentFile(), lKept.ToArray());
            }
            catch (Exception oError)
            { Log("  the recent list could not be written: " + oError.Message); }
            return "{\"value\":\"\"}";
        }

        private static string RecentList()
        {
            try
            {
                if (!File.Exists(RecentFile()))
                    return "{\"error\":\"No pages have been opened yet.\"}";
                var lLines = new List<string>();
                foreach (string sLine in File.ReadAllLines(RecentFile()))
                    if (sLine.Trim() != "") lLines.Add(sLine);
                if (lLines.Count == 0)
                    return "{\"error\":\"No pages have been opened yet.\"}";
                // Newline between records, as every other list here does: a
                // title can hold a vertical bar and XML carries no BEL.
                return "{\"value\":" + Quote(string.Join("\n", lLines.ToArray())) + "}";
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote("The recent list could not be read. "
                    + oError.Message) + "}";
            }
        }

        private static string Elevate()
        {
            const string sRepository = "JamalMazrui/HomerView";
            string sLatest = "";
            try
            {
                ServicePointManager.SecurityProtocol =
                    (SecurityProtocolType) 3072 | SecurityProtocolType.Tls;
                var oRequest = (HttpWebRequest) WebRequest.Create(
                    "https://api.github.com/repos/" + sRepository + "/releases/latest");
                oRequest.Timeout = 15000;
                oRequest.ReadWriteTimeout = 15000;
                // GitHub refuses a request with no user agent.
                oRequest.UserAgent = "HomerView";
                oRequest.Accept = "application/vnd.github+json";
                using (var oReply = (HttpWebResponse) oRequest.GetResponse())
                using (var oReader = new StreamReader(oReply.GetResponseStream()))
                {
                    string sJson = oReader.ReadToEnd();
                    var oMatch = Regex.Match(sJson, "\"tag_name\"\\s*:\\s*\"([^\"]+)\"");
                    if (oMatch.Success) sLatest = oMatch.Groups[1].Value.TrimStart('v', 'V');
                }
            }
            catch (Exception oError)
            {
                Log("  the release could not be checked: " + oError.Message);
                return "{\"error\":" + Quote("The newest version could not be checked. "
                    + oError.Message) + "}";
            }
            if (sLatest == "")
                return "{\"error\":\"GitHub did not name a release.\"}";
            // version.txt IS THE ONE SOURCE OF THE VERSION -- the build writes
            // it from manifest.ini and the installer ships it beside the
            // program, so reading it here cannot drift from what was released.
            string sRunning = "";
            try
            {
                string sFile = Path.Combine(
                    AppFolder(),
                    "version.txt");
                if (File.Exists(sFile)) sRunning = File.ReadAllText(sFile).Trim();
            }
            catch (Exception) { }
            Log("  running " + sRunning + ", newest is " + sLatest);
            // An unknown running version is not a reason to refuse; offering the
            // newest is still the right answer.
            if (sRunning != "" && sLatest == sRunning)
                return "{\"value\":" + Quote("HomerView " + sRunning
                    + " is the newest version.") + "}";

            string sTarget = Path.Combine(Path.GetTempPath(), "HomerView_setup.exe");
            try
            {
                var oGet = (HttpWebRequest) WebRequest.Create(
                    "https://github.com/" + sRepository
                    + "/releases/latest/download/HomerView_setup.exe");
                oGet.Timeout = 30000;
                oGet.ReadWriteTimeout = 120000;
                oGet.UserAgent = "HomerView";
                using (var oReply = (HttpWebResponse) oGet.GetResponse())
                using (var oStream = oReply.GetResponseStream())
                using (var oFile = File.Create(sTarget))
                    oStream.CopyTo(oFile);
                Log("  downloaded " + new FileInfo(sTarget).Length.ToString() + " bytes");
            }
            catch (Exception oError)
            {
                Log("  the installer could not be downloaded: " + oError.Message);
                return "{\"error\":" + Quote("Version " + sLatest
                    + " could not be downloaded. " + oError.Message) + "}";
            }
            try
            {
                var oStart = new ProcessStartInfo(sTarget);
                oStart.UseShellExecute = true;
                Process.Start(oStart);
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote("The installer could not be started. "
                    + oError.Message) + "}";
            }
            return "{\"value\":" + Quote("Version " + sLatest
                + " is downloading and its installer is starting. Follow its questions.") + "}";
        }

        private static string Launch(string sStartUrl)
        {
            // Already there? Then this is a reconnect, which is the ordinary
            // case: a user presses the launch key to come back to the window.
            if (ReadPort())
            {
                try
                {
                    string sExisting = HttpGet("/json/version");
                    // BRACES, BECAUSE THERE ARE TWO STATEMENTS NOW.
                    //
                    // This was a brace-less if, and adding the activation call
                    // under it left the RETURN unconditional: whatever the
                    // browser answered, Launch reported "connected: true" and
                    // never launched. That is why the launch key stopped
                    // launching once the window had gone -- the port file was
                    // still on disk, ReadPort succeeded, and the answer was a
                    // confident lie.
                    if (sExisting.Contains("webSocketDebuggerUrl") && BrowserHasWindow())
                    {
                        // RECONNECTING IS THE CASE THAT MATTERS MOST. The
                        // window already exists, so nothing else will bring
                        // it forward, and a reader who pressed the launch key
                        // is expecting to be taken there.
                        ActivateBrowser();
                        return "{\"launched\":false,\"connected\":true}";
                    }
                    // A DEBUGGER THAT ANSWERS IS NOT A WINDOW HE CAN SEE.
                    // Edge can leave a process alive with no window at all.
                    //
                    // AND STARTING ANOTHER BROWSER IS THE ONE THING THAT
                    // CANNOT WORK HERE, which I learned by doing it: a second
                    // Edge launched on a profile another process still owns
                    // HANDS OFF TO THAT PROCESS AND EXITS. No new window, no
                    // new debugging port, and after ten seconds of waiting the
                    // answer was "the browser started but never answered" --
                    // after which nothing worked at all, because the port file
                    // no longer matched anything.
                    //
                    // THE BROWSER IS ALIVE AND REACHABLE. It does not need
                    // starting; it needs a window. Target.createTarget with
                    // newWindow asks the process we are already talking to for
                    // exactly that.
                    Log("  the debugger answers but there is no window, so one is asked for");
                    if (OpenWindow(sStartUrl))
                    {
                        ActivateBrowser();
                        return "{\"launched\":false,\"connected\":true}";
                    }
                    Log("  a window could not be opened in the running browser");
                }
                catch (Exception)
                {
                    // A port file left behind by a browser that has since
                    // closed. Falling through launches a new one.
                }
            }

            // CLEARED HERE, NOT AT THE TOP OF THIS METHOD. Everything above
            // is the RECONNECT path, and a reader who presses the launch key
            // to come back to their window may well have a converted document
            // open in it. Only a genuinely new browser gets a clean folder.
            ClearTempFolder();
            string sEdge = FindEdge();
            Log("  edge:        " + (sEdge == null ? "NOT FOUND" : sEdge));
            if (sEdge == null)
                return "{\"error\":\"Microsoft Edge was not found\"}";

            // Its own profile folder. Since Edge 136 the debugging switches are
            // ignored when the browser uses its normal profile, so a copy
            // sharing that profile could not be spoken to at all.
            string sProfile = ProfileFolder();
            Directory.CreateDirectory(sProfile);

            // A stale port file would be read as proof that a browser is up.
            try
            {
                if (File.Exists(PortFilePath()))
                    File.Delete(PortFilePath());
            }
            catch (Exception)
            {
            }

            // THE SAME SWITCHES THE NVDA SIDE USES, in the same order.
            //
            // They are not decoration. Between them they stop Edge signing in,
            // offering to sign in, checking whether it is the default browser,
            // updating its components, running its first-run experience, and
            // relaunching itself through a compatibility layer, which is one of
            // the ways the process that was started disappears from under us.
            // Launching with a handful of them instead produced a window with a
            // tab open for every extension in the profile and no start page,
            // because the two sides share one profile and only one of them was
            // keeping it quiet.
            //
            // An unrecognised feature name is ignored rather than rejected, so
            // listing several spellings of Edge's sign-in feature is safe.
            string sArguments =
                "--disable-client-side-phishing-detection" +
                " --disable-component-update" +
                " --disable-default-apps" +
                " --disable-features=msImplicitSignin,msEdgeImplicitSignin,EdgeAutoSignIn," +
                "SyncPromo,SigninPromo,PrivacySandboxSettings4,SearchEngineChoiceScreen" +
                " --metrics-recording-only" +
                " --no-default-browser-check" +
                " --no-first-run" +
                " --no-service-autorun" +
                // A PAGE FROM A PREVIOUS SESSION REOPENING ON ITS OWN.
                //
                // HomerView keeps its own browser profile, and a profile
                // remembers what was open. So a page read days ago came
                // back beside the start page, with nothing to explain it
                // and nothing the reader did to ask for it.
                //
                // --no-restore-session-state stops the restore.
                // The other two stop the "restore pages?" bubble that
                // appears when the browser was not closed cleanly, which
                // is its own small trap: it is a dialog over the page
                // that a reader has to find and dismiss before anything
                // works.
                " --no-restore-session-state" +
                " --disable-session-crashed-bubble" +
                " --hide-crash-restore-bubble" +
                " --edge-skip-compat-layer-relaunch" +
                // --test-type SILENCES THE INFOBAR, and that is all it is here for.
                //
                // Chromium shows "You're using an unsupported command-line flag"
                // for --disable-blink-features, and it has appeared in every
                // session since that flag was added. --test-type is the switch
                // that suppresses the bad-flags infobar. It suppresses OTHER
                // bad-flag warnings too, which would be a real cost in a browser
                // somebody else configured -- here every flag on this line is
                // chosen deliberately a few lines above, so there is nothing else
                // for it to hide.
                //
                // The alternative was dropping --disable-blink-features. That one
                // exists because remote debugging makes navigator.webdriver true
                // and some sign-in pages refuse an automated browser, while this
                // browser really is being driven by a person at a keyboard.
                // Silencing the warning keeps the flag and the quiet both.
                " --test-type" +
                " --disable-blink-features=AutomationControlled" +
                " --remote-debugging-port=0" +
                " --remote-debugging-address=127.0.0.1" +
                " --user-data-dir=\"" + sProfile + "\"" +
                " --new-window" +
                " \"" + (string.IsNullOrEmpty(sStartUrl) ? StartPageUrl() : sStartUrl) + "\"";

            Log("  launching:   " + sEdge + " " + sArguments);
            var startInfo = new ProcessStartInfo
            {
                Arguments = sArguments,
                FileName = sEdge,
                UseShellExecute = false,
            };
            Process.Start(startInfo);

            // Wait for it to answer rather than for a fixed time. The process
            // that was started may exit and hand off to another, so whether it
            // is alive says nothing; whether the port answers says everything.
            for (int iTry = 0; iTry < 100; iTry++)
            {
                Thread.Sleep(100);
                if (!ReadPort())
                    continue;
                try
                {
                    // BRACES. The same fault as in Launch below: adding the
                    // activation call under a brace-less if made the return
                    // unconditional, so this loop reported success on its very
                    // first turn whether or not the browser had answered.
                    if (HttpGet("/json/version").Contains("webSocketDebuggerUrl"))
                    {
                        ActivateBrowser();
                        return "{\"launched\":true,\"connected\":true}";
                    }
                }
                catch (Exception)
                {
                }
            }
            return "{\"error\":\"the browser started but never answered\"}";
        }

        private static string FindEdge()
        {
            foreach (string sFolder in new[]
            {
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
            })
            {
                string sPath = Path.Combine(sFolder, @"Microsoft\Edge\Application\msedge.exe");
                if (File.Exists(sPath))
                    return sPath;
            }
            return null;
        }

        // --- The two halves of the protocol ----------------------------------

        private static string HttpGet(string sPath)
        {
            var request = (HttpWebRequest)WebRequest.Create(
                "http://127.0.0.1:" + iDebugPort + sPath);
            request.Timeout = 5000;
            using (var response = request.GetResponse())
            using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                return reader.ReadToEnd();
        }

        private static string Evaluate(string sJavaScript)
        {
            string sSocketUrl = FindActivePageSocket();
            if (sSocketUrl == null)
                return "{\"error\":\"no page to evaluate in\"}";

            string sMessage =
                "{\"id\":1,\"method\":\"Runtime.evaluate\",\"params\":{" +
                "\"expression\":" + Quote(sJavaScript) + "," +
                "\"returnByValue\":true,\"awaitPromise\":true}}";
            return SendAndWait(sSocketUrl, sMessage);
        }

        // The same as evaluate, but the answer is the VALUE, in plain text.
        //
        // The scripting language has no JSON of its own — not one function in
        // the whole reference — so every JSON answer has to be taken apart by
        // hand, character by character, in a loop. That is bearable for a
        // sentence and hopeless for a page: an extracted article is fifty
        // thousand characters and the loop would run fifty thousand times.
        //
        // So the taking apart happens here, where a runtime exists, and the
        // scripts get what they asked for and nothing else. A failure comes
        // back as a line beginning ERROR:, which one comparison detects.
        private static string EvaluateText(string sJavaScript)
        {
            string sAnswer = Evaluate(sJavaScript);
            if (sAnswer == null)
                return "ERROR: nothing came back.";

            // WAS THREE REGULAR EXPRESSIONS, which is a JSON parser written by
            // hand and not a good one: the pattern that reached inside
            // result.result stopped at the first closing brace, so any value
            // that was itself an object came back wrong rather than not at all.
            // .NET reads the JSON now, and XPath asks for the field.
            string sXml = JsonToXml(sAnswer);
            if (sXml == null)
                return "ERROR: the answer could not be read.";

            // A page that throws says so in exceptionDetails, and that is the
            // sentence worth showing. The old code looked for a description
            // anywhere in the text and could find one belonging to something
            // else entirely.
            string sThrown = XmlText(sXml, "/root/result/exceptionDetails/exception/description");
            if (sThrown == "")
                sThrown = XmlText(sXml, "/root/result/exceptionDetails/text");
            if (sThrown != "")
                return "ERROR: " + sThrown;

            // A protocol level refusal, which is a different thing again.
            string sProtocol = XmlText(sXml, "/root/error/message");
            if (sProtocol != "")
                return "ERROR: " + sProtocol;

            XmlDocument oDocument = new XmlDocument();
            try { oDocument.LoadXml(sXml); }
            catch { return "ERROR: the answer could not be read."; }
            XmlNode oValue = oDocument.SelectSingleNode("/root/result/result/value");
            if (oValue != null)
                return oValue.InnerText;
            // undefined has no value field at all, which is not an error: a
            // command that only acts on the page returns nothing by design.
            if (XmlText(sXml, "/root/result/result/type") == "undefined")
                return "";
            return "ERROR: the answer could not be read.";
        }

        private static string Unescape(string sText)
        {
            var builder = new StringBuilder(sText.Length);
            for (int i = 0; i < sText.Length; i++)
            {
                if (sText[i] != '\\' || i + 1 >= sText.Length)
                {
                    builder.Append(sText[i]);
                    continue;
                }
                i++;
                switch (sText[i])
                {
                    case 'n': builder.Append("\r\n"); break;
                    case 'r': break;
                    case 't': builder.Append('\t'); break;
                    case 'b': break;
                    case 'f': break;
                    case '"': builder.Append('"'); break;
                    case '\\': builder.Append('\\'); break;
                    case '/': builder.Append('/'); break;
                    case 'u':
                        if (i + 4 < sText.Length)
                        {
                            int iCode;
                            if (int.TryParse(sText.Substring(i + 1, 4),
                                System.Globalization.NumberStyles.HexNumber,
                                System.Globalization.CultureInfo.InvariantCulture, out iCode))
                            {
                                builder.Append((char)iCode);
                                i += 4;
                            }
                        }
                        break;
                    default: builder.Append(sText[i]); break;
                }
            }
            return builder.ToString();
        }

        // Extract the readable part of the page, save it, and open it in a tab.
        //
        // THE WHOLE JOB, HERE. The scripts used to ask the page for text and
        // show that, which threw away every link in the article — and a link
        // inside the main content is often the reason for reading it. The NVDA
        // side has always written a document and opened it, so this does the
        // same thing, in the same order, with the same engine.
        //
        // Readability's source is INJECTED AS TEXT rather than as a script
        // element. That survives a page whose content security policy forbids
        // outside scripts, and here it arrives through the debugger in the
        // page's own context, so the policy does not apply at all.
        //
        // The source is cached beside the profile. It is a few hundred
        // kilobytes and does not change between pages, and a reader waiting on
        // a command should not wait on a download twice.
        private const string sReadabilityUrl =
            "https://cdn.jsdelivr.net/npm/@mozilla/readability@0.5.0/Readability.js";
        private const string sReadabilityUrlSpare =
            "https://unpkg.com/@mozilla/readability@0.5.0/Readability.js";

        private static string ReadabilitySource()
        {
            string sCache = Path.Combine(
                Directory.GetParent(ProfileFolder()).FullName, "cache", "Readability.js");
            try
            {
                if (File.Exists(sCache) && new FileInfo(sCache).Length > 10000)
                    return File.ReadAllText(sCache);
            }
            catch (Exception)
            {
            }
            foreach (string sUrl in new[] { sReadabilityUrl, sReadabilityUrlSpare })
            {
                try
                {
                    ServicePointManager.SecurityProtocol =
                        SecurityProtocolType.Tls12 | SecurityProtocolType.Tls11 | SecurityProtocolType.Tls;
                    var request = (HttpWebRequest)WebRequest.Create(sUrl);
                    request.Timeout = 30000;
                    request.UserAgent = "HomerView";
                    using (var response = (HttpWebResponse)request.GetResponse())
                    using (var reader = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                    {
                        string sSource = reader.ReadToEnd();
                        if (sSource.Length > 10000)
                        {
                            try
                            {
                                Directory.CreateDirectory(Path.GetDirectoryName(sCache));
                                File.WriteAllText(sCache, sSource, new UTF8Encoding(false));
                            }
                            catch (Exception)
                            {
                            }
                            return sSource;
                        }
                    }
                }
                catch (Exception exception)
                {
                    Log("  readability from " + sUrl + " failed: " + exception.Message);
                }
            }
            return "";
        }

        // The fields come back separated by a character no page contains, so
        // one evaluation carries all of them and nothing has to be parsed out
        // of a structure this has to agree with the page about.
        private const string sFieldMark = "\u0001";

        private static string Extract()
        {
            string sSource = ReadabilitySource();
            if (sSource != "")
            {
                Log("  injecting Readability, " + sSource.Length + " characters");
                Evaluate(sSource);
            }

            string sScript =
                "(() => {"
                + "const mark = String.fromCharCode(1);"
                + "if (typeof Readability !== 'undefined') {"
                + "  try {"
                + "    const d = new Readability(document.cloneNode(true)).parse();"
                + "    if (d && d.content && d.length > 200)"
                + "      return [d.title || document.title, d.byline || '', d.siteName || '',"
                + "        String(d.length), 'Readability', d.content].join(mark);"
                + "  } catch (e) { }"
                + "}"
                + "let elBest = null, nBest = 0;"
                + "for (const el of document.querySelectorAll('main,[role=main],article,section,div,td')) {"
                + "  const s = (el.innerText || '').trim();"
                + "  if (s.length < 200) continue;"
                + "  let iLink = 0;"
                + "  for (const a of el.querySelectorAll('a')) iLink += (a.innerText || '').length;"
                + "  const nShare = iLink / s.length;"
                + "  if (nShare > 0.5) continue;"
                + "  let n = s.length * (1 - nShare);"
                + "  if (el.tagName === 'MAIN') n *= 2;"
                + "  if (el.tagName === 'ARTICLE') n *= 1.5;"
                + "  if (n > nBest) { nBest = n; elBest = el; }"
                + "}"
                + "if (!elBest) return '';"
                + "return [document.title, '', location.hostname,"
                + "  String(elBest.innerText.length), 'weighing the page', elBest.innerHTML].join(mark);"
                + "})()";

            string sAnswer = EvaluateText(sScript);
            if (sAnswer.StartsWith("ERROR:"))
                return "{\"error\":" + Quote(sAnswer) + "}";
            if (sAnswer.Trim() == "")
                return "{\"error\":\"No main content found\"}";

            string[] lFields = sAnswer.Split(new[] { sFieldMark }, StringSplitOptions.None);
            if (lFields.Length < 6)
                return "{\"error\":\"Extraction answered unexpectedly\"}";
            string sTitle = lFields[0];
            string sByline = lFields[1];
            string sSite = lFields[2];
            string sLength = lFields[3];
            string sMethod = lFields[4];
            string sContent = lFields[5];
            string sPageUrl = EvaluateText("location.href");
            if (sPageUrl.StartsWith("ERROR:"))
                sPageUrl = "";

            var builder = new StringBuilder();
            builder.Append("<!doctype html>\r\n<html lang=\"en\">\r\n<head>\r\n");
            builder.Append("<meta charset=\"utf-8\">\r\n");
            // "Main Content of" first, so the tab says what it is rather
            // than repeating the original page's title and leaving the
            // reader unsure which of the two tabs they are in.
            // The name alone: the page it came from is implicit.
            builder.Append("<title>Main Content</title>\r\n");
            builder.Append("</head>\r\n<body>\r\n<header>\r\n");
            builder.Append("<h1>" + EscapeHtml(sTitle) + "</h1>\r\n");
            if (sByline != "")
                builder.Append("<p>" + EscapeHtml(sByline) + "</p>\r\n");
            if (sSite != "")
                builder.Append("<p>" + EscapeHtml(sSite) + "</p>\r\n");
            if (sPageUrl != "")
                builder.Append("<p><a href=\"" + EscapeHtml(sPageUrl) + "\">The page this came from</a></p>\r\n");
            builder.Append("<p>Extracted by " + EscapeHtml(sMethod) + ".</p>\r\n");
            builder.Append("</header>\r\n<main>\r\n");
            builder.Append(sContent);
            builder.Append("\r\n</main>\r\n</body>\r\n</html>\r\n");

            // Main.htm in the page's own folder, not a temporary directory. An
            // extracted article is something a reader may well keep, and it
            // belongs beside the other things this page produced.
            string sFolder = PageFolder(sTitle);
            string sDocument = Path.Combine(sFolder, "Main.htm");
            try
            {
                File.WriteAllText(sDocument, builder.ToString(), new UTF8Encoding(true));
            }
            catch (Exception exception)
            {
                return "{\"error\":" + Quote("The document could not be saved: " + exception.Message) + "}";
            }
            Log("  wrote " + sDocument + ", " + new FileInfo(sDocument).Length + " bytes");

            // A tab, opened through the debugger rather than by the page.
            // window.open from a page to a file address is refused by the
            // browser, which is why the page cannot be asked to do this.
            string sOpened = OpenInTab(new Uri(sDocument).AbsoluteUri);

            return "{\"value\":" + Quote(
                "Main content extracted by " + sMethod + ", " + sLength
                + " characters, " + sOpened + "\r\n" + sDocument) + "}";
        }

        // The open tabs, as lines rather than as a protocol answer.
        //
        // The scripts could be handed the raw list and made to pick it apart,
        // but that is the per-character loop again, and this side has a
        // runtime. One line per tab, the title then the address.
        private static string TabList()
        {
            string sList = HttpGet("/json/list");
            var lLines = new List<string>();
            int iCount = 0;
            foreach (Match match in Regex.Matches(sList, "\\{[^{}]*?\"type\"\\s*:\\s*\"page\"[^{}]*?\\}"))
            {
                if (match.Value.Contains("devtools://"))
                    continue;
                Match matchTitle = Regex.Match(match.Value,
                    "\"title\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
                Match matchUrl = Regex.Match(match.Value,
                    "\"url\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
                Match matchId = Regex.Match(match.Value,
                    "\"id\"\\s*:\\s*\"([^\"]+)\"");
                iCount += 1;
                // ONE RECORD PER TAB, fields separated by a tab and records by
                // character 7 -- the same separator dialogPick uses. The
                // scripts turn each into a LINK, so Enter on a title activates
                // that tab, which is what a JAWS user expects of a list.
                // Building a paragraph of text here instead would have thrown
                // the target id away, and the id is the only thing that can
                // activate anything.
                lLines.Add((matchId.Success ? matchId.Groups[1].Value : "")
                    + "\t" + (matchTitle.Success
                        ? Unescape(matchTitle.Groups[1].Value) : "no title")
                    + "\t" + (matchUrl.Success
                        ? Unescape(matchUrl.Groups[1].Value) : ""));
            }
            if (iCount == 0)
                return "{\"error\":\"No tabs\"}";
            // Vertical bar, not BEL: see the note above -- XML carries no
            // control characters and this answer is turned into XML.
            // A NEWLINE, NOT A VERTICAL BAR. TITLES CONTAIN BARS.
            //
            // These records were separated by BEL until XML rejected it, and I
            // replaced it with "|" -- which is fine for Windows file names,
            // where the character is illegal, and WRONG FOR PAGE TITLES, where
            // it is everywhere: "Downloads | Microsoft Edge". The first record
            // then ended in the middle of the first title and every later tab
            // vanished, so a reader heard one tab named "Downloads" and nothing
            // else.
            //
            // A newline cannot appear in a title or a URL, and XML carries it
            // happily -- it is one of the three control characters XML allows.
            return "{\"value\":" + Quote(string.Join("\n", lLines.ToArray())) + "}";
        }

        private static string EscapeHtml(string sText)
        {
            return (sText ?? "").Replace("&", "&amp;").Replace("<", "&lt;")
                .Replace(">", "&gt;").Replace("\"", "&quot;");
        }

        // A new tab, asked of the browser itself rather than of a page.
        private static string OpenInTab(string sUrl)
        {
            try
            {
                string sVersion = HttpGet("/json/version");
                Match match = Regex.Match(sVersion,
                    "\"webSocketDebuggerUrl\"\\s*:\\s*\"([^\"]+)\"");
                if (!match.Success)
                    return "but no tab could be opened.";
                string sMessage =
                    "{\"id\":1,\"method\":\"Target.createTarget\",\"params\":{\"url\":"
                    + Quote(sUrl) + "}}";
                SendAndWait(match.Groups[1].Value, sMessage);
                // EVERY PATH THAT OPENS A TAB BELONGS HERE, not at each caller.
                // A tab opened in a window that stays behind another one is a
                // thing done and not delivered: the reader is told it opened
                // and then has to find it by Alt+Tab. Report, guide, log,
                // converted document, extracted article -- all of them arrive
                // through this one function, so all of them are brought
                // forward by fixing it once.
                //
                // A short wait first: the tab has been asked for but the window
                // may not have finished taking it, and activating before then
                // raises the window with the previous page still in it.
                Thread.Sleep(150);
                ActivateBrowser();
                return "opened in a new tab.";
            }
            catch (Exception exception)
            {
                Log("  the tab could not be opened: " + exception.Message);
                return "but no tab could be opened.";
            }
        }

        /// <summary>
        /// The socket of the tab the reader is actually in.
        ///
        /// THIS USED TO RETURN THE FIRST PAGE IN THE LIST, with a comment
        /// saying that which tab has focus was a question for a later version
        /// and that the common case is one tab. The common case stopped being
        /// one tab as soon as Extract Main Content began opening its own, and
        /// the consequence was not silence but a WRONG ANSWER given
        /// confidently: with three tabs open, Say Metadata described
        /// HomerView's own start page while the reader was on ollama.com, and
        /// nothing in the answer suggested it was about a different page.
        ///
        /// document.hasFocus() is true in exactly one tab of the focused
        /// window, so each candidate is simply asked. With one page target
        /// there is nothing to decide and nothing is asked. If no tab claims
        /// focus -- which happens when Edge is not the foreground window at
        /// all -- the first is used, and the log says that is what happened,
        /// because a fallback nobody can see is how this went unnoticed.
        /// </summary>
        /// <summary>
        /// Closes every page tab but the one that has focus (14 October 2026, for the JAWS port of NVDA's Tab Close
        /// Others, and from an audit by another AI). A tab is closed only when exactly one tab answers that it has
        /// focus: FindActivePageSocket falls back to the first tab when none does, which is a fair guess for reading a
        /// page and a wrong one for closing tabs, since the tab being read could be the one closed. So when no tab, or
        /// more than one, claims focus, nothing is closed and the answer says why. Tabs are closed through the same
        /// DevTools address that lists them, /json/close/(id).
        /// </summary>
        // Consult Copilot (14 October 2026, the JAWS port of NVDA's command, and done as NVDA does it): Edge's own key
        // for Copilot, Control+Shift+Period, pressed after the page's text is on the clipboard, ready to paste. The pause
        // lets the HomerView menu close and focus return to the page first. Pressing an application's own shortcut is
        // not driving its interface by clicks.
        [System.Runtime.InteropServices.DllImport("user32.dll")]
        private static extern void keybd_event(byte iVirtualKey, byte iScanCode, uint iFlags, UIntPtr iExtraInfo);
        private const byte iVirtualControl = 0x11;
        private const byte iVirtualShift = 0x10;
        private const byte iVirtualPeriod = 0xBE;
        private const uint iKeyEventKeyUp = 0x0002;
        private const int iCopilotSettleMs = 350;

        private static string Copilot()
        {
            // The page's title, address and main text, laid out as NVDA lays them out, with the text's own length first.
            string sText = EvaluateText("(() => { const el = document.querySelector('main, [role=main], article') || document.body; "
                + "const s = (el.innerText || '').trim().slice(0, 20000); "
                + "return s.length + '\\t' + document.title + '\\n' + location.href + '\\n\\n' + s; })()");
            if (sText.StartsWith("ERROR:"))
                return "{\"error\":" + Quote("The page's text could not be read: " + sText.Substring(6).Trim()) + "}";
            int iCharacters = 0;
            string sPayload = sText;
            int iTab = sText.IndexOf('\t');
            if (iTab > 0)
            {
                int.TryParse(sText.Substring(0, iTab), out iCharacters);
                sPayload = sText.Substring(iTab + 1);
            }
            if (iCharacters > 0)
            {
                string sClip = ClipboardText(sPayload);
                if (sClip.Contains("\"error\"")) Log("  Copilot: the page's text could not be put on the clipboard: " + sClip);
            }
            System.Threading.Thread.Sleep(iCopilotSettleMs);
            try
            {
                keybd_event(iVirtualControl, 0, 0, UIntPtr.Zero);
                keybd_event(iVirtualShift, 0, 0, UIntPtr.Zero);
                keybd_event(iVirtualPeriod, 0, 0, UIntPtr.Zero);
                keybd_event(iVirtualPeriod, 0, iKeyEventKeyUp, UIntPtr.Zero);
                keybd_event(iVirtualShift, 0, iKeyEventKeyUp, UIntPtr.Zero);
                keybd_event(iVirtualControl, 0, iKeyEventKeyUp, UIntPtr.Zero);
            }
            catch (Exception oError)
            {
                return "{\"error\":" + Quote("Copilot did not open: " + oError.Message) + "}";
            }
            Log("  Copilot: sent Control+Shift+Period; " + iCharacters.ToString() + " characters of the page on the clipboard");
            return "{\"characters\":" + iCharacters.ToString() + "}";
        }

        private static string CloseOtherTabs()
        {
            var lTabs = new List<string[]>();
            string sList = HttpGet("/json/list");
            foreach (Match match in Regex.Matches(sList, "\\{[^{}]*?\"type\"\\s*:\\s*\"page\"[^{}]*?\\}"))
            {
                if (match.Value.Contains("devtools://")) continue;
                Match matchSocket = Regex.Match(match.Value, "\"webSocketDebuggerUrl\"\\s*:\\s*\"([^\"]+)\"");
                Match matchId = Regex.Match(match.Value, "\"id\"\\s*:\\s*\"([^\"]+)\"");
                if (!matchSocket.Success || !matchId.Success) continue;
                lTabs.Add(new string[] { matchId.Groups[1].Value, matchSocket.Groups[1].Value });
            }
            if (lTabs.Count <= 1)
            {
                Log("  close other tabs: " + lTabs.Count.ToString() + " tab open, so nothing to close");
                return "{\"closed\":0}";
            }
            string sKeep = null;
            int iFocused = 0;
            foreach (string[] aTab in lTabs)
            {
                try
                {
                    string sAnswer = SendAndWait(aTab[1],
                        "{\"id\":1,\"method\":\"Runtime.evaluate\",\"params\":{"
                        + "\"expression\":\"document.hasFocus()\",\"returnByValue\":true}}");
                    if (sAnswer != null && sAnswer.Contains("\"value\":true")) { sKeep = aTab[0]; iFocused++; }
                }
                catch (Exception oError) { Log("  close other tabs: a tab could not be asked: " + oError.Message); }
            }
            if (iFocused != 1)
            {
                Log("  close other tabs: " + iFocused.ToString() + " of " + lTabs.Count.ToString() + " tabs claim focus, so none was closed");
                return "{\"error\":\"No one tab is the current one, so no tab was closed. Bring the browser to the front and try again.\"}";
            }
            int iClosed = 0;
            foreach (string[] aTab in lTabs)
            {
                if (aTab[0] == sKeep) continue;
                try { HttpGet("/json/close/" + aTab[0]); iClosed++; }
                catch (Exception oError) { Log("  close other tabs: a tab could not be closed: " + oError.Message); }
            }
            Log("  close other tabs: closed " + iClosed.ToString() + ", kept the tab with focus");
            return "{\"closed\":" + iClosed.ToString() + "}";
        }

        private static string FindActivePageSocket()
        {
            var lSockets = new List<string>();
            string sList = HttpGet("/json/list");
            foreach (Match match in Regex.Matches(sList,
                "\\{[^{}]*?\"type\"\\s*:\\s*\"page\"[^{}]*?\\}"))
            {
                Match matchSocket = Regex.Match(match.Value,
                    "\"webSocketDebuggerUrl\"\\s*:\\s*\"([^\"]+)\"");
                if (!matchSocket.Success)
                    continue;
                if (match.Value.Contains("devtools://"))
                    continue;
                lSockets.Add(matchSocket.Groups[1].Value);
            }
            if (lSockets.Count == 0)
                return null;
            if (lSockets.Count == 1)
                return lSockets[0];

            Log("  " + lSockets.Count.ToString() + " tabs are open, asking which has focus");
            foreach (string sSocket in lSockets)
            {
                try
                {
                    string sAnswer = SendAndWait(sSocket,
                        "{\"id\":1,\"method\":\"Runtime.evaluate\",\"params\":{"
                        + "\"expression\":\"document.hasFocus()\",\"returnByValue\":true}}");
                    if (sAnswer != null && sAnswer.Contains("\"value\":true"))
                    {
                        Log("  using the tab that has focus");
                        return sSocket;
                    }
                }
                catch (Exception oError)
                {
                    Log("  a tab could not be asked: " + oError.Message);
                }
            }
            Log("  NO TAB HAS FOCUS, so the first is used and the answer may be about another page");
            return lSockets[0];
        }

        private static int iCallBudgetSeconds = iCallTimeoutSeconds;

        private static string SendAndWait(string sSocketUrl, string sMessage)
        {
            // A CANCELLATION TOKEN IS NOT ENOUGH ON ITS OWN.
            //
            // The IBM engine ran on a large page and the whole thing stopped:
            // no answer, no timeout message, no exception in the log, and JAWS
            // held for as long as anyone was willing to wait. The token was set
            // to twenty seconds and never fired, because ClientWebSocket's
            // ReceiveAsync on .NET Framework does not reliably observe a token
            // once it is blocked on the socket.
            //
            // So every wait is now bounded TWICE: by the token, and by waiting
            // on the task itself with a deadline. The second one cannot be
            // ignored. A command that cannot finish must still return, because
            // the scripts wait for this process and a process that never exits
            // is a screen reader that never comes back.
            DateTime oDeadline = DateTime.UtcNow.AddSeconds(iCallBudgetSeconds);
            // THE REPLY TO THIS MESSAGE, by its own id (8 October 2026, from an audit
            // by another AI): only id 1 was accepted, so the cookie reader's ids 2 and
            // 3 waited out the whole budget and failed.
            Match oId = Regex.Match(sMessage, "\"id\"\\s*:\\s*(\\d+)");
            string sWantedId = oId.Success ? oId.Groups[1].Value : "1";
            using (var socket = new ClientWebSocket())
            using (var cancellation = new CancellationTokenSource(
                TimeSpan.FromSeconds(iCallBudgetSeconds)))
            {
                socket.ConnectAsync(new Uri(sSocketUrl), cancellation.Token)
                    .GetAwaiter().GetResult();

                byte[] bMessage = Encoding.UTF8.GetBytes(sMessage);
                socket.SendAsync(new ArraySegment<byte>(bMessage),
                    WebSocketMessageType.Text, true, cancellation.Token)
                    .GetAwaiter().GetResult();

                // The browser sends events as well as replies, and they arrive
                // in whatever order it likes. So read until the reply carrying
                // our own id turns up rather than taking the first thing said.
                var lBuffer = new byte[64 * 1024];
                var builder = new StringBuilder();
                while (!cancellation.IsCancellationRequested)
                {
                    builder.Clear();
                    WebSocketReceiveResult result;
                    do
                    {
                        int iLeft = (int) (oDeadline - DateTime.UtcNow).TotalMilliseconds;
                        if (iLeft <= 0)
                            return "{\"error\":\"The browser did not answer in "
                                + iCallBudgetSeconds.ToString() + " seconds.\"}";
                        var oReceive = socket.ReceiveAsync(
                            new ArraySegment<byte>(lBuffer), cancellation.Token);
                        if (!oReceive.Wait(iLeft))
                            return "{\"error\":\"The browser did not answer in "
                                + iCallBudgetSeconds.ToString() + " seconds.\"}";
                        result = oReceive.Result;
                        builder.Append(Encoding.UTF8.GetString(lBuffer, 0, result.Count));
                    }
                    while (!result.EndOfMessage);

                    string sReply = builder.ToString();
                    if (Regex.IsMatch(sReply, "^\\s*\\{\\s*\"id\"\\s*:\\s*" + sWantedId + "\\b"))
                        return sReply;
                    if (DateTime.UtcNow >= oDeadline)
                        break;
                }
                return "{\"error\":\"The browser did not answer in "
                    + iCallBudgetSeconds.ToString() + " seconds.\"}";
            }
        }

        // --- Writing the answer ----------------------------------------------


        // --- JSON in, XML out -----------------------------------------------

        /// <summary>
        /// Turns a JSON answer into XML, so the scripting language can read it
        /// with the XML functions it actually has.
        ///
        /// JSL HAS NO JSON FUNCTIONS AT ALL -- not one in the seventeen hundred
        /// odd names the reference documents. It has a full XML side instead,
        /// because the off screen model is XML: CreateXMLDomDoc, then
        /// LoadAndParseXML, and the document answers XPath. So the reliable
        /// direction is to hand it XML.
        ///
        /// NOTHING HERE PARSES ANYTHING. JsonReaderWriterFactory is .NET's own
        /// JSON reader, presented as an XmlReader, and the mapping it uses is
        /// documented and lossless: every object becomes an element, every
        /// array member becomes an item element, and each carries a type
        /// attribute saying what it was. Writing a JSON parser by hand -- which
        /// is what the three regular expressions in EvaluateText were -- is how
        /// a nested object silently becomes the wrong answer.
        ///
        /// The one thing that must be done by hand is dropping characters XML
        /// forbids. JSON is content to carry a byte below space; XML 1.0 is
        /// not, and a page that contains one would otherwise produce an answer
        /// the script side cannot parse, on that page only, which is the worst
        /// kind of fault to be handed.
        /// </summary>
        private static string JsonToXml(string sJson)
        {
            if (string.IsNullOrEmpty(sJson))
                return null;
            try
            {
                string sClean = Regex.Replace(sJson, "[\u0000-\u0008\u000B\u000C\u000E-\u001F]", "");
                byte[] lBytes = Encoding.UTF8.GetBytes(sClean);
                using (XmlReader oReader = JsonReaderWriterFactory.CreateJsonReader(
                    lBytes, new XmlDictionaryReaderQuotas()))
                {
                    XmlDocument oDocument = new XmlDocument();
                    oDocument.Load(oReader);
                    return oDocument.OuterXml;
                }
            }
            catch (Exception oError)
            {
                Log("  the answer could not be turned into XML: " + oError.Message);
                return null;
            }
        }

        /// <summary>
        /// The value of one XPath expression, or an empty string.
        /// </summary>
        private static string XmlText(string sXml, string sPath)
        {
            try
            {
                XmlDocument oDocument = new XmlDocument();
                oDocument.LoadXml(sXml);
                XmlNode oNode = oDocument.SelectSingleNode(sPath);
                return oNode == null ? "" : oNode.InnerText;
            }
            catch
            {
                return "";
            }
        }

        /// <summary>
        /// Every answer but evaluateText's leaves as XML. If the conversion
        /// fails the original goes out unchanged: an answer in a shape the
        /// caller did not expect is still better than no answer, which reads
        /// as a crash.
        /// </summary>
        private static string XmlAnswer(string sJson)
        {
            string sXml = JsonToXml(sJson);
            return sXml == null ? sJson : sXml;
        }

        private static void WriteResult(string sPath, string sText)
        {
            string sFolder = Path.GetDirectoryName(sPath);
            if (!string.IsNullOrEmpty(sFolder))
                Directory.CreateDirectory(sFolder);
            // UTF-16, BECAUSE THAT IS WHAT THE READING SIDE UNDERSTANDS.
            //
            // This was UTF-8 with a byte order mark, and the scripts open the
            // file with OpenTextFile in its default mode, which knows nothing
            // of either. The mark arrived as three visible characters in front
            // of the answer, so no XML would parse and every non-ASCII
            // character was mojibake besides.
            //
            // OpenTextFile's fourth argument asks for Unicode, the
            // FileSystemObject then reads UTF-16 and swallows the mark itself,
            // and accented text survives. The two sides must be changed
            // together, which is why check 13 exists.
            File.WriteAllText(sPath, sText.Replace("\n", "\r\n"),
                new UnicodeEncoding(false, true));
        }

        private static string Quote(string sText)
        {
            var builder = new StringBuilder("\"");
            foreach (char cCharacter in sText ?? "")
            {
                switch (cCharacter)
                {
                    case '"': builder.Append("\\\""); break;
                    case '\\': builder.Append("\\\\"); break;
                    case '\n': builder.Append("\\n"); break;
                    case '\r': builder.Append("\\r"); break;
                    case '\t': builder.Append("\\t"); break;
                    default:
                        if (cCharacter < 32)
                            builder.Append("\\u").Append(((int)cCharacter).ToString("x4"));
                        else
                            builder.Append(cCharacter);
                        break;
                }
            }
            return builder.Append("\"").ToString();
        }
    }
}
