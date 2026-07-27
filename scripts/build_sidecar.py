# PC Pilot Python Sidecar Build Script
# Uses uv for dependency management and pyinstaller for bundling

import os
import sys
import subprocess
import shutil
import platform
from pathlib import Path


def run(cmd, cwd=None, check=True):
    """Run command and return result"""
    print(f"Running: {' '.join(cmd) if isinstance(cmd, list) else cmd}")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"Error: {result.stderr}")
        raise subprocess.CalledProcessError(result.returncode, cmd)
    return result


def main():
    project_root = Path(__file__).parent
    sidecar_dir = project_root / "python-sidecar"
    dist_dir = project_root / "dist" / "python-sidecar"
    
    # Clean previous builds
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    dist_dir.mkdir(parents=True, exist_ok=True)
    
    # Check for uv
    try:
        run(["uv", "--version"])
    except FileNotFoundError:
        print("uv not found, installing...")
        run([sys.executable, "-m", "pip", "install", "uv"])
    
    # Create virtual environment with uv
    venv_dir = sidecar_dir / ".venv"
    if not venv_dir.exists():
        print("Creating virtual environment...")
        run(["uv", "venv", str(venv_dir)], cwd=sidecar_dir)
    
    # Install dependencies
    print("Installing dependencies...")
    if platform.system() == "Windows":
        python = venv_dir / "Scripts" / "python.exe"
        pip = venv_dir / "Scripts" / "pip.exe"
    else:
        python = venv_dir / "bin" / "python"
        pip = venv_dir / "bin" / "pip"
    
    run([str(pip), "install", "-e", ".", "--group", "dev"], cwd=sidecar_dir)
    
    # Install pyinstaller
    run([str(pip), "install", "pyinstaller"], cwd=sidecar_dir)
    
    # Build with pyinstaller
    print("Building with pyinstaller...")
    
    # Create spec file
    spec_content = f'''
# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['src/__main__.py'],
    pathex=['{sidecar_dir.as_posix()}'],
    binaries=[],
    datas=[
        ('{sidecar_dir / "src" / "automation" / "skills" / "__init__.py".as_posix()}', 'automation/skills'),
        ('{sidecar_dir / "src" / "ai" / "providers" / "__init__.py".as_posix()}', 'ai/providers'),
        ('{sidecar_dir / "src" / "ai" / "vision" / "vision_engine.py".as_posix()}', 'ai/vision'),
        ('{sidecar_dir / "src" / "automation" / "executor.py".as_posix()}', 'automation'),
        ('{sidecar_dir / "src" / "automation" / "autopilot.py".as_posix()}', 'automation'),
        ('{sidecar_dir / "src" / "automation" / "plugins.py".as_posix()}', 'automation'),
        ('{sidecar_dir / "src" / "safety" / "validator.py".as_posix()}', 'safety'),
        ('{sidecar_dir / "src" / "notifications" / "manager.py".as_posix()}', 'notifications'),
    ],
    hiddenimports=[
        'pydantic',
        'pydantic_settings',
        'httpx',
        'openai',
        'ollama',
        'numpy',
        'cv2',
        'PIL',
        'mss',
        'pyautogui',
        'pynput',
        'psutil',
        'pywinctl',
        'comtypes',
        'pygetwindow',
        'pytesseract',
        'easyocr',
        'ultralytics',
        'transformers',
        'torch',
        'accelerate',
        'sentence_transformers',
        'jsonrpcserver',
        'loguru',
        'watchdog',
    ],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='pcpilot-sidecar',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
'''
    
    spec_path = sidecar_dir / "pcpilot-sidecar.spec"
    spec_path.write_text(spec_content)
    
    # Run pyinstaller
    pyinstaller_cmd = [str(pip), "run", "pyinstaller", "--clean", "--noconfirm", str(spec_path)]
    run(pyinstaller_cmd, cwd=sidecar_dir)
    
    # Copy built executable to dist directory
    build_dir = sidecar_dir / "dist" / "pcpilot-sidecar"
    if build_dir.exists():
        target = dist_dir / "pcpilot-sidecar.exe" if platform.system() == "Windows" else dist_dir / "pcpilot-sidecar"
        shutil.copy2(build_dir, target)
        print(f"Built executable: {target}")
    
    # Create requirements.txt for reference
    run([str(pip), "freeze"], cwd=sidecar_dir, check=False)
    
    print("Build complete!")


if __name__ == "__main__":
    main()