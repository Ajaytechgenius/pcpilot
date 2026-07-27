# PC Pilot - AI PC Autopilot

<div align="center">
  <img src="docs/logo.svg" alt="PC Pilot Logo" width="200"/>
  
  <h3>Your AI assistant that controls your computer</h3>
  
  <p>
    <a href="#features">Features</a> •
    <a href="#quick-start">Quick Start</a> •
    <a href="#configuration">Configuration</a> •
    <a href="#architecture">Architecture</a> •
    <a href="#security">Security</a> •
    <a href="#contributing">Contributing</a>
  </p>
  
  <p>
    <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey" alt="Platform">
    <img src="https://img.shields.io/badge/License-MIT-green" alt="License">
    <img src="https://img.shields.io/badge/Version-0.1.0-blue" alt="Version">
  </p>
</div>

---

## 🎯 Features

### 🤖 Multi-Provider AI Support
| Provider | Models | Best For |
|----------|--------|----------|
| **OpenRouter** | Claude 3.5 Sonnet, GPT-4o, Gemini 1.5, Llama 3.1 405B | General chat, coding, vision |
| **OpenAI** | GPT-4o, GPT-4o Mini, o1 Preview | Premium quality, vision |
| **NVIDIA NIM** | Nemotron 3 Ultra, Llama 3.1 Nemotron 70B | Reasoning, enterprise |
| **Ollama** | Llama 3.1, CodeLlama, Qwen 2.5, Nemotron 3 | **Local/private** |
| **Groq** | Llama 3.1 70B, Mixtral 8x7B | **Speed** |
| **Together AI** | Llama 3.1 405B, Mixtral 8x22B | Large models |
| **llama.cpp** | Any GGUF model | **Offline/local GGUF** |

**Smart Router** automatically selects the best provider for each task:
- Coding → OpenRouter (Claude 3.5 Sonnet)
- Vision → OpenAI (GPT-4o) / NVIDIA
- Fast/cheap → Groq (Llama 3.1 8B)
- Local/private → Ollama / llama.cpp

### 🖥️ Full PC Control
- **Screen Capture** - Full screen, region, specific window
- **Mouse/Keyboard** - Click, drag, type, hotkeys, scroll
- **Window Management** - List, focus, move, resize, minimize
- **File Operations** - Read, write, list, search (with path restrictions)
- **Shell/Terminal** - Execute commands, run scripts
- **Browser Automation** - Navigate, click, type, extract, screenshot
- **OCR** - Extract text from screen (Tesseract/EasyOCR)
- **Computer Vision** - Template matching, UI detection, CAPTCHA detection

### 🎮 Autopilot Mode
```
User: "Create a GitHub repo for my project, push the code, and enable GitHub Pages"

PC Pilot:
1. 📸 Screenshot → Analyze current directory
2. 🌐 Open browser → github.com
3. ✍️ Create new repository
4. 💻 Open terminal → git init, add, commit
5. 📤 Push to GitHub
6. ⚙️ Enable Pages in settings
7. ✅ Notify when done
```

**Safety Features:**
- ✋ **Permission gates** - Ask before destructive actions
- 🛑 **CAPTCHA detection** - Pauses autopilot, notifies you
- 🔍 **Action verification** - Screenshots before/after each step
- 📝 **Audit log** - Tamper-evident log of all actions
- 🧪 **Dry-run mode** - Preview actions without executing

### 🎨 Claude-Like Interface
- **Sidebar** - Chats, Autopilot, Skills, Permissions, Audit Log, Settings
- **Chat** - Streaming responses, code blocks, tool call visualization
- **Model Selector** - Quick switch between providers/models
- **Resizable Panels** - Customize layout
- **Dark/Light/System Theme** - Matches your OS
- **Global Hotkeys** - `Ctrl+Shift+P` (autopilot), `Ctrl+Shift+C` (chat)

### 🔌 Extensible Skill System
```python
# ~/.pcpilot/skills/my_skill/main.py
from pcpilot.skills import DeclarativeSkill, skill_action, SkillResult

class MyCustomSkill(DeclarativeSkill):
    @skill_action(name="backup_project", description="Backup project to ZIP")
    async def action_backup(self, params: dict) -> SkillResult:
        # Your custom automation here
        return SkillResult(success=True, result={"path": "backup.zip"})

# Auto-discovered and available in UI
```

