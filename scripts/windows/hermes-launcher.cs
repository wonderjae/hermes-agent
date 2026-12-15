// Optional PATH shim. It does not bundle Python. It finds a checkout and runs
// python -m hermes_cli.main. The installer still publishes the distlib launcher.
using System;
using System.Diagnostics;
using System.IO;

class HermesLauncher
{
    static int Main(string[] args)
    {
        string exeDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
        string repo = FindRepo(exeDir);
        if (repo == null)
        {
            Console.Error.WriteLine("hermes: could not find hermes_cli\\main.py beside this exe or under %LOCALAPPDATA%\\hermes\\hermes-agent.");
            Console.Error.WriteLine("Run scripts\\install.ps1, or copy this exe next to a source checkout.");
            return 1;
        }
        string python = FindPython(repo);
        if (python == null)
        {
            Console.Error.WriteLine("hermes: Python 3.11+ was not found.");
            Console.Error.WriteLine("Set HERMES_PYTHON to python.exe, or run scripts\\install.ps1.");
            return 1;
        }
        var start = new ProcessStartInfo();
        start.FileName = python;
        start.Arguments = "-m hermes_cli.main " + QuoteAll(args);
        start.UseShellExecute = false;
        start.WorkingDirectory = Directory.GetCurrentDirectory();
        string existing = Environment.GetEnvironmentVariable("PYTHONPATH");
        start.EnvironmentVariables["PYTHONPATH"] = string.IsNullOrEmpty(existing) ? repo : repo + Path.PathSeparator + existing;
        Process child = Process.Start(start);
        child.WaitForExit();
        return child.ExitCode;
    }

    static string FindRepo(string start)
    {
        string dir = start;
        for (int i = 0; i < 8 && !string.IsNullOrEmpty(dir); i++)
        {
            if (File.Exists(Path.Combine(dir, "hermes_cli", "main.py"))) return dir;
            DirectoryInfo parent = Directory.GetParent(dir);
            dir = parent == null ? null : parent.FullName;
        }
        string local = Environment.GetEnvironmentVariable("LOCALAPPDATA");
        if (!string.IsNullOrEmpty(local))
        {
            string installed = Path.Combine(local, "hermes", "hermes-agent");
            if (File.Exists(Path.Combine(installed, "hermes_cli", "main.py"))) return installed;
        }
        return null;
    }

    static string FindPython(string repo)
    {
        string pinned = Environment.GetEnvironmentVariable("HERMES_PYTHON");
        if (IsFile(pinned)) return pinned;
        string venv = Path.Combine(repo, ".venv", "Scripts", "python.exe");
        if (IsFile(venv)) return venv;
        string legacy = Path.Combine(repo, "venv", "Scripts", "python.exe");
        if (IsFile(legacy)) return legacy;
        string fromPy = Probe("py", "-3 -c \"import sys; print(sys.executable)\"");
        if (IsFile(fromPy)) return fromPy.Trim();
        string fromPython = Probe("python", "-c \"import sys; print(sys.executable)\"");
        if (IsFile(fromPython)) return fromPython.Trim();
        return null;
    }

    static bool IsFile(string path)
    {
        return !string.IsNullOrEmpty(path) && File.Exists(path.Trim());
    }

    static string Probe(string file, string arguments)
    {
        try
        {
            var start = new ProcessStartInfo();
            start.FileName = file;
            start.Arguments = arguments;
            start.UseShellExecute = false;
            start.RedirectStandardOutput = true;
            start.RedirectStandardError = true;
            start.CreateNoWindow = true;
            Process child = Process.Start(start);
            string output = child.StandardOutput.ReadToEnd();
            child.WaitForExit();
            if (child.ExitCode != 0) return null;
            return output;
        }
        catch (Exception)
        {
            return null;
        }
    }

    static string QuoteAll(string[] args)
    {
        if (args == null || args.Length == 0) return "";
        string[] quoted = new string[args.Length];
        for (int i = 0; i < args.Length; i++) quoted[i] = Quote(args[i] ?? "");
        return string.Join(" ", quoted);
    }

    static string Quote(string value)
    {
        if (value.IndexOfAny(new char[] { ' ', '\t', '"' }) < 0) return value;
        return "\"" + value.Replace("\"", "\\\"") + "\"";
    }
}
