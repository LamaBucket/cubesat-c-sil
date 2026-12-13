param([ValidateSet('setup','build','run','experiments','plots','report','test','summary','report-test')][string]$Action='report',[string]$Case='',[string]$Environment='analytic_demo',[string]$EnvironmentCsv='',[string]$Run='',[string]$Out='',[string]$Seeds='')
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
  if ($Action -eq 'setup') {
    py -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'venv failed' }
    & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  } else {
    $argsList=@('tools/run_experiments.py',$Action,'--environment',$Environment)
    if ($EnvironmentCsv) { $argsList+=@('--environment-csv',$EnvironmentCsv) }
    if ($Case) { $argsList+=@('--case',$Case) }
    if ($Run) { $argsList+=@('--run',$Run) }
    if ($Out) { $argsList+=@('--out',$Out) }
    if ($Seeds) { $argsList+=@('--seeds',$Seeds) }
    & .\.venv\Scripts\python.exe @argsList
  }
  if ($LASTEXITCODE -ne 0) { throw "Command failed: $LASTEXITCODE" }
} finally { Pop-Location }
