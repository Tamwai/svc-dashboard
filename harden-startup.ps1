# 收紧凭据注入脚本权限（第13项方案②）
# 移除继承、仅授予当前用户完全控制，避免其他本地账户读取凭据文件路径与提取规则。
$ErrorActionPreference = 'Stop'
$me = "$env:USERDOMAIN\$env:USERNAME"
$target = Join-Path $PSScriptRoot 'inject-credentials.ps1'
if (-not (Test-Path -LiteralPath $target)) { throw "未找到 $target" }
icacls $target /inheritance:r | Out-Null
icacls $target /grant:r ("{0}:(F)" -f $me) | Out-Null
Write-Host "已收紧 ACL：仅 $me 可读取 inject-credentials.ps1"
icacls $target
