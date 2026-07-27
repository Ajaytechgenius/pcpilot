#!/usr/bin/env python3
"""
PC Pilot Python Sidecar
JSON-RPC server for AI providers, vision, automation, and skills.
"""

import asyncio
import json
import logging
import signal
import sys
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

import jsonrpcserver
from jsonrpcserver import method, serve, Result, Success, Error
from loguru import logger

# Import all modules
from .ai.providers import ProviderRegistry
from .ai.vision import VisionEngine
from .automation.executor import AutomationExecutor
from .automation.autopilot import AutopilotEngine
from .automation.plugins import SkillRegistry
from .safety.validator import SafetyValidator
from .notifications.manager import NotificationManager


# Configure logging
logger.remove()
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
)

# Global components
provider_registry: Optional[ProviderRegistry] = None
vision_engine: Optional[VisionEngine] = None
automation_executor: Optional[AutomationExecutor] = None
autopilot_engine: Optional[AutopilotEngine] = None
skill_registry: Optional[SkillRegistry] = None
safety_validator: Optional[SafetyValidator] = None
notification_manager: Optional[NotificationManager] = None

# Configuration
_config: Dict[str, Any] = {}


@asynccontextmanager
async def lifespan():
    """Application lifespan manager"""
    global provider_registry, vision_engine, automation_executor, autopilot_engine
    global skill_registry, safety_validator, notification_manager
    
    logger.info("Initializing PC Pilot Python Sidecar...")
    
    try:
        # Initialize components
        provider_registry = ProviderRegistry(_config.get("ai", {}))
        await provider_registry.initialize()
        
        vision_engine = VisionEngine(_config.get("vision", {}))
        await vision_engine.initialize()
        
        automation_executor = AutomationExecutor(_config.get("automation", {}))
        await automation_executor.initialize()
        
        skill_registry = SkillRegistry(
            plugin_dirs=_config.get("skills", {}).get("plugin_dirs", []),
            config=_config.get("skills", {})
        )
        await skill_registry.initialize()
        
        safety_validator = SafetyValidator(_config.get("safety", {}))
        
        notification_manager = NotificationManager(_config.get("notifications", {}))
        
        # Initialize autopilot engine
        autopilot_engine = AutopilotEngine(
            executor=automation_executor,
            vision_engine=vision_engine,
            provider_registry=provider_registry,
            safety_validator=safety_validator,
            config=_config
        )
        
        logger.info("All components initialized successfully")
        
        yield
        
    except Exception as e:
        logger.error(f"Failed to initialize components: {e}")
        raise
    finally:
        logger.info("Shutting down components...")
        
        if skill_registry:
            await skill_registry.shutdown()
        if autopilot_engine:
            await autopilot_engine.shutdown()
        if automation_executor:
            await automation_executor.shutdown()
        if vision_engine:
            await vision_engine.shutdown()
        if provider_registry:
            await provider_registry.shutdown()
        if notification_manager:
            await notification_manager.shutdown()
        
        logger.info("Shutdown complete")


# =============================================================================
# JSON-RPC Methods
# =============================================================================

@method
async def ping() -> str:
    """Health check"""
    return "pong"


@method
async def get_system_info() -> Dict[str, Any]:
    """Get system information"""
    import platform
    import psutil
    
    return {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "cpu_count": psutil.cpu_count(),
        "memory_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
        "providers": list_providers() if provider_registry else [],
        "skills": list_skills() if skill_registry else [],
        "autopilot_running": autopilot_engine.current_task is not None if autopilot_engine else False
    }


# AI Provider Methods
@method
async def list_providers() -> Dict[str, Any]:
    """List available AI providers"""
    if not provider_registry:
        return {"error": "Provider registry not initialized"}
    return provider_registry.list_providers()


@method
async def list_models(provider: str) -> list:
    """List models for a provider"""
    if not provider_registry:
        return []
    return await provider_registry.list_models(provider)


@method
async def provider_chat(request: Dict[str, Any]) -> Dict[str, Any]:
    """Chat with AI provider"""
    if not provider_registry:
        return {"error": "Provider registry not initialized"}
    
    try:
        provider = provider_registry.get_provider(request.get("provider"))
        if not provider:
            return {"error": f"Provider not found: {request.get('provider')}"}
        
        # Import here to avoid circular imports
        from .ai.providers import ChatRequest, Message
        
        chat_request = ChatRequest(
            model=request.get("model", ""),
            messages=[Message(role=m["role"], content=m["content"]) for m in request.get("messages", [])],
            temperature=request.get("temperature", 0.7),
            max_tokens=request.get("max_tokens", 4096),
            stream=request.get("stream", False)
        )
        
        response = await provider.chat(chat_request)
        
        return {
            "content": response.content,
            "model": response.model,
            "usage": response.usage,
            "finish_reason": response.finish_reason,
            "tool_calls": response.tool_calls
        }
    except Exception as e:
        logger.error(f"Provider chat failed: {e}")
        return {"error": str(e)}


