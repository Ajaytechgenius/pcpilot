"""
Skills Plugin System
Allows users to create custom Python skills/plugins for PC Pilot
"""

import asyncio
import importlib.util
import inspect
import json
import os
import sys
import traceback
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, Callable, Awaitable
from uuid import uuid4

from loguru import logger
from pydantic import BaseModel, Field


class SkillAction(BaseModel):
    """Definition of a skill action"""
    name: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)  # JSON Schema
    required: List[str] = Field(default_factory=list)
    returns: Optional[Dict[str, Any]] = None


class SkillInfo(BaseModel):
    """Skill metadata"""
    id: str
    name: str
    version: str
    description: str
    author: str = "Unknown"
    license: str = "MIT"
    homepage: str = ""
    repository: str = ""
    tags: List[str] = Field(default_factory=list)
    capabilities: List[str] = Field(default_factory=list)
    actions: List[SkillAction] = Field(default_factory=list)
    config_schema: Dict[str, Any] = Field(default_factory=dict)  # JSON Schema for config
    dependencies: List[str] = Field(default_factory=list)  # Python package dependencies
    min_pcpilot_version: str = "0.1.0"


class SkillConfig(BaseModel):
    """Skill configuration"""
    enabled: bool = True
    config: Dict[str, Any] = Field(default_factory=dict)
    custom_settings: Dict[str, Any] = Field(default_factory=dict)


class SkillContext(BaseModel):
    """Context passed to skill actions"""
    session_id: str
    user_id: Optional[str] = None
    conversation_id: Optional[str] = None
    variables: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SkillResult(BaseModel):
    """Result of skill action execution"""
    success: bool
    result: Any = None
    error: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)
    screenshots: List[str] = Field(default_factory=list)  # base64 encoded


class Skill(ABC):
    """Base class for all skills"""
    
    def __init__(self, config: SkillConfig, context: SkillContext):
        self.config = config
        self.context = context
        self.logger = logger.bind(skill=self.info.id)
        self._initialized = False
    
    @property
    @abstractmethod
    def info(self) -> SkillInfo:
        """Return skill metadata"""
        pass
    
    @abstractmethod
    async def initialize(self) -> bool:
        """Initialize skill resources"""
        pass
    
    @abstractmethod
    async def shutdown(self):
        """Cleanup skill resources"""
        pass
    
    @abstractmethod
    async def execute(self, action: str, params: Dict[str, Any]) -> SkillResult:
        """Execute a skill action"""
        pass
    
    async def validate_params(self, action: str, params: Dict[str, Any]) -> bool:
        """Validate action parameters against schema"""
        action_info = next((a for a in self.info.actions if a.name == action), None)
        if not action_info:
            return False
        
        # Check required parameters
        for req in action_info.required:
            if req not in params:
                self.logger.warning(f"Missing required parameter: {req}")
                return False
        
        return True
    
    def get_config(self, key: str, default: Any = None) -> Any:
        """Get configuration value"""
        return self.config.config.get(key, default)


