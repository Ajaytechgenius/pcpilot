"""
Plugin System for PC Pilot
Allows users to create custom Python skills/plugins
"""

import asyncio
import importlib.util
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Type
from uuid import uuid4

from loguru import logger

from .skills import Skill, SkillInfo, SkillConfig, SkillContext, SkillResult, SkillAction, DeclarativeSkill, skill_action


class PluginMetadata:
    """Plugin metadata"""
    
    def __init__(
        self,
        name: str,
        version: str,
        description: str,
        author: str = "",
        license: str = "MIT",
        min_pcpilot_version: str = "0.1.0",
        dependencies: List[str] = None,
        skills: List[str] = None
    ):
        self.name = name
        self.version = version
        self.description = description
        self.author = author
        self.license = license
        self.min_pcpilot_version = min_pcpilot_version
        self.dependencies = dependencies or []
        self.skills = skills or []


class Plugin:
    """Plugin container"""
    
    def __init__(self, path: Path, metadata: PluginMetadata):
        self.path = path
        self.metadata = metadata
        self.module = None
        self.skill_classes: List[Type[Skill]] = []
        self.loaded = False
        self.error: Optional[str] = None
    
    def load(self) -> bool:
        """Load the plugin module"""
        try:
            # Add plugin directory to sys.path
            plugin_dir = self.path.parent
            if str(plugin_dir) not in sys.path:
                sys.path.insert(0, str(plugin_dir))
            
            # Load module
            spec = importlib.util.spec_from_file_location(
                f"pcpilot_plugin_{self.metadata.name}",
                self.path
            )
            if spec and spec.loader:
                self.module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(self.module)
                self.loaded = True
                logger.info(f"Loaded plugin: {self.metadata.name} v{self.metadata.version}")
                return True
        except Exception as e:
            self.error = str(e)
            logger.error(f"Failed to load plugin {self.metadata.name}: {e}")
            traceback.print_exc()
        return False
    
    def discover_skills(self) -> List[Type[Skill]]:
        """Discover skill classes in the plugin"""
        skills = []
        if not self.module:
            return skills
        
        for name in dir(self.module):
            obj = getattr(self.module, name)
            if (
                isinstance(obj, type) and
                issubclass(obj, Skill) and
                obj is not Skill and
                obj is not DeclarativeSkill
            ):
                skills.append(obj)
        
        self.skill_classes = skills
        return skills
    
    def unload(self):
        """Unload the plugin"""
        if self.module:
            # Remove from sys.modules
            module_name = self.module.__name__
            if module_name in sys.modules:
                del sys.modules[module_name]
            self.module = None
            self.loaded = False
            logger.info(f"Unloaded plugin: {self.metadata.name}")