# Vision Methods
@method
async def analyze_vision(request: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze image with vision"""
    if not vision_engine:
        return {"error": "Vision engine not initialized"}
    
    try:
        result = await vision_engine.analyze(
            request.get("image_base64", ""),
            request.get("task", ""),
            request.get("model")
        )
        return {
            "result": result.result,
            "confidence": result.confidence
        }
    except Exception as e:
        logger.error(f"Vision analysis failed: {e}")
        return {"error": str(e)}


@method
async def detect_captcha(image_base64: str) -> Optional[Dict[str, Any]]:
    """Detect CAPTCHA in image"""
    if not vision_engine:
        return None
    
    try:
        detection = await vision_engine.detect_captcha(image_base64)
        if detection:
            return {
                "bbox": detection.bbox.__dict__,
                "confidence": detection.confidence,
                "captcha_type": detection.captcha_type,
                "screenshot_base64": detection.screenshot_base64
            }
        return None
    except Exception as e:
        logger.error(f"CAPTCHA detection failed: {e}")
        return {"error": str(e)}


@method
async def extract_text(image_base64: str, lang: str = "eng") -> str:
    """Extract text from image"""
    if not vision_engine:
        return ""
    
    try:
        return await vision_engine.extract_text(image_base64, lang)
    except Exception as e:
        logger.error(f"OCR failed: {e}")
        return ""


# Automation Methods
@method
async def capture_screen(request: Dict[str, Any]) -> Dict[str, Any]:
    """Capture screen screenshot"""
    if not automation_executor:
        return {"error": "Automation executor not initialized"}
    
    try:
        from .automation.executor import ScreenRegion
        
        region = None
        if request.get("region"):
            region = ScreenRegion(**request["region"])
        
        result = await automation_executor.capture_screen(
            region=region,
            monitor=request.get("monitor", 0),
            format=request.get("format", "png"),
            quality=request.get("quality", 85)
        )
        return result
    except Exception as e:
        logger.error(f"Screen capture failed: {e}")
        return {"error": str(e)}


@method
async def execute_action(request: Dict[str, Any]) -> Dict[str, Any]:
    """Execute automation action"""
    if not automation_executor:
        return {"error": "Automation executor not initialized"}
    
    try:
        from .automation.executor import AutomationAction, AutomationResult
        
        # Safety check
        if request.get("safety_check", True) and safety_validator:
            allowed, reason = await safety_validator.validate_action(
                request.get("action", ""),
                request.get("params", {})
            )
            if not allowed:
                return {"success": False, "error": f"Safety check failed: {reason}"}
        
        action = AutomationAction(
            action=request.get("action", ""),
            params=request.get("params", {}),
            dry_run=request.get("dry_run", False)
        )
        
        result = await automation_executor.execute_action(action)
        return {
            "success": result.success,
            "result": result.result,
            "error": result.error,
            "screenshot_before": result.screenshot_before,
            "screenshot_after": result.screenshot_after
        }
    except Exception as e:
        logger.error(f"Action execution failed: {e}")
        return {"error": str(e)}


@method
async def list_windows() -> list:
    """List all windows"""
    if not automation_executor:
        return []
    return [w.__dict__ for w in automation_executor.list_windows()]


@method
async def focus_window(hwnd: int) -> Dict[str, Any]:
    """Focus a window"""
    if not automation_executor:
        return {"success": False, "error": "Automation executor not initialized"}
    return await automation_executor.focus_window(hwnd)


@method
async def list_processes() -> list:
    """List running processes"""
    if not automation_executor:
        return []
    return automation_executor.list_processes()


@method
async def execute_command(command: str, cwd: str = None) -> Dict[str, Any]:
    """Execute shell command"""
    if not automation_executor:
        return {"error": "Automation executor not initialized"}
    return await automation_executor.execute_command(command, cwd)


# Autopilot Methods
@method
async def start_autopilot(task: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
    """Start autopilot task"""
    if not autopilot_engine:
        return {"error": "Autopilot engine not initialized"}
    
    try:
        autopilot_task = await autopilot_engine.start_task(task, context)
        return {
            "task_id": autopilot_task.id,
            "goal": autopilot_task.goal,
            "steps_count": len(autopilot_task.steps)
        }
    except Exception as e:
        logger.error(f"Failed to start autopilot: {e}")
        return {"error": str(e)}


@method
async def stop_autopilot() -> Dict[str, Any]:
    """Stop autopilot"""
    if not autopilot_engine:
        return {"error": "Autopilot engine not initialized"}
    
    await autopilot_engine.stop()
    return {"success": True}


@method
async def pause_autopilot() -> Dict[str, Any]:
    """Pause autopilot"""
    if not autopilot_engine:
        return {"error": "Autopilot engine not initialized"}
    
    await autopilot_engine.pause()
    return {"success": True}


@method
async def resume_autopilot() -> Dict[str, Any]:
    """Resume autopilot"""
    if not autopilot_engine:
        return {"error": "Autopilot engine not initialized"}
    
    await autopilot_engine.resume()
    return {"success": True}


@method
async def get_autopilot_status() -> Dict[str, Any]:
    """Get autopilot status"""
    if not autopilot_engine:
        return {"running": False}
    return autopilot_engine.get_status()


# Skill Methods
@method
async def list_skills() -> list:
    """List all skills"""
    if not skill_registry:
        return []
    return skill_registry.list_skills()


@method
async def execute_skill(request: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a skill action"""
    if not skill_registry:
        return {"success": False, "error": "Skill registry not initialized"}
    
    try:
        skill = skill_registry.get_skill(request.get("skill", ""))
        if not skill:
            return {"success": False, "error": f"Skill not found: {request.get('skill')}"}
        
        result = await skill.execute(request.get("action", ""), request.get("params", {}))
        return {
            "success": result.success,
            "result": result.result,
            "error": result.error,
            "data": result.data,
            "screenshots": result.screenshots
        }
    except Exception as e:
        logger.error(f"Skill execution failed: {e}")
        return {"success": False, "error": str(e)}


@method
async def get_skill_info(skill_id: str) -> Optional[Dict[str, Any]]:
    """Get skill information"""
    if not skill_registry:
        return None
    skill = skill_registry.get_skill(skill_id)
    if skill:
        return skill.info.__dict__
    return None


# Safety Methods
@method
async def validate_action(action: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Validate action for safety"""
    if not safety_validator:
        return {"allowed": True, "reason": "Safety validator not initialized"}
    
    allowed, reason = await safety_validator.validate_action(action, params)
    return {"allowed": allowed, "reason": reason}


# Notification Methods
@method
async def send_notification(request: Dict[str, Any]) -> Dict[str, Any]:
    """Send notification"""
    if not notification_manager:
        return {"error": "Notification manager not initialized"}
    
    try:
        from .notifications.manager import NotificationPriority
        
        notification = await notification_manager.send(
            title=request.get("title", "Notification"),
            body=request.get("body", ""),
            priority=NotificationPriority(request.get("priority", "normal")),
            actions=request.get("actions", []),
            persistent=request.get("persistent", False),
            sound=request.get("sound", True),
            timeout=request.get("timeout"),
            icon=request.get("icon"),
            metadata=request.get("metadata", {})
        )
        return {"success": True, "id": notification.id}
    except Exception as e:
        logger.error(f"Send notification failed: {e}")
        return {"error": str(e)}


@method
async def notify_captcha(app_name: str, captcha_type: str, confidence: float, screenshot_base64: str) -> Dict[str, Any]:
    """Send CAPTCHA notification"""
    if not notification_manager:
        return {"error": "Notification manager not initialized"}
    
    try:
        # This would need a callback for resume action
        # For now, just send notification
        notification = await notification_manager.send(
            title="🤖 CAPTCHA Detected",
            body=f"Autopilot paused: {captcha_type} detected in {app_name} (confidence: {confidence:.0%})",
            priority="high",
            persistent=True,
            sound=True,
            metadata={"type": "captcha", "app_name": app_name}
        )
        return {"success": True, "id": notification.id}
    except Exception as e:
        return {"error": str(e)}


# Configuration Methods
@method
async def get_config() -> Dict[str, Any]:
    """Get current configuration"""
    return _config


@method
async def update_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Update configuration"""
    global _config
    _config.update(config)
    # Would need to reinitialize components with new config
    return {"success": True, "message": "Config updated (restart required for some changes)"}


# =============================================================================
# Main Entry Point
# =============================================================================

async def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="PC Pilot Python Sidecar")
    parser.add_argument("--config", type=str, help="Config file path")
    parser.add_argument("--stdio", action="store_true", help="Use stdio for JSON-RPC")
    parser.add_argument("--port", type=int, default=0, help="TCP port (0 = stdio)")
    parser.add_argument("--log-level", type=str, default="INFO", help="Log level")
    
    args = parser.parse_args()
    
    # Set log level
    logger.remove()
    logger.add(sys.stderr, level=args.log_level)
    
    # Load config
    global _config
    if args.config and os.path.exists(args.config):
        import toml
        with open(args.config) as f:
            _config = toml.load(f)
        logger.info(f"Loaded config from {args.config}")
    else:
        _config = {}
        logger.info("Using default configuration")
    
    # Run with lifespan
    async with lifespan():
        if args.stdio or args.port == 0:
            logger.info("Starting JSON-RPC server on stdio")
            await serve(stdin=sys.stdin, stdout=sys.stdout)
        else:
            logger.info(f"Starting JSON-RPC server on port {args.port}")
            # TCP server would go here
            # For now, just keep running
            await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Interrupted")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)