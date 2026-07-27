//! PC Pilot Configuration Schema
//! 
//! Strongly-typed configuration structures with serde + schemars for validation

use std::collections::HashMap;
use std::path::PathBuf;
use serde::{Deserialize, Serialize};
use schemars::JsonSchema;
use validator::Validate;

/// Root configuration structure
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case", default)]
pub struct Config {
    #[serde(default)]
    pub app: AppConfig,
    
    #[serde(default)]
    pub ai: AiConfig,
    
    #[serde(default)]
    pub permissions: PermissionsConfig,
    
    #[serde(default)]
    pub autopilot: AutopilotConfig,
    
    #[serde(default)]
    pub skills: SkillsConfig,
    
    #[serde(default)]
    pub notifications: NotificationsConfig,
    
    #[serde(default)]
    pub logging: LoggingConfig,
    
    #[serde(default)]
    pub ui: UiConfig,
    
    #[serde(default)]
    pub security: SecurityConfig,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            app: AppConfig::default(),
            ai: AiConfig::default(),
            permissions: PermissionsConfig::default(),
            autopilot: AutopilotConfig::default(),
            skills: SkillsConfig::default(),
            notifications: NotificationsConfig::default(),
            logging: LoggingConfig::default(),
            ui: UiConfig::default(),
            security: SecurityConfig::default(),
        }
    }
}

/// Expand environment variables in config values
pub fn expand_config_env_vars(config: &mut Config) {
    use std::env;
    
    fn expand(s: &mut String) {
        *s = expand_env_vars(s);
    }
    
    fn expand_opt(s: &mut Option<String>) {
        if let Some(v) = s {
            expand(v);
        }
    }
    
    fn expand_vec(v: &mut Vec<String>) {
        for s in v {
            expand(s);
        }
    }
    
    fn expand_map(m: &mut HashMap<String, String>) {
        for v in m.values_mut() {
            expand(v);
        }
    }
    
    // App config
    if let Some(ref mut dir) = config.app.data_dir {
        *dir = PathBuf::from(expand_env_vars(&dir.to_string_lossy()));
    }
    
    // AI config
    expand_opt(&mut config.ai.default_model);
    expand_opt(&mut config.ai.providers.openai.api_key);
    expand_opt(&mut config.ai.providers.openai.base_url);
    expand_opt(&mut config.ai.providers.nvidia.api_key);
    expand_opt(&mut config.ai.providers.nvidia.base_url);
    expand_opt(&mut config.ai.providers.ollama.base_url);
    expand_opt(&mut config.ai.providers.openrouter.api_key);
    expand_opt(&mut config.ai.providers.openrouter.base_url);
    expand_opt(&mut config.ai.providers.groq.api_key);
    expand_opt(&mut config.ai.providers.groq.base_url);
    expand_opt(&mut config.ai.providers.together.api_key);
    expand_opt(&mut config.ai.providers.together.base_url);
    expand_opt(&mut config.ai.providers.llamacpp.binary_path);
    expand_opt(&mut config.ai.providers.llamacpp.model_path);
    expand_opt(&mut config.ai.providers.llamacpp.models_dir);
    expand_map(&mut config.ai.providers.ollama.extra_headers);
    expand_map(&mut config.ai.providers.llamacpp.model_args);
    
    // Skills config
    for dir in &mut config.skills.plugin_dirs {
        *dir = expand_env_vars(dir);
    }
    
    // Logging
    if let Some(ref mut path) = config.logging.audit_log_path {
        *path = expand_env_vars(path);
    }
    if let Some(ref mut path) = config.logging.audit_signing_key {
        *path = expand_env_vars(path);
    }
    
    // Security
    if let Some(ref mut path) = config.security.config_lock_file {
        *path = expand_env_vars(path);
    }
}

/// Expand environment variables in a string
/// Supports ${VAR}, ${VAR:-default}, ${VAR:-}
pub fn expand_env_vars(s: &str) -> String {
    use regex::Regex;
    
    let re = Regex::new(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(:?-[^}]*)?\}").unwrap();
    
    re.replace_all(s, |caps: &regex::Captures| {
        let var_name = &caps[1];
        let default = caps.get(2).map(|m| &m.as_str()[2..]).unwrap_or("");
        
        std::env::var(var_name).unwrap_or_else(|_| default.to_string())
    }).to_string()
}

// =============================================================================
// APP CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct AppConfig {
    #[validate(length(min = 1))]
    pub name: String,
    
    #[validate(length(min = 1))]
    pub version: String,
    
    pub data_dir: Option<PathBuf>,
    
    #[serde(default = "default_log_level")]
    pub log_level: LogLevel,
    
    #[serde(default = "default_true")]
    pub auto_check_updates: bool,
    
    #[serde(default)]
    pub start_minimized: bool,
    
    #[serde(default = "default_true")]
    pub enable_tray: bool,
    
    #[serde(default = "default_true")]
    pub enable_global_shortcuts: bool,
    
    #[serde(default = "default_true")]
    pub enable_crash_reporting: bool,
    
    pub locale: Option<String>,
}

fn default_log_level() -> LogLevel { LogLevel::Info }
fn default_true() -> bool { true }

impl Default for AppConfig {
    fn default() -> Self {
        Self {
            name: "PC Pilot".to_string(),
            version: env!("CARGO_PKG_VERSION").to_string(),
            data_dir: None,
            log_level: default_log_level(),
            auto_check_updates: true,
            start_minimized: false,
            enable_tray: true,
            enable_global_shortcuts: true,
            enable_crash_reporting: true,
            locale: None,
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq, Eq, Default)]
#[serde(rename_all = "lowercase")]
pub enum LogLevel {
    Trace,
    Debug,
    #[default]
    Info,
    Warn,
    Error,
}

// =============================================================================
// AI CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct AiConfig {
    #[serde(default = "default_ai_provider")]
    pub default_provider: String,
    
