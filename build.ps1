# Build "Rabbit Hole.exe" into the dist folder.
# Run from this folder with the venv active:  .\build.ps1
# One-time setup:  pip install pyinstaller

# --onefile    pack everything into a single .exe
# --windowed   no black console window behind the app
# --icon       the .exe's icon in File Explorer and the taskbar
# --add-data   bundle the icon so the window's title bar can use it too ("source;destination")
# --version-file  the details shown in Properties > Details
python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name "Rabbit Hole" `
    --icon rabbit_hole.ico `
    --add-data "rabbit_hole.ico;." `
    --version-file version_info.txt `
    RabbitHole.py

Write-Host "Built: dist\Rabbit Hole.exe"
