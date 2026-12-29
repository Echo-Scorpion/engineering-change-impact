@echo off
setlocal
pushd "%~dp0"
if exist "change-impact.pyz" (
  python -I -S change-impact.pyz examples/01-late-purchase --serve --open
) else (
  python -B -S app.py examples/01-late-purchase --serve --open
)
if errorlevel 1 (
  echo Review did not start. Check the Python installation and the local packet.
  pause
)
popd
endlocal