    pub default_model: Option<String>,
    
    #[serde(default = "default_max_tokens")]
    #[validate(range(min = 1, max = 200000))]
    pub max_tokens: u32,
    
    #[serde(default = "default_temperature")]
    #[validate(range(min = 0.0, max = 2.0))]
    pub temperature: f32,
    
    #[serde(default = "default_top_p")]
    #[validate(range(min = 0.0, max = 1.0))]
    pub top_p: f32,
    
    #[serde(default = "default_timeout")]
    #[validate(range(min = 1))]
    pub timeout_seconds: u64,
    
    #[serde(default = "default_max_retries")]
    pub max_retries: u32,
    
    #[serde(default = "default_retry_delay")]
    pub retry_delay_ms: u64,
    
    #[serde(default = "default_true")]
    pub stream_responses: bool,
    
    #[serde(default)]
    pub providers: ProvidersConfig,
    
    #[serde(default)]
    pub router: RouterConfig,
    
    #[serde(default)]
    pub safety: SafetyConfig,
}

fn default_ai_provider() -> String { "auto".to_string() }
fn default_max_tokens() -> u32 { 8192 }
fn default_temperature() -> f32 { 0.7 }
fn default_top_p() -> f32 { 0.95 }
fn default_timeout() -> u64 { 120 }
fn default_max_retries() -> u32 { 3 }
fn default_retry_delay() -> u64 { 1000 }

impl Default for AiConfig {
    fn default() -> Self {
        Self {
            default_provider: default_ai_provider(),
            default_model: None,
            max_tokens: default_max_tokens(),
            temperature: default_temperature(),
            top_p: default_top_p(),
            timeout_seconds: default_timeout(),
            max_retries: default_max_retries(),
            retry_delay_ms: default_retry_delay(),
            stream_responses: true,
            providers: ProvidersConfig::default(),
            router: RouterConfig::default(),
            safety: SafetyConfig::default(),
        }
    }
}

/// All provider configurations
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct ProvidersConfig {
    #[serde(default)]
    pub openai: OpenAIConfig,
    
    #[serde(default)]
    pub nvidia: NvidiaConfig,
    
    #[serde(default)]
    pub ollama: OllamaConfig,
    
    #[serde(default)]
    pub openrouter: OpenRouterConfig,
    
    #[serde(default)]
    pub groq: GroqConfig,
    
    #[serde(default)]
    pub together: TogetherConfig,
    
    #[serde(default)]
    pub llamacpp: LlamaCppConfig,
}

impl Default for ProvidersConfig {
    fn default() -> Self {
        Self {
            openai: OpenAIConfig::default(),
            nvidia: NvidiaConfig::default(),
            ollama: OllamaConfig::default(),
            openrouter: OpenRouterConfig::default(),
            groq: GroqConfig::default(),
            together: TogetherConfig::default(),
            llamacpp: LlamaCppConfig::default(),
        }
    }
}

/// OpenAI / OpenAI-compatible provider
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct OpenAIConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    pub api_key: Option<String>,
    
    #[serde(default = "default_openai_base_url")]
    pub base_url: String,
    
    pub organization: Option<String>,
    
    #[serde(default = "default_openai_model")]
    pub default_model: String,
    
    #[serde(default = "default_openai_models")]
    pub models: Vec<String>,
    
    #[serde(default = "default_max_concurrent")]
    #[validate(range(min = 1))]
    pub max_concurrent: u32,
    
    #[serde(default = "default_rate_limit_rpm")]
    pub rate_limit_rpm: u32,
    
    #[serde(default = "default_rate_limit_tpm")]
    pub rate_limit_tpm: u32,
    
    #[serde(default)]
    pub vision: VisionConfig,
}

fn default_openai_base_url() -> String { "https://api.openai.com/v1".to_string() }
fn default_openai_model() -> String { "gpt-4o".to_string() }
fn default_openai_models() -> Vec<String> { vec!["gpt-4o".to_string(), "gpt-4o-mini".to_string(), "gpt-4-turbo".to_string(), "gpt-3.5-turbo".to_string()] }
fn default_max_concurrent() -> u32 { 5 }
fn default_rate_limit_rpm() -> u32 { 500 }
fn default_rate_limit_tpm() -> u32 { 200000 }

impl Default for OpenAIConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            api_key: None,
            base_url: default_openai_base_url(),
            organization: None,
            default_model: default_openai_model(),
            models: default_openai_models(),
            max_concurrent: default_max_concurrent(),
            rate_limit_rpm: default_rate_limit_rpm(),
            rate_limit_tpm: default_rate_limit_tpm(),
            vision: VisionConfig::default(),
        }
    }
}

/// Vision configuration
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct VisionConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    pub model: Option<String>,
    
    #[serde(default = "default_max_image_size")]
    #[validate(range(min = 1, max = 100))]
    pub max_image_size_mb: u32,
    
    #[serde(default = "default_vision_detail")]
    pub detail: VisionDetail,
}

fn default_max_image_size() -> u32 { 20 }
fn default_vision_detail() -> VisionDetail { VisionDetail::High }

impl Default for VisionConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            model: None,
            max_image_size_mb: default_max_image_size(),
            detail: default_vision_detail(),
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq, Eq, Default)]
#[serde(rename_all = "lowercase")]
pub enum VisionDetail {
    Low,
    #[default]
    High,
    Auto,
}

