"""
Notifications Module
Handles desktop notifications, CAPTCHA alerts, and webhook notifications
"""

import asyncio
import json
import platform
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

import httpx
from loguru import logger
from pydantic import BaseModel


class NotificationPriority(Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationAction(BaseModel):
    label: str
    action: str  # callback identifier
    primary: bool = False


class Notification(BaseModel):
    id: str
    title: str
    body: str
    priority: NotificationPriority = NotificationPriority.NORMAL
    icon: Optional[str] = None
    actions: List[NotificationAction] = []
    persistent: bool = False
    sound: bool = True
    timeout: Optional[int] = None  # milliseconds, None = no timeout
    metadata: Dict[str, Any] = {}
    created_at: datetime = field(default_factory=datetime.now)
    clicked: bool = False
    dismissed: bool = False


class NotificationBackend(ABC):
    """Abstract notification backend"""
    
    @abstractmethod
    async def send(self, notification: Notification) -> bool:
        pass
    
    @abstractmethod
    async def close(self, notification_id: str) -> bool:
        pass
    
    @abstractmethod
    async def get_history(self, limit: int = 100) -> List[Notification]:
        pass


class DesktopNotificationBackend(NotificationBackend):
    """Native desktop notifications using plyer or platform-specific APIs"""
    
    def __init__(self):
        self._history: List[Notification] = []
        self._callbacks: Dict[str, Callable] = {}
        self._initialize_backend()
    
    def _initialize_backend(self):
        """Initialize platform-specific notification system"""
        system = platform.system()
        if system == "Windows":
            try:
                import win10toast
                self._toaster = win10toast.ToastNotifier()
                self._backend_type = "win10toast"
            except ImportError:
                logger.warning("win10toast not available, using fallback")
                self._backend_type = "fallback"
        elif system == "Darwin":
            try:
                import subprocess
                self._backend_type = "osascript"
            except ImportError:
                self._backend_type = "fallback"
        elif system == "Linux":
            try:
                import subprocess
                # Check for notify-send
                result = subprocess.run(["which", "notify-send"], capture_output=True)
                if result.returncode == 0:
                    self._backend_type = "notify_send"
                else:
                    self._backend_type = "fallback"
            except Exception:
                self._backend_type = "fallback"
        else:
            self._backend_type = "fallback"
        
        logger.info(f"Notification backend: {self._backend_type}")
    
    async def send(self, notification: Notification) -> bool:
        try:
            if self._backend_type == "win10toast":
                return await self._send_windows(notification)
            elif self._backend_type == "osascript":
                return await self._send_macos(notification)
            elif self._backend_type == "notify_send":
                return await self._send_linux(notification)
            else:
                return await self._send_fallback(notification)
        except Exception as e:
            logger.error(f"Failed to send notification: {e}")
            return False
    
    async def _send_windows(self, notification: Notification) -> bool:
        """Send Windows toast notification"""
        try:
            # Use win10toast for simple notifications
            duration = notification.timeout / 1000 if notification.timeout else 10
            
            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self._toaster.show_toast(
                    notification.title,
                    notification.body,
                    duration=int(duration),
                    icon_path=None,
                    threaded=True
                )
            )
            
            self._history.append(notification)
            return True
        except Exception as e:
            logger.error(f"Windows notification failed: {e}")
            return False
    
    async def _send_macos(self, notification: Notification) -> bool:
        """Send macOS notification via osascript"""
        try:
            script = f'''
            display notification "{notification.body}" with title "{notification.title}"
            '''
            if notification.sound:
                script += ' sound name "default"'
            
            proc = await asyncio.create_subprocess_exec(
                "osascript", "-e", script,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            await proc.communicate()
            
            self._history.append(notification)
            return True
        except Exception as e:
            logger.error(f"macOS notification failed: {e}")
            return False
    
    async def _send_linux(self, notification: Notification) -> bool:
        """Send Linux notification via notify-send"""
        try:
            cmd = ["notify-send", notification.title, notification.body]
            
            if notification.icon:
                cmd.extend(["-i", notification.icon])
            
            if notification.timeout:
                cmd.extend(["-t", str(notification.timeout)])
            
            if notification.priority == NotificationPriority.CRITICAL:
                cmd.extend(["-u", "critical"])
            elif notification.priority == NotificationPriority.HIGH:
                cmd.extend(["-u", "normal"])
            elif notification.priority == NotificationPriority.LOW:
                cmd.extend(["-u", "low"])
            
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            await proc.communicate()
            
            self._history.append(notification)
            return True
        except Exception as e:
            logger.error(f"Linux notification failed: {e}")
            return False
    
    async def _send_fallback(self, notification: Notification) -> bool:
        """Fallback: log notification"""
        logger.info(f"NOTIFICATION: {notification.title} - {notification.body}")
        self._history.append(notification)
        return True
    
    async def close(self, notification_id: str) -> bool:
        # Most desktop notification systems don't support closing
        # but we can mark as dismissed
        for n in self._history:
            if n.id == notification_id:
                n.dismissed = True
                return True
        return False
    
    async def get_history(self, limit: int = 100) -> List[Notification]:
        return self._history[-limit:]
    
    def register_action_callback(self, action: str, callback: Callable):
        """Register callback for notification actions"""
        self._callbacks[action] = callback
    
    async def trigger_action(self, notification_id: str, action: str):
        """Trigger action callback"""
        if action in self._callbacks:
            try:
                await self._callbacks[action](notification_id)
            except Exception as e:
                logger.error(f"Action callback failed: {e}")


class WebhookNotificationBackend(NotificationBackend):
    """Webhook notification backend for remote notifications"""
    
    def __init__(self, webhook_url: str, headers: Dict[str, str] = None):
        self.webhook_url = webhook_url
        self.headers = headers or {}
        self.headers.setdefault("Content-Type", "application/json")
        self._history: List[Notification] = []
        self._client = httpx.AsyncClient(timeout=10.0)
    
    async def send(self, notification: Notification) -> bool:
        try:
            payload = notification.model_dump(mode="json")
            response = await self._client.post(
                self.webhook_url,
                json=payload,
                headers=self.headers
            )
            response.raise_for_status()
            
            self._history.append(notification)
            return True
        except Exception as e:
            logger.error(f"Webhook notification failed: {e}")
            return False
    
    async def close(self, notification_id: str) -> bool:
        # Webhooks typically don't support closing
        for n in self._history:
            if n.id == notification_id:
                n.dismissed = True
                return True
        return False
    
    async def get_history(self, limit: int = 100) -> List[Notification]:
        return self._history[-limit:]
    
    async def close_client(self):
        await self._client.aclose()


class NotificationManager:
    """Main notification manager coordinating multiple backends"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.backends: List[NotificationBackend] = []
        self._history: List[Notification] = []
        self._action_handlers: Dict[str, Callable] = {}
        
        # Initialize backends
        self._init_backends()
        
        # CAPTCHA-specific settings
        self.captcha_config = config.get("captcha", {})
        self.captcha_sound = self.captcha_config.get("sound", True)
        self.captcha_persistent = self.captcha_config.get("persistent", True)
        self.captcha_action = self.captcha_config.get("action_button", "Resume Autopilot")
        self.captcha_timeout = self.captcha_config.get("timeout_seconds")
    
    def _init_backends(self):
        """Initialize notification backends from config"""
        # Desktop notifications = ["native", "webhook"]
        backends_config = self.config.get("backends", ["native"])
        
        if "native" in backends_config:
            self.backends.append(DesktopNotificationBackend())
        
        webhook_url = self.config.get("webhook_url")
        if "webhook" in backends_config and webhook_url:
            headers = self.config.get("webhook_headers", {})
            self.backends.append(WebhookNotificationBackend(webhook_url, headers))
        
        if not self.backends:
            self.backends.append(DesktopNotificationBackend())
    
    async def send(
        self,
        title: str,
        body: str,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        actions: List[NotificationAction] = None,
        persistent: bool = False,
        sound: bool = True,
        timeout: Optional[int] = None,
        icon: Optional[str] = None,
        metadata: Dict[str, Any] = None
    ) -> Notification:
        """Send notification through all backends"""
        import uuid
        
        notification = Notification(
            id=str(uuid.uuid4()),
            title=title,
            body=body,
            priority=priority,
            actions=actions or [],
            persistent=persistent,
            sound=sound,
            timeout=timeout,
            icon=icon,
            metadata=metadata or {}
        )
        
        # Send to all backends
        results = await asyncio.gather(
            *[backend.send(notification) for backend in self.backends],
            return_exceptions=True
        )
        
        success = any(r is True for r in results)
        
        if success:
            self._history.append(notification)
            logger.debug(f"Notification sent: {title}")
        else:
            logger.warning(f"Notification failed: {title}")
        
        return notification
    
    async def send_captcha_alert(
        self,
        app_name: str,
        captcha_type: str,
        confidence: float,
        screenshot_base64: str,
        on_resume: Callable
    ) -> Notification:
        """Send CAPTCHA detection alert"""
        actions = [
            NotificationAction(
                label=self.captcha_action,
                action="autopilot_resume",
                primary=True
            ),
            NotificationAction(
                label="Open Browser",
                action="open_browser"
            ),
            NotificationAction(
                label="Dismiss",
                action="dismiss_captcha"
            )
        ]
        
        notification = await self.send(
            title="🤖 CAPTCHA Detected",
            body=f"Autopilot paused: {captcha_type} detected in {app_name} (confidence: {confidence:.0%})",
            priority=NotificationPriority.HIGH,
            actions=actions,
            persistent=self.captcha_persistent,
            sound=self.captcha_sound,
            timeout=self.captcha_timeout * 1000 if self.captcha_timeout else None,
            metadata={
                "type": "captcha",
                "app_name": app_name,
                "captcha_type": captcha_type,
                "confidence": confidence,
                "screenshot": screenshot_base64,
                "on_resume": "autopilot_resume"
            }
        )
        
        # Register action handlers
        self._action_handlers[f"autopilot_resume_{notification.id}"] = on_resume
        self._action_handlers[f"open_browser_{notification.id}"] = lambda: self._open_browser(app_name)
        self._action_handlers[f"dismiss_captcha_{notification.id}"] = lambda: self._dismiss_captcha(notification.id)
        
        # Register with backends that support actions
        for backend in self.backends:
            if hasattr(backend, 'register_action_callback'):
                for action in actions:
                    backend.register_action_callback(
                        action.action,
                        lambda n_id=notification.id, a=action.action: self._handle_action(n_id, a)
                    )
        
        return notification
    
    async def _handle_action(self, notification_id: str, action: str):
        """Handle notification action"""
        handler_key = f"{action}_{notification_id}"
        if handler_key in self._action_handlers:
            try:
                await self._action_handlers[handler_key]()
                # Mark notification as clicked
                for n in self._history:
                    if n.id == notification_id:
                        n.clicked = True
                        break
            except Exception as e:
                logger.error(f"Action handler failed: {e}")
    
    def _open_browser(self, app_name: str):
        """Open browser to relevant page"""
        import webbrowser
        webbrowser.open("https://google.com")  # Would open the actual URL in real implementation
    
    def _dismiss_captcha(self, notification_id: str):
        """Dismiss CAPTCHA notification"""
        for n in self._history:
            if n.id == notification_id:
                n.dismissed = True
                break
    
    async def notify_permission_request(
        self,
        capability: str,
        app_name: str,
        on_allow: Callable,
        on_deny: Callable
    ) -> Notification:
        """Send permission request notification"""
        actions = [
            NotificationAction(label="Allow", action="allow", primary=True),
            NotificationAction(label="Deny", action="deny"),
            NotificationAction(label="Allow Once", action="allow_once")
        ]
        
        notification = await self.send(
            title="🔐 Permission Request",
            body=f"{app_name} wants to use {capability}",
            priority=NotificationPriority.NORMAL,
            actions=actions,
            persistent=True,
            sound=True,
            timeout=30000,  # 30 seconds
            metadata={"type": "permission", "capability": capability, "app_name": app_name}
        )
        
        self._action_handlers[f"allow_{notification.id}"] = on_allow
        self._action_handlers[f"deny_{notification.id}"] = on_deny
        self._action_handlers[f"allow_once_{notification.id}"] = lambda: on_allow(once=True)
        
        return notification
    
    async def notify_autopilot_completed(self, task_id: str, task_description: str):
        """Notify autopilot task completion"""
        await self.send(
            title="✅ Autopilot Completed",
            body=f"Task completed: {task_description}",
            priority=NotificationPriority.NORMAL,
            sound=True,
            metadata={"type": "autopilot_completed", "task_id": task_id}
        )
    
    async def notify_autopilot_failed(self, task_id: str, task_description: str, error: str):
        """Notify autopilot task failure"""
        await self.send(
            title="❌ Autopilot Failed",
            body=f"Task failed: {task_description}\nError: {error}",
            priority=NotificationPriority.HIGH,
            sound=True,
            persistent=True,
            metadata={"type": "autopilot_failed", "task_id": task_id, "error": error}
        )
    
    async def notify_autopilot_paused(self, task_id: str, reason: str):
        """Notify autopilot paused"""
        await self.send(
            title="⏸️ Autopilot Paused",
            body=f"Autopilot paused: {reason}",
            priority=NotificationPriority.NORMAL,
            sound=False,
            metadata={"type": "autopilot_paused", "task_id": task_id, "reason": reason}
        )
    
    async def notify_config_changed(self, setting: str, old_value: Any, new_value: Any):
        """Notify configuration change"""
        await self.send(
            title="⚙️ Configuration Changed",
            body=f"{setting}: {old_value} → {new_value}",
            priority=NotificationPriority.LOW,
            sound=False,
            metadata={"type": "config_changed", "setting": setting}
        )
    
    async def get_history(self, limit: int = 100) -> List[Notification]:
        """Get notification history"""
        all_history = []
        for backend in self.backends:
            all_history.extend(await backend.get_history(limit))
        
        # Deduplicate by ID
        seen = set()
        unique = []
        for n in all_history:
            if n.id not in seen:
                seen.add(n.id)
                unique.append(n)
        
        # Sort by creation time, newest first
        unique.sort(key=lambda n: n.created_at, reverse=True)
        return unique[:limit]
    
    async def clear_history(self):
        """Clear notification history"""
        self._history.clear()
        for backend in self.backends:
            if hasattr(backend, '_history'):
                backend._history.clear()
    
    async def shutdown(self):
        """Shutdown notification manager"""
        for backend in self.backends:
            if hasattr(backend, 'close_client'):
                await backend.close_client()


async def main():
    """Test notification manager"""
    config = {
        "backends": ["native"],
        "captcha": {
            "sound": True,
            "persistent": True,
            "action_button": "Resume Autopilot"
        }
    }
    
    manager = NotificationManager(config)
    
    # Test basic notification
    await manager.send(
        title="Test Notification",
        body="This is a test notification from PC Pilot",
        priority=NotificationPriority.NORMAL
    )
    
    # Test CAPTCHA alert
    await manager.send_captcha_alert(
        app_name="Chrome",
        captcha_type="recaptcha_v2",
        confidence=0.92,
        screenshot_base64="",
        on_resume=lambda: print("Resume called!")
    )
    
    await asyncio.sleep(2)
    print("Notifications sent")


if __name__ == "__main__":
    asyncio.run(main())