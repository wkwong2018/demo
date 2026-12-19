@echo off
rem Thin wrapper: forwards all arguments to the Python tool and
rem propagates its exit code. Dry-run is the default; pass --apply
rem explicitly to import. No credentials are stored or read here.
setlocal
python "%~dp0task_scheduler_auto_importer.py" %*
exit /b %ERRORLEVEL%