/// NVIDIA NIM / API provider
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct NvidiaConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    pub api_key: Option<String>,
    
    #[serde(default = "default_nvidia_base_url")]
    pub base_url: String,
    
    #[serde(default = "default_nvidia_model")]
    pub default_model: String,
    
    #[serde(default = "default_nvidia_models")]
    pub models: Vec<String>,
    
    #[serde(default = "default_max_concurrent")]
    #[validate(range(min = 1))]
    pub max_concurrent: u32,
    
    #[serde(default = "default_nvidia_rate_limit_rpm")]
    pub rate_limit_rpm: u32,
    
    #[serde(default = "default_nvidia_rate_limit_tpm")]
    pub rate_limit_tpm: u32,
    
    #[serde(default)]
    pub nim: NvidiaNimConfig,
}

fn default_nvidia_base_url() -> String { "https://integrate.api.nvidia.com/v1".to_string() }
fn default_nvidia_model() -> String { "nvidia/nemotron-3-ultra".to_string() }
fn default_nvidia_models() -> Vec<String> { vec!["nvidia/nemotron-3-ultra".to_string(), "nvidia/llama-3.1-nemotron-70b-instruct".to_string(), "nvidia/llama-3.1-nemotron-ultra-253b-v1".to_string()] }
fn default_nvidia_rate_limit_rpm() -> u32 { 100 }
fn default_nvidia_rate_limit_tpm() -> u32 { 50000 }

impl Default for NvidiaConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            api_key: None,
            base_url: default_nvidia_base_url(),
            default_model: default_nvidia_model(),
            models: default_nvidia_models(),
            max_concurrent: default_max_concurrent(),
            rate_limit_rpm: default_nvidia_rate_limit_rpm(),
            rate_limit_tpm: default_nvidia_rate_limit_tpm(),
            nim: NvidiaNimConfig::default(),
        }
    }
}

/// NVIDIA NIM specific config
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct NvidiaNimConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    #[serde(default = "default_nim_base_url")]
    pub base_url: String,
    
    #[serde(default = "default_nim_models")]
    pub models: Vec<String>,
}

fn default_nim_base_url() -> String { "https://integrate.api.nvidia.com/v1".to_string() }
fn default_nim_models() -> Vec<String> { vec!["meta/llama-3.1-405b-instruct".to_string(), "meta/llama-3.1-70b-instruct".to_string(), "mistralai/mixtral-8x22b-instruct".to_string()] }

impl Default for NvidiaNimConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            base_url: default_nim_base_url(),
            models: default_nim_models(),
        }
    }
}

/// Ollama provider (local or remote)
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct OllamaConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    #[serde(default = "default_ollama_base_url")]
    pub base_url: String,
    
    #[serde(default = "default_ollama_model")]
    pub default_model: String,
    
    #[serde(default = "default_ollama_models")]
    pub models: Vec<String>,
    
    #[serde(default = "default_max_concurrent")]
    #[validate(range(min = 1))]
    pub max_concurrent: u32,
    
    #[serde(default = "default_keep_alive")]
    pub keep_alive: String,
    
    #[serde(default = "default_ollama_timeout")]
    #[validate(range(min = 1))]
    pub timeout_seconds: u64,
    
    #[serde(default = "default_true")]
    pub auto_pull: bool,
    
    #[serde(default)]
    pub extra_headers: HashMap<String, String>,
}

fn default_ollama_base_url() -> String { "http://localhost:11434".to_string() }
fn default_ollama_model() -> String { "llama3.1:8b".to_string() }
fn default_ollama_models() -> Vec<String> { vec!["llama3.1:8b".to_string(), "llama3.1:70b".to_string(), "codellama:34b".to_string(), "qwen2.5:32b".to_string(), "nemotron3:8b".to_string()] }
fn default_keep_alive() -> String { "5m".to_string() }
fn default_ollama_timeout() -> u64 { 300 }

impl Default for OllamaConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            base_url: default_ollama_base_url(),
            default_model: default_ollama_model(),
            models: default_ollama_models(),
            max_concurrent: default_max_concurrent(),
            keep_alive: default_keep_alive(),
            timeout_seconds: default_ollama_timeout(),
            auto_pull: true,
            extra_headers: HashMap::new(),
        }
    }
}

/// OpenRouter provider
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct OpenRouterConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    pub api_key: Option<String>,
    
    #[serde(default = "default_openrouter_base_url")]
    pub base_url: String,
    
    #[serde(default = "default_openrouter_model")]
    pub default_model: String,
    
    #[serde(default = "default_openrouter_models")]
    pub models: Vec<String>,
    
    #[serde(default = "default_max_concurrent")]
    #[validate(range(min = 1))]
    pub max_concurrent: u32,
    
    #[serde(default = "default_openrouter_rate_limit_rpm")]
    pub rate_limit_rpm: u32,
    
    #[serde(default = "default_openrouter_rate_limit_tpm")]
    pub rate_limit_tpm: u32,
    
    #[serde(default = "default_openrouter_referer")]
    pub referer: String,
    
    #[serde(default = "default_openrouter_title")]
    pub title: String,
}

fn default_openrouter_base_url() -> String { "https://openrouter.ai/api/v1".to_string() }
fn default_openrouter_model() -> String { "anthropic/claude-3.5-sonnet".to_string() }
fn default_openrouter_models() -> Vec<String> { vec!["anthropic/claude-3.5-sonnet".to_string(), "anthropic/claude-3-opus".to_string(), "google/gemini-pro-1.5".to_string(), "meta-llama/llama-3.1-405b-instruct".to_string()] }
fn default_openrouter_rate_limit_rpm() -> u32 { 200 }
fn default_openrouter_rate_limit_tpm() -> u32 { 100000 }
fn default_openrouter_referer() -> String { "https://pcpilot.app".to_string() }
fn default_openrouter_title() -> String { "PC Pilot".to_string() }

