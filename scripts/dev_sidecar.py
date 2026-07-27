#!/usr/bin/env python3
"""
Development script for PC Pilot Python Sidecar
Runs the sidecar in development mode with hot reload
"""

import asyncio
import sys
import os
import subprocess
from pathlib import Path


async def main():
    project_root = Path(__file__).parent.parent
    sidecar_dir = project_root / "python-sidecar"
    
    # Check if .venv exists
    venv_dir = sidecar_dir / ".venv"
    if not venv_dir.exists():
        print("Virtual environment not found. Run build_sidecar.py first.")
        return
    
    if sys.platform == "win32":
        python = venv_dir / "Scripts" / "python.exe"
    else:
        python = venv_dir / "bin" / "python"
    
    # Run with watchgod for auto-reload if available
    try:
        import watchgod
        has_watchgod = True
    except ImportError:
        has_watchgod = False
    
    if has_watchgod:
        print("Starting with auto-reload...")
        from watchgod import run_process
        run_process(str(sidecar_dir / "src"), str(python), "-m", "src.__main__", "--stdio")
    else:
        print("Starting without auto-reload (install watchgod for auto-reload)...")
        proc = await asyncio.create_subprocess_exec(
            str(python), "-m", "src.__main__", "--stdio",
            cwd=str(sidecar_dir)
        )
        await proc.wait()


if __name__ == "__main__":
    asyncio.run(main())