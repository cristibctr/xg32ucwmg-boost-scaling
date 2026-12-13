@echo off
setlocal
title XG32UCWMG - Check Integer Scaling
echo This read-only test shows stripes for a few seconds. Press Esc to stop.
"%SystemRoot%\py.exe" -3.12 -I -B "%~dp0tools\check_copy.py" --live
set "result=%errorlevel%"
echo.
if not defined BOOST_NO_PAUSE pause
exit /b %result%
