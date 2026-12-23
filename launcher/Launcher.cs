// Finds the app folder, runs the first setup, then hands over to modular_resume/launch.py.
// Everything else belongs in launch.py, so an app update does not need a new program.
// Compiled as C# 5 by the compiler that comes with Windows. See README.md in this folder.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

class Problem : Exception
{
    public readonly string Todo, Log, Page;
    public string Action;
    public Action<LauncherWindow> OnAction;
    public Problem(string what, string todo, string log = "", string page = "") : base(what)
    {
        Todo = todo; Log = log; Page = page;
    }
}

/// <summary>
/// Windows ends everything in this job with the program, so closing the window leaves no build or
/// installation running behind it.
/// </summary>
static class Family
{
    const uint KillOnClose = 0x2000, SilentBreakaway = 0x1000;
    const int ExtendedLimits = 9;
    static readonly IntPtr job = CreateJobObject(IntPtr.Zero, null);

    [StructLayout(LayoutKind.Sequential)]
    struct Limits
    {
        public long ProcessTime, JobTime;
        public uint Flags;
        public UIntPtr MinimumSet, MaximumSet;
        public uint ActiveProcesses;
        public UIntPtr Affinity;
        public uint Priority, Scheduling;
        public ulong ReadCount, WriteCount, OtherCount, ReadBytes, WriteBytes, OtherBytes;
        public UIntPtr ProcessMemory, JobMemory, PeakProcessMemory, PeakJobMemory;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr CreateJobObject(IntPtr security, string name);
    [DllImport("kernel32.dll")]
    static extern bool SetInformationJobObject(IntPtr job, int kind, ref Limits limits, int size);
    [DllImport("kernel32.dll")]
    static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")]
    static extern IntPtr GetCurrentProcess();

    static void Set(uint flags)
    {
        var limits = new Limits { Flags = flags };
        SetInformationJobObject(job, ExtendedLimits, ref limits, Marshal.SizeOf(limits));
    }

    // The program joins too, so that what it starts belongs to the job from its first moment.
    public static void Gather() { Set(KillOnClose); AssignProcessToJobObject(job, GetCurrentProcess()); }
    public static void Work() { Set(KillOnClose); }
    /// <summary>A browser or text editor opened from the window outlives it.</summary>
    public static void Rest() { Set(KillOnClose | SilentBreakaway); }
    /// <summary>The app is running and stays when this program ends.</summary>
    public static void Release() { Set(0); }
}

/// <summary>Runs on a worker thread. Reports through Status and by throwing Problem.</summary>
class Work
{
    const string UvPage = "https://docs.astral.sh/uv/getting-started/installation/";
    const string FirstTime = "Setting up Modular Resume. This happens once and needs the internet.";
    const int LogLimit = 512 * 1024;
    public Action<string> Status;

    // An override, so tests leave nothing in the user's own folder.
    static readonly string Memory = Environment.GetEnvironmentVariable("MODULAR_RESUME_LAUNCHER_DIR")
        ?? Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "modular-resume-launcher");
    static readonly string FolderNote = Path.Combine(Memory, "folder.txt");
    static readonly string LogFile = Path.Combine(Memory, "setup.log");

    public static bool IsAppFolder(string folder)
    {
        return File.Exists(Path.Combine(folder, @"backend\modular_resume\launch.py")) && File.Exists(Path.Combine(folder, "uv.lock"));
    }

    public static void Remember(string folder)
    {
        Directory.CreateDirectory(Memory);
        File.WriteAllText(FolderNote, folder, Encoding.UTF8);
    }

    static string FindFolder()
    {
        string own = Path.GetDirectoryName(Application.ExecutablePath);
        if (IsAppFolder(own)) { Remember(own); return own; }
        string known = File.Exists(FolderNote) ? File.ReadAllText(FolderNote, Encoding.UTF8).Trim() : "";
        if (known != "" && IsAppFolder(known)) return known;
        throw new Problem("Modular Resume could not find its folder.",
            "Choose the folder you downloaded. It contains a file named uv.lock.")
        { Action = "Choose the folder", OnAction = window => window.ChooseFolder() };
    }

    public void Start()
    {
        string folder = FindFolder();
        File.Delete(LogFile);
        bool ready = HasPython(folder);
        if (!ready && !Setup(folder, false, FirstTime)) throw CouldNotSetUp();
        string[] answer = Launch(folder, ready ? "" : " --after-setup");
        if (answer[0] == "setup" || answer[0] == "repair")
        {
            // When the update fails, for example offline, the packages from before may still do.
            bool updated = Setup(folder, answer[0] == "repair", answer[1]);
            answer = Launch(folder, updated ? " --after-setup" : " --setup-failed");
            if (!updated && answer[0] != "done") throw CouldNotSetUp();
        }
        if (answer[0] == "error" && answer.Length >= 3)
            throw new Problem(answer[1], answer[2], answer.ElementAtOrDefault(3), answer.ElementAtOrDefault(4));
        if (answer[0] != "done")
            throw new Problem("Modular Resume did not start.", "Try again. If it keeps happening, open the log.", LogFile);
    }

