# PC Pilot Configuration Reference

Complete reference for `pcpilot.toml` configuration file.

## File Location

| Platform | Path |
|----------|------|
| Windows | `%APPDATA%\pcpilot\pcpilot.toml` |
| macOS | `~/Library/Application Support/pcpilot/pcpilot.toml` |
| Linux | `~/.config/pcpilot/pcpilot.toml` |

## Configuration Sections

### [app] - Application Settings
```toml
[app]
name = "PC Pilot"              # Application name
version = "0.1.0"              # Version (auto-filled)
data_dir = ""                  # Custom data directory (empty = default)
log_level = "info"             # trace, debug, info, warn, error
auto_check_updates = true      # Check for updates on startup
start_minimized = false        # Start minimized to tray
enable_tray = true             # Show system tray icon
enable_global_shortcuts = true # Enable Ctrl+Shift+P/C/S shortcuts
enable_crash_reporting = true  # Send crash reports
locale = ""                    # Language (empty = system)
```

### [ai] - AI Provider Settings
```toml
[ai]
default_provider = "auto"      # auto, openai, nvidia, ollama, openrouter, groq, together, llamacpp
default_model = ""             # Override default model
max_tokens = 8192              # Max tokens per request
temperature = 0.7              # Sampling temperature (0.0-2.0)
top_p = 0.95                   # Nucleus sampling (0.0-1.0)
timeout_seconds = 120          # Request timeout
max_retries = 3                # Retry failed requests
retry_delay_ms = 1000          # Delay between retries
stream_responses = true        # Stream responses
```

#### [ai.providers.openai]
```toml
[ai.providers.openai]
enabled = true
api_key = "${OPENAI_API_KEY}"  # Environment variable expansion
base_url = "https://api.openai.com/v1"
organization = ""              # Optional org ID
default_model = "gpt-4o"
models = ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"]
max_concurrent = 5
rate_limit_rpm = 500
rate_limit_tpm = 200000

[ai.providers.openai.vision]
enabled = true
model = "gpt-4o"
max_image_size_mb = 20
detail = "high"                # low, high, auto
```

#### [ai.providers.nvidia]
```toml
[ai.providers.nvidia]
enabled = true
api_key = "${NVIDIA_API_KEY}"
base_url = "https://integrate.api.nvidia.com/v1"
default_model = "nvidia/nemotron-3-ultra"
models = ["nvidia/nemotron-3-ultra", "nvidia/llama-3.1-nemotron-70b-instruct"]
max_concurrent = 3
rate_limit_rpm = 100
rate_limit_tpm = 50000

[ai.providers.nvidia.nim]
enabled = true
base_url = "https://integrate.api.nvidia.com/v1"
models = ["meta/llama-3.1-405b-instruct", "meta/llama-3.1-70b-instruct"]
```

#### [ai.providers.ollama]
```toml
[ai.providers.ollama]
enabled = true
base_url = "http://localhost:11434"
default_model = "llama3.1:8b"
models = ["llama3.1:8b", "llama3.1:70b", "codellama:34b", "qwen2.5:32b"]
max_concurrent = 2
keep_alive = "5m"
timeout_seconds = 300
auto_pull = true
extra_headers = {}
```

#### [ai.providers.openrouter]
```toml
[ai.providers.openrouter]
enabled = true
api_key = "${OPENROUTER_API_KEY}"
base_url = "https://openrouter.ai/api/v1"
default_model = "anthropic/claude-3.5-sonnet"
models = ["anthropic/claude-3.5-sonnet", "anthropic/claude-3-opus", "google/gemini-pro-1.5"]
max_concurrent = 5
rate_limit_rpm = 200
rate_limit_tpm = 100000
referer = "https://pcpilot.app"
title = "PC Pilot"
```

#### [ai.providers.groq]
```toml
[ai.providers.groq]
enabled = true
api_key = "${GROQ_API_KEY}"
base_url = "https://api.groq.com/openai/v1"
default_model = "llama-3.1-70b-versatile"
models = ["llama-3.1-70b-versatile", "llama-3.1-8b-instant", "mixtral-8x7b-32768"]
max_concurrent = 10
rate_limit_rpm = 1000
rate_limit_tpm = 500000
```

#### [ai.providers.together]
```toml
[ai.providers.together]
enabled = true
api_key = "${TOGETHER_API_KEY}"
base_url = "https://api.together.xyz/v1"
default_model = "meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo"
models = ["meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo", "mistralai/Mixtral-8x22B-Instruct-v0.1"]
max_concurrent = 5
rate_limit_rpm = 200
rate_limit_tpm = 100000
```

#### [ai.providers.llamacpp]
```toml
[ai.providers.llamacpp]
enabled = true
binary_path = ""               # Empty = bundled llama.cpp
model_path = ""                # Empty = models_dir + default_model
models_dir = ""                # Empty = $DATADIR/models
context_size = 8192
gpu_layers = -1                # -1 = all layers on GPU
threads = 0                    # 0 = auto
batch_size = 512
ubatch_size = 512
flash_attn = true
mmap = true
mlock = false
numa = false
default_model = "llama-3.1-8b-instruct-q4_k_m.gguf"
model_args = {}
```

