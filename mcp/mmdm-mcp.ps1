# mcp 的 PowerShell shim：与 bash 那一份同一条规矩 —— **自己找路**，不要求任何配置。
#
# 用法：把这个文件夹放进 PATH，然后就
#     mmdm-mcp run <脚本文件|-> [-- 脚本自己的参数...] [--json]
#     mmdm-mcp shot [路径] [--json]
#     mmdm-mcp kill [--json]
#
# 从 stdin 读脚本时，那一格 '-' 在 PowerShell 里要自己引起来：光秃秃的 '-' 会被它的参数解析当成参数名，
#   -File 那条路甚至会在脚本跑起来之前就报 "the value of argument "name" is not valid"。
# 从别的父进程传进来的那一格带着空格或双引号时，同样要由它自己引用好 —— 这一份读的是 $args。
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