impl Default for OpenRouterConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            api_key: None,
            base_url: default_openrouter_base_url(),
            default_model: default_openrouter_model(),
            models: default_openrouter_models(),
            max_concurrent: default_max_concurrent(),
            rate_limit_rpm: default_openrouter_rate_limit_rpm(),
            rate_limit_tpm: default_openrouter_rate_limit_tpm(),
            referer: default_openrouter_referer(),
            title: default_openrouter_title(),
        }
    }
}

/// Groq provider
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct GroqConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    pub api_key: Option<String>,
    
    #[serde(default = "default_groq_base_url")]
    pub base_url: String,
    
    #[serde(default = "default_groq_model")]
    pub default_model: String,
    
    #[serde(default = "default_groq_models")]
    pub models: Vec<String>,
    
    #[serde(default = "default_groq_max_concurrent")]
    #[validate(range(min = 1))]
    pub max_concurrent: u32,
    
    #[serde(default = "default_groq_rate_limit_rpm")]
    pub rate_limit_rpm: u32,
    
    #[serde(default = "default_groq_rate_limit_tpm")]
    pub rate_limit_tpm: u32,
}

fn default_groq_base_url() -> String { "https://api.groq.com/openai/v1".to_string() }
fn default_groq_model() -> String { "llama-3.1-70b-versatile".to_string() }
fn default_groq_models() -> Vec<String> { vec!["llama-3.1-70b-versatile".to_string(), "llama-3.1-8b-instant".to_string(), "mixtral-8x7b-32768".to_string(), "gemma2-9b-it".to_string()] }
fn default_groq_max_concurrent() -> u32 { 10 }
fn default_groq_rate_limit_rpm() -> u32 { 1000 }
fn default_groq_rate_limit_tpm() -> u32 { 500000 }

impl Default for GroqConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            api_key: None,
            base_url: default_groq_base_url(),
            default_model: default_groq_model(),
            models: default_groq_models(),
            max_concurrent: default_groq_max_concurrent(),
            rate_limit_rpm: default_groq_rate_limit_rpm(),
            rate_limit_tpm: default_groq_rate_limit_tpm(),
        }
    }
}

/// Together AI provider
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct TogetherConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    pub api_key: Option<String>,
    
    #[serde(default = "default_together_base_url")]
    pub base_url: String,
    
    #[serde(default = "default_together_model")]
    pub default_model: String,
    
    #[serde(default = "default_together_models")]
    pub models: Vec<String>,
    
    #[serde(default = "default_max_concurrent")]
    #[validate(range(min = 1))]
    pub max_concurrent: u32,
    
    #[serde(default = "default_together_rate_limit_rpm")]
    pub rate_limit_rpm: u32,
    
    #[serde(default = "default_together_rate_limit_tpm")]
    pub rate_limit_tpm: u32,
}

fn default_together_base_url() -> String { "https://api.together.xyz/v1".to_string() }
fn default_together_model() -> String { "meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo".to_string() }
fn default_together_models() -> Vec<String> { vec!["meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo".to_string(), "meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo".to_string(), "mistralai/Mixtral-8x22B-Instruct-v0.1".to_string()] }
fn default_together_rate_limit_rpm() -> u32 { 200 }
fn default_together_rate_limit_tpm() -> u32 { 100000 }

impl Default for TogetherConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            api_key: None,
            base_url: default_together_base_url(),
            default_model: default_together_model(),
            models: default_together_models(),
            max_concurrent: default_max_concurrent(),
            rate_limit_rpm: default_together_rate_limit_rpm(),
            rate_limit_tpm: default_together_rate_limit_tpm(),
        }
    }
}

/// llama.cpp provider (local GGUF models)
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct LlamaCppConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    pub binary_path: Option<PathBuf>,
    
    pub model_path: Option<PathBuf>,
    
    pub models_dir: Option<PathBuf>,
    
    #[serde(default = "default_context_size")]
    #[validate(range(min = 512, max = 1000000))]
    pub context_size: u32,
    
    #[serde(default = "default_gpu_layers")]
    pub gpu_layers: i32,
    
    #[serde(default)]
    #[validate(range(min = 0))]
    pub threads: u32,
    
    #[serde(default = "default_batch_size")]
    #[validate(range(min = 1))]
    pub batch_size: u32,
    
    #[serde(default = "default_ubatch_size")]
    #[validate(range(min = 1))]
    pub ubatch_size: u32,
    
    #[serde(default = "default_true")]
    pub flash_attn: bool,
    
    #[serde(default = "default_true")]
    pub mmap: bool,
    
    #[serde(default)]
    pub mlock: bool,
    
    #[serde(default)]
    pub numa: bool,
    
    #[serde(default = "default_llamacpp_model")]
    pub default_model: String,
    
    #[serde(default)]
    pub model_args: HashMap<String, String>,
}

fn default_context_size() -> u32 { 8192 }
fn default_gpu_layers() -> i32 { -1 }
fn default_batch_size() -> u32 { 512 }
fn default_ubatch_size() -> u32 { 512 }
fn default_llamacpp_model() -> String { "llama-3.1-8b-instruct-q4_k_m.gguf".to_string() }

impl Default for LlamaCppConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            binary_path: None,
            model_path: None,
            models_dir: None,
            context_size: default_context_size(),
            gpu_layers: default_gpu_layers(),
            threads: 0,
            batch_size: default_batch_size(),
            ubatch_size: default_ubatch_size(),
            flash_attn: true,
            mmap: true,
            mlock: false,
            numa: false,
            default_model: default_llamacpp_model(),
            model_args: HashMap::new(),
        }
    }
}

