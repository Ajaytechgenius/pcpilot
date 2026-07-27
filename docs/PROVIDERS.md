# PC Pilot AI Providers Guide

Complete guide to configuring and using AI providers in PC Pilot.

## Supported Providers

| Provider | Type | Models | Best For | Cost |
|----------|------|--------|----------|------|
| **OpenRouter** | Cloud | 100+ | General, coding, vision | Pay-per-use |
| **OpenAI** | Cloud | GPT-4o, o1 | Premium quality | Pay-per-use |
| **NVIDIA NIM** | Cloud | Nemotron, Llama | Reasoning, enterprise | Free tier |
| **Ollama** | Local | Llama, CodeLlama, Qwen | Privacy, offline | Free (hardware) |
| **Groq** | Cloud | Llama, Mixtral | Speed | Free tier |
| **Together AI** | Cloud | Llama 405B, Mixtral | Large models | Pay-per-use |
| **llama.cpp** | Local | Any GGUF | Offline, custom | Free (hardware) |

## Quick Setup

### 1. Get API Keys
```bash
# OpenAI
https://platform.openai.com/api-keys

# NVIDIA NIM
https://build.nvidia.com/

# OpenRouter
https://openrouter.ai/keys

# Groq
https://console.groq.com/keys

# Together AI
https://api.together.xyz/settings/api-keys
```

### 2. Set Environment Variables (Recommended)
```bash
# Windows PowerShell
$env:OPENAI_API_KEY = "sk-..."
$env:OPENROUTER_API_KEY = "sk-or-..."
$env:NVIDIA_API_KEY = "nvapi-..."
$env:GROQ_API_KEY = "gsk_..."
$env:TOGETHER_API_KEY = "..."

# Linux/macOS
export OPENAI_API_KEY="sk-..."
export OPENROUTER_API_KEY="sk-or-..."
export NVIDIA_API_KEY="nvapi-..."
export GROQ_API_KEY="gsk_..."
export TOGETHER_API_KEY="..."
```

### 3. Or Add to Config
```toml
[ai.providers.openai]
api_key = "sk-..."  # Or use ${OPENAI_API_KEY}

[ai.providers.openrouter]
api_key = "sk-or-..."
```

## Provider Details

### OpenRouter
**Best for:** General purpose, coding, vision tasks
**Models:** 100+ including Claude 3.5 Sonnet, GPT-4o, Gemini 1.5, Llama 3.1 405B
**Pricing:** Pay-per-use, competitive
**Setup:**
```toml
[ai.providers.openrouter]
enabled = true
api_key = "${OPENROUTER_API_KEY}"
base_url = "https://openrouter.ai/api/v1"
default_model = "anthropic/claude-3.5-sonnet"
referer = "https://pcpilot.app"
title = "PC Pilot"
```
**Notes:**
- Best all-around provider
- Automatic model fallback
- Supports vision and tools
- Referer required for analytics

### OpenAI
**Best for:** Premium quality, vision, latest models
**Models:** GPT-4o, GPT-4o-mini, o1-preview, o1-mini, GPT-4 Turbo
**Pricing:** Higher cost, premium quality
**Setup:**
```toml
[ai.providers.openai]
enabled = true
api_key = "${OPENAI_API_KEY}"
base_url = "https://api.openai.com/v1"
organization = ""  # Optional
default_model = "gpt-4o"
```
**Notes:**
- Best vision capabilities (GPT-4o)
- o1 series for reasoning tasks
- Expensive for high-volume usage

### NVIDIA NIM
**Best for:** Reasoning, enterprise, Nemotron models
**Models:** Nemotron 3 Ultra, Llama 3.1 Nemotron 70B, Llama 3.1 405B
**Pricing:** Free tier available, pay-per-use
**Setup:**
```toml
[ai.providers.nvidia]
enabled = true
api_key = "${NVIDIA_API_KEY}"
base_url = "https://integrate.api.nvidia.com/v1"
default_model = "nvidia/nemotron-3-ultra"
```
**Notes:**
- Nemotron 3 Ultra excellent for reasoning
- Access to latest NVIDIA-optimized models
- Good for enterprise use cases

### Ollama (Local)
**Best for:** Privacy, offline, cost control
**Models:** Llama 3.1 (8B, 70B), CodeLlama, Qwen 2.5, Nemotron 3, Phi-3, Gemma 2
**Cost:** Free (requires hardware)
**Setup:**
```bash
# Install Ollama
# Windows: Download from ollama.ai
# macOS: brew install ollama
# Linux: curl -fsSL https://ollama.ai/install.sh | sh

# Start server
ollama serve

# Pull models
ollama pull llama3.1:8b
ollama pull codellama:34b
ollama pull qwen2.5:32b
ollama pull nemotron3:8b
```
```toml
[ai.providers.ollama]
enabled = true
base_url = "http://localhost:11434"
default_model = "llama3.1:8b"
auto_pull = true
timeout_seconds = 300
```
**Notes:**
- Fully local, no data leaves machine
- Requires RAM: 8B models ~8GB, 70B ~48GB
- GPU acceleration recommended
- Auto-pull downloads missing models