class SkillRegistry:
    """Registry for managing skills"""
    
    def __init__(self, plugin_dirs: List[str] = None, config: Dict[str, Any] = None):
        self.plugin_dirs = plugin_dirs or []
        self.config = config or {}
        self._skills: Dict[str, Skill] = {}
        self._skill_classes: Dict[str, Type[Skill]] = {}
        self._skill_configs: Dict[str, SkillConfig] = {}
        self._skill_instances: Dict[str, Skill] = {}
        self._context = SkillContext(session_id=str(uuid4()))
        self._loading = False
    
    async def initialize(self):
        """Initialize skill registry and load plugins"""
        # Add default plugin directories
        default_dirs = [
            Path.home() / ".pcpilot" / "skills",
            Path(os.getenv("APPDATA", "")) / "pcpilot" / "skills",
        ]
        
        for d in default_dirs:
            if d not in self.plugin_dirs and d.exists():
                self.plugin_dirs.append(str(d))
        
        # Create directories if they don't exist
        for d in self.plugin_dirs:
            Path(d).mkdir(parents=True, exist_ok=True)
        
        # Load built-in skills
        await self._load_builtin_skills()
        
        # Load plugin skills
        await self._load_plugin_skills()
        
        # Initialize all skills
        for skill_id in self._skills:
            await self._initialize_skill(skill_id)
        
        logger.info(f"Skill registry initialized with {len(self._skills)} skills")
    
    async def _load_builtin_skills(self):
        """Load built-in skills"""
        # Import built-in skills module
        try:
            from . import builtins
            for name, cls in inspect.getmembers(builtins, inspect.isclass):
                if issubclass(cls, Skill) and cls is not Skill:
                    await self._register_skill_class(cls)
        except ImportError:
            pass
    
    async def _load_plugin_skills(self):
        """Load skills from plugin directories"""
        for plugin_dir in self.plugin_dirs:
            path = Path(plugin_dir)
            if not path.exists():
                continue
            
            # Look for skill packages (directories with __init__.py)
            for item in path.iterdir():
                if item.is_dir() and (item / "__init__.py").exists():
                    await self._load_skill_from_dir(item)
                elif item.suffix == ".py" and item.name != "__init__.py":
                    await self._load_skill_from_file(item)
    
    async def _load_skill_from_dir(self, skill_dir: Path):
        """Load skill from directory"""
        try:
            # Check for skill.json metadata
            metadata_file = skill_dir / "skill.json"
            if metadata_file.exists():
                with open(metadata_file) as f:
                    metadata = json.load(f)
            
            # Load the module
            spec = importlib.util.spec_from_file_location(
                f"skill_{skill_dir.name}",
                skill_dir / "__init__.py"
            )
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                sys.modules[spec.name] = module
                spec.loader.exec_module(module)
                
                # Find Skill classes
                for name, cls in inspect.getmembers(module, inspect.isclass):
                    if issubclass(cls, Skill) and cls is not Skill:
                        await self._register_skill_class(cls)
                        logger.info(f"Loaded skill from {skill_dir}: {cls.__name__}")
        
        except Exception as e:
            logger.error(f"Failed to load skill from {skill_dir}: {e}")
            traceback.print_exc()
    
    async def _load_skill_from_file(self, skill_file: Path):
        """Load skill from single Python file"""
        try:
            spec = importlib.util.spec_from_file_location(
                f"skill_{skill_file.stem}",
                skill_file
            )
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                sys.modules[spec.name] = module
                spec.loader.exec_module(module)
                
                for name, cls in inspect.getmembers(module, inspect.isclass):
                    if issubclass(cls, Skill) and cls is not Skill:
                        await self._register_skill_class(cls)
                        logger.info(f"Loaded skill from {skill_file}: {cls.__name__}")
        
        except Exception as e:
            logger.error(f"Failed to load skill from {skill_file}: {e}")
            traceback.print_exc()
    
    async def _register_skill_class(self, cls: Type[Skill]):
        """Register a skill class"""
        # Create temporary instance to get info
        temp_config = SkillConfig()
        temp_context = self._context
        instance = cls(temp_config, temp_context)
        
        skill_info = instance.info
        skill_id = skill_info.id or cls.__name__.lower()
        
        self._skill_classes[skill_id] = cls
        self._skills[skill_id] = instance
        
        # Load saved config if exists
        if skill_id in self._skill_configs:
            instance.config = self._skill_configs[skill_id]
        else:
            self._skill_configs[skill_id] = instance.config
    
    async def _initialize_skill(self, skill_id: str) -> bool:
        """Initialize a skill"""
        skill = self._skills.get(skill_id)
        if not skill:
            return False
        
        try:
            success = await skill.initialize()
            if success:
                self._skill_instances[skill_id] = skill
                logger.debug(f"Initialized skill: {skill_id}")
            else:
                logger.warning(f"Skill initialization returned False: {skill_id}")
            return success
        except Exception as e:
            logger.error(f"Failed to initialize skill {skill_id}: {e}")
            return False
    
    async def shutdown(self):
        """Shutdown all skills"""
        for skill_id, skill in self._skill_instances.items():
            try:
                await skill.shutdown()
            except Exception as e:
                logger.error(f"Error shutting down skill {skill_id}: {e}")
        self._skill_instances.clear()
    
    def get_skill(self, skill_id: str) -> Optional[Skill]:
        """Get skill instance"""
        return self._skill_instances.get(skill_id)
    
    def list_skills(self) -> List[SkillInfo]:
        """List all available skills"""
        return [skill.info for skill in self._skills.values()]
    
    def get_skill_info(self, skill_id: str) -> Optional[SkillInfo]:
        """Get skill info"""
        skill = self._skills.get(skill_id)
        return skill.info if skill else None
    
    async def execute(self, skill_id: str, action: str, params: Dict[str, Any]) -> SkillResult:
        """Execute a skill action"""
        skill = self._skill_instances.get(skill_id)
        if not skill:
            return SkillResult(success=False, error=f"Skill not found: {skill_id}")
        
        if not await skill.validate_params(action, params):
            return SkillResult(success=False, error=f"Invalid parameters for action: {action}")
        
        try:
            result = await skill.execute(action, params)
            return result
        except Exception as e:
            logger.error(f"Skill {skill_id} action {action} failed: {e}")
            return SkillResult(success=False, error=str(e))
    
    async def enable_skill(self, skill_id: str) -> bool:
        """Enable a skill"""
        if skill_id in self._skill_configs:
            self._skill_configs[skill_id].enabled = True
            if skill_id in self._skills and skill_id not in self._skill_instances:
                return await self._initialize_skill(skill_id)
        return False
    
    async def disable_skill(self, skill_id: str) -> bool:
        """Disable a skill"""
        if skill_id in self._skill_configs:
            self._skill_configs[skill_id].enabled = False
            if skill_id in self._skill_instances:
                skill = self._skill_instances[skill_id]
                try:
                    await skill.shutdown()
                except Exception:
                    pass
                del self._skill_instances[skill_id]
            return True
        return False
    
    def update_config(self, skill_id: str, config: Dict[str, Any]):
        """Update skill configuration"""
        if skill_id in self._skill_configs:
            self._skill_configs[skill_id].config.update(config)
            if skill_id in self._skill_instances:
                self._skill_instances[skill_id].config.config.update(config)
    
    def get_config(self, skill_id: str) -> Optional[SkillConfig]:
        """Get skill configuration"""
        return self._skill_configs.get(skill_id)
    
    def add_plugin_dir(self, path: str):
        """Add a plugin directory"""
        if path not in self.plugin_dirs:
            self.plugin_dirs.append(path)
            Path(path).mkdir(parents=True, exist_ok=True)
    
    async def reload(self):
        """Reload all skills"""
        await self.shutdown()
        self._skills.clear()
        self._skill_classes.clear()
        self._skill_instances.clear()
        await self.initialize()


