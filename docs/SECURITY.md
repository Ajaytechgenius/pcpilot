# PC Pilot Security Model

Comprehensive security architecture and threat model for PC Pilot.

## Security Principles

1. **Least Privilege** - Capability-based permissions, no ambient authority
2. **Defense in Depth** - Multiple validation layers
3. **Fail Secure** - Default deny, explicit allow
4. **Audit Everything** - Tamper-evident logging
5. **User Control** - Explicit consent for sensitive actions
6. **Privacy First** - Local processing preferred, PII scrubbing

## Threat Model

### Assets
| Asset | Sensitivity | Protection |
|-------|-------------|------------|
| User credentials/tokens | Critical | Encrypted config, PII scrubbing |
| File system access | High | Capability-based, path restrictions |
| Shell command execution | Critical | Explicit confirmation, allowlist |
| Network requests | High | Permission-gated, allowlist |
| Screen content | High | Local processing, no cloud without consent |
| Audit logs | High | Signed, append-only, tamper-evident |

### Threat Actors
| Actor | Capability | Mitigation |
|-------|-----------------|
| Malicious prompt injection | Prompt injection detection, tool allowlist, PII scrubbing |
| Compromised skill/plugin | Signed plugins, capability declarations, sandboxing |
| Malicious AI provider response | Response validation, tool call verification |
| Local privilege escalation | Capability-based, no ambient authority |
| Audit log tampering | Ed25519 signatures, hash chaining |
| CAPTCHA bypass | Detection + pause, never auto-solve |
| Data exfiltration | Network permission gates, PII scrubbing |

### Attack Surfaces
```
┌─────────────────────────────────────────────────────────────────┐
│                        USER REQUEST                              │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    PROMPT INJECTION DETECTION                    │
│  • Heuristic patterns (ignore, forget, system, etc.)           │
│  • Embedding-based anomaly detection                            │
│  • Tool call allowlist validation                               │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    PII SCRUBBING (Cloud Providers)               │
│  • Email, phone, SSN, API keys, tokens, passwords               │
│  • Configurable: scrub / block / log                            │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    PERMISSION GATE                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │ Capability  │──│ App         │──│ Skill       │             │
│  │ Check       │  │ Override    │  │ Allowlist   │             │
│  └─────────────┘  └─────────────┘  └─────────────┘             │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
                    ┌────────┴────────┐
                    │   ASK USER      │  (if "ask" or destructive)
                    │   (Toast/Modal) │
                    └────────┬────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    AUDIT LOG (Append-only, Signed)              │
│  { timestamp, capability, action, params, result, consent }    │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    SAFETY VALIDATOR                              │
│  • Destructive action check                                     │
│  • Prompt injection detection                                   │
│  • PII scrubbing (cloud providers)                              │
│  • CAPTCHA detection                                            │
│  • Dry-run simulation                                           │
└────────────────────────────┬────────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    EXECUTOR (Rust + Python)                      │
│  • Screen capture → AI vision → Action planning                 │
│  • Enigo (Rust) / pyautogui (Python) for input                  │
│  • Accessibility APIs for semantic UI interaction               │
└─────────────────────────────────────────────────────────────────┘
```

## Permission System

### Capability Model
```rust
// Atomic capabilities (cannot be subdivided)
enum Capability {
    // Screen & Input
    ScreenCapture, ScreenRecord, KeyboardInput, MouseInput, TouchInput,
    // File System
    FsRead, FsWrite, FsDelete, FsExecute, FsList,
    // Process & Shell
    ProcessSpawn, ProcessKill, ProcessList, ShellExec,
    // Network
    NetHttp, NetWebsocket, NetTcp, NetUdp, NetDns,
    // System
    ClipboardRead, ClipboardWrite, Notifications, SystemPower, SystemAudio,
    // Window Management
    WindowList, WindowControl,
    // Browser
    BrowserNavigate, BrowserClick, BrowserType, BrowserExtract,
    BrowserScreenshot, BrowserCookies, BrowserStorage,
    // AI
    AiChat, AiVision, AiEmbeddings, AiTools, AiLocalModels,
    // Skills (high-level)
    SkillsBrowser, SkillsFiles, SkillsTerminal, SkillsCode, SkillsOs, SkillsMedia,
}
```

### Policy Decisions
| Policy | Behavior |
|--------|----------|
| `allow` | Always permit |
| `deny` | Always block, log audit |
| `ask` | Prompt user, timeout configurable |

### Resolution Order
1. **Skill allowlist** - Trusted skills get declared capabilities
2. **App override** - Per-application policy (e.g., Chrome gets browser caps)
3. **Global capability** - Base policy for capability
4. **Default policy** - Fallback (`ask` by default)