### Groq
**Best for:** Speed, high throughput
**Models:** Llama 3.1 70B/8B, Mixtral 8x7B, Gemma 2 9B
**Pricing:** Free tier generous, very fast
**Setup:**
```toml
[ai.providers.groq]
enabled = true
api_key = "${GROQ_API_KEY}"
base_url = "https://api.groq.com/openai/v1"
default_model = "llama-3.1-70b-versatile"
```
**Notes:**
- Fastest inference (tokens/sec)
- Great for autopilot steps
- Free tier: 14,400 req/day
- No vision support yet

### Together AI
**Best for:** Large open models, 405B parameters
**Models:** Llama 3.1 405B/70B, Mixtral 8x22B
**Pricing:** Competitive pay-per-use
**Setup:**
```toml
[ai.providers.together]
enabled = true
api_key = "${TOGETHER_API_KEY}"
base_url = "https://api.together.xyz/v1"
default_model = "meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo"
```
**Notes:**
- Access to largest open models
- Good for complex reasoning
- Supports vision on some models

### llama.cpp (Local GGUF)
**Best for:** Fully offline, custom models, maximum control
**Models:** Any GGUF format model
**Cost:** Free (hardware only)
**Setup:**
```bash
# Option 1: Use bundled llama.cpp (included)
# Option 2: Install llama.cpp
# Windows: winget install ggerganov.llamacpp
# macOS: brew install ggerganov/llama.cpp/llama.cpp
# Linux: See https://github.com/ggerganov/llama.cpp

# Download GGUF models
# https://huggingface.co/models?library=gguf
# Recommended: llama-3.1-8b-instruct-q4_k_m.gguf
```
```toml
[ai.providers.llamacpp]
enabled = true
binary_path = ""        # Empty = bundled
model_path = ""         # Empty = auto
models_dir = ""         # Empty = $DATADIR/models
context_size = 8192
gpu_layers = -1         # -1 = all on GPU
threads = 0             # 0 = auto
flash_attn = true
default_model = "llama-3.1-8b-instruct-q4_k_m.gguf"
```
**Notes:**
- Fully offline, no network required
- Supports any GGUF model
- Metal/ROCm/CUDA acceleration
- Quantization: q4_k_m recommended (balance)

## Smart Router Configuration

The router automatically selects the best provider for each task:

```toml
[ai.router]
enabled = true
strategy = "task_aware"  # task_aware, cost_optimized, speed_optimized, local_first, manual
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

### Strategies Explained

| Strategy | Behavior |
|----------|----------|
| `task_aware` | Uses task_rules for specific tasks, fallback otherwise |
| `cost_optimized` | Prefers cheapest providers (Groq, local) |
| `speed_optimized` | Prefers fastest (Groq, local) |
| `local_first` | Tries local first, falls back to cloud |
| `manual` | Uses default_provider only |

### Task Types
| Task | Typical Use | Best Provider |
|------|-------------|---------------|
| `coding` | Write, debug, refactor code | Claude 3.5 Sonnet, GPT-4o |
| `vision` | Analyze screenshots, OCR | GPT-4o, Nemotron 3 Ultra |
| `reasoning` | Complex logic, math | o1-preview, Claude 3 Opus |
| `fast` | Quick responses, chat | Groq 8B, local 8B |
| `local` | Private/sensitive data | Ollama, llama.cpp |
| `cost_sensitive` | High volume, budget | Groq 8B, local |

## Model Recommendations

### For Autopilot (Planning + Execution)
| Priority | Model | Provider |
|----------|-------|----------|
| 1 | Claude 3.5 Sonnet | OpenRouter |
| 2 | GPT-4o | OpenAI/OpenRouter |
| 3 | Nemotron 3 Ultra | NVIDIA |
| 4 | Llama 3.1 70B | Groq/Ollama |
| 5 | Llama 3.1 8B | Ollama/llama.cpp |

### For Vision (Screen Analysis)
| Priority | Model | Provider |
|----------|-------|----------|
| 1 | GPT-4o | OpenAI/OpenRouter |
| 2 | Nemotron 3 Ultra | NVIDIA |
| 3 | Gemini Pro 1.5 | OpenRouter |
| 4 | Llava 7B/13B | Ollama |
| 5 | LLaVA GGUF | llama.cpp |

### For Local/Private
| Model | Size | RAM | Quality |
|-------|------|-----|---------|
| Llama 3.1 8B | 4.7 GB | 8 GB | Good |
| Nemotron 3 8B | 4.7 GB | 8 GB | Excellent |
| Qwen 2.5 7B | 4.4 GB | 8 GB | Good |
| Phi-3 Mini | 2.3 GB | 4 GB | Decent |
| Llama 3.1 70B | 40 GB | 48 GB | Excellent |
| Mixtral 8x7B | 26 GB | 32 GB | Excellent |

## Configuration Examples

### Cloud-First (Recommended for Most Users)
```toml
[ai]
default_provider = "auto"

