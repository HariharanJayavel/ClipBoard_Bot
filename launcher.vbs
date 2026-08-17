' launcher.vbs - Silent Release Launcher for Clipboard Bot
' This script performs pre-flight checks and launches the bot completely invisibly.

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
Set app = CreateObject("Shell.Application")

currentDir = fso.GetParentFolderName(WScript.ScriptFullName)

' ==========================================
' 1. Check Python installation silently
' ==========================================
tempFile = fso.GetSpecialFolder(2) & "\bot_python_path.txt"
shell.Run "cmd /c where python > """ & tempFile & """", 0, True

pythonExe = ""
If fso.FileExists(tempFile) Then
    If fso.GetFile(tempFile).Size > 0 Then
        Set f = fso.OpenTextFile(tempFile, 1)
        pythonExe = Trim(f.ReadLine())
        f.Close
    End If
    fso.DeleteFile tempFile
End If

If pythonExe = "" Then
    MsgBox "Python is not installed or not added to your system PATH." & vbCrLf & vbCrLf & "Please install Python from python.org to use Clipboard Bot.", 16, "Clipboard Bot - Initialization Error"
    WScript.Quit
End If

pythonwExe = Replace(pythonExe, "python.exe", "pythonw.exe")
If Not fso.FileExists(pythonwExe) Then
    MsgBox "pythonw.exe was not found." & vbCrLf & vbCrLf & "Clipboard Bot requires pythonw.exe for silent background execution.", 16, "Clipboard Bot - Initialization Error"
    WScript.Quit
End If

' ==========================================
' 2. Check bot.py exists
' ==========================================
If Not fso.FileExists(currentDir & "\bot.py") Then
    MsgBox "bot.py was not found." & vbCrLf & vbCrLf & "Ensure you are launching from the correct project directory.", 16, "Clipboard Bot - Initialization Error"
    WScript.Quit
End If

' ==========================================
' 3. Check Configuration File (.env)
' ==========================================
envPath = currentDir & "\.env"
If Not fso.FileExists(envPath) Then
    MsgBox "The .env configuration file is missing." & vbCrLf & vbCrLf & "Please copy .env.example to .env and configure your API key.", 48, "Clipboard Bot - Configuration Missing"
    WScript.Quit
End If

' ==========================================
' 4. Verify API Key in .env
' ==========================================
apiKeyFound = False
Set f = fso.OpenTextFile(envPath, 1)
Do Until f.AtEndOfStream
    line = Trim(f.ReadLine())
    If InStr(line, "OPENROUTER_API_KEY=") = 1 Then
        val = Trim(Mid(line, 20))
        If val <> "" And val <> "your_api_key_here" Then 
            apiKeyFound = True
        End If
    End If
Loop
f.Close

If Not apiKeyFound Then
    MsgBox "OPENROUTER_API_KEY is missing or invalid in your .env file." & vbCrLf & vbCrLf & "Please open the .env file and add a valid OpenRouter API key.", 48, "Clipboard Bot - Missing API Key"
    WScript.Quit
End If

' ==========================================
' 5. Administrator Privileges Check
' ==========================================
Function IsElevated()
    On Error Resume Next
    Err.Clear
    ' Attempt to read a registry key that requires Admin rights
    shell.RegRead "HKEY_USERS\S-1-5-19\Environment\TEMP"
    If Err.Number = 0 Then
        IsElevated = True
    Else
        IsElevated = False
    End If
    On Error GoTo 0
End Function

' ==========================================
' 6. Launch Application Silently
' ==========================================
If Not IsElevated() Then
    ' Request UAC and run pythonw silently
    app.ShellExecute pythonwExe, "bot.py", currentDir, "runas", 0
Else
    ' Already elevated, run silently
    shell.Run Chr(34) & pythonwExe & Chr(34) & " bot.py", 0, False
End If
