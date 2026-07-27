"""
Safety Validator Module
Validates automation actions for safety before execution
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple
from dataclasses import dataclass, field
from pydantic import BaseModel
from loguru import logger


class SafetyRule(BaseModel):
    """Safety rule definition"""
    name: str
    description: str
    severity: str  # "critical", "high", "medium", "low"
    check: str  # Function name to call


class ValidationResult(BaseModel):
    """Result of safety validation"""
    allowed: bool
    reason: str
    severity: str
    rule: Optional[str] = None
    suggestions: List[str] = []


class SafetyValidator:
    """Validates automation actions for safety"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.enabled = config.get("enabled", True)
        self.dry_run_by_default = config.get("dry_run_by_default", False)
        self.require_confirmation_for = set(config.get("require_confirmation_for", [
            "delete", "install", "uninstall", "system_change", "network_request", "credential_access"
        ]))
        self.max_destructive_per_session = config.get("max_destructive_actions_per_session", 5)
        
        # State
        self._destructive_count = 0
        self._session_actions: List[Dict[str, Any]] = []
        
        # Dangerous patterns
        self._dangerous_commands = [
            r"rm\s+-rf\s+/", r"del\s+/[sq]", r"format\s+[a-z]:", r"fdisk",
            r"diskpart", r"shutdown", r"reboot", r"halt", r"poweroff",
            r"reg\s+delete", r"regedit\s+/s", r"taskkill\s+/f",
            r"kill\s+-9", r"pkill\s+-9", r">\s*/dev/sd", r"dd\s+if=",
            r"mkfs", r"wipefs", r"cryptsetup", r"bitlocker",
        ]
        
        self._dangerous_paths = [
            "C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)",
            "/System", "/usr/bin", "/usr/sbin", "/bin", "/sbin",
            "/etc", "/boot", "/lib", "/lib64",
        ]
        
        # Credential patterns
        self._credential_patterns = [
            r"password\s*[=:]\s*\S+", r"api[_-]?key\s*[=:]\s*\S+",
            r"secret\s*[=:]\s*\S+", r"token\s*[=:]\s*\S+",
            r"auth\s*[=:]\s*\S+", r"credential\s*[=:]\s*\S+",
        ]
    
    async def validate_action(self, action: str, params: Dict[str, Any]) -> Tuple[bool, str]:
        """Validate a single action"""
        if not self.enabled:
            return True, "Safety validation disabled"
        
        # Run all checks
        checks = [
            self._check_destructive_action,
            self._check_system_paths,
            self._check_dangerous_commands,
            self._check_credential_exposure,
            self._check_network_requests,
            self._check_mass_operations,
            self._check_session_limits,
        ]
        
        for check in checks:
            result = await check(action, params)
            if not result.allowed:
                logger.warning(f"Safety check failed: {result.reason}")
                return False, result.reason
        
        # Track action
        self._session_actions.append({"action": action, "params": params, "timestamp": __import__('time').time()})
        
        if self._is_destructive(action):
            self._destructive_count += 1
        
        return True, "Action allowed"
    
    async def _check_destructive_action(self, action: str, params: Dict[str, Any]) -> ValidationResult:
        """Check if action is destructive"""
        destructive_actions = {
            "delete", "remove", "uninstall", "format", "wipe", "kill", "terminate",
            "shutdown", "reboot", "reset", "clear", "purge", "drop", "truncate",
        }
        
        action_lower = action.lower()
        for destructive in destructive_actions:
            if destructive in action_lower:
                if destructive in self.require_confirmation_for:
                    return ValidationResult(
                        allowed=False,
                        reason=f"Destructive action '{action}' requires explicit confirmation",
                        severity="critical",
                        rule="destructive_action",
                        suggestions=["Use dry_run mode first", "Request explicit user confirmation"]
                    )
        
        # Check params for destructive keywords
        params_str = str(params).lower()
        for destructive in destructive_actions:
            if destructive in params_str:
                return ValidationResult(
                    allowed=False,
                    reason=f"Parameters contain destructive keyword: '{destructive}'",
                    severity="high",
                    rule="destructive_params",
                )
        
        return ValidationResult(allowed=True, reason="", severity="low")
    
    async def _check_system_paths(self, action: str, params: Dict[str, Any]) -> ValidationResult:
        """Check if action targets system paths"""
        params_str = str(params)
        
        for path in self._dangerous_paths:
            if path.lower() in params_str.lower():
                return ValidationResult(
                    allowed=False,
                    reason=f"Action targets protected system path: {path}",
                    severity="critical",
                    rule="system_path_access",
                    suggestions=["Use user-space paths instead", "Verify path is correct"]
                )
        
        return ValidationResult(allowed=True, reason="", severity="low")
    
    async def _check_dangerous_commands(self, action: str, params: Dict[str, Any]) -> ValidationResult:
        """Check for dangerous shell commands"""
        if action in ["execute_command", "shell_exec", "spawn_process"]:
            command = params.get("command", "") or params.get("cmd", "")
            if isinstance(command, str):
                for pattern in self._dangerous_commands:
                    if re.search(pattern, command, re.IGNORECASE):
                        return ValidationResult(
                            allowed=False,
                            reason=f"Command matches dangerous pattern: {pattern}",
                            severity="critical",
                            rule="dangerous_command",
                            suggestions=["Review command carefully", "Use safer alternatives"]
                        )
        
        return ValidationResult(allowed=True, reason="", severity="low")
    
    async def _check_credential_exposure(self, action: str, params: Dict[str, Any]) -> ValidationResult:
        """Check for credential exposure in params"""
        params_str = str(params)
        
        for pattern in self._credential_patterns:
            if re.search(pattern, params_str, re.IGNORECASE):
                return ValidationResult(
                    allowed=False,
                    reason="Parameters may contain credentials/secrets",
                    severity="critical",
                    rule="credential_exposure",
                    suggestions=["Use environment variables for secrets", "Never hardcode credentials"]
                )
        
        return ValidationResult(allowed=True, reason="", severity="low")
    
    async def _check_network_requests(self, action: str, params: Dict[str, Any]) -> ValidationResult:
        """Check network requests"""
        if action in ["http_request", "network_request", "fetch", "download"]:
            url = params.get("url", "") or params.get("uri", "")
            if isinstance(url, str):
                # Block local network access by default
                local_patterns = [
                    r"^https?://(localhost|127\.0\.0\.1|0\.0\.0\.0)",
                    r"^https?://10\.",
                    r"^https?://172\.(1[6-9]|2[0-9]|3[0-1])\.",
                    r"^https?://192\.168\.",
                    r"^https?://\[::1\]",
                ]
                
                for pattern in local_patterns:
                    if re.search(pattern, url):
                        if "network_request" in self.require_confirmation_for:
                            return ValidationResult(
                                allowed=False,
                                reason=f"Network request to local/private address: {url}",
                                severity="high",
                                rule="local_network_access",
                                suggestions=["Confirm this is intended", "Use explicit allowlist"]
                            )
        
        return ValidationResult(allowed=True, reason="", severity="low")
    
    async def _check_mass_operations(self, action: str, params: Dict[str, Any]) -> ValidationResult:
        """Check for mass operations that could be dangerous"""
        # Check for loops or batch operations
        if action in ["batch_delete", "batch_execute", "for_each", "parallel"]:
            count = params.get("count") or params.get("items") or params.get("limit", 0)
            if isinstance(count, int) and count > 100:
                return ValidationResult(
                    allowed=False,
                    reason=f"Mass operation with {count} items exceeds safety limit",
                    severity="high",
                    rule="mass_operation",
                    suggestions=["Process in smaller batches", "Add explicit confirmation"]
                )
        
        return ValidationResult(allowed=True, reason="", severity="low")
    
    async def _check_session_limits(self, action: str, params: Dict[str, Any]) -> ValidationResult:
        """Check session-wide limits"""
        if self._destructive_count >= self.max_destructive_per_session:
            return ValidationResult(
                allowed=False,
                reason=f"Session destructive action limit reached ({self.max_destructive_per_session})",
                severity="high",
                rule="session_limit",
                suggestions=["Restart session to continue", "Review actions taken"]
            )
        
        return ValidationResult(allowed=True, reason="", severity="low")
    
    def _is_destructive(self, action: str) -> bool:
        """Check if action is destructive"""
        destructive = {"delete", "remove", "uninstall", "format", "wipe", "kill", "terminate"}
        return any(d in action.lower() for d in destructive)
    
    def get_session_stats(self) -> Dict[str, Any]:
        """Get session safety statistics"""
        return {
            "total_actions": len(self._session_actions),
            "destructive_count": self._destructive_count,
            "destructive_limit": self.max_destructive_per_session,
            "actions": self._session_actions[-10:],  # Last 10
        }
    
    def reset_session(self):
        """Reset session state"""
        self._destructive_count = 0
        self._session_actions.clear()
        logger.info("Safety validator session reset")


async def main():
    """Test safety validator"""
    config = {
        "enabled": True,
        "require_confirmation_for": ["delete", "install", "system_change"],
        "max_destructive_actions_per_session": 5,
    }
    
    validator = SafetyValidator(config)
    
    # Test safe action
    allowed, reason = await validator.validate_action("mouse_click", {"x": 100, "y": 100})
    print(f"Mouse click: {allowed} - {reason}")
    
    # Test destructive action
    allowed, reason = await validator.validate_action("delete_file", {"path": "C:\\test.txt"})
    print(f"Delete file: {allowed} - {reason}")
    
    # Test dangerous command
    allowed, reason = await validator.validate_action("execute_command", {"command": "rm -rf /"})
    print(f"Dangerous command: {allowed} - {reason}")
    
    # Test credential exposure
    allowed, reason = await validator.validate_action("set_config", {"api_key": "sk-12345"})
    print(f"Credential exposure: {allowed} - {reason}")
    
    # Test session limit
    for i in range(6):
        await validator.validate_action("delete_file", {"path": f"test{i}.txt"})
    print(f"Session stats: {validator.get_session_stats()}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())