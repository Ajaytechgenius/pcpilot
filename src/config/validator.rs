//! PC Pilot Configuration Validator
//! 
//! Validates configuration using validator crate and custom rules.

use crate::schema::Config;
use anyhow::{Result, Context, bail};
use validator::{Validate, ValidationError, ValidationErrors};

/// Validate the entire configuration
pub fn validate_config(config: &Config) -> Result<()> {
    // Run validator crate validations
    config.validate()
        .map_err(|e| anyhow::anyhow!("Configuration validation failed: {}", format_validation_errors(&e)))?;
    
    // Custom validations
    validate_ai_config(config)?;
    validate_permissions_config(config)?;
    validate_autopilot_config(config)?;
    validate_paths(config)?;
    
    Ok(())
}

/// Format validator errors into readable string
fn format_validation_errors(errors: &ValidationErrors) -> String {
    let mut msgs = Vec::new();
    for (field, errs) in errors.errors() {
        for err in errs {
            let msg = err.message.as_ref()
                .map(|m| m.to_string())
                .unwrap_or_else(|| format!("Invalid value for {}", field));
            msgs.push(format!("  {}: {}", field, msg));
        }
    }
    msgs.join("\n")
}

/// Validate AI provider configuration
fn validate_ai_config(config: &Config) -> Result<()> {
    let ai = &config.ai;
    
    // At least one provider must be enabled
    let providers = &ai.providers;
    let enabled_count = [
        providers.openai.enabled,
        providers.nvidia.enabled,
        providers.ollama.enabled,
        providers.openrouter.enabled,
        providers.groq.enabled,
        providers.together.enabled,
        providers.llamacpp.enabled,
    ].iter().filter(|&&v| v).count();
    
    if enabled_count == 0 {
        bail!("At least one AI provider must be enabled");
    }
    
    // Validate default provider exists and is enabled
    if ai.default_provider != "auto" {
        let provider_enabled = match ai.default_provider.as_str() {
            "openai" => providers.openai.enabled,
            "nvidia" => providers.nvidia.enabled,
            "ollama" => providers.ollama.enabled,
            "openrouter" => providers.openrouter.enabled,
            "groq" => providers.groq.enabled,
            "together" => providers.together.enabled,
            "llamacpp" => providers.llamacpp.enabled,
            _ => false,
        };
        
        if !provider_enabled {
            bail!("Default provider '{}' is not enabled", ai.default_provider);
        }
    }
    
    // Validate API keys for cloud providers (warn if missing)
    validate_api_keys(&ai.providers)?;
    
    // Validate router config
    if ai.router.enabled {
        if ai.router.fallback_chain.is_empty() {
            bail!("Router fallback chain cannot be empty when router is enabled");
        }
        
        // All fallback providers should be enabled
        for provider in &ai.router.fallback_chain {
            let is_enabled = match provider.as_str() {
                "openai" => providers.openai.enabled,
                "nvidia" => providers.nvidia.enabled,
                "ollama" => providers.ollama.enabled,
                "openrouter" => providers.openrouter.enabled,
                "groq" => providers.groq.enabled,
                "together" => providers.together.enabled,
                "llamacpp" => providers.llamacpp.enabled,
                _ => false,
            };
            
            if !is_enabled {
                tracing::warn!("Router fallback provider '{}' is not enabled", provider);
            }
        }
    }
    
    Ok(())
}

/// Check API keys for cloud providers
fn validate_api_keys(providers: &crate::schema::ProvidersConfig) -> Result<()> {
    if providers.openai.enabled && providers.openai.api_key.is_none() {
        tracing::warn!("OpenAI API key not configured (set OPENAI_API_KEY env var or in config)");
    }
    
    if providers.nvidia.enabled && providers.nvidia.api_key.is_none() {
        tracing::warn!("NVIDIA API key not configured (set NVIDIA_API_KEY env var or in config)");
    }
    
    if providers.openrouter.enabled && providers.openrouter.api_key.is_none() {
        tracing::warn!("OpenRouter API key not configured (set OPENROUTER_API_KEY env var or in config)");
    }
    
    if providers.groq.enabled && providers.groq.api_key.is_none() {
        tracing::warn!("Groq API key not configured (set GROQ_API_KEY env var or in config)");
    }
    
    if providers.together.enabled && providers.together.api_key.is_none() {
        tracing::warn!("Together AI API key not configured (set TOGETHER_API_KEY env var or in config)");
    }
    
    Ok(())
}

