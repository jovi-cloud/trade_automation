@echo off
REM NIFTY PAPER Desk local UI launcher (M16.4).
REM Does NOT connect to Kite, does NOT auto-start trading, does NOT place orders.
setlocal
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
  echo status=REFUSED reason=venv_python_missing
  echo fix=Create the project .venv before launching.
  exit /b 3
)

set "PATHS_FILE=config\operator\launch_paths.json"
if not exist "%PATHS_FILE%" (
  echo status=REFUSED reason=launch_paths_missing
  echo fix=Copy config\operator_templates\launch_paths.template.json to config\operator\launch_paths.json and edit paths.
  exit /b 3
)

echo execution_mode=PAPER
echo broker_execution=disabled
echo orders_placed=0
echo connect_on_start=false
echo auto_start=false
echo kite_connect=false
echo ui_hint=Open the printed ui_url. Run scripts\run_operator_preflight.bat before any authorised START.

".venv\Scripts\python.exe" -B -m src.desk_ops.live_paper_app_main ^
  --confirm-live-market-data-paper ^
  --paths-file "%PATHS_FILE%" ^
  --bind 127.0.0.1 ^
  --port 8765

endlocal
