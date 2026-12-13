@echo off
setlocal
title XG32UCWMG - Restore Factory Scaling
"%SystemRoot%\py.exe" -3.12 -I -B "%~dp0tools\boost_copy.py" restore
set "result=%errorlevel%"
echo.
if not "%result%"=="0" echo Check the display mode, COM4 and Python 3.12 with pyserial.
if not defined BOOST_NO_PAUSE pause
exit /b %result%