# =============================================================================
# Skill Decorator for Easy Creation
# =============================================================================

def skill_action(name: str = None, description: str = "", parameters: Dict = None, required: List = None):
    """Decorator to define a skill action"""
    def decorator(func):
        func._skill_action = True
        func._skill_action_name = name or func.__name__
        func._skill_action_description = description
        func._skill_action_parameters = parameters or {}
        func._skill_action_required = required or []
        return func
    return decorator


class DeclarativeSkill(Skill):
    """Base class for declarative skills using @skill_action decorator"""
    
    def __init__(self, config: SkillConfig, context: SkillContext):
        super().__init__(config, context)
        self._actions = {}
        self._collect_actions()
    
    def _collect_actions(self):
        """Collect actions from decorated methods"""
        for name, method in inspect.getmembers(self, predicate=inspect.ismethod):
            if getattr(method, '_skill_action', False):
                action_name = method._skill_action_name
                self._actions[action_name] = {
                    'method': method,
                    'description': method._skill_action_description,
                    'parameters': method._skill_action_parameters,
                    'required': method._skill_action_required
                }
    
    @property
    def info(self) -> SkillInfo:
        actions = [
            SkillAction(
                name=name,
                description=info['description'],
                parameters=info['parameters'],
                required=info['required']
            )
            for name, info in self._actions.items()
        ]
        return SkillInfo(
            id=self.__class__.__name__.lower(),
            name=self.__class__.__name__,
            version="1.0.0",
            description=self.__doc__ or "",
            actions=actions
        )
    
    async def initialize(self) -> bool:
        return True
    
    async def shutdown(self):
        pass
    
    async def execute(self, action: str, params: Dict[str, Any]) -> SkillResult:
        if action not in self._actions:
            return SkillResult(success=False, error=f"Unknown action: {action}")
        
        method = self._actions[action]['method']
        try:
            result = await method(params)
            if isinstance(result, SkillResult):
                return result
            return SkillResult(success=True, result=result)
        except Exception as e:
            return SkillResult(success=False, error=str(e))


