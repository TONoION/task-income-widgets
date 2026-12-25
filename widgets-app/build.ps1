$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $Here
$Stage = Join-Path $Here "build_stage\widgets"
$StageRoot = Join-Path $Here "build_stage"
$Dist = Join-Path $Here "dist"
$Build = Join-Path $Here "build"

if (Test-Path -LiteralPath $StageRoot) { Remove-Item -Recurse -Force -LiteralPath $StageRoot }
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
Copy-Item -LiteralPath (Join-Path $Root "task-widget\widget.py") -Destination (Join-Path $Stage "task_widget.py") -Force
Copy-Item -LiteralPath (Join-Path $Root "income-widget\widget.py") -Destination (Join-Path $Stage "income_widget.py") -Force

& py (Join-Path $Here "make_icon.py") (Join-Path $Here "icon.ico")
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed" }

Push-Location $Here
try {
    & py -m PyInstaller --noconfirm --clean --onefile --windowed --name DesktopWidgets --icon (Join-Path $Here "icon.ico") --add-data "$Stage;widgets" --distpath $Dist --workpath $Build --specpath $Build (Join-Path $Here "app.py")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
} finally {
    Pop-Location
}

Remove-Item -Recurse -Force -LiteralPath $StageRoot -ErrorAction SilentlyContinue
Write-Output "Built: $(Join-Path $Dist 'DesktopWidgets.exe')"
