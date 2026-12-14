@echo off
chcp 65001 >nul
cd /d "%~dp0\.."

set "PYTHON_EXE="
for %%P in (python.exe) do (
    where %%P >nul 2>nul
    if not errorlevel 1 (
        for /f "delims=" %%I in ('where %%P') do (
            echo %%I | find /i "WindowsApps" >nul
            if errorlevel 1 (
                set "PYTHON_EXE=%%I"
                goto :python_ready
            )
        )
    )
)

where winget >nul 2>nul
if errorlevel 1 (
    echo [ERREUR] Python est absent et "winget" n'est pas disponible sur ce poste.
    echo Installez "App Installer" depuis le Microsoft Store ou installez Python manuellement.
    exit /b 1
)

echo === Python non detecte : installation automatique via winget ===
winget install --id Python.Python.3.12 --exact --silent --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
    echo [ERREUR] L'installation de Python via winget a echoue.
    exit /b 1
)

if exist "%LocalAppData%\Programs\Python\Python312\python.exe" (
    set "PYTHON_EXE=%LocalAppData%\Programs\Python\Python312\python.exe"
) else if exist "%ProgramFiles%\Python312\python.exe" (
    set "PYTHON_EXE=%ProgramFiles%\Python312\python.exe"
) else (
    where py >nul 2>nul
    if not errorlevel 1 set "PYTHON_EXE=py"
)

if not defined PYTHON_EXE (
    echo [ERREUR] Python a ete installe mais son executable reste introuvable. Fermez et relancez launch.bat.
    exit /b 1
)

:python_ready
echo === Creation de l'environnement virtuel Windows (venv) ===
"%PYTHON_EXE%" -m venv venv
if errorlevel 1 (
    echo [ERREUR] Impossible de creer le venv.
    exit /b 1
)

call "venv\Scripts\activate.bat"

echo === Installation des dependances ===
python -m pip install --upgrade pip
if exist "requirements.txt" (
    pip install -r requirements.txt
) else (
    pip install requests qrcode Pillow reportlab
)

if errorlevel 1 (
    echo [ERREUR] Echec lors de l'installation des dependances.
    exit /b 1
)

echo [OK] Environnement virtuel pret.
exit /b 0
