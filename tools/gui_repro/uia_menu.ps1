
param([int]$TargetPid, [string]$Menu, [string]$Item)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$process = Get-Process -Id $TargetPid -ErrorAction Stop
$root = [System.Windows.Automation.AutomationElement]::FromHandle($process.MainWindowHandle)
if ($root -eq $null) { Write-Output "no window"; exit 1 }
$items = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::MenuItem)
$bar = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $items)
$target = $bar | Where-Object { $_.Current.Name -eq $Menu } | Select-Object -First 1
if ($target -eq $null) { Write-Output "no menu $Menu"; exit 1 }
$pattern = $null
if (-not $target.TryGetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern, [ref]$pattern)) {
  Write-Output "the menu $Menu carries no expand pattern"; exit 1
}
$pattern.Expand()
Start-Sleep -Milliseconds 350
$rows = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $items)
$row = $rows | Where-Object { $_.Current.Name -eq $Item } | Select-Object -First 1
if ($row -eq $null) { Write-Output "no item $Item"; exit 1 }
$invoke = $null
if (-not $row.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$invoke)) {
  Write-Output "the item $Item carries no invoke pattern"; exit 1
}
$invoke.Invoke()
Start-Sleep -Milliseconds 400
Write-Output "clicked $Menu > $Item"