/// Intelligent router configuration
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct RouterConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    #[serde(default = "default_router_strategy")]
    pub strategy: RouterStrategy,
    
    #[serde(default = "default_fallback_chain")]
    pub fallback_chain: Vec<String>,
    
    #[serde(default)]
    pub task_rules: TaskRulesConfig,
    
    #[serde(default = "default_cost_weight")]
    #[validate(range(min = 0.0, max = 1.0))]
    pub cost_weight: f32,
    
    #[serde(default = "default_speed_weight")]
    #[validate(range(min = 0.0, max = 1.0))]
    pub speed_weight: f32,
    
    #[serde(default = "default_quality_weight")]
    #[validate(range(min = 0.0, max = 1.0))]
    pub quality_weight: f32,
    
    #[serde(default = "default_local_preference")]
    #[validate(range(min = 0.0, max = 1.0))]
    pub local_preference: f32,
}

fn default_router_strategy() -> RouterStrategy { RouterStrategy::TaskAware }
fn default_fallback_chain() -> Vec<String> { vec!["openrouter".to_string(), "openai".to_string(), "groq".to_string(), "nvidia".to_string(), "ollama".to_string(), "llamacpp".to_string()] }
fn default_cost_weight() -> f32 { 0.2 }
fn default_speed_weight() -> f32 { 0.3 }
fn default_quality_weight() -> f32 { 0.4 }
fn default_local_preference() -> f32 { 0.1 }

impl Default for RouterConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            strategy: default_router_strategy(),
            fallback_chain: default_fallback_chain(),
            task_rules: TaskRulesConfig::default(),
            cost_weight: default_cost_weight(),
            speed_weight: default_speed_weight(),
            quality_weight: default_quality_weight(),
            local_preference: default_local_preference(),
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq, Eq, Default)]
#[serde(rename_all = "snake_case")]
pub enum RouterStrategy {
    #[default]
    TaskAware,
    CostOptimized,
    SpeedOptimized,
    LocalFirst,
    Manual,
}

/// Task-specific routing rules
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct TaskRulesConfig {
    #[serde(default = "default_coding_rules")]
    pub coding: Vec<String>,
    
    #[serde(default = "default_vision_rules")]
    pub vision: Vec<String>,
    
    #[serde(default = "default_reasoning_rules")]
    pub reasoning: Vec<String>,
    
    #[serde(default = "default_fast_rules")]
    pub fast: Vec<String>,
    
    #[serde(default = "default_local_rules")]
    pub local: Vec<String>,
    
    #[serde(default = "default_cost_sensitive_rules")]
    pub cost_sensitive: Vec<String>,
}

fn default_coding_rules() -> Vec<String> { vec!["openrouter:anthropic/claude-3.5-sonnet".to_string(), "openai:gpt-4o".to_string(), "groq:llama-3.1-70b-versatile".to_string()] }
fn default_vision_rules() -> Vec<String> { vec!["openai:gpt-4o".to_string(), "nvidia:nvidia/nemotron-3-ultra".to_string(), "openrouter:google/gemini-pro-1.5".to_string()] }
fn default_reasoning_rules() -> Vec<String> { vec!["openai:o1-preview".to_string(), "openrouter:anthropic/claude-3-opus".to_string(), "nvidia:nvidia/nemotron-3-ultra".to_string()] }
fn default_fast_rules() -> Vec<String> { vec!["groq:llama-3.1-8b-instant".to_string(), "ollama:llama3.1:8b".to_string(), "llamacpp:llama-3.1-8b-instruct-q4_k_m".to_string()] }
fn default_local_rules() -> Vec<String> { vec!["ollama:llama3.1:8b".to_string(), "llamacpp:llama-3.1-8b-instruct-q4_k_m".to_string(), "ollama:qwen2.5:32b".to_string()] }
fn default_cost_sensitive_rules() -> Vec<String> { vec!["groq:llama-3.1-8b-instant".to_string(), "openrouter:meta-llama/llama-3.1-8b-instruct".to_string(), "ollama:llama3.1:8b".to_string()] }

impl Default for TaskRulesConfig {
    fn default() -> Self {
        Self {
            coding: default_coding_rules(),
            vision: default_vision_rules(),
            reasoning: default_reasoning_rules(),
            fast: default_fast_rules(),
            local: default_local_rules(),
            cost_sensitive: default_cost_sensitive_rules(),
        }
    }
}

/// Safety configuration
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct SafetyConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    #[serde(default = "default_true")]
    pub prompt_injection_detection: bool,
    
    #[serde(default = "default_true")]
    pub pii_detection: bool,
    
    #[serde(default = "default_pii_action")]
    pub pii_action: PiAction,
    
    #[serde(default = "default_true")]
    pub content_filter: bool,
    
    #[serde(default = "default_block_categories")]
    pub block_categories: Vec<String>,
    
    #[serde(default = "default_max_prompt_tokens")]
    #[validate(range(min = 1))]
    pub max_prompt_tokens: u32,
    
    #[serde(default = "default_max_context_tokens")]
    #[validate(range(min = 1))]
    pub max_context_tokens: u32,
    
    #[serde(default = "default_true")]
    pub sanitize_logs: bool,
    
    #[serde(default = "default_true")]
    pub audit_all_requests: bool,
}

fn default_pii_action() -> PiAction { PiAction::Scrub }
fn default_block_categories() -> Vec<String> { vec!["hate".to_string(), "harassment".to_string(), "violence".to_string(), "sexual".to_string(), "self-harm".to_string(), "illegal".to_string()] }
fn default_max_prompt_tokens() -> u32 { 100000 }
fn default_max_context_tokens() -> u32 { 128000 }

impl Default for SafetyConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            prompt_injection_detection: true,
            pii_detection: true,
            pii_action: default_pii_action(),
            content_filter: true,
            block_categories: default_block_categories(),
            max_prompt_tokens: default_max_prompt_tokens(),
            max_context_tokens: default_max_context_tokens(),
            sanitize_logs: true,
            audit_all_requests: true,
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq, Eq, Default)]
#[serde(rename_all = "lowercase")]
pub enum PiAction {
    #[default]
    Scrub,
    Block,
    Log,
}

