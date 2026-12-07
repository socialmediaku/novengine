@echo off
chcp 65001 >nul
echo ==== Build VN Engine menjadi EXE ====
where python >nul 2>nul || (echo Python belum terpasang. Install dari python.org lalu centang "Add to PATH". & pause & exit /b 1)

if not exist .venv (
    echo Membuat virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate.bat

echo Memasang dependensi...
python -m pip install --upgrade pip
pip install -r requirements.txt

echo Membangun EXE...
pyinstaller --noconfirm --clean --onefile --windowed --name VNEngine main.py

echo.
echo Selesai! File ada di: dist\VNEngine.exe
pause
