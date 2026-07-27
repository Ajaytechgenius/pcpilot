//! PC Pilot Configuration Loader
//! 
//! Handles loading, validation, and environment variable expansion for pcpilot.toml

use std::path::{Path, PathBuf};
use std::fs;
use anyhow::{Result, Context, bail};
use figment::{Figment, providers::{Toml, Env, Format}};
use serde::de::DeserializeOwned;
use tracing::{info, warn, debug};
use crate::config::schema::{Config, expand_config_env_vars, expand_env_vars};

/// Default configuration file name
const DEFAULT_CONFIG_NAME: &str = "pcpilot.toml";

/// Configuration loader with support for multiple sources
pub struct ConfigLoader {
    config_dir: PathBuf,
    config_file: PathBuf,
}

impl ConfigLoader {
    /// Create a new config loader with default paths
    pub fn new() -> Result<Self> {
        let config_dir = Self::get_config_dir()?;
        let config_file = config_dir.join(DEFAULT_CONFIG_NAME);
        
        Ok(Self {
            config_dir,
            config_file,
        })
    }
    
    /// Create a config loader with custom config directory
    pub fn with_config_dir(config_dir: PathBuf) -> Result<Self> {
        let config_file = config_dir.join(DEFAULT_CONFIG_NAME);
        Ok(Self { config_dir, config_file })
    }
    
    /// Get the default config directory for the current OS
    pub fn get_config_dir() -> Result<PathBuf> {
        #[cfg(target_os = "windows")]
        {
            let appdata = std::env::var("APPDATA")
                .context("APPDATA environment variable not set")?;
            Ok(PathBuf::from(appdata).join("pcpilot"))
        }
        
        #[cfg(target_os = "macos")]
        {
            let home = dirs::home_dir().context("Could not determine home directory")?;
            Ok(home.join("Library").join("Application Support").join("pcpilot"))
        }
        
        #[cfg(target_os = "linux")]
        {
            let config_home = std::env::var("XDG_CONFIG_HOME")
                .map(PathBuf::from)
                .unwrap_or_else(|_| dirs::home_dir().context("Could not determine home directory")?.join(".config"));
            Ok(config_home.join("pcpilot"))
        }
        
        #[cfg(not(any(target_os = "windows", target_os = "macos", target_os = "linux")))]
        {
            let home = dirs::home_dir().context("Could not determine home directory")?;
            Ok(home.join(".pcpilot"))
        }
    }
    
    /// Load configuration from file with environment variable expansion
    pub fn load(&self) -> Result<Config> {
        info!("Loading configuration from: {}", self.config_file.display());
        
        // Create config directory if it doesn't exist
        fs::create_dir_all(&self.config_dir)
            .context("Failed to create config directory")?;
        
        // If config file doesn't exist, create default
        if !self.config_file.exists() {
            warn!("Config file not found, creating default: {}", self.config_file.display());
            self.create_default_config()?;
        }
        
        // Load config using figment (TOML + environment override)
        let mut config: Config = Figment::new()
            .merge(Toml::file(&self.config_file))
            .merge(Env::prefixed("PCPILOT_").split("_"))
            .extract()
            .context("Failed to parse configuration")?;
        
        // Expand environment variables in config values
        expand_config_env_vars(&mut config);
        
        // Validate configuration
        config.validate()
            .context("Configuration validation failed")?;
        
        info!("Configuration loaded successfully");
        Ok(config)
    }
    
    /// Load configuration from a specific file path
    pub fn load_from_file<P: AsRef<Path>>(path: P) -> Result<Config> {
        let path = path.as_ref();
        info!("Loading configuration from: {}", path.display());
        
        let mut config: Config = Figment::new()
            .merge(Toml::file(path))
            .merge(Env::prefixed("PCPILOT_").split("_"))
            .extract()
            .context("Failed to parse configuration")?;
        
        expand_config_env_vars(&mut config);
        config.validate()
            .context("Configuration validation failed")?;
        
        Ok(config)
    }
    
    /// Save configuration to file (creates backup if file exists)
    pub fn save(&self, config: &Config) -> Result<()> {
        let toml = toml::to_string_pretty(config)
            .context("Failed to serialize configuration")?;
        
        // Create backup if file exists
        if self.config_file.exists() {
            let backup_path = self.config_file.with_extension(format!("toml.bak.{}", chrono::Utc::now().timestamp()));
            fs::copy(&self.config_file, &backup_path)
                .context("Failed to create config backup")?;
            debug!("Created config backup: {}", backup_path.display());
        }
        
        fs::write(&self.config_file, toml)
            .context("Failed to write configuration file")?;
        
        info!("Configuration saved to: {}", self.config_file.display());
        Ok(())
    }
    
    /// Create default configuration file
    pub fn create_default_config(&self) -> Result<()> {
        let default_config = Config::default();
        self.save(&default_config)?;
        info!("Default configuration created at: {}", self.config_file.display());
        Ok(())
    }
    
    /// Get config file path
    pub fn config_file(&self) -> &Path {
        &self.config_file
    }
    
    /// Get config directory
    pub fn config_dir(&self) -> &Path {
        &self.config_dir
    }
    
    /// Check if config file exists
    pub fn exists(&self) -> bool {
        self.config_file.exists()
    }
    
    /// Reset configuration to defaults (with backup)
    pub fn reset_to_defaults(&self) -> Result<Config> {
        if self.config_file.exists() {
            let backup_path = self.config_file.with_extension(format!("toml.bak.{}", chrono::Utc::now().timestamp()));
            fs::copy(&self.config_file, &backup_path)
                .context("Failed to create backup before reset")?;
        }
        
        let default_config = Config::default();
        self.save(&default_config)?;
        Ok(default_config)
    }
    
