' MarkItDown Studio — 콘솔 창 없이 실행
Option Explicit
Dim fso, shell, here, py, cmd

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
here = fso.GetParentFolderName(WScript.ScriptFullName)

py = shell.ExpandEnvironmentStrings("%MDSTUDIO_PYTHON%")
If py = "%MDSTUDIO_PYTHON%" Or py = "" Then py = ""

If py = "" Then
    ' Prefer pythonw.exe from the same install that provides python.exe
    Dim exec_, exePath, wPath
    Set exec_ = shell.Exec("where python")
    If exec_.StdOut.AtEndOfStream Then
        MsgBox "python not found in PATH." & vbCrLf & _
               "Install Python 3.10+ and run: pip install markitdown[all]", 16, "MarkItDown Studio"
        WScript.Quit 1
    End If
    exePath = Trim(exec_.StdOut.ReadLine())
    wPath = fso.BuildPath(fso.GetParentFolderName(exePath), "pythonw.exe")
    If fso.FileExists(wPath) Then
        py = wPath
    Else
        py = exePath
    End If
End If

cmd = """" & py & """ """ & fso.BuildPath(here, "main.py") & """"
shell.CurrentDirectory = here
shell.Run cmd, 0, False
