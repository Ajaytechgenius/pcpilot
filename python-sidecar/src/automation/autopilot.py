"""
Autopilot Engine Module
Main autopilot loop that plans, executes, and verifies actions
"""

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Callable, Awaitable
from uuid import uuid4

from loguru import logger
from pydantic import BaseModel

from .executor import AutomationExecutor, AutomationAction, AutomationResult
from ..ai.vision import VisionEngine, VisionResult, CaptchaDetection
from ..ai.providers import ProviderRegistry, ChatRequest, Message
from ..safety.validator import SafetyValidator, ValidationResult


class AutopilotState(Enum):
    IDLE = "idle"
    PLANNING = "planning"
    EXECUTING = "executing"
    VERIFYING = "verifying"
    PAUSED = "paused"
    CAPTCHA_WAIT = "captcha_wait"
    COMPLETED = "completed"
    FAILED = "failed"


class StepStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class AutopilotStep:
    id: str
    description: str
    action: Optional[str] = None
    params: Dict[str, Any] = field(default_factory=dict)
    status: StepStatus = StepStatus.PENDING
    screenshot_before: Optional[str] = None
    screenshot_after: Optional[str] = None
    result: Optional[AutomationResult] = None
    error: Optional[str] = None
    retry_count: int = 0
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None


@dataclass
class AutopilotTask:
    id: str
    goal: str
    steps: List[AutopilotStep] = field(default_factory=list)
    current_step_index: int = 0
    state: AutopilotState = AutopilotState.IDLE
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class Planner(ABC):
    """Abstract planner interface"""
    
    @abstractmethod
    async def create_plan(self, goal: str, context: Dict[str, Any]) -> List[AutopilotStep]:
        pass
    
    @abstractmethod
    async def replan(self, task: AutopilotTask, failed_step: AutopilotStep, context: Dict[str, Any]) -> List[AutopilotStep]:
        pass