### [ai.router] - Smart Model Routing
```toml
[ai.router]
enabled = true
strategy = "task_aware"        # task_aware, cost_optimized, speed_optimized, local_first, manual
fallback_chain = ["openrouter", "openai", "groq", "nvidia", "ollama", "llamacpp"]
cost_weight = 0.2
speed_weight = 0.3
quality_weight = 0.4
local_preference = 0.1

[ai.router.task_rules]
coding = ["openrouter:anthropic/claude-3.5-sonnet", "openai:gpt-4o", "groq:llama-3.1-70b-versatile"]
vision = ["openai:gpt-4o", "nvidia:nvidia/nemotron-3-ultra", "openrouter:google/gemini-pro-1.5"]
reasoning = ["openai:o1-preview", "openrouter:anthropic/claude-3-opus", "nvidia:nvidia/nemotron-3-ultra"]
fast = ["groq:llama-3.1-8b-instant", "ollama:llama3.1:8b", "llamacpp:llama-3.1-8b-instruct-q4_k_m"]
local = ["ollama:llama3.1:8b", "llamacpp:llama-3.1-8b-instruct-q4_k_m", "ollama:qwen2.5:32b"]
cost_sensitive = ["groq:llama-3.1-8b-instant", "openrouter:meta-llama/llama-3.1-8b-instruct", "ollama:llama3.1:8b"]
```

### [ai.safety] - Content Safety
```toml
[ai.safety]
enabled = true
prompt_injection_detection = true
pii_detection = true
pii_action = "scrub"           # scrub, block, log
content_filter = true
block_categories = ["hate", "harassment", "violence", "sexual", "self-harm", "illegal"]
max_prompt_tokens = 100000
max_context_tokens = 128000
sanitize_logs = true
audit_all_requests = true
```

### [permissions] - Capability-Based Permissions
```toml
[permissions]
default_policy = "ask"         # allow, deny, ask

[permissions.capabilities]
# Screen & Input
screen.capture = "allow"
screen.record = "ask"
input.keyboard = "ask"
input.mouse = "ask"
input.touch = "deny"

# File System
fs.read = "allow"
fs.write = "ask"
fs.delete = "deny"
fs.execute = "deny"
fs.list = "allow"

# Process & Shell
process.spawn = "deny"
process.kill = "deny"
process.list = "allow"
shell.exec = "deny"

# Network
net.http = "ask"
net.websocket = "deny"
net.tcp = "deny"
net.udp = "deny"
net.dns = "allow"

# System
system.clipboard = "ask"
system.notifications = "allow"
system.power = "deny"
system.audio = "deny"

# Window Management
window.list = "allow"
window.focus = "ask"
window.move = "ask"
window.resize = "ask"
window.close = "deny"

# Browser Automation
browser.navigate = "ask"
browser.click = "ask"
browser.type = "ask"
browser.extract = "ask"
browser.screenshot = "ask"
browser.cookies = "deny"
browser.storage = "deny"

# AI & ML
ai.chat = "allow"
ai.vision = "allow"
ai.embeddings = "allow"
ai.tools = "allow"
ai.local_models = "allow"

# Skills
skills.browser = "ask"
skills.files = "ask"
skills.terminal = "deny"
skills.code = "ask"
skills.os = "ask"
skills.media = "deny"
```

#### [permissions.apps] - Per-Application Overrides
```toml
[permissions.apps."*"]
# Wildcard defaults

[permissions.apps."code.exe"]
screen.capture = "allow"
input.keyboard = "allow"
input.mouse = "allow"
window.focus = "allow"
window.move = "allow"
window.resize = "allow"

[permissions.apps."chrome.exe"]
screen.capture = "allow"
net.http = "allow"
input.keyboard = "allow"
input.mouse = "allow"

[permissions.apps."firefox.exe"]
screen.capture = "allow"
net.http = "allow"
input.keyboard = "allow"
input.mouse = "allow"

[permissions.apps."powershell.exe"]
process.spawn = "ask"
shell.exec = "ask"

[permissions.apps."cmd.exe"]
process.spawn = "ask"
shell.exec = "ask"

[permissions.apps."wt.exe"]
process.spawn = "ask"
shell.exec = "ask"

[permissions.apps."explorer.exe"]
window.list = "allow"
window.focus = "allow"
window.move = "allow"
window.resize = "allow"
fs.list = "allow"
```

#### [permissions.skills] - Trusted Skill Allowlists
```toml
[permissions.skills.trusted]
file_ops = ["fs.read", "fs.write", "fs.list"]
terminal = ["shell.exec", "process.spawn", "process.list"]
browser = ["net.http", "screen.capture", "input.keyboard", "input.mouse"]
window_manager = ["window.list", "window.focus", "window.move", "window.resize"]
```