/// Validate permissions configuration
fn validate_permissions_config(config: &Config) -> Result<()> {
    let perms = &config.permissions;
    
    // Validate capability policies are valid enums
    // (serde already validates this, but double-check)
    
    // Ensure default policy is valid
    match perms.default_policy {
        crate::schema::PermissionPolicy::Allow | 
        crate::schema::PermissionPolicy::Deny | 
        crate::schema::PermissionPolicy::Ask => {}
    }
    
    // Check for conflicting app permissions
    for (app_name, app_perms) in &perms.apps {
        if app_name != "*" && app_name.contains('*') {
            tracing::warn!("App name '{}' contains wildcard - use exact names", app_name);
        }
    }
    
    // Validate skills permissions
    for (skill, caps) in &perms.skills.trusted {
        for cap in caps {
            // Validate capability name format
            if !cap.contains('.') {
                tracing::warn!("Skill '{}' capability '{}' should use dotted notation (e.g., 'fs.read')", skill, cap);
            }
        }
    }
    
    Ok(())
}

/// Validate autopilot configuration
fn validate_autopilot_config(config: &Config) -> Result<()> {
    let autopilot = &config.autopilot;
    
    if autopilot.max_concurrent_tasks == 0 {
        bail!("Autopilot max_concurrent_tasks must be at least 1");
    }
    
    if autopilot.step_delay_ms > 60000 {
        bail!("Autopilot step_delay_ms cannot exceed 60000ms (1 minute)");
    }
    
    if autopilot.vision_confidence_threshold < 0.0 || autopilot.vision_confidence_threshold > 1.0 {
        bail!("Autopilot vision_confidence_threshold must be between 0.0 and 1.0");
    }
    
    if autopilot.max_retries_per_action > 10 {
        bail!("Autopilot max_retries_per_action should not exceed 10");
    }
    
    if autopilot.max_steps == 0 {
        bail!("Autopilot max_steps must be at least 1");
    }
    
    if autopilot.max_steps > 500 {
        bail!("Autopilot max_steps should not exceed 500 (safety limit)");
    }
    
    // Validate enabled skills exist
    let available_skills = [
        "browser", "file_ops", "terminal", "window_mgmt", 
        "text_input", "ocr", "clipboard", "code", "media"
    ];
    
    for skill in &autopilot.enabled_skills {
        if !available_skills.contains(&skill.as_str()) {
            tracing::warn!("Autopilot skill '{}' may not be available", skill);
        }
    }
    
    Ok(())
}

/// Validate file paths exist or can be created
fn validate_paths(config: &Config) -> Result<()> {
    use std::path::Path;
    
    // Check data directory
    if let Some(data_dir) = &config.app.data_dir {
        if !data_dir.exists() {
            tracing::info!("Data directory does not exist, will be created: {}", data_dir.display());
        }
    }
    
    // Check llama.cpp paths
    let llamacpp = &config.ai.providers.llamacpp;
    if llamacpp.enabled {
        if let Some(binary) = &llamacpp.binary_path {
            if !binary.exists() {
                tracing::warn!("llama.cpp binary not found at: {}", binary.display());
            }
        }
        
        if let Some(model) = &llamacpp.model_path {
            if !model.exists() {
                tracing::warn!("llama.cpp model not found at: {}", model.display());
            }
        }
        
        if let Some(models_dir) = &llamacpp.models_dir {
            if !models_dir.exists() {
                tracing::info!("llama.cpp models directory does not exist: {}", models_dir.display());
            }
        }
    }
    
    // Check skill plugin directories
    for dir in &config.skills.plugin_dirs {
        let expanded = shellexpand::tilde(dir).to_string();
        let path = Path::new(&expanded);
        if !path.exists() {
            tracing::info!("Skill plugin directory does not exist: {}", path.display());
        }
    }
    
    Ok(())
}

