"""
Automation Executor Module
Handles mouse, keyboard, window management, and screen capture on Windows
"""

import asyncio
import base64
import io
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import cv2
import mss
import numpy as np
import pyautogui
import pygetwindow as gw
import win32api
import win32con
import win32gui
import win32process
import wmi
from PIL import Image
from pydantic import BaseModel
from loguru import logger

# Configure pyautogui
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.01


class MousePosition(BaseModel):
    x: int
    y: int


class ScreenRegion(BaseModel):
    left: int
    top: int
    width: int
    height: int


class WindowInfo(BaseModel):
    hwnd: int
    title: str
    class_name: str
    process_id: int
    process_name: str
    rect: Dict[str, int]
    is_visible: bool
    is_minimized: bool
    is_maximized: bool


class MonitorInfo(BaseModel):
    index: int
    left: int
    top: int
    width: int
    height: int
    is_primary: bool


class AutomationAction(BaseModel):
    action: str
    params: Dict[str, Any]
    dry_run: bool = False


class AutomationResult(BaseModel):
    success: bool
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    screenshot_before: Optional[str] = None
    screenshot_after: Optional[str] = None


class AutomationExecutor:
    """Main automation executor for Windows"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.sct = mss.mss()
        self.step_delay = config.get("step_delay_ms", 100) / 1000.0
        self.screenshot_on_action = config.get("screenshot_on_action", True)
        self._last_screenshot: Optional[np.ndarray] = None
        self._mouse_speed = config.get("mouse_speed", "normal")  # slow, normal, fast
    
    async def initialize(self):
        """Initialize automation executor"""
        logger.info("Automation executor initialized")
    
    async def shutdown(self):
        """Shutdown automation executor"""
        self.sct.close()
        logger.info("Automation executor shut down")
    
    # ==================== Screen Capture ====================
    
    async def capture_screen(
        self,
        region: Optional[ScreenRegion] = None,
        monitor: int = 0,
        format: str = "png",
        quality: int = 85
    ) -> Dict[str, Any]:
        """Capture screen screenshot"""
        try:
            if region:
                monitor_dict = {
                    "left": region.left,
                    "top": region.top,
                    "width": region.width,
                    "height": region.height
                }
            else:
                monitors = self.sct.monitors
                if monitor >= len(monitors):
                    monitor = 0
                monitor_dict = monitors[monitor]
            
            screenshot = self.sct.grab(monitor_dict)
            img = Image.frombytes("RGB", screenshot.size, screenshot.rgb)
            
            # Convert to numpy for processing
            img_np = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
            self._last_screenshot = img_np
            
            # Encode to base64
            buffer = io.BytesIO()
            if format.lower() == "png":
                img.save(buffer, format="PNG")
            else:
                img.save(buffer, format="JPEG", quality=quality)
            
            img_base64 = base64.b64encode(buffer.getvalue()).decode()
            
            return {
                "image_base64": img_base64,
                "width": img.width,
                "height": img.height,
                "format": format,
            }
        except Exception as e:
            logger.error(f"Screen capture failed: {e}")
            raise
    
    async def capture_window(self, hwnd: int) -> Dict[str, Any]:
        """Capture specific window"""
        try:
            # Get window rect
            rect = win32gui.GetWindowRect(hwnd)
            left, top, right, bottom = rect
            width = right - left
            height = bottom - top
            
            if width <= 0 or height <= 0:
                raise ValueError("Invalid window dimensions")
            
            region = ScreenRegion(left=left, top=top, width=width, height=height)
            return await self.capture_screen(region=region)
        except Exception as e:
            logger.error(f"Window capture failed: {e}")
            raise
    
    def list_monitors(self) -> List[MonitorInfo]:
        """List all monitors"""
        monitors = []
        for i, mon in enumerate(self.sct.monitors[1:], 1):  # Skip "all monitors" entry
            monitors.append(MonitorInfo(
                index=i,
                left=mon["left"],
                top=mon["top"],
                width=mon["width"],
                height=mon["height"],
                is_primary=(i == 1)
            ))
        return monitors
    
    # ==================== Input Automation ====================
    
    def _get_mouse_duration(self) -> float:
        """Get mouse movement duration based on speed setting"""
        speeds = {"slow": 0.5, "normal": 0.1, "fast": 0.01, "instant": 0}
        return speeds.get(self._mouse_speed, 0.1)
    
    async def mouse_move(self, x: int, y: int, duration: Optional[float] = None) -> AutomationResult:
        """Move mouse to position"""
        try:
            if not self.config.get("dry_run", False):
                dur = duration if duration is not None else self._get_mouse_duration()
                pyautogui.moveTo(x, y, duration=dur)
                await asyncio.sleep(self.step_delay)
            
            return AutomationResult(success=True, result={"x": x, "y": y})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def mouse_click(
        self,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left",
        clicks: int = 1,
        interval: float = 0.0
    ) -> AutomationResult:
        """Click at position"""
        try:
            screenshot_before = None
            if self.screenshot_on_action:
                screenshot_before = await self.capture_screen()
            
            if not self.config.get("dry_run", False):
                if x is not None and y is not None:
                    pyautogui.moveTo(x, y)
                    await asyncio.sleep(0.05)
                
                pyautogui.click(
                    x=x, y=y,
                    button=button,
                    clicks=clicks,
                    interval=interval
                )
                await asyncio.sleep(self.step_delay)
            
            screenshot_after = None
            if self.screenshot_on_action:
                screenshot_after = await self.capture_screen()
            
            return AutomationResult(
                success=True,
                result={"x": x, "y": y, "button": button, "clicks": clicks},
                screenshot_before=screenshot_before.get("image_base64") if screenshot_before else None,
                screenshot_after=screenshot_after.get("image_base64") if screenshot_after else None
            )
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def mouse_double_click(
        self,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left"
    ) -> AutomationResult:
        """Double click"""
        return await self.mouse_click(x, y, button, clicks=2, interval=0.1)
    
    async def mouse_right_click(
        self,
        x: Optional[int] = None,
        y: Optional[int] = None
    ) -> AutomationResult:
        """Right click"""
        return await self.mouse_click(x, y, button="right")
    
    async def mouse_drag(
        self,
        start_x: int,
        start_y: int,
        end_x: int,
        end_y: int,
        duration: float = 0.5,
        button: str = "left"
    ) -> AutomationResult:
        """Drag from start to end"""
        try:
            if not self.config.get("dry_run", False):
                pyautogui.moveTo(start_x, start_y)
                await asyncio.sleep(0.05)
                pyautogui.dragTo(end_x, end_y, duration=duration, button=button)
                await asyncio.sleep(self.step_delay)
            
            return AutomationResult(success=True, result={
                "start": {"x": start_x, "y": start_y},
                "end": {"x": end_x, "y": end_y}
            })
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def mouse_scroll(self, clicks: int, x: Optional[int] = None, y: Optional[int] = None) -> AutomationResult:
        """Scroll mouse wheel"""
        try:
            if not self.config.get("dry_run", False):
                if x is not None and y is not None:
                    pyautogui.moveTo(x, y)
                    await asyncio.sleep(0.05)
                pyautogui.scroll(clicks)
                await asyncio.sleep(self.step_delay)
            
            return AutomationResult(success=True, result={"clicks": clicks})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def keyboard_type(self, text: str, interval: float = 0.01) -> AutomationResult:
        """Type text"""
        try:
            if not self.config.get("dry_run", False):
                pyautogui.write(text, interval=interval)
                await asyncio.sleep(self.step_delay)
            
            return AutomationResult(success=True, result={"text": text, "length": len(text)})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def keyboard_press(self, key: str, presses: int = 1, interval: float = 0.0) -> AutomationResult:
        """Press key"""
        try:
            if not self.config.get("dry_run", False):
                for _ in range(presses):
                    pyautogui.press(key)
                    if interval > 0:
                        await asyncio.sleep(interval)
                await asyncio.sleep(self.step_delay)
            
            return AutomationResult(success=True, result={"key": key, "presses": presses})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def keyboard_hotkey(self, *keys: str) -> AutomationResult:
        """Press hotkey combination"""
        try:
            if not self.config.get("dry_run", False):
                pyautogui.hotkey(*keys)
                await asyncio.sleep(self.step_delay)
            
            return AutomationResult(success=True, result={"keys": list(keys)})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def keyboard_key_down(self, key: str) -> AutomationResult:
        """Hold key down"""
        try:
            if not self.config.get("dry_run", False):
                pyautogui.keyDown(key)
            return AutomationResult(success=True, result={"key": key})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def keyboard_key_up(self, key: str) -> AutomationResult:
        """Release key"""
        try:
            if not self.config.get("dry_run", False):
                pyautogui.keyUp(key)
            return AutomationResult(success=True, result={"key": key})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    # ==================== Window Management ====================
    
    def list_windows(self, filter_visible: bool = True) -> List[WindowInfo]:
        """List all windows"""
        windows = []
        
        def enum_callback(hwnd, _):
            try:
                if not win32gui.IsWindow(hwnd):
                    return
                
                if filter_visible and not win32gui.IsWindowVisible(hwnd):
                    return
                
                title = win32gui.GetWindowText(hwnd)
                if not title:
                    return
                
                class_name = win32gui.GetClassName(hwnd)
                
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                process_name = ""
                try:
                    import psutil
                    process_name = psutil.Process(pid).name()
                except Exception:
                    pass
                
                rect = win32gui.GetWindowRect(hwnd)
                left, top, right, bottom = rect
                
                placement = win32gui.GetWindowPlacement(hwnd)
                is_minimized = placement[1] == win32con.SW_SHOWMINIMIZED
                is_maximized = placement[1] == win32con.SW_MAXIMIZE
                
                windows.append(WindowInfo(
                    hwnd=hwnd,
                    title=title,
                    class_name=class_name,
                    process_id=pid,
                    process_name=process_name,
                    rect={"left": left, "top": top, "right": right, "bottom": bottom},
                    is_visible=win32gui.IsWindowVisible(hwnd),
                    is_minimized=is_minimized,
                    is_maximized=is_maximized,
                ))
            except Exception:
                pass
        
        win32gui.EnumWindows(enum_callback, None)
        return windows
    
    def find_window(self, title: str, class_name: Optional[str] = None) -> Optional[int]:
        """Find window by title and optionally class name"""
        hwnd = win32gui.FindWindow(class_name, title)
        return hwnd if hwnd else None
    
    def find_windows(self, title_contains: str) -> List[int]:
        """Find windows with title containing string"""
        hwnds = []
        
        def enum_callback(hwnd, _):
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if title_contains.lower() in title.lower():
                    hwnds.append(hwnd)
        
        win32gui.EnumWindows(enum_callback, None)
        return hwnds
    
    async def focus_window(self, hwnd: int) -> AutomationResult:
        """Bring window to front and focus"""
        try:
            if not self.config.get("dry_run", False):
                # Restore if minimized
                placement = win32gui.GetWindowPlacement(hwnd)
                if placement[1] == win32con.SW_SHOWMINIMIZED:
                    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
                    await asyncio.sleep(0.2)
                
                # Bring to front
                win32gui.SetForegroundWindow(hwnd)
                await asyncio.sleep(0.1)
            
            return AutomationResult(success=True, result={"hwnd": hwnd})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def move_window(self, hwnd: int, x: int, y: int, width: Optional[int] = None, height: Optional[int] = None) -> AutomationResult:
        """Move (and optionally resize) window"""
        try:
            if not self.config.get("dry_run", False):
                rect = win32gui.GetWindowRect(hwnd)
                w = width if width is not None else rect[2] - rect[0]
                h = height if height is not None else rect[3] - rect[1]
                
                win32gui.SetWindowPos(
                    hwnd, win32con.HWND_TOP,
                    x, y, w, h,
                    win32con.SWP_SHOWWINDOW
                )
                await asyncio.sleep(self.step_delay)
            
            return AutomationResult(success=True, result={"hwnd": hwnd, "x": x, "y": y})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def resize_window(self, hwnd: int, width: int, height: int) -> AutomationResult:
        """Resize window"""
        return await self.move_window(hwnd, 0, 0, width, height)
    
    async def minimize_window(self, hwnd: int) -> AutomationResult:
        """Minimize window"""
        try:
            if not self.config.get("dry_run", False):
                win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
                await asyncio.sleep(self.step_delay)
            return AutomationResult(success=True, result={"hwnd": hwnd})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def maximize_window(self, hwnd: int) -> AutomationResult:
        """Maximize window"""
        try:
            if not self.config.get("dry_run", False):
                win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
                await asyncio.sleep(self.step_delay)
            return AutomationResult(success=True, result={"hwnd": hwnd})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    async def close_window(self, hwnd: int) -> AutomationResult:
        """Close window"""
        try:
            if not self.config.get("dry_run", False):
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                await asyncio.sleep(self.step_delay)
            return AutomationResult(success=True, result={"hwnd": hwnd})
        except Exception as e:
            return AutomationResult(success=False, error=str(e))
    
    def get_window_info(self, hwnd: int) -> Optional[WindowInfo]:
        """Get detailed window info"""
        try:
            title = win32gui.GetWindowText(hwnd)
            class_name = win32gui.GetClassName(hwnd)
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            
            process_name = ""
            try:
                import psutil
                process_name = psutil.Process(pid).name()
            except Exception:
                pass
            
            rect = win32gui.GetWindowRect(hwnd)
            placement = win32gui.GetWindowPlacement(hwnd)
            
            return WindowInfo(
                hwnd=hwnd,
                title=title,
                class_name=class_name,
                process_id=pid,
                process_name=process_name,
                rect={"left": rect[0], "top": rect[1], "right": rect[2], "bottom": rect[3]},
                is_visible=win32gui.IsWindowVisible(hwnd),
                is_minimized=placement[1] == win32con.SW_SHOWMINIMIZED,
                is_maximized=placement[1] == win32con.SW_MAXIMIZE,
            )
        except Exception:
            return None
    
    # ==================== Process Management ====================
    
    def list_processes(self) -> List[Dict[str, Any]]:
        """List running processes"""
        import psutil
        processes = []
        for proc in psutil.process_iter(['pid', 'name', 'exe', 'cpu_percent', 'memory_percent']):
            try:
                info = proc.info
                processes.append(info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return processes
    
    def get_process_info(self, pid: int) -> Optional[Dict[str, Any]]:
        """Get process info"""
        import psutil
        try:
            proc = psutil.Process(pid)
            return proc.as_dict(attrs=['pid', 'name', 'exe', 'cmdline', 'cpu_percent', 'memory_percent', 'create_time'])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None
    
    async def execute_command(self, command: str, cwd: Optional[str] = None, shell: bool = True) -> Dict[str, Any]:
        """Execute shell command"""
        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                cwd=cwd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                shell=shell
            )
            stdout, stderr = await proc.communicate()
            
            return {
                "returncode": proc.returncode,
                "stdout": stdout.decode('utf-8', errors='replace'),
                "stderr": stderr.decode('utf-8', errors='replace'),
            }
        except Exception as e:
            return {"returncode": -1, "stdout": "", "stderr": str(e)}
    
    # ==================== System Info ====================
    
    def get_system_info(self) -> Dict[str, Any]:
        """Get system information"""
        import psutil
        import platform
        
        return {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "cpu_count": psutil.cpu_count(),
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory": {
                "total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
                "available_gb": round(psutil.virtual_memory().available / (1024**3), 2),
                "percent": psutil.virtual_memory().percent,
            },
            "disk": {
                "total_gb": round(psutil.disk_usage('C:\\').total / (1024**3), 2),
                "free_gb": round(psutil.disk_usage('C:\\').free / (1024**3), 2),
            },
            "boot_time": psutil.boot_time(),
        }
    
    # ==================== High-level Actions ====================
    
    async def execute_action(self, action: AutomationAction) -> AutomationResult:
        """Execute high-level automation action"""
        action_name = action.action.lower()
        params = action.params
        
        # Map action names to methods
        action_map = {
            "mouse_move": self.mouse_move,
            "mouse_click": self.mouse_click,
            "mouse_double_click": self.mouse_double_click,
            "mouse_right_click": self.mouse_right_click,
            "mouse_drag": self.mouse_drag,
            "mouse_scroll": self.mouse_scroll,
            "keyboard_type": self.keyboard_type,
            "keyboard_press": self.keyboard_press,
            "keyboard_hotkey": self.keyboard_hotkey,
            "keyboard_key_down": self.keyboard_key_down,
            "keyboard_key_up": self.keyboard_key_up,
            "focus_window": self.focus_window,
            "move_window": self.move_window,
            "resize_window": self.resize_window,
            "minimize_window": self.minimize_window,
            "maximize_window": self.maximize_window,
            "close_window": self.close_window,
            "capture_screen": self.capture_screen,
            "capture_window": self.capture_window,
            "list_windows": lambda **k: AutomationResult(success=True, result={"windows": [w.model_dump() for w in self.list_windows()]}),
            "execute_command": lambda cmd, **k: AutomationResult(success=True, result=asyncio.run(self.execute_command(cmd, **k))),
        }
        
        if action_name not in action_map:
            return AutomationResult(success=False, error=f"Unknown action: {action_name}")
        
        # Extract parameters
        method = action_map[action_name]
        import inspect
        sig = inspect.signature(method)
        filtered_params = {k: v for k, v in params.items() if k in sig.parameters}
        
        return await method(**filtered_params)
    
    async def execute_sequence(self, actions: List[AutomationAction]) -> List[AutomationResult]:
        """Execute sequence of actions"""
        results = []
        for action in actions:
            result = await self.execute_action(action)
            results.append(result)
            if not result.success:
                logger.warning(f"Action {action.action} failed: {result.error}")
                if self.config.get("stop_on_error", True):
                    break
        return results


async def main():
    """Test automation executor"""
    config = {
        "step_delay_ms": 100,
        "screenshot_on_action": True,
        "dry_run": True,  # Set False for real actions
    }
    
    executor = AutomationExecutor(config)
    await executor.initialize()
    
    # Test listing windows
    windows = executor.list_windows()
    print(f"Found {len(windows)} windows")
    for w in windows[:5]:
        print(f"  {w.title} ({w.process_name})")
    
    # Test screen capture
    result = await executor.capture_screen()
    print(f"Captured screen: {result['width']}x{result['height']}")
    
    # Test mouse move (dry run)
    result = await executor.mouse_move(100, 100)
    print(f"Mouse move: {result.success}")
    
    await executor.shutdown()


if __name__ == "__main__":
    asyncio.run(main())