    static Problem CouldNotSetUp()
    {
        return new Problem("Modular Resume could not be set up.",
            "Check your internet connection and free disk space, then try again. If it keeps happening, open the log.", LogFile);
    }

    // The environment points at a Python elsewhere on the disk, which may have been removed.
    static bool HasPython(string folder)
    {
        string settings = Path.Combine(folder, @".venv\pyvenv.cfg");
        if (!File.Exists(settings) || !File.Exists(Path.Combine(folder, @".venv\Scripts\pythonw.exe"))) return false;
        string home = File.ReadAllLines(settings).Where(l => l.StartsWith("home")).Select(l => l.Substring(l.IndexOf('=') + 1).Trim()).FirstOrDefault();
        return home != null && File.Exists(Path.Combine(home, "python.exe"));
    }

    bool Setup(string folder, bool repair, string text)
    {
        Status(text);
        string uv = FindTool("uv.exe", @"%USERPROFILE%\.local\bin", @"%LOCALAPPDATA%\Microsoft\WinGet\Links", @"%USERPROFILE%\.cargo\bin");
        if (uv == null) throw MissingUv();
        // uv keeps an environment whose Python has gone, so that one is made again.
        if (!HasPython(folder) && File.Exists(Path.Combine(folder, @".venv\pyvenv.cfg")) && Run(Tool(uv, "venv --clear .venv", folder)) != 0) return false;
        // --inexact leaves extra packages, such as a developer's tools, alone.
        ProcessStartInfo info = Tool(uv, "sync --frozen --inexact --no-dev" + (repair ? " --reinstall" : ""), folder);
        info.EnvironmentVariables["UV_PROJECT_ENVIRONMENT"] = Path.Combine(folder, ".venv");
        return Run(info) == 0;
    }

    static Problem MissingUv()
    {
        string winget = FindTool("winget.exe", @"%LOCALAPPDATA%\Microsoft\WindowsApps");
        var problem = new Problem("Modular Resume needs uv, a free tool that sets up Python for it.",
            winget == null ? "Install it from its page, then try again." : "Install it now, or from its page and then try again.", "", UvPage);
        if (winget != null)
        {
            problem.Action = "Install uv";
            problem.OnAction = window => window.Begin(work => work.InstallUv(winget));
        }
        return problem;
    }

    void InstallUv(string winget)
    {
        Status("Installing uv");
        const string arguments = "install --id astral-sh.uv --exact --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity";
        if (Run(Tool(winget, arguments, Memory)) != 0)
            throw new Problem("uv could not be installed.", "Install it from its page, then try again.", LogFile, UvPage);
        Start();
    }

    static string FindTool(string name, params string[] usual)
    {
        string path = Environment.GetEnvironmentVariable("PATH") ?? "";
        return path.Split(';').Concat(usual.Select(Environment.ExpandEnvironmentVariables))
            .Where(d => d.Trim() != "" && d.IndexOfAny(Path.GetInvalidPathChars()) < 0)
            .Select(d => Path.Combine(d.Trim(), name)).FirstOrDefault(File.Exists);
    }

    // Arguments are always constants. Anything that varies travels as a folder or an environment variable.
    static ProcessStartInfo Tool(string file, string arguments, string folder)
    {
        var info = new ProcessStartInfo(file, arguments)
        {
            WorkingDirectory = folder, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
        };
        // Settings from another Python would point ours at the wrong files.
        foreach (string name in new[] { "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV" }) info.EnvironmentVariables.Remove(name);
        return info;
    }

    int Run(ProcessStartInfo info)
    {
        using (Process process = Begin(info))
        {
            process.OutputDataReceived += (s, e) => Note(e.Data);
            process.BeginOutputReadLine();
            process.WaitForExit();
            return process.ExitCode;
        }
    }

    string[] Launch(string folder, string option)
    {
        string python = Path.Combine(folder, @".venv\Scripts\pythonw.exe");
        ProcessStartInfo info = Tool(python, "-m modular_resume.launch" + option, Path.Combine(folder, "backend"));
        string uv = FindTool("uv.exe", @"%USERPROFILE%\.local\bin", @"%LOCALAPPDATA%\Microsoft\WinGet\Links", @"%USERPROFILE%\.cargo\bin");
        if (uv != null) info.EnvironmentVariables["PATH"] = Path.GetDirectoryName(uv) + ";" + info.EnvironmentVariables["PATH"];
        using (Process process = Begin(info))
        {
            string line;
            while ((line = process.StandardOutput.ReadLine()) != null)
            {
                Note(line);
                string[] parts = line.Split('\t');
                if (parts[0] == "status" && parts.Length > 1) Status(parts[1]);
                else if (new[] { "setup", "repair", "error", "done" }.Contains(parts[0]))
                {
                    // It must be gone before uv may replace the files it runs from.
                    process.WaitForExit(10000);
                    return parts;
                }
            }
        }
        return new[] { "" };
    }

    Process Begin(ProcessStartInfo info)
    {
        Process process = Process.Start(info);
        process.ErrorDataReceived += (s, e) => Note(e.Data);
        process.BeginErrorReadLine();
        return process;
    }