### Example: Browser Automation for Chrome
```toml
[permissions.capabilities]
browser.navigate = "ask"
browser.click = "ask"
browser.type = "ask"
screen.capture = "ask"

[permissions.apps."chrome.exe"]
browser.navigate = "allow"
browser.click = "allow"
browser.type = "allow"
screen.capture = "allow"
net.http = "allow"
```

### Example: Trusted File Operations Skill
```toml
[permissions.skills.trusted]
file_ops = ["fs.read", "fs.write", "fs.list"]
```

When skill declares these capabilities, they're auto-granted without prompting.

## Safety Validator

### Validation Pipeline
```python
async def validate_action(action: str, params: dict) -> ValidationResult:
    checks = [
        check_destructive_action,      # delete, format, install, etc.
        check_system_paths,            # Windows, Program Files, etc.
        check_dangerous_commands,      # rm -rf, format, dd, etc.
        check_credential_exposure,     # passwords, API keys in params
        check_network_requests,        # local/private IP access
        check_mass_operations,         # batch > 100 items
        check_session_limits,          # max destructive per session
    ]
    
    for check in checks:
        result = await check(action, params)
        if not result.allowed:
            return result
    
    return ValidationResult(allowed=True)
```

### Destructive Actions (Require Confirmation)
- File/delete operations: `delete`, `remove`, `uninstall`, `format`, `wipe`
- System: `shutdown`, `reboot`, `reset`, `kill`, `terminate`
- Network: Credential access, external requests to sensitive endpoints
- Shell: Any `shell.exec` with destructive commands

### Path Protection
```toml
[skills.config.file_ops]
config = {
  allowed_paths = ["~/Documents", "~/Downloads", "~/Desktop"],
  blocked_paths = [
    "C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)",
    "/System", "/usr/bin", "/usr/sbin", "/bin", "/sbin",
    "/etc", "/boot", "/lib", "/lib64"
  ],
  max_file_size_mb = 100
}
```

### Credential Detection
```regex
# Patterns scanned in all parameters
password\s*[=:]\s*\S+
api[_-]?key\s*[=:]\s*\S+
secret\s*[=:]\s*\S+
token\s*[=:]\s*\S+
auth\s*[=:]\s*\S+
credential\s*[=:]\s*\S+
```

Action: **scrub** (default) / **block** / **log**

## Audit Logging

### Log Structure
```json
{
  "id": "01ARZ3NDEKTSV4RRFFQ69G5FAV",
  "timestamp": "2025-01-15T10:30:45.123Z",
  "event_type": "ToolCall",
  "capability": "fs.write",
  "app_name": "code.exe",
  "skill_id": "file_ops",
  "action": "Write file: C:\\Users\\user\\Documents\\test.txt",
  "params": {"path": "C:\\Users\\user\\Documents\\test.txt", "content": "[REDACTED]"},
  "result": {"status": "success", "details": "Written 1024 bytes"},
  "permission_decision": {"decision": "allowed", "reason": "Skill file_ops allowlist"},
  "request_id": "01ARZ3NDEKTSV4RRFFQ69G5FAV",
  "parent_id": null,
  "prev_hash": "a1b2c3d4...",
  "hash": "e5f6g7h8...",
  "signature": "i9j0k1l2..."
}
```

### Tamper-Evident Chain
```
Entry N:     hash_N = BLAKE3(entry_N + prev_hash_N-1)
             signature_N = Ed25519.sign(hash_N, private_key)

Verification:
  1. Load public key
  2. For each entry: verify signature
  2. Compute hash chain, verify prev_hash links
  3. Any mismatch = tampering detected
```

### Log Integrity
- **Format**: JSON Lines (append-only)
- **Hash**: BLAKE3 (fast, secure)
- **Signature**: Ed25519 (fast, small)
- **Rotation**: Daily, compressed after 7 days
- **Retention**: 90 days default
- **Export**: JSONL, JSON, CSV, Parquet

### Query Examples
```bash
# All permission denials
pcpilot audit query --event-type PermissionDenied

# Actions by app
pcpilot audit query --app chrome.exe

# Failed actions
pcpilot audit query --result failure

# Export for compliance
pcpilot audit export --format json --output audit.json
```

## CAPTCHA Handling

### Detection Methods
1. **reCAPTCHA v2** - Checkbox iframe detection
2. **reCAPTCHA v3** - Badge in corner
3. **hCaptcha** - Widget detection
4. **Image Grid** - 3x3/4x4 image selection
5. **Text CAPTCHA** - Distorted text
6. **Slider** - Puzzle piece slider

