$ErrorActionPreference = "Stop"

if (-not $env:DATABASE_URL) {
  $env:DATABASE_URL = "mysql+pymysql://root:Westbrook35kd@127.0.0.1:3306/chat_medical?charset=utf8mb4"
}

Set-Location -Path $PSScriptRoot

py -3.11 check_mysql.py 
py -3.11 rebuild_case_index.py --reset
py -3.11 build_rag.py --reset
$listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($listeners) {
  $listeners | ForEach-Object {
    try {
      Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
    } catch {
    }
  }
}

py -3.11 -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