// =============================================================================
// PERMISSIONS CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct PermissionsConfig {
    #[serde(default = "default_permission_policy")]
    pub default_policy: PermissionPolicy,
    
    #[serde(default)]
    pub capabilities: CapabilitiesConfig,
    
    #[serde(default)]
    pub apps: HashMap<String, AppPermissionsConfig>,
    
    #[serde(default)]
    pub skills: SkillsPermissionsConfig,
    
    #[serde(default = "default_true")]
    pub audit_enabled: bool,
    
    #[serde(default = "default_true")]
    pub require_confirmation_for_destructive: bool,
}

fn default_permission_policy() -> PermissionPolicy { PermissionPolicy::Ask }

impl Default for PermissionsConfig {
    fn default() -> Self {
        Self {
            default_policy: default_permission_policy(),
            capabilities: CapabilitiesConfig::default(),
            apps: HashMap::new(),
            skills: SkillsPermissionsConfig::default(),
            audit_enabled: true,
            require_confirmation_for_destructive: true,
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq, Eq, Default)]
#[serde(rename_all = "lowercase")]
pub enum PermissionPolicy {
    Allow,
    Deny,
    #[default]
    Ask,
}

/// Atomic capabilities
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct CapabilitiesConfig {
    // Screen & input
    #[serde(default = "default_allow")]
    pub screen_capture: PermissionPolicy,
    
    #[serde(default = "default_ask")]
    pub screen_record: PermissionPolicy,
    
    #[serde(default = "default_ask")]
    pub keyboard_input: PermissionPolicy,
    
    #[serde(default = "default_ask")]
    pub mouse_input: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub touch_input: PermissionPolicy,
    
    // File system
    #[serde(default = "default_allow")]
    pub fs_read: PermissionPolicy,
    
    #[serde(default = "default_ask")]
    pub fs_write: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub fs_delete: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub fs_execute: PermissionPolicy,
    
    #[serde(default = "default_allow")]
    pub fs_list: PermissionPolicy,
    
    // Process & shell
    #[serde(default = "default_deny")]
    pub process_spawn: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub process_kill: PermissionPolicy,
    
    #[serde(default = "default_allow")]
    pub process_list: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub shell_exec: PermissionPolicy,
    
    // Network
    #[serde(default = "default_ask")]
    pub net_http: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub net_websocket: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub net_tcp: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub net_udp: PermissionPolicy,
    
    #[serde(default = "default_allow")]
    pub net_dns: PermissionPolicy,
    
    // System
    #[serde(default = "default_ask")]
    pub clipboard_read: PermissionPolicy,
    
    #[serde(default = "default_ask")]
    pub clipboard_write: PermissionPolicy,
    
    #[serde(default = "default_allow")]
    pub notifications: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub system_power: PermissionPolicy,
    
    #[serde(default = "default_deny")]
    pub system_audio: PermissionPolicy,
    
    // Window management
    #[serde(default = "default_allow")]
    pub window_list: PermissionPolicy,
    
    #[serde(default = "default_ask")]
    pub window_control: PermissionPolicy,
}

fn default_allow() -> PermissionPolicy { PermissionPolicy::Allow }
fn default_deny() -> PermissionPolicy { PermissionPolicy::Deny }
fn default_ask() -> PermissionPolicy { PermissionPolicy::Ask }

impl Default for CapabilitiesConfig {
    fn default() -> Self {
        Self {
            screen_capture: default_allow(),
            screen_record: default_ask(),
            keyboard_input: default_ask(),
            mouse_input: default_ask(),
            touch_input: default_deny(),
            fs_read: default_allow(),
            fs_write: default_ask(),
            fs_delete: default_deny(),
            fs_execute: default_deny(),
            fs_list: default_allow(),
            process_spawn: default_deny(),
            process_kill: default_deny(),
            process_list: default_allow(),
            shell_exec: default_deny(),
            net_http: default_ask(),
            net_websocket: default_deny(),
            net_tcp: default_deny(),
            net_udp: default_deny(),
            net_dns: default_allow(),
            clipboard_read: default_ask(),
            clipboard_write: default_ask(),
            notifications: default_allow(),
            system_power: default_deny(),
            system_audio: default_deny(),
            window_list: default_allow(),
            window_control: default_ask(),
        }
    }
}

/// Per-application permission overrides
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate, Default)]
#[serde(rename_all = "kebab-case")]
pub struct AppPermissionsConfig {
    pub screen_capture: Option<PermissionPolicy>,
    pub screen_record: Option<PermissionPolicy>,
    pub keyboard_input: Option<PermissionPolicy>,
    pub mouse_input: Option<PermissionPolicy>,
    pub fs_read: Option<PermissionPolicy>,
    pub fs_write: Option<PermissionPolicy>,
    pub fs_delete: Option<PermissionPolicy>,
    pub fs_execute: Option<PermissionPolicy>,
    pub fs_list: Option<PermissionPolicy>,
    pub process_spawn: Option<PermissionPolicy>,
    pub process_kill: Option<PermissionPolicy>,
    pub process_list: Option<PermissionPolicy>,
    pub shell_exec: Option<PermissionPolicy>,
    pub net_http: Option<PermissionPolicy>,
    pub net_websocket: Option<PermissionPolicy>,
    pub net_tcp: Option<PermissionPolicy>,
    pub net_udp: Option<PermissionPolicy>,
    pub net_dns: Option<PermissionPolicy>,
    pub clipboard_read: Option<PermissionPolicy>,
    pub clipboard_write: Option<PermissionPolicy>,
    pub notifications: Option<PermissionPolicy>,
    pub system_power: Option<PermissionPolicy>,
    pub system_audio: Option<PermissionPolicy>,
    pub window_list: Option<PermissionPolicy>,
    pub window_control: Option<PermissionPolicy>,
}

