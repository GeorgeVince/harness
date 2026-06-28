__version__ = "0.1"

from .builtins import register_builtins
from .context import CompactionResult, ContextManager
from .hooks import Hooks
from .loop import Agent
from .model import OpenAIChatModel, ScriptedModel, model_from_env
from .permissions import PermissionManager
from .persistence import JsonlSession
from .prompt import assemble_prompt
from .skills import Skill, SkillRegistry
from .tools import Tool, ToolRegistry

__all__ = [
    "Agent", "Tool", "ToolRegistry", "register_builtins", "ContextManager", "CompactionResult", "Hooks",
    "PermissionManager", "JsonlSession", "assemble_prompt", "Skill", "SkillRegistry",
    "ScriptedModel", "OpenAIChatModel", "model_from_env", "__version__",
]
