# Changelog

All notable changes to PC Pilot will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Initial project structure with Tauri + React + Rust + Python
- Multi-provider AI support (OpenAI, NVIDIA NIM, Ollama, OpenRouter, Groq, Together, llama.cpp)
- Capability-based permission system with app-specific overrides
- Tamper-evident audit logging with cryptographic signatures
- Autopilot mode with plan-execute-verify loop
- CAPTCHA detection with user notification
- Python sidecar for heavy AI/automation tasks
- Extensible skill plugin system
- Claude-style desktop UI with chat, sidebar, settings
- Configuration via `pcpilot.toml` with environment variable expansion
- Global hotkeys for quick access

### Security
- Prompt injection detection
- PII scrubbing before cloud API calls
- Destructive action confirmation gates
- Dry-run mode
- Session-based destructive action limits

## [0.1.0] - 2025-01-XX

### Added
- Project initialization
- Core architecture
- Basic AI provider integrations
- Screen capture and input automation (Windows)
- Basic chat interface
- Configuration system

---

## Release Types

- **Major** - Breaking changes, major architecture shifts
- **Minor** - New features, new providers, new skills (backward compatible)
- **Patch** - Bug fixes, security patches, minor improvements

## Versioning Strategy

- `v0.x.x` - Pre-1.0, API may change
- `v1.0.0` - First stable release with stable API
- Even minor versions (0.2, 0.4) - Stable releases
- Odd minor versions (0.1, 0.3) - Development/preview releases