/// Skill-based permission allowlists
#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct SkillsPermissionsConfig {
    #[serde(default)]
    pub trusted: HashMap<String, Vec<String>>,
}

impl Default for SkillsPermissionsConfig {
    fn default() -> Self {
        let mut trusted = HashMap::new();
        trusted.insert("file_ops".to_string(), vec!["fs.read".to_string(), "fs.write".to_string(), "fs.list".to_string()]);
        trusted.insert("terminal".to_string(), vec!["shell.exec".to_string(), "process.spawn".to_string(), "process.list".to_string()]);
        trusted.insert("browser".to_string(), vec!["net.http".to_string(), "screen.capture".to_string(), "input.keyboard".to_string(), "input.mouse".to_string()]);
        trusted.insert("window_manager".to_string(), vec!["window.list".to_string(), "window.focus".to_string(), "window.move".to_string(), "window.resize".to_string()]);
        Self { trusted }
    }
}

// =============================================================================
// AUTOPILOT CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct AutopilotConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    #[serde(default = "default_max_concurrent")]
    #[validate(range(min = 1))]
    pub max_concurrent_tasks: u32,
    
    #[serde(default = "default_step_delay")]
    #[validate(range(min = 0, max = 60000))]
    pub step_delay_ms: u64,
    
    #[serde(default = "default_true")]
    pub screenshot_before_action: bool,
    
    #[serde(default = "default_true")]
    pub audit_screenshots: bool,
    
    #[serde(default = "default_max_retries")]
    #[validate(range(min = 0, max = 10))]
    pub max_retries_per_action: u32,
    
    #[serde(default = "default_vision_confidence")]
    #[validate(range(min = 0.0, max = 1.0))]
    pub vision_confidence_threshold: f32,
    
    #[serde(default = "default_enabled_skills")]
    pub enabled_skills: Vec<String>,
    
    #[serde(default = "default_system_prompt")]
    pub system_prompt: String,
    
    #[serde(default = "default_max_steps")]
    #[validate(range(min = 1, max = 500))]
    pub max_steps: u32,
    
    #[serde(default = "default_true")]
    pub pause_on_error: bool,
    
    #[serde(default = "default_true")]
    pub pause_on_captcha: bool,
    
    #[serde(default = "default_true")]
    pub notify_on_captcha: bool,
}

fn default_step_delay() -> u64 { 500 }
fn default_vision_confidence() -> f32 { 0.85 }
fn default_enabled_skills() -> Vec<String> { vec!["browser".to_string(), "file_ops".to_string(), "terminal".to_string(), "window_mgmt".to_string(), "text_input".to_string(), "ocr".to_string(), "clipboard".to_string()] }
fn default_system_prompt() -> String { 
    r#"You are PC Pilot, an AI assistant that controls the user's computer.
You have access to screen capture, mouse/keyboard control, window management, file operations, and shell execution.
Always ask for confirmation before destructive actions (delete, format, install, system changes).
If you encounter a CAPTCHA, pause immediately and notify the user.
Work step by step, taking screenshots to verify each action.
Be precise and careful - the user is watching."#.to_string()
}
fn default_max_steps() -> u32 { 50 }

impl Default for AutopilotConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            max_concurrent_tasks: 1,
            step_delay_ms: default_step_delay(),
            screenshot_before_action: true,
            audit_screenshots: true,
            max_retries_per_action: 3,
            vision_confidence_threshold: default_vision_confidence(),
            enabled_skills: default_enabled_skills(),
            system_prompt: default_system_prompt(),
            max_steps: default_max_steps(),
            pause_on_error: true,
            pause_on_captcha: true,
            notify_on_captcha: true,
        }
    }
}

// =============================================================================
// SKILLS CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct SkillsConfig {
    #[serde(default = "default_true")]
    pub enabled: bool,
    
    #[serde(default = "default_enabled_skills")]
    pub enabled_skills: Vec<String>,
    
    #[serde(default = "default_plugin_dirs")]
    pub plugin_dirs: Vec<String>,
    
    #[serde(default)]
    pub auto_reload: bool,
}

fn default_plugin_dirs() -> Vec<String> { 
    vec!["~/.pcpilot/skills".to_string(), "%APPDATA%/pcpilot/skills".to_string()] 
}

impl Default for SkillsConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            enabled_skills: default_enabled_skills(),
            plugin_dirs: default_plugin_dirs(),
            auto_reload: false,
        }
    }
}

// =============================================================================
// NOTIFICATIONS CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct NotificationsConfig {
    #[serde(default)]
    pub captcha: CaptchaNotificationConfig,
    
    #[serde(default)]
    pub permission_request: PermissionNotificationConfig,
    
    #[serde(default)]
    pub audit_alert: AuditNotificationConfig,
    
    #[serde(default)]
    pub task_complete: TaskCompleteNotificationConfig,
    
    #[serde(default)]
    pub error: ErrorNotificationConfig,
}