### Response Flow
```
1. Autopilot step captures screen
2. Vision engine analyzes for CAPTCHA
3. If detected (confidence > 0.85):
   a. PAUSE autopilot immediately
   b. Create persistent notification:
      🔔 "CAPTCHA Detected on Chrome"
      [View Screenshot] [Resume Autopilot] [Open Browser]
   c. Log audit entry: CaptchaDetected (blocked)
   d. Wait for user action
4. User solves CAPTCHA manually
5. User clicks "Resume Autopilot"
6. Autopilot continues from next step
```

### Configuration
```toml
[autopilot]
pause_on_captcha = true
notify_on_captcha = true
auto_resume_after_captcha = false
captcha_detection_confidence = 0.85

[notifications.captcha]
sound = true
persistent = true
action_button = "Resume Autopilot"
timeout_seconds = 0  # No auto-dismiss
```

## Network Security

### Request Validation
```toml
[permissions.capabilities]
net.http = "ask"
net.websocket = "deny"
net.tcp = "deny"
net.udp = "deny"
net.dns = "allow"
```

### Local Network Blocking
```python
# Blocked by default (RFC 1918 + localhost)
BLOCKED_PATTERNS = [
    r"^https?://(localhost|127\.0\.0\.1|0\.0\.0\.0)",
    r"^https?://10\.",
    r"^https?://172\.(1[6-9]|2[0-9]|3[0-1])\.",
    r"^https?://192\.168\.",
    r"^https?://\[::1\]",
]
```

## Skill/Plugin Security

### Plugin Signing (Future)
```toml
[skills]
allow_unsigned_plugins = false
plugin_signature_required = true
```

### Capability Declaration
```python
class MySkill(DeclarativeSkill):
    @skill_action(
        name="backup",
        description="Backup files to ZIP",
        capabilities=["fs.read", "fs.write", "fs.list"]  # Declared
    )
    async def action_backup(self, params):
        # Runtime validated against declared capabilities
        pass
```

### Sandboxing
- Python sidecar runs in separate process
- No direct access to Rust process memory
- Communication via stdio JSON-RPC
- Timeouts on all operations

## Configuration Security

### Environment Variable Expansion
```toml
# Supports ${VAR} and ${VAR:-default}
api_key = "${OPENAI_API_KEY}"
api_key = "${CUSTOM_KEY:-default_value}"
```

### Config Integrity
```toml
[security]
verify_config_integrity = true
config_lock_file = ""  # Auto-generated hash
encrypt_sensitive_config = true
```

### Session Management
```toml
[security]
require_auth_for_admin = true
session_timeout_minutes = 60
```

## Compliance

### GDPR
- ✅ Data minimization (local processing)
- ✅ Right to access (audit log export)
- ✅ Right to deletion (config + audit purge)
- ✅ Data portability (JSONL export)
- ✅ Privacy by design (local-first)

### SOC 2
- ✅ Access controls (capability-based)
- ✅ Audit logging (tamper-evident)
- ✅ Encryption (config, transit)
- ✅ Monitoring (audit log queries)

### HIPAA (with configuration)
- ✅ Local-only providers (Ollama, llama.cpp)
- ✅ PII scrubbing
- ✅ Audit trail
- ⚠️ Requires BAA with cloud providers

## Incident Response

### Compromise Indicators
| Indicator | Action |
|-----------|--------|
| Unexpected permission grants | Review audit log, revoke |
| Unknown skills installed | Verify signatures, remove |
| Anomalous network requests | Block at firewall, investigate |
| Audit log gaps | Verify hash chain, restore backup |

### Recovery Procedures
1. **Revoke all permissions** - Reset to defaults
2. **Verify audit log** - Check hash chain integrity
3. **Remove unknown skills** - `pcpilot skills uninstall <id>`
4. **Rotate API keys** - Update in config
5. **Review recent actions** - `pcpilot audit query --since 24h`

## Security Checklist

### Deployment
- [ ] EV code signing certificate (Windows)
- [ ] Developer ID + Notarization (macOS)
- [ ] Reproducible builds
- [ ] Dependency scanning (cargo audit, pip-audit)
- [ ] SBOM generation

### Runtime
- [ ] Config file permissions (600)
- [ ] Audit log directory permissions (700)
- [ ] API keys in environment (not config)
- [ ] Local providers preferred
- [ ] PII scrubbing enabled
- [ ] CAPTCHA detection enabled

### Operations
- [ ] Audit log monitoring alerts
- [ ] Regular integrity verification
- [ ] Backup audit logs offsite
- [ ] Regular permission reviews
- [ ] Skill/plugin inventory