
param([int]$TargetPid)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$process = Get-Process -Id $TargetPid -ErrorAction Stop
$root = [System.Windows.Automation.AutomationElement]::FromHandle($process.MainWindowHandle)
if ($root -eq $null) { Write-Output "[]"; exit 0 }
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$valuePattern = [System.Windows.Automation.ValuePattern]::Pattern
$elements = New-Object System.Collections.ArrayList
function The-Value($element) {
  try {
    $pattern = $null
    if ($element.TryGetCurrentPattern($valuePattern, [ref]$pattern)) {
      return [string]$pattern.Current.Value
    }
  } catch {
    return ""
  }
  return ""
}
function Walk($element, $depth) {
  if ($depth -gt 16) { return }
  $current = $element.Current
  $rect = $current.BoundingRectangle
  $null = $elements.Add([pscustomobject]@{
    depth = $depth
    name = [string]$current.Name
    value = (The-Value $element)
    type = [string]($current.ControlType.ProgrammaticName -replace 'ControlType\.', '')
    cls = [string]$current.ClassName
    offscreen = [bool]$current.IsOffscreen
    x = [int]$rect.X
    y = [int]$rect.Y
    w = [int]$rect.Width
    h = [int]$rect.Height
  })
  $child = $walker.GetFirstChild($element)
  while ($child -ne $null) {
    Walk $child ($depth + 1)
    $child = $walker.GetNextSibling($child)
  }
}
Walk $root 0
ConvertTo-Json -InputObject @($elements) -Compress -Depth 4
