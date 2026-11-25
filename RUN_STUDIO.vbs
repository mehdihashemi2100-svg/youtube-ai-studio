Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = root & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(pythonw) Then
  shell.CurrentDirectory = root
  shell.Run Chr(34) & pythonw & Chr(34) & " " & Chr(34) & root & "\app.py" & Chr(34), 0, False
Else
  MsgBox "The app is not installed yet. Run INSTALL_WINDOWS.bat once, then launch this shortcut again.", 48, "YouTube AI Studio"
End If
