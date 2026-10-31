# mcp 的 PowerShell shim：与 bash 那一份同一条规矩 —— **自己找路**，不要求任何配置。
#
# 用法：把这个文件夹放进 PATH，然后就
#     mmdm-mcp run <代码> | - | -- [--script <文件>] [--json]
#     mmdm-mcp shot [路径] [--json]
#     mmdm-mcp kill [--json]
#
# 参数里带双引号的代码在交互式 PowerShell 里要用单引号包住那一格（PowerShell 自己的解析规矩）。
#   从非 PowerShell 的父进程用 -File 传进来时，外层引号会被那个父进程的命令行规则吃掉 —— 那不是这一份
#   能修的（脚本里读的是 PowerShell 交过来的 $args）。
# 从 stdin 读用的是 '--' 而不是 '-'：PowerShell 自己的参数解析不接受一个光秃秃的 '-'
#   （-File 那条路会在脚本跑起来之前就报 "the value of argument "name" is not valid"）。
$ErrorActionPreference = 'Stop'

$here = $PSScriptRoot
$pkg = Split-Path -Parent $here
$py = Join-Path $pkg 'python\python.exe'
$program = Join-Path $here 'mmdm-mcp.py'

if (-not (Test-Path -LiteralPath $py -PathType Leaf)) {
    [Console]::Error.WriteLine("[FAIL] mmdm-mcp: refusing: the Python runtime this package ships is not there (tried: $py); nothing was done")
    exit 2
}
if (-not (Test-Path -LiteralPath $program -PathType Leaf)) {
    [Console]::Error.WriteLine("[FAIL] mmdm-mcp: refusing: the wrapper program itself is not there (tried: $program); nothing was done")
    exit 2
}

# 包内那份 python3XX.dll 在**包根**：放到最前面，别的机器上那份同名 DLL 就抢不走它。
$env:PATH = "$pkg;$env:PATH"

& $py $program @args
$code = $LASTEXITCODE
if ($null -eq $code) { exit 2 }
exit $code
