# Puts AETHER on the desktop and in the Start menu:  .\app\window\shortcuts.ps1
$home_ = Split-Path (Split-Path $PSScriptRoot)
$program = Join-Path $home_ 'AETHER.exe'
if (-not (Test-Path $program)) { throw 'AETHER.exe: python app/window/build.py' }
$shell = New-Object -ComObject WScript.Shell
foreach ($place in 'Desktop', 'Programs') {
    $file = Join-Path ([Environment]::GetFolderPath($place)) 'AETHER.lnk'
    $link = $shell.CreateShortcut($file)
    $link.TargetPath = $program
    $link.WorkingDirectory = $home_
    $link.Description = 'AETHER'
    $link.Save()
    $file
}
