@echo off
REM Offline operator preflight (M16.4). No Kite connect. No runtime start.
setlocal
cd /d "%~dp0.."

if not exist ".venv\Scripts\python.exe" (
  echo status=REFUSED reason=venv_python_missing
  exit /b 3
)

set "PATHS_FILE=config\operator\launch_paths.json"
if exist "%PATHS_FILE%" (
  ".venv\Scripts\python.exe" -B -m src.desk_ops.operator_preflight_main --paths-file "%PATHS_FILE%"
) else (
  echo status=REFUSED reason=launch_paths_missing
  echo fix=Copy config\operator_templates\launch_paths.template.json to config\operator\launch_paths.json
  exit /b 3
)

endlocal