### 📋 Configuration (`pcpilot.toml`)
```toml
# All behavior in one editable file
[ai.router]
strategy = "task_aware"  # or cost_optimized, local_first

[permissions.capabilities]
screen.capture = "allow"
input.keyboard = "ask"
fs.write = "ask"
shell.exec = "deny"  # Requires explicit approval

[autopilot]
enabled = true
max_steps = 50
pause_on_captcha = true

[skills]
enabled = ["browser", "file_ops", "terminal", "window_mgmt"]
plugin_dirs = ["~/.pcpilot/skills"]
```

---

## 🚀 Quick Start

### Prerequisites
- **Windows 10/11** (primary), macOS 13+, or Linux
- **Rust** 1.75+ (`rustup`)
- **Node.js** 20+ (`nvm` recommended)
- **Python** 3.11+ (bundled in release)
- **Ollama** (optional, for local models): `curl -fsSL https://ollama.ai/install.sh | sh`

### Development Build
```bash
# Clone
git clone https://github.com/pcpilot/pcpilot
cd pcpilot

# Install frontend deps
cd frontend && npm ci && cd ..

# Build Python sidecar (one-time)
cd python-sidecar
uv venv .venv && .venv\Scripts\activate  # Windows
uv pip install -e . --group dev
pyinstaller --clean --noconfirm pcpilot-sidecar.spec
cd ..

# Build & run
python scripts/build.py all        # Full build
python scripts/build.py dev-sidecar  # Sidecar with hot reload

# Tauri dev mode
cd src-tauri && cargo tauri dev
```

