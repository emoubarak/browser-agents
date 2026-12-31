# Run by the uninstaller: Browsie stops and no longer starts with Windows. The agents and their logins stay in WSL (docs/deploy.md).
$env:WSL_UTF8 = '1'
$file = "$env:LOCALAPPDATA\Browsie\where.txt"
$where = @(if (Test-Path $file) { Get-Content $file -Encoding UTF8 })
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path ([Environment]::GetFolderPath('Startup')) 'Browsie.lnk')
Remove-ItemProperty -ErrorAction SilentlyContinue -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce' -Name Browsie
if ($where.Count -ge 3) {
    $distro, $user, $dir = $where
    & wsl.exe -d $distro -u $user --cd '~' --exec sh -c "$dir/bin/admin uninstall; e=`$(command -v podman || command -v docker); `$e stop `$(`$e ps -q --filter label=com.docker.compose.project=browsie)" *> $null
    $keep = "-d $distro --exec /bin/sleep infinity"
    Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | Where-Object { $_.CommandLine -like "*$keep*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Remove-Item -Force $file
}
