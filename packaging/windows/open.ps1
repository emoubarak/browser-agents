# The Browsie icon on Windows (Browsie-Setup.exe puts it next to install.ps1). The first time, it sets Browsie up in a window that
# shows where it is. Then it opens the app, already signed in, starting WSL if needed. ASCII only, as install.ps1.
param([switch]$Update)   # the Update Browsie icon: the same window, install.ps1 updates what is there
$ErrorActionPreference = 'Continue'
$env:WSL_UTF8 = '1'
$powershell = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"

function Start-Setup {
    $env:BROWSIE_ICON = '1'
    $script = (Join-Path $PSScriptRoot 'install.ps1') -replace "['\u2018-\u201B]", '$0$0'   # PowerShell reads curly quotes as quotes
    Start-Process $powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', "`"`$Host.UI.RawUI.WindowTitle = 'Browsie'; & '$script'; Read-Host 'Press Enter to close this window'`""
}

$file = "$env:LOCALAPPDATA\Browsie\where.txt"
$where = @(if (Test-Path $file) { Get-Content $file -Encoding UTF8 })
if ($Update -or $where.Count -lt 3) { Start-Setup; return }
$distro, $user, $dir = $where

$p = Start-Process wsl.exe -ArgumentList "-d $distro -u $user --cd ~ --exec sh -c `"$dir/bin/admin open`"" -WindowStyle Hidden -PassThru
$null = $p.Handle   # without it Windows PowerShell forgets the exit code

# WSL stops a distribution once nothing of Windows' holds it: the same line as in install.ps1, which starts it with Windows
$keep = "-d $distro --exec /bin/sleep infinity"
if (-not (Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like "*$keep*" })) {
    Start-Process "$env:SystemRoot\System32\conhost.exe" -ArgumentList "--headless wsl.exe $keep" -WindowStyle Hidden
}

# after a restart of Windows it takes a while: say so rather than leave a click without an answer
if (-not $p.WaitForExit(2500)) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $form = New-Object System.Windows.Forms.Form -Property @{ Text = 'Browsie'; ClientSize = '300,84'; StartPosition = 'CenterScreen'
        FormBorderStyle = 'FixedDialog'; MaximizeBox = $false; MinimizeBox = $false; BackColor = 'White'; Font = 'Segoe UI,10' }
    $ico = Join-Path $PSScriptRoot 'browsie.ico'; if (Test-Path $ico) { $form.Icon = New-Object System.Drawing.Icon $ico }
    $form.Controls.Add((New-Object System.Windows.Forms.Label -Property @{ Text = 'Browsie is starting...'; Location = '20,16'; AutoSize = $true }))
    $form.Controls.Add((New-Object System.Windows.Forms.ProgressBar -Property @{ Style = 'Marquee'; Location = '20,48'; Size = '260,12' }))
    $timer = New-Object System.Windows.Forms.Timer -Property @{ Interval = 300 }
    $timer.Add_Tick({ if ($p.HasExited) { $form.Close() } })
    $timer.Start()
    $null = $form.ShowDialog()
    if (-not $p.HasExited) { return }   # closed by hand: the app still opens when it is ready
}
if ($p.ExitCode -ne 0) { Start-Setup }   # not finished, or something is wrong: in a window, where it can be read