class LLMPlanner(Planner):
    """LLM-based planner using AI provider"""
    
    def __init__(self, provider_registry: ProviderRegistry, config: Dict[str, Any]):
        self.provider_registry = provider_registry
        self.config = config
        self.model = config.get("planner_model", "auto")
        self.temperature = config.get("planner_temperature", 0.3)
        self.max_tokens = config.get("planner_max_tokens", 4096)
    
    async def create_plan(self, goal: str, context: Dict[str, Any]) -> List[AutopilotStep]:
        """Create execution plan from goal"""
        system_prompt = self._get_system_prompt()
        
        context_str = json.dumps(context, indent=2, default=str)
        
        user_prompt = f"""Goal: {goal}

Current Context:
{context_str}

Create a step-by-step plan to achieve the goal. Each step should be a specific action that can be executed by the automation system.

Available actions:
- mouse_click: Click at coordinates (x, y) or on element
- mouse_move: Move mouse to coordinates
- mouse_drag: Drag from start to end
- mouse_scroll: Scroll at position
- keyboard_type: Type text
- keyboard_press: Press key (Enter, Tab, Escape, etc.)
- keyboard_hotkey: Press key combination (ctrl+c, alt+tab, etc.)
- focus_window: Focus window by title/process
- capture_screen: Take screenshot
- capture_window: Capture specific window
- execute_command: Run shell command
- wait: Wait for specified milliseconds

Respond with JSON array of steps:
[
  {{"description": "Step description", "action": "action_name", "params": {{...}}}},
  ...
]"""
        
        request = ChatRequest(
            model=self.model,
            messages=[
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens
        )
        
        try:
            provider = self.provider_registry.get_provider("openrouter") or self.provider_registry.get_default_provider()
            if not provider:
                raise RuntimeError("No AI provider available for planning")
            
            response = await provider.chat(request)
            
            # Parse JSON from response
            plan_data = self._extract_json(response.content)
            
            steps = []
            for i, step_data in enumerate(plan_data):
                steps.append(AutopilotStep(
                    id=f"step-{i}-{uuid4().hex[:8]}",
                    description=step_data.get("description", ""),
                    action=step_data.get("action"),
                    params=step_data.get("params", {})
                ))
            
            return steps
            
        except Exception as e:
            logger.error(f"Planning failed: {e}")
            # Return fallback plan
            return self._fallback_plan(goal)
    
    async def replan(self, task: AutopilotTask, failed_step: AutopilotStep, context: Dict[str, Any]) -> List[AutopilotStep]:
        """Replan after failure"""
        context["failed_step"] = {
            "description": failed_step.description,
            "action": failed_step.action,
            "params": failed_step.params,
            "error": failed_step.error
        }
        context["completed_steps"] = [
            {"description": s.description, "action": s.action, "result": "success" if s.status == StepStatus.COMPLETED else "failed"}
            for s in task.steps[:task.current_step_index]
        ]
        
        return await self.create_plan(f"Recover from failure and continue: {task.goal}", context)
    
    def _get_system_prompt(self) -> str:
        return """You are an expert PC automation planner. Create detailed, executable plans for controlling a Windows computer.
Break down complex goals into simple, atomic actions. Each action must be one of the available automation actions.
Be specific with coordinates, text, and parameters. Consider error handling and verification steps.
Return ONLY valid JSON array."""
    
    def _extract_json(self, text: str) -> List[Dict[str, Any]]:
        """Extract JSON array from LLM response"""
        import re
        # Find JSON array in response
        match = re.search(r'\[.*\]', text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        # Try to parse entire response
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return []
    
    def _fallback_plan(self, goal: str) -> List[AutopilotStep]:
        """Fallback plan when LLM planning fails"""
        return [
            AutopilotStep(
                id=f"fallback-{uuid4().hex[:8]}",
                description=f"Manual intervention needed for: {goal}",
                action="wait",
                params={"ms": 5000}
            )
        ]


class Verifier(ABC):
    """Abstract verifier interface"""
    
    @abstractmethod
    async def verify(self, step: AutopilotStep, result: AutomationResult, context: Dict[str, Any]) -> bool:
        pass


class VisionVerifier(Verifier):
    """Vision-based verification using AI vision"""
    
    def __init__(self, vision_engine: VisionEngine, config: Dict[str, Any]):
        self.vision_engine = vision_engine
        self.config = config
        self.confidence_threshold = config.get("vision_confidence_threshold", 0.85)
    
    async def verify(self, step: AutopilotStep, result: AutomationResult, context: Dict[str, Any]) -> bool:
        """Verify action result using vision"""
        if not step.screenshot_after or not result.success:
            return result.success
        
        try:
            verification_prompt = f"""Verify if this action was successful:
Action: {step.action}
Description: {step.description}
Parameters: {json.dumps(step.params)}

Compare the before and after screenshots. Has the expected change occurred?
Respond with only: SUCCESS or FAILURE"""
            
            vision_result = await self.vision_engine.analyze(
                step.screenshot_after,
                verification_prompt
            )
            
            confidence = vision_result.confidence
            is_success = "SUCCESS" in vision_result.result.get("result", "").upper()
            
            return is_success and confidence >= self.confidence_threshold
            
        except Exception as e:
            logger.warning(f"Vision verification failed: {e}")
            return result.success


class CaptchaHandler:
    """Handles CAPTCHA detection and user notification"""
    
    def __init__(self, vision_engine: VisionEngine, config: Dict[str, Any], notifier: 'Notifier'):
        self.vision_engine = vision_engine
        self.config = config
        self.notifier = notifier
        self.enabled = config.get("pause_on_captcha", True)
        self.confidence_threshold = config.get("captcha_detection_confidence", 0.85)
        self.auto_resume = config.get("auto_resume_after_captcha", False)
    
    async def check_for_captcha(self, screenshot_base64: str) -> Optional[CaptchaDetection]:
        """Check screenshot for CAPTCHA"""
        return await self.vision_engine.detect_captcha(screenshot_base64)
    
    async def handle_captcha(self, detection: CaptchaDetection, task: AutopilotTask) -> bool:
        """Handle detected CAPTCHA"""
        logger.warning(f"CAPTCHA detected: {detection.captcha_type} (confidence: {detection.confidence:.2f})")
        
        # Pause autopilot
        task.state = AutopilotState.CAPTCHA_WAIT
        
        # Notify user
        await self.notifier.notify_captcha(detection)
        
        if self.auto_resume:
            # Wait for user to solve (poll for resolution)
            return await self._wait_for_captcha_resolution(detection)
        
        # Wait for manual resume signal
        return await self._wait_for_resume_signal()
    
    async def _wait_for_captcha_resolution(self, detection: CaptchaDetection) -> bool:
        """Poll for CAPTCHA resolution"""
        max_wait = 300  # 5 minutes
        poll_interval = 5
        waited = 0
        
        while waited < max_wait:
            await asyncio.sleep(poll_interval)
            waited += poll_interval
            
            # Would re-capture and check here
            # For now, just wait
            logger.info(f"Waiting for CAPTCHA resolution... ({waited}s)")
        
        return False
    
    async def _wait_for_resume_signal(self) -> bool:
        """Wait for user to click resume"""
        # This would be implemented with an event/queue
        # For now, return False to indicate manual intervention needed
        return False


class Notifier:
    """Notification system for autopilot events"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.desktop_notifications = config.get("notifications", {}).get("enabled", True)
    
    async def notify_captcha(self, detection: CaptchaDetection):
        """Notify user about CAPTCHA"""
        message = f"CAPTCHA detected: {detection.captcha_type} (confidence: {detection.confidence:.0%})"
        
        if self.desktop_notifications:
            await self._send_desktop_notification(
                title="PC Pilot - CAPTCHA Detected",
                message=message,
                action_button="Resume Autopilot"
            )
        
        logger.warning(message)
    
    async def notify_autopilot_paused(self, task: AutopilotTask, reason: str):
        """Notify autopilot paused"""
        await self._send_desktop_notification(
            title="PC Pilot - Autopilot Paused",
            message=f"Task paused: {reason}",
            action_button="View Details"
        )
    
    async def notify_autopilot_completed(self, task: AutopilotTask):
        """Notify autopilot completed"""
        await self._send_desktop_notification(
            title="PC Pilot - Task Completed",
            message=f"Goal achieved: {task.goal[:100]}",
            action_button="View Results"
        )
    
    async def notify_autopilot_failed(self, task: AutopilotTask, error: str):
        """Notify autopilot failed"""
        await self._send_desktop_notification(
            title="PC Pilot - Task Failed",
            message=f"Error: {error[:200]}",
            action_button="View Logs"
        )
    
    async def _send_desktop_notification(self, title: str, message: str, action_button: str = None):
        """Send desktop notification"""
        # This would use platform-specific notification APIs
        # For Windows: win10toast or similar
        # For now, just log
        logger.info(f"NOTIFICATION: {title} - {message}")


class AutopilotEngine:
    """Main autopilot engine coordinating planning, execution, and verification"""
    
    def __init__(
        self,
        executor: AutomationExecutor,
        vision_engine: VisionEngine,
        provider_registry: ProviderRegistry,
        safety_validator: SafetyValidator,
        config: Dict[str, Any]
    ):
        self.executor = executor
        self.vision_engine = vision_engine
        self.provider_registry = provider_registry
        self.safety_validator = safety_validator
        self.config = config
        
        # Components
        self.planner = LLMPlanner(provider_registry, config.get("autopilot", {}))
        self.verifier = VisionVerifier(vision_engine, config.get("autopilot", {}))
        self.captcha_handler = CaptchaHandler(vision_engine, config.get("autopilot", {}), Notifier(config))
        self.notifier = Notifier(config)
        
        # State
        self.current_task: Optional[AutopilotTask] = None
        self.task_history: List[AutopilotTask] = []
        self._running = False
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # Not paused initially
        self._stop_event = asyncio.Event()
        self._callbacks: Dict[str, List[Callable]] = {
            "step_started": [],
            "step_completed": [],
            "step_failed": [],
            "task_completed": [],
            "task_failed": [],
            "captcha_detected": [],
        }
    
    def on(self, event: str, callback: Callable):
        """Register event callback"""
        if event in self._callbacks:
            self._callbacks[event].append(callback)
    
    async def start_task(self, goal: str, context: Optional[Dict[str, Any]] = None) -> AutopilotTask:
        """Start a new autopilot task"""
        if self._running:
            raise RuntimeError("Autopilot already running")
        
        self._running = True
        self._stop_event.clear()
        self._pause_event.set()
        
        task = AutopilotTask(
            id=f"task-{uuid4().hex[:12]}",
            goal=goal,
            metadata=context or {}
        )
        
        self.current_task = task
        self.task_history.append(task)
        
        logger.info(f"Starting autopilot task: {goal}")
        
        # Run task in background
        asyncio.create_task(self._run_task(task))
        
        return task
    
    async def _run_task(self, task: AutopilotTask):
        """Main task execution loop"""
        try:
            # Planning phase
            task.state = AutopilotState.PLANNING
            await self._emit("task_planning", task)
            
            context = await self._gather_context()
            task.steps = await self.planner.create_plan(task.goal, context)
            
            logger.info(f"Created plan with {len(task.steps)} steps")
            
            # Execution phase
            task.state = AutopilotState.EXECUTING
            
            for i, step in enumerate(task.steps):
                if self._stop_event.is_set():
                    task.state = AutopilotState.FAILED
                    task.error = "Stopped by user"
                    break
                
                # Wait if paused
                await self._pause_event.wait()
                
                task.current_step_index = i
                step = task.steps[i]
                step.status = StepStatus.IN_PROGRESS
                step.started_at = time.time()
                
                await self._emit("step_started", step)
                
                # Execute step
                success = await self._execute_step(task, step)
                
                if not success:
                    # Handle failure
                    if step.retry_count < self.config.get("autopilot", {}).get("max_retries", 3):
                        step.retry_count += 1
                        step.status = StepStatus.PENDING
                        i -= 1  # Retry same step
                        await asyncio.sleep(self.config.get("autopilot", {}).get("retry_delay_seconds", 2))
                        continue
                    
                    # Replan if enabled
                    if self.config.get("autopilot", {}).get("replan_on_failure", True):
                        await self._replan_and_continue(task, step)
                        continue
                    
                    task.state = AutopilotState.FAILED
                    task.error = step.error or f"Step failed: {step.description}"
                    break
                
                step.status = StepStatus.COMPLETED
                step.completed_at = time.time()
                await self._emit("step_completed", step)
                
                # Small delay between steps
                await asyncio.sleep(self.config.get("autopilot", {}).get("step_delay_ms", 500) / 1000)
            
            # Check completion
            if task.state == AutopilotState.EXECUTING:
                task.state = AutopilotState.COMPLETED
                task.completed_at = time.time()
                await self.notifier.notify_autopilot_completed(task)
                await self._emit("task_completed", task)
            
        except Exception as e:
            logger.error(f"Autopilot task failed: {e}")
            task.state = AutopilotState.FAILED
            task.error = str(e)
            task.completed_at = time.time()
            await self.notifier.notify_autopilot_failed(task, str(e))
            await self._emit("task_failed", task)
        finally:
            self._running = False
            self.current_task = None
    
    async def _execute_step(self, task: AutopilotTask, step: AutopilotStep) -> bool:
        """Execute a single step"""
        try:
            # Capture screenshot before action
            if self.config.get("autopilot", {}).get("screenshot_before_action", True):
                screen_result = await self.executor.capture_screen()
                step.screenshot_before = screen_result.get("image_base64")
            
            # Check for CAPTCHA before action
            if step.screenshot_before:
                captcha = await self.captcha_handler.check_for_captcha(step.screenshot_before)
                if captcha and captcha.confidence >= self.captcha_handler.confidence_threshold:
                    await self._emit("captcha_detected", captcha)
                    handled = await self.captcha_handler.handle_captcha(captcha, task)
                    if not handled:
                        step.error = "CAPTCHA requires manual resolution"
                        return False
            
            # Safety validation
            if step.action:
                allowed, reason = await self.safety_validator.validate_action(step.action, step.params)
                if not allowed:
                    step.error = f"Safety check failed: {reason}"
                    return False
            
            # Execute action
            if step.action:
                action = AutomationAction(
                    action=step.action,
                    params=step.params,
                    dry_run=self.config.get("autopilot", {}).get("dry_run_by_default", False)
                )
                result = await self.executor.execute_action(action)
                step.result = result
                
                if not result.success:
                    step.error = result.error
                    return False
            
            # Capture screenshot after action
            if self.config.get("autopilot", {}).get("screenshot_after_action", True):
                screen_result = await self.executor.capture_screen()
                step.screenshot_after = screen_result.get("image_base64")
            
            # Verify action
            if self.config.get("autopilot", {}).get("verify_actions", True) and step.action:
                verified = await self.verifier.verify(step, step.result or AutomationResult(success=True), await self._gather_context())
                if not verified:
                    step.error = "Action verification failed"
                    return False
            
            return True
            
        except Exception as e:
            step.error = str(e)
            logger.error(f"Step execution failed: {e}")
            return False
    
    async def _replan_and_continue(self, task: AutopilotTask, failed_step: AutopilotStep):
        """Replan after step failure"""
        logger.info("Replanning after failure...")
        task.state = AutopilotState.PLANNING
        
        context = await self._gather_context()
        new_steps = await self.planner.replan(task, failed_step, context)
        
        # Replace remaining steps
        task.steps = task.steps[:task.current_step_index] + new_steps
        task.state = AutopilotState.EXECUTING
    
    async def _gather_context(self) -> Dict[str, Any]:
        """Gather current context for planning"""
        screen = await self.executor.capture_screen()
        windows = self.executor.list_windows()
        processes = self.executor.list_processes()
        
        return {
            "screen": {"width": screen.get("width"), "height": screen.get("height")},
            "active_windows": [w.title for w in windows[:10] if w.is_visible],
            "running_processes": [p.name for p in processes[:20]],
            "timestamp": time.time()
        }
    
    async def pause(self):
        """Pause autopilot"""
        self._pause_event.clear()
        if self.current_task:
            self.current_task.state = AutopilotState.PAUSED
            await self.notifier.notify_autopilot_paused(self.current_task, "Paused by user")
    
    async def resume(self):
        """Resume autopilot"""
        self._pause_event.set()
        if self.current_task and self.current_task.state == AutopilotState.PAUSED:
            self.current_task.state = AutopilotState.EXECUTING
    
    async def stop(self):
        """Stop autopilot"""
        self._stop_event.set()
        self._pause_event.set()  # Unblock if paused
        if self.current_task:
            self.current_task.state = AutopilotState.FAILED
            self.current_task.error = "Stopped by user"
    
    def get_status(self) -> Dict[str, Any]:
        """Get current autopilot status"""
        if not self.current_task:
            return {"running": False}
        
        task = self.current_task
        current_step = task.steps[task.current_step_index] if task.current_step_index < len(task.steps) else None
        
        return {
            "running": self._running,
            "task_id": task.id,
            "goal": task.goal,
            "state": task.state.value,
            "progress": {
                "current": task.current_step_index + 1,
                "total": len(task.steps),
                "percentage": round((task.current_step_index + 1) / len(task.steps) * 100) if task.steps else 0
            },
            "current_step": {
                "description": current_step.description if current_step else None,
                "action": current_step.action if current_step else None,
                "status": current_step.status.value if current_step else None
            } if current_step else None,
            "paused": not self._pause_event.is_set()
        }
    
    async def _emit(self, event: str, data: Any):
        """Emit event to callbacks"""
        for callback in self._callbacks.get(event, []):
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(data)
                else:
                    callback(data)
            except Exception as e:
                logger.error(f"Callback error for {event}: {e}")


async def main():
    """Test autopilot engine"""
    config = {
        "autopilot": {
            "planner_model": "auto",
            "planner_temperature": 0.3,
            "max_retries": 3,
            "retry_delay_seconds": 2,
            "replan_on_failure": True,
            "step_delay_ms": 500,
            "screenshot_before_action": True,
            "screenshot_after_action": True,
            "verify_actions": True,
            "vision_confidence_threshold": 0.85,
            "pause_on_captcha": True,
            "captcha_detection_confidence": 0.85,
            "auto_resume_after_captcha": False,
            "dry_run_by_default": True,
        },
        "notifications": {"enabled": True}
    }
    
    # Mock components would be initialized here
    # engine = AutopilotEngine(...)
    # task = await engine.start_task("Open Notepad and type 'Hello World'")
    # await asyncio.sleep(10)
    # print(engine.get_status())
    
    print("Autopilot engine module loaded successfully")


if __name__ == "__main__":
    asyncio.run(main())