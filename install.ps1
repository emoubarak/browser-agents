# Browsie on Windows, from nothing to an open app (PowerShell, as your normal user):
#   irm https://raw.githubusercontent.com/mahdidaemon/browsie/main/install.ps1 | iex
# Browsie runs in WSL 2, the Linux that comes with Windows. This script turns WSL on if needed (it asks first), then runs
# install.sh inside it. Safe to run again: it then updates.
# BROWSIE_DISTRO: the WSL distribution to use (installed when missing; default: yours, else Ubuntu-24.04). BROWSIE_YES=1: answer yes to the questions. BROWSIE_REPO, BROWSIE_BRANCH and BROWSIE_DIR: as in
# install.sh. BROWSIE_INSTALL_SH: another address for install.sh.
# Browsie-Setup.exe (packaging/windows) runs this same script in a window: BROWSIE_ICON=1, it then goes on by itself after a restart.
# ASCII only: Windows PowerShell 5.1 reads a file without a BOM in the machine's old code page.

function Install-Browsie {
    $ErrorActionPreference = 'Continue'   # wsl.exe writes notes on stderr: they are not failures, the exit codes are read
    $env:WSL_UTF8 = '1'                   # without it wsl.exe answers in UTF-16
    $sh = if ($env:BROWSIE_INSTALL_SH) { $env:BROWSIE_INSTALL_SH } else { 'https://raw.githubusercontent.com/mahdidaemon/browsie/main/install.sh' }
    $icon = $env:BROWSIE_ICON -eq '1'
    $again = if ($icon) { 'then open Browsie again.' } else { 'then run this command again.' }

    function Confirm-Step([string]$question) {
        if ($env:BROWSIE_YES -eq '1') { return $true }
        return ((Read-Host "$question [Y/n]") -match '^\s*(y|yes)?\s*$')
    }
    function Request-Restart([string]$why) {
        if (-not $icon) { Write-Host "`n$why, $again"; return }
        Write-Host "`n$why. Browsie then goes on by itself when you sign in."
        # run once, at the next sign-in; Windows removes the line before it runs it
        $line = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSScriptRoot\open.ps1`""
        $once = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce'
        if (-not (Test-Path $once)) { $null = New-Item $once }   # a new Windows account does not have it yet
        $null = New-ItemProperty -Force -Path $once -Name Browsie -Value $line
        if ((Read-Host 'Restart now? Save your work first. [y/N]') -match '^\s*(y|yes)\s*$') { & shutdown.exe /r /t 5 }
    }
    # one command in $distro, as its default user or another one; the output comes back as clean lines
    function Invoke-Linux([string]$command, [string]$user) {
        $who = if ($user) { @('-u', $user) } else { @() }
        # through stdin, and no double quote in the argument: Windows PowerShell drops them. The empty first line takes the
        # byte order mark that a PowerShell set to UTF-8 sends.
        $out = "`n$command" | & wsl.exe -d $distro @who --cd / --exec sh -c "tr -d '\015' | sh" 2>$null
        return ($out | ForEach-Object { "$_".Trim([char]0, [char]0xFEFF, ' ') } | Where-Object { $_ })
    }
    # wsl.exe prints its errors on the output too: only the word itself counts
    function Test-Linux([string]$test, [string]$user) {
        return (@(Invoke-Linux "$test && echo browsie-ok" $user) -contains 'browsie-ok')
    }
    function Get-Distros([string]$how) {
        return @(& wsl.exe --list $how 2>$null | ForEach-Object { "$_".Trim([char]0, [char]0xFEFF, ' ') } | Where-Object { $_ })
    }

    # --- this computer ---
    $build = [Environment]::OSVersion.Version.Build
    if ($build -lt 19041) { Write-Host "Browsie needs Windows 10 version 2004 or later, or Windows 11 (this is build $build)."; return }
    if ($env:PROCESSOR_ARCHITEW6432 -eq 'AMD64') { Write-Host 'This is the 32-bit PowerShell. Open the one named "Windows PowerShell", without (x86).'; return }
    if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { Write-Host 'Browsie needs a 64-bit Intel or AMD computer for now.'; return }

    # --- WSL 2 ---
    # looked up, not asked: where WSL is missing, Windows' own wsl.exe waits a minute for a key before it answers anything
    $wsl = Join-Path $env:ProgramFiles 'WSL\wsl.exe'
    $agreed = $icon   # the installer has just said what it sets up
    if (-not (Test-Path $wsl)) {
        Write-Host 'Browsie runs in WSL, the Linux that comes with Windows. It needs to be set up on this computer, with Ubuntu.'
        if (-not $agreed -and -not (Confirm-Step 'Set it up now? Windows asks for your permission, and may need a restart.')) { Write-Host 'Nothing was changed.'; return }
        $agreed = $true
        try { Start-Process wsl.exe -ArgumentList '--install', '--no-distribution' -Verb RunAs -Wait }
        catch { Write-Host 'Windows did not get your permission. Nothing was changed.'; return }
        if (-not (Test-Path $wsl)) { Request-Restart 'Restart Windows to finish setting up WSL'; return }
    }

    # --- the distribution: the one asked for, else the default one when it can run Browsie, else Ubuntu ---
    $distro = $env:BROWSIE_DISTRO
    if (-not $distro) {
        $line = Get-Distros '--verbose' | Where-Object { $_ -match '^\*' } | Select-Object -First 1   # "* Ubuntu  Running  2"
        if ($line -match '^\*\s+(\S+)\s+.*\s2$' -and $Matches[1] -notlike 'docker-desktop*') { $distro = $Matches[1] }
        else { $distro = 'Ubuntu-24.04' }
    }
    $new = -not ((Get-Distros '--quiet') -contains $distro)
    if ($new) {
        if (-not $agreed -and -not (Confirm-Step "Browsie needs $distro in WSL. Install it now?")) { Write-Host 'Nothing was changed.'; return }
        & wsl.exe --install -d $distro --no-launch
    }
    if (-not (Test-Linux 'true' 'root')) {
        if ($new) {
            Request-Restart 'One more step: restart Windows'
            Write-Host 'Still the same after a restart? Turn on virtualization in the BIOS of this computer: https://aka.ms/enablevirtualization'
        } else { Write-Host "The Linux distribution '$distro' does not start. See: wsl -d $distro" }
        return
    }

    # --- background services ---
    if (-not (Test-Linux 'test -d /run/systemd/system' 'root')) {
        Write-Host "Browsie needs background services (systemd) in $distro, and $distro restarts once to turn them on."
        if (-not $new -and -not (Confirm-Step "Restart $distro now? What runs in it stops.")) { Write-Host 'Browsie was not installed.'; return }
        $null = Invoke-Linux @'
if grep -q '^ *systemd *=' /etc/wsl.conf 2>/dev/null; then sed -i 's/^ *systemd *=.*/systemd=true/' /etc/wsl.conf
elif grep -q '^\[boot\]' /etc/wsl.conf 2>/dev/null; then sed -i '/^\[boot\]/a systemd=true' /etc/wsl.conf
else printf '\n[boot]\nsystemd=true\n' >> /etc/wsl.conf; fi
'@ 'root'
        & wsl.exe --terminate $distro *> $null
        if (-not (Test-Linux 'test -d /run/systemd/system' 'root')) {
            Write-Host "Background services do not start in $distro. Update WSL (wsl --update), $again"; return
        }
    }

    # --- the account: yours, never root ---
    $user = @(Invoke-Linux 'id -un') | Select-Object -Last 1
    if ($user -eq 'root') {
        $user = @(Invoke-Linux 'getent passwd 1000 | cut -d: -f1') | Select-Object -Last 1
        if (-not $user) {
            # a new Ubuntu has only root: an account with the Windows name, no password (Windows opens it, `wsl -u root` administers it)
            $user = ($env:USERNAME.ToLower() -replace '[^a-z0-9]', '')
            if ($user -notmatch '^[a-z]') { $user = "u$user" }
            if (-not $new -and -not (Confirm-Step "$distro has only the root account. Create the account '$user' for Browsie?")) { Write-Host 'Browsie was not installed.'; return }
            if (Test-Linux "getent passwd $user >/dev/null" 'root') { $user = 'browsie' }
            if (-not (Test-Linux "useradd -m -u 1000 -s /bin/bash $user" 'root')) { Write-Host "Could not create your account in $distro."; return }
        }
        if ($new) {   # the account it opens with; a distribution that was here before keeps its own choice
            $null = Invoke-Linux "printf '\n[user]\ndefault=%s\n' $user >> /etc/wsl.conf" 'root'
            & wsl.exe --terminate $distro *> $null
        }
    }
    # its services start with the distribution, not with its first window (the account may have no password for sudo)
    $null = Invoke-Linux "loginctl enable-linger $user" 'root'

    # --- what install.sh would ask sudo for: installed as root from here ---
    # without Windows' folders in the PATH: Docker Desktop leaves there a `docker` that does not run in this distribution
    $need = @(Invoke-Linux @'
PATH=$(printf %s "$PATH" | tr : '\n' | grep -v '^/mnt/[a-z]/' | paste -sd: -)
command -v git >/dev/null || echo git
command -v curl >/dev/null || echo curl
command -v podman >/dev/null || command -v docker >/dev/null || echo podman
'@ $user)
    if ($need) {
        Write-Host "Installing in ${distro}: $($need -join ', ')..."
        $list = $need -join ' '
        if (-not (Test-Linux "export DEBIAN_FRONTEND=noninteractive; { if command -v apt-get; then apt-get update -qq; apt-get install -y -qq $list; elif command -v dnf; then dnf install -y -q $list; else false; fi; } >/dev/null 2>&1 </dev/null" 'root')) {
            Write-Host "Could not install $($need -join ', ') in $distro. Install them there, $again"; return
        }
    }

    # --- Browsie itself, in this window ---
    $vars = @(foreach ($n in 'BROWSIE_REPO', 'BROWSIE_BRANCH', 'BROWSIE_DIR', 'BROWSIE_YES') {   # @(): one string alone would be passed letter by letter
        $v = [Environment]::GetEnvironmentVariable($n); if ($v) { "$n=$v" }
    })
    $vars += "BROWSIE_LANG=$((Get-UICulture).Name)"
    # to a file first: `curl | sh` succeeds when the download failed
    & wsl.exe -d $distro -u $user --cd '~' --exec env @vars "BROWSIE_SH=$sh" sh -c 'f=$(mktemp) && curl -fsSL -o $f $BROWSIE_SH && sh $f; code=$?; rm -f $f; exit $code'
    if ($LASTEXITCODE -ne 0) { Write-Host "`nBrowsie was not installed. Fix what is said above, $again"; return }

    # --- keep it running: WSL stops a distribution a few seconds after its last window closes, services included ---
    $keep = "-d $distro --exec /bin/sleep infinity"
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Startup')) 'Browsie.lnk'))
    $s.TargetPath = "$env:SystemRoot\System32\conhost.exe"
    $s.Arguments = "--headless wsl.exe $keep"
    $s.WindowStyle = 7
    $s.Description = 'Keeps Browsie running in WSL. To turn it off: Windows Settings, Apps, Startup.'
    $s.Save()
    if (-not (Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like "*$keep*" })) {
        Start-Process "$env:SystemRoot\System32\conhost.exe" -ArgumentList "--headless wsl.exe $keep" -WindowStyle Hidden
    }
    $dir = if ($env:BROWSIE_DIR) { $env:BROWSIE_DIR } else { '~/browsie' }
    $null = New-Item -ItemType Directory -Force -Path "$env:LOCALAPPDATA\Browsie"   # where the icon finds it (packaging/windows/open.ps1)
    Set-Content -Path "$env:LOCALAPPDATA\Browsie\where.txt" -Encoding UTF8 -Value $distro, $user, $dir
    Write-Host "`nBrowsie starts with Windows. Its files are in WSL: \\wsl.localhost\$distro"
    Write-Host "Its commands run there too: wsl -d $distro -u $user, then $dir/bin/admin"
}

Install-Browsie