### Release Download
Download the latest installer from [GitHub Releases](https://github.com/pcpilot/pcpilot/releases):
- **Windows**: `PCPilot_Setup_x64.msi` or `.exe`
- **macOS**: `PCPilot_aarch64.dmg` (Apple Silicon)
- **Linux**: `PCPilot.AppImage` or `.deb`

### First Run
1. **Launch PC Pilot** - Opens to welcome screen
2. **Add API Keys** - Settings → Providers → Enter keys (or set env vars)
   - `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `NVIDIA_API_KEY`, etc.
3. **Start Ollama** (optional) - `ollama serve` + `ollama pull llama3.1:8b`
4. **New Chat** - Click `+` or press `Ctrl+Shift+C`
5. **Try Autopilot** - Click ⚡ Autopilot tab, describe a task

---

## ⚙️ Configuration

### Config File Locations
| OS | Path |
|---|---|
| **Windows** | `%APPDATA%\pcpilot\pcpilot.toml` |
| **macOS** | `~/Library/Application Support/pcpilot/pcpilot.toml` |
| **Linux** | `~/.config/pcpilot/pcpilot.toml` |

### Environment Variables (Recommended for API Keys)
```bash
# Windows PowerShell
$env:OPENAI_API_KEY = "sk-..."
$env:OPENROUTER_API_KEY = "sk-or-..."
$env:NVIDIA_API_KEY = "nvapi-..."

# Linux/macOS
export OPENAI_API_KEY="sk-..."
export OPENROUTER_API_KEY="sk-or-..."
```

### Key Configuration Sections
```toml
[ai]
default_provider = "auto"  # auto, openai, openrouter, nvidia, ollama, groq, together, llamacpp

[ai.providers.openrouter]
api_key = "${OPENROUTER_API_KEY}"
default_model = "anthropic/claude-3.5-sonnet"

[ai.providers.ollama]
base_url = "http://localhost:11434"
auto_pull = true

[ai.safety]
prompt_injection_detection = true
pii_action = "scrub"  # scrub, block, log

[permissions]
default_policy = "ask"
capabilities = { screen.capture = "allow", shell.exec = "deny" }

[autopilot]
enabled = true
step_delay_ms = 500
vision_confidence_threshold = 0.85

[notifications.captcha]
sound = true
persistent = true
action_button = "Resume Autopilot"
```

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Tauri Frontend (React)                   │
│  ┌─────────┐ ┌──────────┐ ┌────────┐ ┌────────┐ ┌────────┐  │
│  │  Chat   │ │Autopilot │ │ Skills │ │ Perms  │ │ Audit  │  │
│  └────┬────┘ └────┬─────┘ └────┬───┘ └────┬───┘ └────┬───┘  │
│       │           │            │          │          │       │
│       └───────────┼────────────┼──────────┼──────────┘       │
│                   ▼            ▼          ▼                  │
│         ┌─────────────────────────────────────────┐          │
│         │          Tauri IPC Layer                │          │
│         └────────────────────┬────────────────────┘          │
└───────────────────────────────┼──────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
          ┌─────────────────┐     ┌─────────────────┐
          │  Rust Backend   │     │ Python Sidecar  │
          │  (Tauri Core)   │◀───▶│  (JSON-RPC)     │
          │                 │     │                 │
          │ • Config Mgmt   │     │ • AI Providers  │
          │ • Permissions   │     │ • Vision Engine │
          │ • Audit Log     │     │ • Automation    │
          │ • Window/Sys    │     │ • Autopilot     │
          │ • Tray/Shortcuts│     │ • Skills/Plugins│
          └─────────────────┘     └─────────────────┘
```

### Components

| Layer | Technology | Responsibility |
|-------|------------|----------------|
| **Frontend** | React 18 + TypeScript + Vite | UI, Chat, Settings, Visualization |
| **Backend** | Rust + Tauri 2 | Config, Permissions, Audit, System Integration |
| **Sidecar** | Python 3.11 + uv | AI Providers, Vision, Automation, Autopilot |
| **IPC** | JSON-RPC over stdio | Type-safe communication |
| **Config** | TOML + Figment | Hot-reloadable, validated, env-expansion |
| **Database** | SQLite (sqlx) | Audit log, conversation history |

### Data Flow (Autopilot Step)
```
1. User: "Click the submit button"
2. Rust: Capture screen → send to Python
3. Python: Vision engine detects CAPTCHA? → No
4. Python: LLM plans action (click at x,y)
5. Rust: Permission check (input.mouse for chrome.exe)
6. Rust: If "ask" → notify user → wait for approval
7. Python: Execute click via pyautogui
8. Python: Capture screen after → verify with vision
9. Python: Return result → Rust → UI update
10. Audit log entry created (signed)
```

---

## 🔒 Security

### Threat Model
| Threat | Mitigation |
|--------|------------|
| **Prompt Injection** | Heuristic + embedding-based detection; strict tool allowlist |
| **PII Leakage** | Automatic PII detection + scrubbing before cloud API calls |
| **Unauthorized Actions** | Capability-based permissions + explicit user confirmation for destructive ops |
| **CAPTCHA Bypass** | **Never** auto-solve; detect + pause + notify user |
| **Malicious Skills** | Signed plugins, capability declarations, sandboxed execution |
| **Audit Tampering** | Append-only log + Ed25519 signatures + hash chaining |
| **Config Tampering** | SHA256 lock file + optional encryption |

### Permission Model
```
Capability (atomic)     →  "input.mouse", "fs.write", "shell.exec"
App Override            →  "chrome.exe": {input.mouse: "allow"}
Skill Allowlist         →  "browser": ["net.http", "input.mouse", "screen.capture"]
Default Policy          →  "ask" | "allow" | "deny"
```

### Audit Log
- **Every** security-relevant event logged
- Cryptographically signed (Ed25519)
- Hash-chained (tamper-evident)
- Queryable, exportable (JSONL/CSV/Parquet)
- 90-day retention (configurable)

---

## 🛠️ Development

### Project Structure
```
pcpilot/
├── src-tauri/              # Rust backend
│   ├── src/
│   │   ├── main.rs         # Entry point
│   │   ├── config/         # TOML config + validation
│   │   ├── permissions/    # Capability system + audit
│   │   ├── ai/             # Provider traits (Rust side)
│   │   ├── automation/     # Screen/input (Rust side)
│   │   ├── ipc/            # Python sidecar communication
│   │   └── state/          # App state management
│   └── Cargo.toml
├── python-sidecar/         # Python automation + AI
│   ├── src/
│   │   ├── ai/providers/   # OpenAI, NVIDIA, Ollama, etc.
│   │   ├── ai/vision/      # OCR, UI detection, CAPTCHA
│   │   ├── automation/     # Executor, autopilot, plugins
│   │   ├── safety/         # Action validation
│   │   └── notifications/  # Desktop + webhook alerts
│   └── pyproject.toml
├── frontend/               # React + TypeScript
│   ├── src/
│   │   ├── components/     # Chat, Sidebar, Panels
│   │   ├── hooks/          # useAutopilot, useChat, etc.
│   │   ├── stores/         # Zustand state
│   │   └── types/          # TypeScript types
│   └── package.json
├── scripts/                # Build automation
└── pcpilot.default.toml    # Default config template
```

### Running Tests
```bash
# Rust tests
cd src-tauri && cargo test

# Python tests
cd python-sidecar && uv run pytest

# Frontend tests
cd frontend && npm test

# E2E (requires built app)
cd scripts && python test_e2e.py
```

### Adding a New AI Provider
1. **Rust**: Add provider struct in `src/ai/providers/`
2. **Python**: Implement `AIProvider` in `python-sidecar/src/ai/providers/`
3. **Config**: Add section to `pcpilot.default.toml` + `schema.rs`
4. **Frontend**: Add to provider list in Settings

### Creating a Custom Skill
```bash
# 1. Create skill directory
mkdir -p ~/.pcpilot/skills/my_skill

# 2. Create skill.json
cat > ~/.pcpilot/skills/my_skill/skill.json <<EOF
{
  "name": "my_skill",
  "version": "1.0.0",
  "description": "My custom automation",
  "capabilities": ["fs.read", "fs.write"],
  "entry_point": "main.py"
}
EOF

# 3. Create main.py with DeclarativeSkill
cat > ~/.pcpilot/skills/my_skill/main.py <<EOF
from pcpilot.skills import DeclarativeSkill, skill_action, SkillResult

class MySkill(DeclarativeSkill):
    @skill_action(name="do_thing", description="Does something cool")
    async def action_do_thing(self, params: dict) -> SkillResult:
        # Your code here
        return SkillResult(success=True, result={"message": "Done!"})
EOF

# 4. Restart PC Pilot or Settings → Skills → Reload
```

---

## 📦 Distribution

### Build for Release
```bash
# Full build with signing (requires certificates)
python scripts/build.py all --target x86_64-pc-windows-msvc --sign

# Output in dist/
# - PCPilot_Setup_x64.msi
# - PCPilot_x64.msix
# - PCPilot_x64.exe (NSIS)
```

### Auto-Updates
- Tauri updater configured for GitHub Releases
- Ed25519 signature verification
- Channels: stable, beta, nightly
- `tauri.conf.json` → `updater.endpoints`

### Code Signing (Windows)
```bash
# EV certificate required for SmartScreen
signtool sign /fd sha256 /tr http://timestamp.digicert.com \
  /td sha256 /sha1 <THUMBPRINT> PCPilot_Setup_x64.exe
```

---

## 🤝 Contributing

1. Fork the repository
2. Create feature branch: `git checkout -b feat/amazing-feature`
3. Make changes with tests
4. Run `cargo fmt && cargo clippy` (Rust) / `ruff check` (Python)
5. Submit PR with description

### Code Style
- **Rust**: `rustfmt` + `clippy` (pedantic)
- **Python**: `ruff` + `black` (line-length 100)
- **TypeScript**: `eslint` + `prettier`
- **Commits**: Conventional Commits (`feat:`, `fix:`, `docs:`, etc.)

---

## 📄 License

MIT License - see [LICENSE](LICENSE) for details.

---

## 🙏 Acknowledgments

- **Tauri** - Amazing Rust/Web framework
- **OpenRouter** - Unified API for 100+ models
- **Ollama** - Making local LLMs accessible
- **Groq** - Incredible inference speed
- **NVIDIA** - Nemotron models
- **llama.cpp** - Efficient GGUF inference
- **All open-source AI/ML libraries** that make this possible

---

## 📞 Support

- **Issues**: [GitHub Issues](https://github.com/pcpilot/pcpilot/issues)
- **Discussions**: [GitHub Discussions](https://github.com/pcpilot/pcpilot/discussions)
- **Discord**: [PC Pilot Community](https://discord.gg/pcpilot) (planned)

---

<div align="center">
  <strong>Made with ❤️ by the PC Pilot team</strong>
  <br>
  <sub>Empowering humans with AI that can actually *do* things</sub>
</div>