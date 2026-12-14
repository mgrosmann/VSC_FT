@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "venv\Scripts\activate.bat" (
    echo [INFO] Environnement virtuel introuvable. Lancement de script\active_venv.bat...
    call "script\active_venv.bat"
    if errorlevel 1 (
        echo [ERREUR] La creation du venv a echoue.
        pause
        exit /b 1
    )
)

call "venv\Scripts\activate.bat"

echo.
echo === 1/3 : Recuperation des evenements (script\import_info_month.py) ===
python "script\import_info_month.py"
if errorlevel 1 (
    echo [ERREUR] Echec lors de import_info_month.py
    pause
    exit /b 1
)

echo.
echo === 2/3 : Verification et ajout des descriptions (script\get_description.py) ===
python "script\get_description.py"
if errorlevel 1 (
    echo [ERREUR] Echec lors de get_description.py
    pause
    exit /b 1
)

echo.
echo === 3/3 : Generation de la newsletter PDF (script\make_pdf.py) ===
python "script\make_pdf.py"
if errorlevel 1 (
    echo [ERREUR] Echec lors de make_pdf.py
    pause
    exit /b 1
)

echo.
echo [OK] Newsletter generee avec succes : newsletter_cournon.pdf
pause