[ai.providers.openrouter]
enabled = true
api_key = "${OPENROUTER_API_KEY}"
default_model = "anthropic/claude-3.5-sonnet"

[ai.providers.openai]
enabled = true
api_key = "${OPENAI_API_KEY}"
default_model = "gpt-4o"

[ai.providers.groq]
enabled = true
api_key = "${GROQ_API_KEY}"

[ai.providers.nvidia]
enabled = true
api_key = "${NVIDIA_API_KEY}"

[ai.router]
strategy = "task_aware"
```

### Privacy-First (Local Only)
```toml
[ai]
default_provider = "ollama"

[ai.providers.ollama]
enabled = true
base_url = "http://localhost:11434"
default_model = "llama3.1:8b"
auto_pull = true

[ai.providers.llamacpp]
enabled = true
default_model = "llama-3.1-8b-instruct-q4_k_m.gguf"

[ai.router]
strategy = "local_first"
fallback_chain = ["ollama", "llamacpp"]
```

### Cost-Optimized
```toml
[ai]
default_provider = "auto"

[ai.providers.groq]
enabled = true
api_key = "${GROQ_API_KEY}"
default_model = "llama-3.1-70b-versatile"

[ai.providers.openrouter]
enabled = true
api_key = "${OPENROUTER_API_KEY}"
default_model = "meta-llama/llama-3.1-8b-instruct"

[ai.router]
strategy = "cost_optimized"
fallback_chain = ["groq", "openrouter", "ollama"]
```

### Enterprise (Maximum Quality)
```toml
[ai]
default_provider = "auto"

[ai.providers.openai]
enabled = true
api_key = "${OPENAI_API_KEY}"
default_model = "gpt-4o"

[ai.providers.openrouter]
enabled = true
api_key = "${OPENROUTER_API_KEY}"
default_model = "anthropic/claude-3.5-sonnet"

[ai.providers.nvidia]
enabled = true
api_key = "${NVIDIA_API_KEY}"
default_model = "nvidia/nemotron-3-ultra"

[ai.router]
strategy = "task_aware"
quality_weight = 0.6
cost_weight = 0.1
```

## Troubleshooting

### Common Issues

**Provider not connecting:**
- Check API key validity
- Verify base_url is correct
- Check firewall/proxy settings
- Review rate limits

**Model not found:**
- Verify model name spelling
- Check provider's model list
- For Ollama: run `ollama pull <model>`

**Slow responses:**
- Switch to faster provider (Groq, local)
- Reduce max_tokens
- Lower temperature

**Vision not working:**
- Ensure provider supports vision
- Check image size limits (usually 20MB)
- Verify base64 encoding

**Out of memory (local):**
- Use smaller model (8B instead of 70B)
- Increase swap space
- Reduce context_size
- Use lower quantization (q3_k_m)

### Debug Commands
```bash
# Test provider connectivity
pcpilot provider test openrouter
pcpilot provider test ollama

# List available models
pcpilot models openrouter
pcpilot models ollama

# Check provider status
pcpilot status
```

## Advanced: Custom OpenAI-Compatible Providers

Any OpenAI-compatible API can be used:

```toml
[ai.providers.custom]
enabled = true
api_key = "${CUSTOM_API_KEY}"
base_url = "https://your-proxy.example.com/v1"
default_model = "your-model-name"
models = ["your-model-name"]
```

Examples:
- **LiteLLM** - Multi-provider proxy
- **Text Generation Inference** - Hugging Face TGI
- **vLLM** - High-throughput serving
- **LocalAI** - Local OpenAI-compatible server

## Monitoring Usage

```toml
[ai.safety]
audit_all_requests = true  # Log all API calls

[logging]
level = "info"
log_ai_requests = true
log_ai_responses = true
```

View usage in audit log:
```bash
pcpilot audit query --event-type AiRequest --limit 100
```