class PluginManager:
    """Manages plugins and their skills"""
    
    def __init__(self, skill_registry: 'SkillRegistry', config: Dict[str, Any]):
        self.skill_registry = skill_registry
        self.config = config
        self.plugins_dir = Path(config.get("plugins_dir", "~/.pcpilot/plugins")).expanduser()
        self.plugins: Dict[str, Plugin] = {}
        self._watch_task: Optional[asyncio.Task] = None
        
        # Ensure plugins directory exists
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
    
    async def initialize(self):
        """Initialize plugin manager"""
        await self.discover_plugins()
        await self.load_all_plugins()
        
        # Start watching for changes if enabled
        if self.config.get("auto_reload", True):
            self._start_watcher()
    
    async def discover_plugins(self) -> List[Plugin]:
        """Discover plugins in the plugins directory"""
        plugins = []
        
        for item in self.plugins_dir.iterdir():
            if item.is_dir():
                # Look for plugin.json or main.py
                plugin_json = item / "plugin.json"
                main_py = item / "main.py"
                
                if plugin_json.exists():
                    try:
                        with open(plugin_json) as f:
                            data = json.load(f)
                        metadata = PluginMetadata(**data)
                    except Exception as e:
                        logger.warning(f"Invalid plugin.json in {item}: {e}")
                        continue
                    
                    # Determine entry point
                    entry_point = main_py if main_py.exists() else (item / "plugin.py")
                    if entry_point.exists():
                        plugin = Plugin(entry_point, metadata)
                        plugins.append(plugin)
                        self.plugins[metadata.name] = plugin
                    else:
                        logger.warning(f"No entry point found for plugin {metadata.name}")
        
        logger.info(f"Discovered {len(plugins)} plugins")
        return plugins
    
    async def load_all_plugins(self) -> int:
        """Load all discovered plugins"""
        loaded = 0
        
        for plugin in self.plugins.values():
            if plugin.load():
                skills = plugin.discover_skills()
                for skill_class in skills:
                    try:
                        # Register skill with registry
                        skill_config = SkillConfig(enabled=True)
                        skill_context = self.skill_registry.context
                        skill_instance = skill_class(skill_config, skill_context)
                        
                        await self.skill_registry.register_skill(skill_instance)
                        loaded += 1
                        logger.info(f"Registered skill from plugin: {skill_instance.info.name}")
                    except Exception as e:
                        logger.error(f"Failed to register skill from plugin {plugin.metadata.name}: {e}")
            else:
                logger.error(f"Failed to load plugin: {plugin.metadata.name} - {plugin.error}")
        
        return loaded
    
    async def load_plugin(self, name: str) -> bool:
        """Load a specific plugin by name"""
        plugin = self.plugins.get(name)
        if not plugin:
            logger.warning(f"Plugin not found: {name}")
            return False
        
        if plugin.load():
            skills = plugin.discover_skills()
            for skill_class in skills:
                try:
                    skill_config = SkillConfig(enabled=True)
                    skill_context = self.skill_registry.context
                    skill_instance = skill_class(skill_config, skill_context)
                    await self.skill_registry.register_skill(skill_instance)
                    logger.info(f"Registered skill from plugin: {skill_instance.info.name}")
                except Exception as e:
                    logger.error(f"Failed to register skill: {e}")
            return True
        return False
    
    async def unload_plugin(self, name: str) -> bool:
        """Unload a plugin"""
        plugin = self.plugins.get(name)
        if not plugin:
            return False
        
        # Unregister skills
        for skill_class in plugin.skill_classes:
            skill_id = skill_class.__name__.lower()
            await self.skill_registry.unregister_skill(skill_id)
        
        plugin.unload()
        return True
    
    async def reload_plugin(self, name: str) -> bool:
        """Reload a plugin"""
        await self.unload_plugin(name)
        return await self.load_plugin(name)
    
    def _start_watcher(self):
        """Start file watcher for auto-reload"""
        try:
            from watchdog.observers import Observer
            from watchdog.events import FileSystemEventHandler
            
            class PluginHandler(FileSystemEventHandler):
                def __init__(self, manager):
                    self.manager = manager
                
                def on_modified(self, event):
                    if event.src_path.endswith(('.py', '.json')):
                        # Debounce
                        asyncio.create_task(self.manager._handle_file_change(event.src_path))
            
            observer = Observer()
            observer.schedule(PluginHandler(self), str(self.plugins_dir), recursive=True)
            observer.start()
            logger.info("Plugin watcher started")
            
        except ImportError:
            logger.warning("watchdog not installed, auto-reload disabled")
        except Exception as e:
            logger.warning(f"Failed to start plugin watcher: {e}")
    
    async def _handle_file_change(self, path: str):
        """Handle plugin file change"""
        # Find which plugin this belongs to
        for plugin in self.plugins.values():
            if str(plugin.path).startswith(str(self.plugins_dir)):
                if path.startswith(str(plugin.path.parent)):
                    logger.info(f"Plugin file changed: {path}, reloading...")
                    await asyncio.sleep(0.5)  # Debounce
                    await self.reload_plugin(plugin.metadata.name)
                    break
    
    def get_plugin(self, name: str) -> Optional[Plugin]:
        """Get plugin by name"""
        return self.plugins.get(name)
    
    def list_plugins(self) -> List[Dict[str, Any]]:
        """List all plugins with their status"""
        return [
            {
                "name": p.metadata.name,
                "version": p.metadata.version,
                "description": p.metadata.description,
                "author": p.metadata.author,
                "loaded": p.loaded,
                "error": p.error,
                "skills": [s.__name__ for s in p.skill_classes]
            }
            for p in self.plugins.values()
        ]
    
    async def install_plugin(self, source: str, name: Optional[str] = None) -> bool:
        """Install a plugin from a path or URL"""
        import shutil
        import zipfile
        import urllib.request
        
        target_dir = self.plugins_dir / (name or Path(source).stem)
        
        try:
            if source.startswith(("http://", "https://")):
                # Download and extract
                zip_path = self.plugins_dir / f"{target_dir.name}.zip"
                urllib.request.urlretrieve(source, zip_path)
                
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(target_dir)
                
                zip_path.unlink()
            else:
                # Copy directory
                source_path = Path(source)
                if source_path.is_dir():
                    shutil.copytree(source_path, target_dir)
                else:
                    logger.error("Source must be a directory or URL to zip")
                    return False
            
            # Discover the new plugin
            await self.discover_plugins()
            return await self.load_plugin(name or target_dir.name)
            
        except Exception as e:
            logger.error(f"Failed to install plugin: {e}")
            if target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=True)
            return False
    
    async def uninstall_plugin(self, name: str) -> bool:
        """Uninstall a plugin"""
        import shutil
        
        plugin = self.plugins.get(name)
        if not plugin:
            return False
        
        await self.unload_plugin(name)
        
        # Remove directory
        plugin_dir = plugin.path.parent
        try:
            shutil.rmtree(plugin_dir)
            del self.plugins[name]
            logger.info(f"Uninstalled plugin: {name}")
            return True
        except Exception as e:
            logger.error(f"Failed to uninstall plugin: {e}")
            return False


# =============================================================================
# Plugin Template Generator
# =============================================================================

