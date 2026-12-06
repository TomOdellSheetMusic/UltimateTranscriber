param([Parameter(Mandatory)][string]$Application)
$ErrorActionPreference = 'Stop'
try {
    if (-not (Test-Path -LiteralPath $Application -PathType Leaf)) { throw 'The application executable is missing.' }
    # Ask the existing desktop Explorer process to launch the app. A direct
    # installer child would inherit RedirectionGuard and break uv runtimes.
    $windows = (New-Object -ComObject Shell.Application).Windows()
    $location = $null; $root = $null; $handle = 0
    $desktop = $windows.FindWindowSW([ref]$location, [ref]$root, 8, [ref]$handle, 1)
    if (-not $desktop) { throw 'Windows Explorer is not available.' }
    $desktop.Document.Application.ShellExecute($Application, '', (Split-Path -Parent $Application), 'open', 1)
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show('Setup finished, but could not start UltimateTranscriber. Open it from the Start menu.', 'UltimateTranscriber') | Out-Null
    exit 1
}