    /// Reload configuration from disk
    pub fn reload(&self) -> Result<Config> {
        self.load()
    }
    
    /// Watch for configuration changes
    pub fn watch<F>(&self, mut callback: F) -> Result<notify::RecommendedWatcher>
    where
        F: FnMut() + Send + 'static,
    {
        use notify::{Watcher, RecursiveMode, Event};
        
        let config_file = self.config_file.clone();
        let mut watcher = notify::recommended_watcher(move |res: Result<Event, notify::Error>| {
            if let Ok(event) = res {
                if event.paths.contains(&config_file) {
                    callback();
                }
            }
        })?;
        
        watcher.watch(&self.config_dir, RecursiveMode::NonRecursive)?;
        Ok(watcher)
    }
}

/// Configuration change event
#[derive(Debug, Clone)]
pub enum ConfigEvent {
    /// Configuration file changed
    Changed,
    /// Configuration was reloaded
    Reloaded(Config),
    /// Configuration validation failed
    ValidationError(String),
}

/// Load embedded default configuration
pub fn load_embedded_default() -> Result<Config> {
    let toml_str = include_str!("../pcpilot.default.toml");
    let mut config: Config = toml::from_str(toml_str)
        .context("Failed to parse embedded default config")?;
    
    expand_config_env_vars(&mut config);
    config.validate()
        .context("Embedded default config validation failed")?;
    
    Ok(config)
}

/// Merge user config with defaults (user values take precedence)
pub fn merge_with_defaults(user_config: Config) -> Result<Config> {
    let default_config = load_embedded_default()?;
    
    // Serialize both to JSON values for deep merge
    let mut default_json = serde_json::to_value(default_config)?;
    let user_json = serde_json::to_value(user_config)?;
    
    deep_merge(&mut default_json, user_json);
    
    let merged: Config = serde_json::from_value(default_json)
        .context("Failed to deserialize merged config")?;
    
    expand_config_env_vars(&mut merged);
    merged.validate()?;
    
    Ok(merged)
}

/// Deep merge two JSON values (b into a)
fn deep_merge(a: &mut serde_json::Value, b: serde_json::Value) {
    match (a, b) {
        (serde_json::Value::Object(a_map), serde_json::Value::Object(b_map)) => {
            for (key, b_val) in b_map {
                if let Some(a_val) = a_map.get_mut(&key) {
                    deep_merge(a_val, b_val);
                } else {
                    a_map.insert(key, b_val);
                }
            }
        }
        (a, b) => *a = b,
    }
}

/// Configuration manager for runtime updates
pub struct ConfigManager {
    loader: ConfigLoader,
    current_config: Config,
    watcher: Option<notify::RecommendedWatcher>,
}

impl ConfigManager {
    pub fn new() -> Result<Self> {
        let loader = ConfigLoader::new()?;
        let current_config = loader.load()?;
        
        Ok(Self {
            loader,
            current_config,
            watcher: None,
        })
    }
    
    pub fn get_config(&self) -> &Config {
        &self.current_config
    }
    
    pub fn get_config_mut(&mut self) -> &mut Config {
        &mut self.current_config
    }
    
    pub fn reload(&mut self) -> Result<&Config> {
        self.current_config = self.loader.load()?;
        Ok(&self.current_config)
    }
    
    pub fn save(&self) -> Result<()> {
        self.loader.save(&self.current_config)
    }
    
    pub fn update<F>(&mut self, f: F) -> Result<&Config>
    where
        F: FnOnce(&mut Config),
    {
        f(&mut self.current_config);
        self.current_config.validate()?;
        self.save()?;
        Ok(&self.current_config)
    }
    
    pub fn start_watching(&mut self) -> Result<()> {
        let config = self.current_config.clone();
        let callback = move || {
            // In a real app, this would send an event to the UI
            tracing::info!("Config file changed, reload recommended");
        };
        
        self.watcher = Some(self.loader.watch(callback)?);
        Ok(())
    }
    
    pub fn stop_watching(&mut self) {
        self.watcher = None;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::TempDir;
    
    #[test]
    fn test_env_var_expansion() {
        std::env::set_var("TEST_VAR", "expanded_value");
        let result = expand_env_vars("${TEST_VAR}");
        assert_eq!(result, "expanded_value");
        
        let result = expand_env_vars("${NONEXISTENT:-default}");
        assert_eq!(result, "default");
        
        let result = expand_env_vars("prefix_${TEST_VAR}_suffix");
        assert_eq!(result, "prefix_expanded_value_suffix");
    }
    
    #[test]
    fn test_config_loader() {
        let temp_dir = TempDir::new().unwrap();
        let loader = ConfigLoader::with_config_dir(temp_dir.path().to_path_buf()).unwrap();
        
        // Should create default config
        let config = loader.load().unwrap();
        assert!(config.app.name == "PC Pilot");
        
        // Config file should exist now
        assert!(loader.exists());
    }
    
    #[test]
    fn test_merge_with_defaults() {
        let mut user_config = Config::default();
        user_config.app.log_level = crate::config::schema::LogLevel::Debug;
        user_config.ai.temperature = 0.5;
        
        let merged = merge_with_defaults(user_config).unwrap();
        assert_eq!(merged.app.log_level, crate::config::schema::LogLevel::Debug);
        assert_eq!(merged.ai.temperature, 0.5);
        // Other values should come from defaults
        assert!(merged.ai.providers.openai.enabled);
    }
}