impl Default for NotificationsConfig {
    fn default() -> Self {
        Self {
            captcha: CaptchaNotificationConfig::default(),
            permission_request: PermissionNotificationConfig::default(),
            audit_alert: AuditNotificationConfig::default(),
            task_complete: TaskCompleteNotificationConfig::default(),
            error: ErrorNotificationConfig::default(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct CaptchaNotificationConfig {
    #[serde(default = "default_true")]
    pub sound: bool,
    
    #[serde(default = "default_true")]
    pub persistent: bool,
    
    #[serde(default = "default_action_button")]
    pub action_button: String,
    
    #[serde(default)]
    pub timeout_seconds: u32,
}

fn default_action_button() -> String { "Resume Autopilot".to_string() }

impl Default for CaptchaNotificationConfig {
    fn default() -> Self {
        Self {
            sound: true,
            persistent: true,
            action_button: default_action_button(),
            timeout_seconds: 0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct PermissionNotificationConfig {
    #[serde(default = "default_true")]
    pub sound: bool,
    
    #[serde(default = "default_permission_timeout")]
    pub timeout_ms: u32,
}

fn default_permission_timeout() -> u32 { 30000 }

impl Default for PermissionNotificationConfig {
    fn default() -> Self {
        Self {
            sound: true,
            timeout_ms: default_permission_timeout(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct AuditNotificationConfig {
    #[serde(default)]
    pub sound: bool,
    
    #[serde(default)]
    pub persistent: bool,
}

impl Default for AuditNotificationConfig {
    fn default() -> Self {
        Self {
            sound: false,
            persistent: false,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct TaskCompleteNotificationConfig {
    #[serde(default = "default_true")]
    pub sound: bool,
    
    #[serde(default)]
    pub persistent: bool,
}

impl Default for TaskCompleteNotificationConfig {
    fn default() -> Self {
        Self {
            sound: true,
            persistent: false,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct ErrorNotificationConfig {
    #[serde(default = "default_true")]
    pub sound: bool,
    
    #[serde(default = "default_true")]
    pub persistent: bool,
}

impl Default for ErrorNotificationConfig {
    fn default() -> Self {
        Self {
            sound: true,
            persistent: true,
        }
    }
}

// =============================================================================
// LOGGING CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct LoggingConfig {
    #[serde(default = "default_log_level")]
    pub level: LogLevel,
    
    pub audit_log_path: Option<PathBuf>,
    
    #[serde(default = "default_retention_days")]
    #[validate(range(min = 1))]
    pub audit_retention_days: u32,
    
    pub audit_signing_key: Option<PathBuf>,
    
    #[serde(default = "default_max_log_files")]
    #[validate(range(min = 1))]
    pub max_log_files: u32,
    
    #[serde(default = "default_max_log_size")]
    #[validate(range(min = 1))]
    pub max_log_size_mb: u32,
    
    #[serde(default = "default_true")]
    pub compress_rotated: bool,
    
    #[serde(default)]
    pub json_format: bool,
}

fn default_retention_days() -> u32 { 90 }
fn default_max_log_files() -> u32 { 10 }
fn default_max_log_size() -> u32 { 100 }

impl Default for LoggingConfig {
    fn default() -> Self {
        Self {
            level: default_log_level(),
            audit_log_path: None,
            audit_retention_days: default_retention_days(),
            audit_signing_key: None,
            max_log_files: default_max_log_files(),
            max_log_size_mb: default_max_log_size(),
            compress_rotated: true,
            json_format: false,
        }
    }
}

// =============================================================================
// UI CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct UiConfig {
    #[serde(default = "default_theme")]
    pub theme: Theme,
    
    #[serde(default = "default_language")]
    pub language: String,
    
    #[serde(default)]
    pub start_minimized: bool,
    
    #[serde(default = "default_true")]
    pub show_tray_icon: bool,
    
    #[serde(default = "default_true")]
    pub enable_animations: bool,
    
    #[serde(default = "default_sidebar_width")]
    #[validate(range(min = 200))]
    pub sidebar_width: u32,
    
    #[serde(default = "default_chat_width")]
    #[validate(range(min = 400))]
    pub chat_width: u32,
    
    pub custom_css: Option<String>,
}

fn default_theme() -> Theme { Theme::System }
fn default_language() -> String { "en".to_string() }
fn default_sidebar_width() -> u32 { 280 }
fn default_chat_width() -> u32 { 800 }

impl Default for UiConfig {
    fn default() -> Self {
        Self {
            theme: default_theme(),
            language: default_language(),
            start_minimized: false,
            show_tray_icon: true,
            enable_animations: true,
            sidebar_width: default_sidebar_width(),
            chat_width: default_chat_width(),
            custom_css: None,
        }
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq, Eq, Default)]
#[serde(rename_all = "lowercase")]
pub enum Theme {
    Light,
    Dark,
    #[default]
    System,
}

// =============================================================================
// SECURITY CONFIG
// =============================================================================

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Validate)]
#[serde(rename_all = "kebab-case")]
pub struct SecurityConfig {
    #[serde(default = "default_true")]
    pub verify_config_integrity: bool,
    
    pub config_lock_file: Option<PathBuf>,
    
    #[serde(default = "default_true")]
    pub require_auth_for_admin: bool,
    
    #[serde(default = "default_session_timeout")]
    #[validate(range(min = 1))]
    pub session_timeout_minutes: u32,
    
    #[serde(default = "default_true")]
    pub encrypt_sensitive_config: bool,
    
    #[serde(default = "default_true")]
    pub sandbox_python_sidecar: bool,
}

fn default_session_timeout() -> u32 { 60 }

impl Default for SecurityConfig {
    fn default() -> Self {
        Self {
            verify_config_integrity: true,
            config_lock_file: None,
            require_auth_for_admin: true,
            session_timeout_minutes: default_session_timeout(),
            encrypt_sensitive_config: true,
            sandbox_python_sidecar: true,
        }
    }
}

// =============================================================================
// VALIDATION TRAIT IMPLEMENTATION
// =============================================================================

impl Validate for Config {
    fn validate(&self) -> Result<(), validator::ValidationErrors> {
        self.app.validate()?;
        self.ai.validate()?;
        self.permissions.validate()?;
        self.autopilot.validate()?;
        self.skills.validate()?;
        self.notifications.validate()?;
        self.logging.validate()?;
        self.ui.validate()?;
        self.security.validate()?;
        Ok(())
    }
}