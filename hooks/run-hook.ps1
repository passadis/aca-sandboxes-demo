# Windows launcher for the bash hooks: azd up from PowerShell or cmd lands here.
# A bare `bash` on Windows is usually WSL's launcher (C:\Windows\System32\bash.exe), which cannot open
# C:\ paths, so find Git Bash explicitly and run the same hooks/<name>.sh with it.
param([Parameter(Mandatory = $true)][string]$Hook)

$candidates = @($env:GIT_BASH)                                     # optional override: full path to bash.exe
$git = Get-Command git -ErrorAction SilentlyContinue
if ($git) {
    $gitRoot = Split-Path (Split-Path $git.Source)                # ...\Git\cmd\git.exe -> ...\Git
    $candidates += (Join-Path $gitRoot 'bin\bash.exe'), (Join-Path (Split-Path $gitRoot) 'bin\bash.exe')
}
$candidates += "$env:ProgramFiles\Git\bin\bash.exe", "$env:LOCALAPPDATA\Programs\Git\bin\bash.exe"
$bash = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

if (-not $bash) {
    Write-Host "ERROR: Git Bash not found. The azd hooks are bash scripts; on Windows they need Git for Windows" -ForegroundColor Red
    Write-Host "       (winget install --id Git.Git -e), or set GIT_BASH to bash.exe, or use WSL/Codespaces." -ForegroundColor Red
    exit 1
}

& $bash "./hooks/$Hook.sh"
exit $LASTEXITCODE