### [autopilot] - Autopilot Configuration
```toml
[autopilot]
enabled = true
max_concurrent = 1
step_delay_ms = 500
screenshot_before_action = true
audit_screenshots = true
max_retries = 3
vision_confidence_threshold = 0.85
enabled_skills = ["browser", "file_ops", "terminal", "window_mgmt", "text_input", "ocr"]
system_prompt = """
You are PC Pilot, an AI assistant that controls the user's computer.
You have access to screen capture, mouse/keyboard control, window management, file operations, and shell execution.
Always ask for confirmation before destructive actions (delete, format, install, system changes).
If you encounter a CAPTCHA, pause immediately and notify the user.
Work step by step, taking screenshots to verify each action.
Be precise and careful - the user is watching.
"""
max_steps = 50
pause_on_error = true
pause_on_captcha = true
notify_on_captcha = true
```

### [skills] - Skill System
```toml
[skills]
enabled = true
enabled_skills = ["browser", "file_ops", "terminal", "window_mgmt", "text_input", "ocr", "clipboard"]
plugin_dirs = ["~/.pcpilot/skills", "%APPDATA%/pcpilot/skills"]
auto_reload = true

[skills.config.browser]
enabled = true
config = { default_browser = "chrome", headless = false, viewport = { width = 1280, height = 720 } }
required_capabilities = ["net.http", "screen.capture", "input.keyboard", "input.mouse"]

[skills.config.file_ops]
enabled = true
config = { allowed_paths = ["~/Documents", "~/Downloads", "~/Desktop"], max_file_size_mb = 100 }
required_capabilities = ["fs.read", "fs.write", "fs.list"]

[skills.config.terminal]
enabled = true
config = { shell = "powershell", timeout_seconds = 30, working_dir = "~" }
required_capabilities = ["shell.exec", "process.spawn", "process.list"]

[skills.config.window_mgmt]
enabled = true
config = { animation_duration_ms = 200 }
required_capabilities = ["window.list", "window.focus", "window.move", "window.resize"]

[skills.config.text_input]
enabled = true
config = { typing_speed_wpm = 60, delay_between_keys_ms = 10 }
required_capabilities = ["input.keyboard"]

[skills.config.ocr]
enabled = true
config = { engine = "tesseract", languages = ["eng"], dpi = 300 }
required_capabilities = ["screen.capture"]

[skills.config.clipboard]
enabled = true
config = { max_history = 100 }
required_capabilities = ["system.clipboard"]
```

### [notifications] - Notification Settings
```toml
[notifications]
[notifications.captcha]
sound = true
persistent = true
action_button = "Resume Autopilot"
timeout_seconds = 0

[notifications.permission_request]
sound = true
timeout_ms = 30000

[notifications.audit_alert]
sound = false
persistent = false

[notifications.task_complete]
sound = true
persistent = false

[notifications.error]
sound = true
persistent = true
```

### [logging] - Audit & Logging
```toml
[logging]
level = "info"
audit_log_path = ""            # Empty = $DATADIR/audit.log
audit_retention_days = 90
audit_signing_key = ""         # Empty = no signing
max_log_files = 10
max_log_size_mb = 100
compress_rotated = true
json_format = true
```

### [ui] - User Interface
```toml
[ui]
theme = "system"               # light, dark, system
language = "en"
start_minimized = false
show_tray_icon = true
enable_animations = true
sidebar_width = 280
chat_width = 800
custom_css = ""
```

### [security] - Security Settings
```toml
[security]
verify_config_integrity = true
config_lock_file = ""          # Empty = auto
require_auth_for_admin = true
session_timeout_minutes = 60
encrypt_sensitive_config = true
sandbox_python_sidecar = true
```

### [update] - Auto-Update
```toml
[update]
enabled = true
channel = "stable"             # stable, beta, nightly
check_interval_hours = 6
auto_download = true
auto_install = false
allow_prerelease = false
signature_verification = true
```

### [experimental] - Experimental Features
```toml
[experimental]
mcp_enabled = false            # Model Context Protocol
mcp_servers = []
wasm_plugins = false
distributed_autopilot = false
telemetry_enabled = false
telemetry_endpoint = ""
```

## Environment Variable Expansion

All string values support `${VAR}` and `${VAR:-default}` syntax:
```toml
api_key = "${OPENAI_API_KEY}"
model_path = "${HOME}/models/llama.gguf"
data_dir = "${APPDATA}/pcpilot"           # Windows
data_dir = "${XDG_CONFIG_HOME}/pcpilot"   # Linux
```

## Validation

Run validation:
```bash
# From built binary
pcpilot --validate-config

# Or from source
cargo run -- validate-config
```

## Example Complete Config

See `pcpilot.default.toml` for a complete example with all options.