def create_plugin_template(
    name: str,
    description: str,
    author: str = "",
    output_dir: Optional[str] = None
) -> Path:
    """Create a new plugin template"""
    import textwrap
    
    if output_dir is None:
        output_dir = Path.cwd() / "plugins"
    
    plugin_dir = Path(output_dir) / name.lower().replace(" ", "-")
    plugin_dir.mkdir(parents=True, exist_ok=True)
    
    # plugin.json
    plugin_json = {
        "name": name,
        "version": "1.0.0",
        "description": description,
        "author": author,
        "license": "MIT",
        "min_pcpilot_version": "0.1.0",
        "dependencies": [],
        "skills": []
    }
    
    (plugin_dir / "plugin.json").write_text(json.dumps(plugin_json, indent=2))
    
    # main.py
    main_py = textwrap.dedent(f'''"""
{name} - {description}

A PC Pilot plugin providing custom skills.
"""

from pcpilot.skills import (
    Skill, SkillInfo, SkillConfig, SkillContext, SkillResult,
    DeclarativeSkill, skill_action
)


class {name.replace(" ", "").replace("-", "")}Skill(DeclarativeSkill):
    """Custom skill for {name}"""
    
    @skill_action(
        name="hello",
        description="Say hello",
        parameters={{"type": "object", "properties": {{"name": {{"type": "string"}}}}, "required": ["name"]}}
    )
    async def action_hello(self, params: dict) -> SkillResult:
        return SkillResult(success=True, result={{"message": f"Hello, {{params['name']}}!"}})
    
    @skill_action(
        name="custom_action",
        description="Your custom action here",
        parameters={{"type": "object", "properties": {{"input": {{"type": "string"}}}}, "required": ["input"]}}
    )
    async def action_custom(self, params: dict) -> SkillResult:
        # Your implementation here
        return SkillResult(success=True, result={{"output": f"Processed: {{params['input']}}"}}


# Export the skill class
__all__ = ["{name.replace(" ", "").replace("-", "")}Skill"]
''')
    
    (plugin_dir / "main.py").write_text(main_py)
    
    # README.md
    readme = textwrap.dedent(f'''# {name}

{description}

## Installation

1. Copy this folder to `~/.pcpilot/plugins/`
2. Restart PC Pilot or use the plugin manager to reload

## Skills

- `{name.replace(" ", "").replace("-", "")}Skill` - Custom skill

## Development

Edit `main.py` to add your custom skills. See the PC Pilot documentation for more details.
''')
    
    (plugin_dir / "README.md").write_text(readme)
    
    return plugin_dir


# =============================================================================
# Example Plugin: Custom Calculator
# =============================================================================

class CalculatorSkill(DeclarativeSkill):
    """Calculator skill example"""
    
    @skill_action(
        name="calculate",
        description="Evaluate a mathematical expression",
        parameters={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}
    )
    async def action_calculate(self, params: dict) -> SkillResult:
        import ast
        import operator
        
        expression = params["expression"]
        
        # Safe evaluation using AST
        allowed_nodes = {
            ast.Expression, ast.BinOp, ast.UnaryOp, ast.Num, ast.Constant,
            ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
            ast.UAdd, ast.USub, ast.FloorDiv
        }
        
        try:
            tree = ast.parse(expression, mode='eval')
            
            for node in ast.walk(tree):
                if type(node) not in allowed_nodes:
                    return SkillResult(success=False, error=f"Unsupported operation: {type(node).__name__}")
            
            # Evaluate safely
            result = eval(compile(tree, '<string>', 'eval'), {"__builtins__": {}}, {})
            return SkillResult(success=True, result={"result": result, "expression": expression})
            
        except Exception as e:
            return SkillResult(success=False, error=str(e))
    
    @skill_action(
        name="convert",
        description="Convert between units",
        parameters={"type": "object", "properties": {
            "value": {"type": "number"},
            "from_unit": {"type": "string"},
            "to_unit": {"type": "string"}
        }, "required": ["value", "from_unit", "to_unit"]}
    )
    async def action_convert(self, params: dict) -> SkillResult:
        # Simple unit conversions
        conversions = {
            ("celsius", "fahrenheit"): lambda c: c * 9/5 + 32,
            ("fahrenheit", "celsius"): lambda f: (f - 32) * 5/9,
            ("meters", "feet"): lambda m: m * 3.28084,
            ("feet", "meters"): lambda f: f / 3.28084,
            ("kilograms", "pounds"): lambda k: k * 2.20462,
            ("pounds", "kilograms"): lambda p: p / 2.20462,
            ("kilometers", "miles"): lambda k: k * 0.621371,
            ("miles", "kilometers"): lambda m: m / 0.621371,
        }
        
        key = (params["from_unit"].lower(), params["to_unit"].lower())
        if key in conversions:
            result = conversions[key](params["value"])
            return SkillResult(success=True, result={"result": result, "from": params["from_unit"], "to": params["to_unit"]})
        
        return SkillResult(success=False, error=f"Unknown conversion: {params['from_unit']} to {params['to_unit']}")


# =============================================================================
# Main entry point for plugin
# =============================================================================

__all__ = ["CalculatorSkill", "PluginMetadata", "Plugin", "PluginManager", "create_plugin_template"]