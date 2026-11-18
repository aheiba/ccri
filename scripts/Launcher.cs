// Build: Framework64\v4.0.30319\csc.exe /target:winexe /reference:System.Windows.Forms.dll /out:Start_CCRI.exe scripts\Launcher.cs
// A small local launcher: no installer, network calls, registry edits or terminal.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

internal static class Launcher
{
    [STAThread]
    private static void Main()
    {
        try
        {
            string root = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            string setting = Path.Combine(root, "python-runtime.txt");
            string python = File.Exists(setting) ? File.ReadAllText(setting).Trim().Trim('"') : "";
            if (python.Length == 0)
                python = Path.Combine(root, ".venv", "Scripts", "pythonw.exe");
            if (String.Equals(Path.GetFileName(python), "python.exe", StringComparison.OrdinalIgnoreCase))
            {
                string hiddenPython = Path.Combine(Path.GetDirectoryName(python), "pythonw.exe");
                if (File.Exists(hiddenPython)) python = hiddenPython;
            }
            if (!File.Exists(python))
                throw new Exception("The Python runtime in python-runtime.txt was not found.\n\nEnter the full path to a working Python 3.11-3.13 executable with the project dependencies installed.");
            string script = Path.Combine(root, "scripts", "gui.py");
            if (!File.Exists(script))
                throw new Exception("scripts\\gui.py is missing. Extract the complete CCRI project before opening it.");
            ProcessStartInfo start = new ProcessStartInfo();
            start.FileName = python;
            start.Arguments = "\"" + script + "\" --root \"" + root + "\"";
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WindowStyle = ProcessWindowStyle.Hidden;
            Process.Start(start);
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message + "\n\nOpen START_HERE.html for the guide.", "CCRI Lab", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }
}
