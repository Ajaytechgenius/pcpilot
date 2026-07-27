"""
Automation Skills Package
"""

from .executor import AutomationExecutor
from .autopilot import AutopilotEngine, AutopilotTask, AutopilotStep, AutopilotState, StepStatus
from .plugins import (
    Skill,
    SkillInfo,
    SkillConfig,
    SkillContext,
    SkillResult,
    SkillAction,
    SkillRegistry,
    DeclarativeSkill,
    skill_action,
    Plugin,
    PluginMetadata,
    PluginManager,
    create_plugin_template,
    CalculatorSkill,
)

__all__ = [
    "AutomationExecutor",
    "AutopilotEngine",
    "AutopilotTask",
    "AutopilotStep",
    "AutopilotState",
    "StepStatus",
    "Skill",
    "SkillInfo",
    "SkillConfig",
    "SkillContext",
    "SkillResult",
    "SkillAction",
    "SkillRegistry",
    "DeclarativeSkill",
    "skill_action",
    "Plugin",
    "PluginMetadata",
    "PluginManager",
    "create_plugin_template",
    "CalculatorSkill",
]