# =============================================================================
# Example Built-in Skills
# =============================================================================

class BrowserSkill(DeclarativeSkill):
    """Browser automation skill"""
    
    @skill_action(
        name="navigate",
        description="Navigate to a URL",
        parameters={"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}
    )
    async def action_navigate(self, params: Dict) -> SkillResult:
        from ..automation.executor import AutomationExecutor
        executor = self.get_config("executor")
        if not executor:
            return SkillResult(success=False, error="Executor not configured")
        
        result = await executor.execute_action("navigate", {"url": params["url"]})
        return SkillResult(success=result.success, result=result.result, error=result.error)
    
    @skill_action(
        name="click",
        description="Click an element",
        parameters={"type": "object", "properties": {"selector": {"type": "string"}}, "required": ["selector"]}
    )
    async def action_click(self, params: Dict) -> SkillResult:
        executor = self.get_config("executor")
        if not executor:
            return SkillResult(success=False, error="Executor not configured")
        
        result = await executor.execute_action("click", {"selector": params["selector"]})
        return SkillResult(success=result.success, result=result.result, error=result.error)
    
    @skill_action(
        name="type",
        description="Type text into an element",
        parameters={"type": "object", "properties": {"selector": {"type": "string"}, "text": {"type": "string"}}, "required": ["selector", "text"]}
    )
    async def action_type(self, params: Dict) -> SkillResult:
        executor = self.get_config("executor")
        if not executor:
            return SkillResult(success=False, error="Executor not configured")
        
        result = await executor.execute_action("type", {"selector": params["selector"], "text": params["text"]})
        return SkillResult(success=result.success, result=result.result, error=result.error)


class FileOpsSkill(DeclarativeSkill):
    """File operations skill"""
    
    @skill_action(
        name="read",
        description="Read file contents",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}
    )
    async def action_read(self, params: Dict) -> SkillResult:
        path = params["path"]
        try:
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()
            return SkillResult(success=True, result={"content": content})
        except Exception as e:
            return SkillResult(success=False, error=str(e))
    
    @skill_action(
        name="write",
        description="Write file contents",
        parameters={"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}
    )
    async def action_write(self, params: Dict) -> SkillResult:
        path = params["path"]
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(params["content"])
            return SkillResult(success=True, result={"path": path})
        except Exception as e:
            return SkillResult(success=False, error=str(e))
    
    @skill_action(
        name="list",
        description="List directory contents",
        parameters={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}
    )
    async def action_list(self, params: Dict) -> SkillResult:
        path = params["path"]
        try:
            items = []
            for item in os.listdir(path):
                item_path = os.path.join(path, item)
                items.append({
                    "name": item,
                    "path": item_path,
                    "is_dir": os.path.isdir(item_path),
                    "size": os.path.getsize(item_path) if os.path.isfile(item_path) else 0
                })
            return SkillResult(success=True, result={"items": items})
        except Exception as e:
            return SkillResult(success=False, error=str(e))


class TerminalSkill(DeclarativeSkill):
    """Terminal/shell skill"""
    
    @skill_action(
        name="execute",
        description="Execute shell command",
        parameters={"type": "object", "properties": {"command": {"type": "string"}, "cwd": {"type": "string"}}, "required": ["command"]}
    )
    async def action_execute(self, params: Dict) -> SkillResult:
        import subprocess
        try:
            result = subprocess.run(
                params["command"],
                shell=True,
                cwd=params.get("cwd"),
                capture_output=True,
                text=True,
                timeout=60
            )
            return SkillResult(
                success=result.returncode == 0,
                result={
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "returncode": result.returncode
                },
                error=result.stderr if result.returncode != 0 else None
            )
        except subprocess.TimeoutExpired:
            return SkillResult(success=False, error="Command timed out")
        except Exception as e:
            return SkillResult(success=False, error=str(e))


# =============================================================================
# Built-in skills module for import
# =============================================================================

__all__ = [
    "Skill",
    "SkillInfo",
    "SkillConfig",
    "SkillContext",
    "SkillResult",
    "SkillAction",
    "SkillRegistry",
    "DeclarativeSkill",
    "skill_action",
    "BrowserSkill",
    "FileOpsSkill",
    "TerminalSkill",
]