/// Custom validator for API key format
pub fn validate_api_key(key: &str) -> Result<(), ValidationError> {
    if key.is_empty() {
        return Err(ValidationError::new("API key cannot be empty"));
    }
    
    // Basic format checks for common providers
    if key.starts_with("sk-") && key.len() < 20 {
        return Err(ValidationError::new("OpenAI API key appears too short"));
    }
    
    if key.starts_with("nvapi-") && key.len() < 30 {
        return Err(ValidationError::new("NVIDIA API key appears too short"));
    }
    
    if key.starts_with("sk-or-") && key.len() < 30 {
        return Err(ValidationError::new("OpenRouter API key appears too short"));
    }
    
    if key.starts_with("gsk_") && key.len() < 30 {
        return Err(ValidationError::new("Groq API key appears too short"));
    }
    
    Ok(())
}

/// Custom validator for URLs
pub fn validate_url(url: &str) -> Result<(), ValidationError> {
    if url.is_empty() {
        return Err(ValidationError::new("URL cannot be empty"));
    }
    
    url::Url::parse(url)
        .map_err(|_| ValidationError::new("Invalid URL format"))?;
    
    Ok(())
}

/// Custom validator for file paths
pub fn validate_path(path: &str) -> Result<(), ValidationError> {
    use std::path::Path;
    
    let expanded = shellexpand::tilde(path).to_string();
    let p = Path::new(&expanded);
    
    // For directories, just check parent exists
    if path.ends_with('/') || path.ends_with('\\') {
        if let Some(parent) = p.parent() {
            if !parent.exists() {
                return Err(ValidationError::new("Parent directory does not exist"));
            }
        }
    } else if let Some(parent) = p.parent() {
        if !parent.exists() {
            return Err(ValidationError::new("Parent directory does not exist"));
        }
    }
    
    Ok(())
}

/// Custom validator for positive integers
pub fn validate_positive(value: u32) -> Result<(), ValidationError> {
    if value == 0 {
        return Err(ValidationError::new("Value must be positive"));
    }
    Ok(())
}

/// Custom validator for percentage (0.0 - 1.0)
pub fn validate_percentage(value: f32) -> Result<(), ValidationError> {
    if value < 0.0 || value > 1.0 {
        return Err(ValidationError::new("Value must be between 0.0 and 1.0"));
    }
    Ok(())
}

/// Custom validator for temperature (0.0 - 2.0)
pub fn validate_temperature(value: f32) -> Result<(), ValidationError> {
    if value < 0.0 || value > 2.0 {
        return Err(ValidationError::new("Temperature must be between 0.0 and 2.0"));
    }
    Ok(())
}

/// Custom validator for top_p (0.0 - 1.0)
pub fn validate_top_p(value: f32) -> Result<(), ValidationError> {
    if value < 0.0 || value > 1.0 {
        return Err(ValidationError::new("Top-p must be between 0.0 and 1.0"));
    }
    Ok(())
}

/// Generate JSON Schema for configuration
pub fn generate_json_schema() -> Result<schemars::schema::RootSchema> {
    let mut generator = schemars::gen::SchemaGenerator::default();
    generator.into_root_schema_for::<Config>()
}

/// Export JSON Schema to file
pub fn export_json_schema<P: AsRef<std::path::Path>>(path: P) -> Result<()> {
    let schema = generate_json_schema()?;
    let json = serde_json::to_string_pretty(&schema)?;
    std::fs::write(path, json)?;
    Ok(())
}