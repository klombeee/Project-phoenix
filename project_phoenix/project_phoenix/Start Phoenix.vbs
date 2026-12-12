Set sh = CreateObject("WScript.Shell")
folder = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = folder
On Error Resume Next
sh.Run "pyw """ & folder & "\phoenix_launcher.pyw""", 0, False
If Err.Number <> 0 Then
  Err.Clear
  sh.Run "pythonw """ & folder & "\phoenix_launcher.pyw""", 0, False
End If
