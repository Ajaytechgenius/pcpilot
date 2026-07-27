#!/usr/bin/env python3
"""
PC Pilot Build Script
Builds the complete application: Python sidecar, frontend, and Tauri app
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


class Builder:
    def __init__(self, project_root: Path):
        self.project_root = project_root
        self.sidecar_dir = project_root / "python-sidecar"
        self.frontend_dir = project_root / "frontend"
        self.src_tauri_dir = project_root / "src-tauri"
        self.dist_dir = project_root / "dist"
        self.platform = platform.system().lower()
        
    def run(self, cmd, cwd=None, check=True, env=None):
        """Run command with logging"""
        print(f"\n{'='*60}")
        print(f"Running: {' '.join(cmd) if isinstance(cmd, list) else cmd}")
        print(f"CWD: {cwd or self.project_root}")
        print(f"{'='*60}")
        
        result = subprocess.run(
            cmd,
            cwd=cwd or self.project_root,
            capture_output=False,
            text=True,
            env={**os.environ, **(env or {})},
            shell=isinstance(cmd, str)
        )
        
        if check and result.returncode != 0:
            raise subprocess.CalledProcessError(result.returncode, cmd)
        return result
    
    def clean(self):
        """Clean build artifacts"""
        print("Cleaning build artifacts...")
        
        dirs_to_clean = [
            self.dist_dir,
            self.sidecar_dir / "dist",
            self.sidecar_dir / "build",
            self.sidecar_dir / ".venv",
            self.frontend_dir / "dist",
            self.frontend_dir / "node_modules",
            self.src_tauri_dir / "target",
        ]
        
        for d in dirs_to_clean:
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
                print(f"  Removed: {d}")
        
        # Clean pycache
        for pycache in self.project_root.rglob("__pycache__"):
            shutil.rmtree(pycache, ignore_errors=True)
        
        print("Clean complete!")
    
    def build_sidecar(self):
        """Build Python sidecar with PyInstaller"""
        print("\n🐍 Building Python Sidecar...")
        
        # Ensure uv is installed
        self.run([sys.executable, "-m", "pip", "install", "uv"], check=False)
        
        # Create virtual environment
        venv_dir = self.sidecar_dir / ".venv"
        if not venv_dir.exists():
            self.run(["uv", "venv", str(venv_dir)], cwd=self.sidecar_dir)
        
        # Get python executable
        if self.platform == "windows":
            python = venv_dir / "Scripts" / "python.exe"
            pip = venv_dir / "Scripts" / "pip.exe"
        else:
            python = venv_dir / "bin" / "python"
            pip = venv_dir / "bin" / "pip"
        
        # Install dependencies
        self.run([str(pip), "install", "-e", ".[dev]"], cwd=self.sidecar_dir)
        self.run([str(pip), "install", "pyinstaller"], cwd=self.sidecar_dir)
        
        # Build with PyInstaller
        spec_file = self.sidecar_dir / "pcpilot-sidecar.spec"
        if not spec_file.exists():
            # Create spec file if not exists
            self._create_spec_file(spec_file)
        
        self.run([str(python), "-m", "PyInstaller", "--clean", "--noconfirm", str(spec_file)], cwd=self.sidecar_dir)
        
        # Copy to dist
        self.dist_dir.mkdir(parents=True, exist_ok=True)
        if self.platform == "windows":
            built = self.sidecar_dir / "dist" / "pcpilot-sidecar.exe"
            target = self.dist_dir / "pcpilot-sidecar.exe"
        else:
            built = self.sidecar_dir / "dist" / "pcpilot-sidecar"
            target = self.dist_dir / "pcpilot-sidecar"
        
        if built.exists():
            shutil.copy2(built, target)
            print(f"✅ Sidecar built: {target}")
        else:
            raise FileNotFoundError(f"Built sidecar not found at {built}")
    
    def _create_spec_file(self, spec_path: Path):
        """Create PyInstaller spec file"""
        spec_content = f'''# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path

SIDECAR_DIR = Path(r"{self.sidecar_dir.as_posix()}")

block_cipher = None

a = Analysis(
    ['src/__main__.py'],
    pathex=[SIDECAR_DIR.as_posix()],
    binaries=[],
    datas=[
        (SIDECAR_DIR / "src" / "automation" / "skills" / "__init__.py", "automation/skills"),
        (SIDECAR_DIR / "src" / "ai" / "providers" / "__init__.py", "ai/providers"),
        (SIDECAR_DIR / "src" / "ai" / "vision" / "vision_engine.py", "ai/vision"),
        (SIDECAR_DIR / "src" / "automation" / "executor.py", "automation"),
        (SIDECAR_DIR / "src" / "automation" / "autopilot.py", "automation"),
        (SIDECAR_DIR / "src" / "automation" / "plugins.py", "automation"),
        (SIDECAR_DIR / "src" / "safety" / "validator.py", "safety"),
        (SIDECAR_DIR / "src" / "notifications" / "manager.py", "notifications"),
    ],
    hiddenimports=[
        'pydantic', 'pydantic_settings', 'pydantic_core',
        'httpx', 'httpcore', 'h11', 'h2', 'hpack', 'hyperframe',
        'openai', 'ollama', 'jsonrpcserver',
        'numpy', 'numpy.core', 'numpy.core.multiarray', 'numpy.core.umath',
        'cv2', 'PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageFont',
        'mss', 'pyautogui', 'pynput', 'pynput.keyboard', 'pynput.mouse',
        'pywinctl', 'comtypes', 'comtypes.client', 'comtypes.gen',
        'pygetwindow', 'psutil', 'wmi',
        'pytesseract', 'easyocr', 'easyocr.easyocr', 'easyocr.utils',
        'ultralytics', 'transformers', 'torch', 'accelerate',
        'sentence_transformers', 'loguru', 'watchdog',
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
        spec_path.write_text(spec_content)
        print(f"Created spec file: {spec_path}")
    
    def build_frontend(self):
        """Build React frontend"""
        print("\n⚛️ Building Frontend...")
        
        # Install dependencies
        self.run(["npm", "ci"], cwd=self.frontend_dir)
        
        # Build
        self.run(["npm", "run", "build"], cwd=self.frontend_dir)
        
        print("✅ Frontend built!")
    
    def build_tauri(self, target=None):
        """Build Tauri application"""
        print("\n🦀 Building Tauri App...")
        
        # Ensure frontend is built
        if not (self.frontend_dir / "dist").exists():
            self.build_frontend()
        
        # Ensure sidecar exists
        sidecar_name = "pcpilot-sidecar.exe" if self.platform == "windows" else "pcpilot-sidecar"
        sidecar_path = self.dist_dir / sidecar_name
        if not sidecar_path.exists():
            print("Sidecar not found, building...")
            self.build_sidecar()
        
        # Build Tauri
        cmd = ["cargo", "tauri", "build"]
        if target:
            cmd.extend(["--target", target])
        
        self.run(cmd, cwd=self.src_tauri_dir)
        
        # Copy outputs to dist
        self._copy_tauri_outputs()
        
        print("✅ Tauri app built!")
    
    def _copy_tauri_outputs(self):
        """Copy Tauri build outputs to dist directory"""
        # Find bundle outputs
        bundle_dir = self.src_tauri_dir / "target" / "release" / "bundle"
        
        if not bundle_dir.exists():
            # Try with target triple
            for target_dir in (self.src_tauri_dir / "target").glob("*/release/bundle"):
                bundle_dir = target_dir
                break
        
        if bundle_dir.exists():
            for item in bundle_dir.rglob("*"):
                if item.is_file() and item.suffix in ('.exe', '.msi', '.msix', '.dmg', '.appimage', '.deb', '.AppImage'):
                    target = self.dist_dir / item.name
                    shutil.copy2(item, target)
                    print(f"  Copied: {item.name} -> {target}")
    
    def build_all(self):
        """Build everything"""
        print("🚀 Building PC Pilot (all components)...")
        
        self.clean()
        self.build_sidecar()
        self.build_frontend()
        self.build_tauri()
        
        print(f"\n🎉 Build complete! Outputs in: {self.dist_dir}")
        for item in self.dist_dir.iterdir():
            print(f"  - {item.name}")
    
    def dev_sidecar(self):
        """Run sidecar in development mode with auto-reload"""
        print("🔧 Starting sidecar in dev mode...")
        
        venv_dir = self.sidecar_dir / ".venv"
        if not venv_dir.exists():
            self.run(["uv", "venv", str(venv_dir)], cwd=self.sidecar_dir)
        
        if self.platform == "windows":
            python = venv_dir / "Scripts" / "python.exe"
        else:
            python = venv_dir / "bin" / "python"
        
        # Install watchgod if not present
        self.run([str(python), "-m", "pip", "install", "watchgod"], check=False)
        
        # Run with auto-reload
        self.run([str(python), "-m", "watchgod", "src", str(python), "-m", "src.__main__", "--stdio"], cwd=self.sidecar_dir)


def main():
    parser = argparse.ArgumentParser(description="PC Pilot Build Script")
    parser.add_argument("command", choices=["all", "sidecar", "frontend", "tauri", "clean", "dev-sidecar"],
                        help="Build command")
    parser.add_argument("--target", help="Rust target triple (e.g., x86_64-pc-windows-msvc)")
    parser.add_argument("--no-clean", action="store_true", help="Skip clean step")
    
    args = parser.parse_args()
    
    project_root = Path(__file__).parent
    builder = Builder(project_root)
    
    try:
        if args.command == "clean":
            builder.clean()
        elif args.command == "sidecar":
            if not args.no_clean:
                builder.clean()
            builder.build_sidecar()
        elif args.command == "frontend":
            if not args.no_clean:
                shutil.rmtree(builder.frontend_dir / "dist", ignore_errors=True)
            builder.build_frontend()
        elif args.command == "tauri":
            if not args.no_clean:
                shutil.rmtree(builder.src_tauri_dir / "target", ignore_errors=True)
            builder.build_tauri(args.target)
        elif args.command == "dev-sidecar":
            builder.dev_sidecar()
        elif args.command == "all":
            if not args.no_clean:
                builder.clean()
            builder.build_all()
    except subprocess.CalledProcessError as e:
        print(f"\n❌ Build failed with exit code {e.returncode}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Build error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()