    void Note(string line)
    {
        if (line == null) return;
        try
        {
            lock (this)
            {
                Directory.CreateDirectory(Memory);
                if (!File.Exists(LogFile) || new FileInfo(LogFile).Length < LogLimit) File.AppendAllText(LogFile, line + Environment.NewLine);
            }
        }
        catch (IOException) { }
    }
}

class LauncherWindow : Form
{
    readonly Label text = new Label { AutoSize = true, MaximumSize = new Size(420, 0), Margin = new Padding(0, 0, 0, 8) };
    readonly Label todo = new Label { AutoSize = true, MaximumSize = new Size(420, 0), Margin = new Padding(0, 0, 0, 8), Visible = false };
    readonly ProgressBar progress = new ProgressBar { Style = ProgressBarStyle.Marquee, Width = 420, Height = 14, Margin = new Padding(0, 8, 0, 8) };
    readonly FlowLayoutPanel buttons = new FlowLayoutPanel { AutoSize = true, Margin = new Padding(0, 8, 0, 0), Visible = false };
    readonly System.Windows.Forms.Timer patience = new System.Windows.Forms.Timer { Interval = 700 };
    Work work;

    public LauncherWindow()
    {
        Text = "Modular Resume";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        Font = SystemFonts.MessageBoxFont;
        text.Font = new Font(Font.FontFamily, Font.Size + 2);
        BackColor = SystemColors.Window;
        ForeColor = SystemColors.WindowText;
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        var stack = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true, Padding = new Padding(20) };
        stack.Controls.AddRange(new Control[] { text, todo, progress, buttons });
        Controls.Add(stack);
        text.Text = "Starting Modular Resume";
        // Most starts are quick, and a window that flashes by only distracts.
        patience.Tick += (s, e) => { patience.Stop(); Show(); };
        FormClosed += (s, e) => Application.ExitThread();
        CreateHandle();
        Begin(w => w.Start());
    }

    public void Begin(Action<Work> job)
    {
        text.Text = "Starting Modular Resume";
        todo.Visible = buttons.Visible = false;
        progress.Visible = true;
        patience.Start();
        Family.Work();
        work = new Work { Status = line => Ui(() => text.Text = line) };
        new Thread(() => InTurn(job)) { IsBackground = true }.Start();
    }

    // Two quick starts take turns, so they never set up the same folder at once.
    void InTurn(Action<Work> job)
    {
        Problem problem = null;
        using (var turn = new Mutex(false, @"Local\ModularResumeLauncher"))
        {
            try { turn.WaitOne(); }
            catch (AbandonedMutexException) { } // The other one was ended. It is our turn all the same.
            try { job(work); Family.Release(); }
            catch (Problem found) { problem = found; }
            catch (Exception error)
            {
                problem = new Problem("Modular Resume did not start.", "Try again. Windows said: " + error.Message);
            }
            finally { turn.ReleaseMutex(); }
        }
        if (problem == null) Ui(Close);
        else Ui(() => Explain(problem));
    }

    void Explain(Problem problem)
    {
        patience.Stop();
        Family.Rest();
        text.Text = problem.Message;
        todo.Text = problem.Todo;
        buttons.Controls.Clear();
        if (problem.Action != null) AddButton(problem.Action, () => problem.OnAction(this));
        AddButton("Try again", () => Begin(w => w.Start()));
        if ((problem.Page ?? "").StartsWith("https://")) AddButton("Open its page", () => Open(problem.Page));
        if ((problem.Log ?? "").EndsWith(".log") && File.Exists(problem.Log)) AddButton("Open the log", () => Open(problem.Log));
        progress.Visible = false;
        todo.Visible = buttons.Visible = true;
        Show();
        Activate();
        buttons.Controls[0].Focus();
    }

    void AddButton(string name, Action act)
    {
        var button = new Button { Text = name, AutoSize = true, Padding = new Padding(8, 4, 8, 4), Margin = new Padding(0, 0, 8, 0), UseVisualStyleBackColor = true };
        button.Click += (s, e) => act();
        buttons.Controls.Add(button);
    }

    static void Open(string target)
    {
        try { Process.Start(new ProcessStartInfo(target) { UseShellExecute = true }); }
        catch (System.ComponentModel.Win32Exception) { MessageBox.Show("Windows could not open " + target, "Modular Resume"); }
    }

    public void ChooseFolder()
    {
        using (var dialog = new FolderBrowserDialog { Description = "Choose the Modular Resume folder", ShowNewFolderButton = false })
        {
            if (dialog.ShowDialog(this) != DialogResult.OK) return;
            if (!Work.IsAppFolder(dialog.SelectedPath))
            {
                todo.Text = "That folder is not Modular Resume. Choose the one that contains a file named uv.lock.";
                return;
            }
            Work.Remember(dialog.SelectedPath);
        }
        Begin(w => w.Start());
    }

    void Ui(Action act)
    {
        try { BeginInvoke(act); }
        catch (InvalidOperationException) { } // The window has closed.
    }

    [STAThread]
    static void Main()
    {
        Family.Gather();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        new LauncherWindow();
        Application.Run();
    }
}
