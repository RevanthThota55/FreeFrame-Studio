@echo off
rem Offline AI video workflow launcher:  vw prep input\clip.mp4 --lang te
set "ROOT=%~dp0"
set "HF_HOME=%ROOT%models\hf"
set "PYTHONIOENCODING=utf-8"
"%ROOT%envs\main\Scripts\python.exe" "%ROOT%pipeline\vw.py" %*
