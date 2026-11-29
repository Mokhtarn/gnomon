# Dump what Windows' accessibility interface (UI Automation) can see inside FL Studio.
#
# Answers: does FL expose its buttons, knobs and slots as named elements with
# rectangles (which would give exact pointing positions), or nothing useful?
#
# Usage:  powershell -ExecutionPolicy Bypass -File uia_dump.ps1 [label]
# Output: summary + runs\probes\uia_<label>.txt
param([string]$Label = "snapshot", [int]$MaxDepth = 12, [int]$MaxNodes = 4000)

Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$AE = [System.Windows.Automation.AutomationElement]

$procs = Get-Process -Name "FL64", "FL64 (scaled)" -ErrorAction SilentlyContinue
if (-not $procs) { Write-Error "FL Studio is not running."; exit 1 }

$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$lines = New-Object System.Collections.Generic.List[string]
$types = @{}
$script:nodes = 0
$script:named = 0

function Walk($el, $depth) {
    if ($depth -gt $MaxDepth -or $script:nodes -ge $MaxNodes) { return }
    $script:nodes++
    $c = $el.Current
    $type = $c.ControlType.ProgrammaticName -replace '^ControlType\.', ''
    $types[$type] = 1 + [int]$types[$type]
    if ($c.Name) { $script:named++ }
    $r = $c.BoundingRectangle
    $rect = if ($r.IsEmpty) { "no rect" } else { "{0}x{1} @ {2},{3}" -f [int]$r.Width, [int]$r.Height, [int]$r.X, [int]$r.Y }
    $lines.Add(("{0}{1,-14} {2,-40} class={3} id={4} {5}" -f ("  " * $depth), $type, ('"' + $c.Name + '"'), $c.ClassName, $c.AutomationId, $rect))
    $child = $walker.GetFirstChild($el)
    while ($child -ne $null -and $script:nodes -lt $MaxNodes) {
        Walk $child ($depth + 1)
        $child = $walker.GetNextSibling($child)
    }
}

$sw = [System.Diagnostics.Stopwatch]::StartNew()
foreach ($p in $procs) {
    $cond = New-Object System.Windows.Automation.PropertyCondition($AE::ProcessIdProperty, $p.Id)
    $tops = $AE::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond)
    foreach ($top in $tops) { Walk $top 0 }
}
$sw.Stop()

$outDir = Join-Path $PSScriptRoot "runs\probes"
New-Item -ItemType Directory -Force $outDir | Out-Null
$outFile = Join-Path $outDir "uia_$Label.txt"
$lines | Out-File -Encoding utf8 $outFile

"elements: $($script:nodes)   with a name: $($script:named)   walk took $($sw.ElapsedMilliseconds) ms"
"by control type:"
$types.GetEnumerator() | Sort-Object Value -Descending | ForEach-Object { "  {0,-16} {1}" -f $_.Key, $_.Value }
"first 40 elements:"
$lines | Select-Object -First 40
"full dump: $outFile"
