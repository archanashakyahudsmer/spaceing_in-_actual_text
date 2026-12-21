@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo  Span Space Normalizer - Windows EXE Build
echo ==========================================

py -3 -m venv .venv
if errorlevel 1 goto error

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install pyinstaller

echo.
echo Building the Windows executable...
pyinstaller --noconfirm --clean --onedir --name SpanSpaceNormalizer ^
  --add-data "frontend;frontend" ^
  --collect-all pdfminer ^
  --collect-all pypdf ^
  --collect-all uvicorn ^
  --collect-all fastapi ^
  --collect-all starlette ^
  --hidden-import multipart ^
  launcher.py

if errorlevel 1 goto error

echo.
echo Build complete:
echo dist\SpanSpaceNormalizer\SpanSpaceNormalizer.exe
echo.
echo Copy the entire dist\SpanSpaceNormalizer folder when distributing.
pause
exit /b 0

:error
echo.
echo Build failed. Review the error above.
pause
exit /b 1
