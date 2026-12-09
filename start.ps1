param([switch]$CheckOnly, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
Set-Location -LiteralPath (Join-Path $projectRoot 'backend')
$env:PYTHONDONTWRITEBYTECODE = '1'
$probe = 'import fastapi, uvicorn, sqlalchemy, pydantic_settings, jwt, bcrypt, httpx, psycopg; import app.main'
$candidates = @((Join-Path $projectRoot '.venv\Scripts\python.exe'))
$systemPython = Get-Command python.exe -ErrorAction SilentlyContinue
if ($systemPython) { $candidates += $systemPython.Source }
$projectPython = $null
foreach ($candidate in $candidates) {
    if (-not (Test-Path -LiteralPath $candidate)) { continue }
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $candidate -B -c $probe 2>$null | Out-Null
    $usable = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $previousPreference
    if ($usable) { $projectPython = $candidate; break }
}
if (-not $projectPython) {
    if (-not $systemPython) { throw '请先安装 Python 3.12，再双击启动智护.cmd。' }
    Write-Host '正在准备 Python 环境与依赖，请保持联网。'
    & $systemPython.Source -m venv (Join-Path $projectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python 环境创建失败。' }
    $projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
    & $projectPython -m pip install -r (Join-Path $projectRoot 'backend\requirements-lock.txt')
    if ($LASTEXITCODE -ne 0) { throw '依赖安装失败，请检查网络后重新启动。' }
    & $projectPython -B -c $probe
    if ($LASTEXITCODE -ne 0) { throw '运行环境检查失败。' }
}
if ($CheckOnly) { Write-Host "运行环境检查通过：$projectPython"; exit 0 }
$url = 'http://127.0.0.1:8000'
try {
    $health = Invoke-RestMethod "$url/api/health" -TimeoutSec 2
    if ($health.ok -and $health.version -eq '3.0' -and $health.app -eq '智护') {
        if (-not $NoBrowser) { Start-Process $url }
        Write-Host "智护已在运行：$url"
        exit 0
    }
} catch {}
$browserJob = $null
if (-not $NoBrowser) {
    $browserJob = Start-Job -ArgumentList $url -ScriptBlock {
        param($url)
        for ($i = 0; $i -lt 60; $i++) {
            try {
                $health = Invoke-RestMethod "$url/api/health" -TimeoutSec 1
                if ($health.ok -and $health.version -eq '3.0' -and $health.app -eq '智护') { Start-Process $url; return }
            } catch {}
            Start-Sleep -Seconds 1
        }
    }
}
Write-Host "正在启动智护，服务就绪后自动打开 $url"
Write-Host '保持此窗口开启，按 Ctrl+C 停止。'
try {
    & $projectPython -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000
    if ($LASTEXITCODE -ne 0) { throw '启动失败，请查看上方错误信息。' }
} finally {
    if ($browserJob) { Stop-Job $browserJob; Remove-Job $browserJob -Force }
}