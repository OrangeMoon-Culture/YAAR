@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
if exist ".work\venv\Scripts\python.exe" (
  ".work\venv\Scripts\python.exe" -m station serve --demo --port 8724 --open
) else (
  where py.exe >nul 2>&1
  if errorlevel 1 (
    python.exe -m station serve --demo --port 8724 --open
  ) else (
    py.exe -3 -m station serve --demo --port 8724 --open
  )
)
if errorlevel 1 pause
popd
endlocal
