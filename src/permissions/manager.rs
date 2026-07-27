//! Permission Manager
//! 
//! Manages capability-based permissions with app-specific overrides and skill allowlists.

use std::collections::HashMap;
use std::sync::Arc;
use parking_lot::RwLock;
use serde::{Deserialize, Serialize};
use tracing::{info, warn, debug};
use anyhow::{Result, Context, bail};
use ulid::Ulid;

use crate::config::schema::{PermissionsConfig, PermissionPolicy, CapabilitiesConfig, AppPermissionsConfig, SkillsPermissionsConfig};
use crate::permissions::capability::{Capability, CapabilityId, CapabilitySet, CapabilityCategory};

/// Permission manager state
#[derive(Debug)]
pub struct PermissionManager {
    config: RwLock<PermissionsConfig>,
    /// Cache for resolved permissions per app
    cache: RwLock<HashMap<String, CapabilityPolicy>>,
    /// Pending permission requests awaiting user decision
    pending_requests: RwLock<HashMap<Ulid, PendingRequest>>,
}

/// Resolved permission policy for a specific capability
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum CapabilityPolicy {
    Allow,
    Deny,
    Ask,
}

/// A pending permission request
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PendingRequest {
    pub id: Ulid,
    pub capability: Capability,
    pub app_name: Option<String>,
    pub skill_id: Option<String>,
    pub reason: String,
    pub created_at: chrono::DateTime<chrono::Utc>,
    pub expires_at: chrono::DateTime<chrono::Utc>,
}

/// Permission decision result
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "decision", rename_all = "lowercase")]
pub enum PermissionDecision {
    Allowed { reason: Option<String> },
    Denied { reason: String },
    Ask { request_id: Ulid, timeout_ms: u64 },
}

impl PermissionManager {
    /// Create a new permission manager from config
    pub fn new(config: PermissionsConfig) -> Self {
        Self {
            config: RwLock::new(config),
            cache: RwLock::new(HashMap::new()),
            pending_requests: RwLock::new(HashMap::new()),
        }
    }
    
    /// Check if a capability is allowed for an app/skill context
    pub fn check_permission(
        &self,
        capability: Capability,
        app_name: Option<&str>,
        skill_id: Option<&str>,
    ) -> CapabilityPolicy {
        let config = self.config.read();
        let cache_key = self.cache_key(app_name, skill_id);
        
        // Check cache first
        if let Some(cached) = self.cache.read().get(&cache_key) {
            if let Some(policy) = cached.get(&capability) {
                return *policy;
            }
        }
        
        // Resolve permission
        let policy = self.resolve_permission(&config, capability, app_name, skill_id);
        
        // Cache result
        self.cache.write().entry(cache_key).or_default().insert(capability, policy);
        
        policy
    }
    
    /// Request permission (may prompt user)
    pub async fn request_permission(
        &self,
        capability: Capability,
        app_name: Option<&str>,
        skill_id: Option<&str>,
        reason: String,
    ) -> Result<PermissionDecision> {
        let policy = self.check_permission(capability, app_name, skill_id);
        
        match policy {
            CapabilityPolicy::Allow => Ok(PermissionDecision::Allowed { reason: None }),
            CapabilityPolicy::Deny => Ok(PermissionDecision::Denied { reason: "Capability denied by policy".to_string() }),
            CapabilityPolicy::Ask => {
                // Check if we have a trusted skill that grants this
                if let Some(skill) = skill_id {
                    if self.is_skill_trusted(skill, capability) {
                        return Ok(PermissionDecision::Allowed { reason: Some(format!("Granted by trusted skill: {}", skill)) });
                    }
                }
                
                // Create pending request
                let request_id = Ulid::new();
                let timeout_ms = self.get_permission_timeout();
                let expires_at = chrono::Utc::now() + chrono::Duration::milliseconds(timeout_ms as i64);
                
                let request = PendingRequest {
                    id: request_id,
                    capability,
                    app_name: app_name.map(String::from),
                    skill_id: skill_id.map(String::from),
                    reason,
                    created_at: chrono::Utc::now(),
                    expires_at,
                };
                
                self.pending_requests.write().insert(request_id, request);
                
                Ok(PermissionDecision::Ask { request_id, timeout_ms })
            }
        }
    }
    
    /// Resolve a pending permission request
    pub fn resolve_request(&self, request_id: Ulid, granted: bool) -> Result<()> {
        let mut requests = self.pending_requests.write();
        if let Some(request) = requests.remove(&request_id) {
            if granted {
                // Grant permission (could persist to config)
                info!("Permission granted for {:?} (request {})", request.capability, request_id);
            } else {
                warn!("Permission denied for {:?} (request {})", request.capability, request_id);
            }
            Ok(())
        } else {
            bail!("Permission request not found: {}", request_id)
        }
    }
    
    /// Get pending requests
    pub fn get_pending_requests(&self) -> Vec<PendingRequest> {
        self.pending_requests.read().values().cloned().collect()
    }
    
    /// Clean up expired requests
    pub fn cleanup_expired(&self) {
        let now = chrono::Utc::now();
        let mut requests = self.pending_requests.write();
        requests.retain(|_, req| req.expires_at > now);
    }
    
    /// Resolve permission from config
    fn resolve_permission(
        &self,
        config: &PermissionsConfig,
        capability: Capability,
        app_name: Option<&str>,
        skill_id: Option<&str>,
    ) -> CapabilityPolicy {
        // 1. Check skill allowlist first
        if let Some(skill) = skill_id {
            if self.is_skill_trusted_internal(&config, skill, capability) {
                return CapabilityPolicy::Allow;
            }
        }
        
        // 2. Check app-specific override
        if let Some(app) = app_name {
            if let Some(app_config) = config.apps.get(app) {
                if let Some(policy) = self.get_app_policy(app_config, capability) {
                    return policy;
                }
            }
            
            // Check wildcard app config
            if let Some(app_config) = config.apps.get("*") {
                if let Some(policy) = self.get_app_policy(app_config, capability) {
                    return policy;
                }
            }
        }
        
        // 3. Check global capability config
        self.get_global_policy(&config.capabilities, capability)
            .unwrap_or(config.default_policy.into())
    }
    
    fn get_global_policy(&self, caps: &CapabilitiesConfig, capability: Capability) -> Option<CapabilityPolicy> {
        let policy = match capability {
            Capability::ScreenCapture => caps.screen_capture,
            Capability::ScreenRecord => caps.screen_record,
            Capability::KeyboardInput => caps.keyboard_input,
            Capability::MouseInput => caps.mouse_input,
            Capability::TouchInput => caps.touch_input,
            Capability::FsRead => caps.fs_read,
            Capability::FsWrite => caps.fs_write,
            Capability::FsDelete => caps.fs_delete,
            Capability::FsExecute => caps.fs_execute,
            Capability::FsList => caps.fs_list,
            Capability::ProcessSpawn => caps.process_spawn,
            Capability::ProcessKill => caps.process_kill,
            Capability::ProcessList => caps.process_list,
            Capability::ShellExec => caps.shell_exec,
            Capability::NetHttp => caps.net_http,
            Capability::NetWebsocket => caps.net_websocket,
            Capability::NetTcp => caps.net_tcp,
            Capability::NetUdp => caps.net_udp,
            Capability::NetDns => caps.net_dns,
            Capability::ClipboardRead => caps.clipboard_read,
            Capability::ClipboardWrite => caps.clipboard_write,
            Capability::Notifications => caps.notifications,
            Capability::SystemPower => caps.system_power,
            Capability::SystemAudio => caps.system_audio,
            Capability::WindowList => caps.window_list,
            Capability::WindowControl => caps.window_control,
            // Browser capabilities not in global config yet - default to Ask
            Capability::BrowserNavigate | Capability::BrowserClick | Capability::BrowserType
            | Capability::BrowserExtract | Capability::BrowserScreenshot
            | Capability::BrowserCookies | Capability::BrowserStorage => PermissionPolicy::Ask,
            // AI capabilities default to Allow
            Capability::AiChat | Capability::AiVision | Capability::AiEmbeddings
            | Capability::AiTools | Capability::AiLocalModels => PermissionPolicy::Allow,
            // Skills default to Ask
            Capability::SkillsBrowser | Capability::SkillsFiles | Capability::SkillsTerminal
            | Capability::SkillsCode | Capability::SkillsOs | Capability::SkillsMedia => PermissionPolicy::Ask,
        };
        
        Some(policy.into())
    }
    
    fn get_app_policy(&self, app_config: &AppPermissionsConfig, capability: Capability) -> Option<CapabilityPolicy> {
        let policy = match capability {
            Capability::ScreenCapture => app_config.screen_capture,
            Capability::ScreenRecord => app_config.screen_record,
            Capability::KeyboardInput => app_config.keyboard_input,
            Capability::MouseInput => app_config.mouse_input,
            Capability::FsRead => app_config.fs_read,
            Capability::FsWrite => app_config.fs_write,
            Capability::FsDelete => app_config.fs_delete,
            Capability::FsExecute => app_config.fs_execute,
            Capability::FsList => app_config.fs_list,
            Capability::ProcessSpawn => app_config.process_spawn,
            Capability::ProcessKill => app_config.process_kill,
            Capability::ProcessList => app_config.process_list,
            Capability::ShellExec => app_config.shell_exec,
            Capability::NetHttp => app_config.net_http,
            Capability::NetWebsocket => app_config.net_websocket,
            Capability::NetTcp => app_config.net_tcp,
            Capability::NetUdp => app_config.net_udp,
            Capability::NetDns => app_config.net_dns,
            Capability::ClipboardRead => app_config.clipboard_read,
            Capability::ClipboardWrite => app_config.clipboard_write,
            Capability::Notifications => app_config.notifications,
            Capability::SystemPower => app_config.system_power,
            Capability::SystemAudio => app_config.system_audio,
            Capability::WindowList => app_config.window_list,
            Capability::WindowControl => app_config.window_control,
            _ => return None,
        };
        
        policy.map(Into::into)
    }
    
    fn is_skill_trusted_internal(&self, config: &PermissionsConfig, skill_id: &str, capability: Capability) -> bool {
        if let Some(caps) = config.skills.trusted.get(skill_id) {
            let cap_str = capability.id().to_string();
            caps.iter().any(|c| c == &cap_str || c == &format!("{:?}", capability).to_lowercase().replace("::", "."))
        } else {
            false
        }
    }
    
    fn is_skill_trusted(&self, skill_id: &str, capability: Capability) -> bool {
        let config = self.config.read();
        self.is_skill_trusted_internal(&config, skill_id, capability)
    }
    
    fn get_permission_timeout(&self) -> u64 {
        // Default 30 seconds
        30000
    }
    
    fn cache_key(&self, app_name: Option<&str>, skill_id: Option<&str>) -> String {
        format!("{}:{}", app_name.unwrap_or("global"), skill_id.unwrap_or("none"))
    }
    
    /// Invalidate cache for an app
    pub fn invalidate_cache(&self, app_name: Option<&str>) {
        let mut cache = self.cache.write();
        if let Some(app) = app_name {
            cache.retain(|k, _| !k.starts_with(app));
        } else {
            cache.clear();
        }
    }
    
    /// Update configuration
    pub fn update_config(&self, new_config: PermissionsConfig) {
        *self.config.write() = new_config;
        self.cache.write().clear();
    }
    
    /// Get current configuration
    pub fn get_config(&self) -> PermissionsConfig {
        self.config.read().clone()
    }
    
    /// Grant permission permanently for an app
    pub fn grant_permission(&self, capability: Capability, app_name: &str) -> Result<()> {
        let mut config = self.config.write();
        
        let app_config = config.apps.entry(app_name.to_string()).or_default();
        
        match capability {
            Capability::ScreenCapture => app_config.screen_capture = Some(PermissionPolicy::Allow),
            Capability::ScreenRecord => app_config.screen_record = Some(PermissionPolicy::Allow),
            Capability::KeyboardInput => app_config.keyboard_input = Some(PermissionPolicy::Allow),
            Capability::MouseInput => app_config.mouse_input = Some(PermissionPolicy::Allow),
            Capability::FsRead => app_config.fs_read = Some(PermissionPolicy::Allow),
            Capability::FsWrite => app_config.fs_write = Some(PermissionPolicy::Allow),
            Capability::FsDelete => app_config.fs_delete = Some(PermissionPolicy::Allow),
            Capability::FsExecute => app_config.fs_execute = Some(PermissionPolicy::Allow),
            Capability::FsList => app_config.fs_list = Some(PermissionPolicy::Allow),
            Capability::ProcessSpawn => app_config.process_spawn = Some(PermissionPolicy::Allow),
            Capability::ProcessKill => app_config.process_kill = Some(PermissionPolicy::Allow),
            Capability::ProcessList => app_config.process_list = Some(PermissionPolicy::Allow),
            Capability::ShellExec => app_config.shell_exec = Some(PermissionPolicy::Allow),
            Capability::NetHttp => app_config.net_http = Some(PermissionPolicy::Allow),
            Capability::NetWebsocket => app_config.net_websocket = Some(PermissionPolicy::Allow),
            Capability::NetTcp => app_config.net_tcp = Some(PermissionPolicy::Allow),
            Capability::NetUdp => app_config.net_udp = Some(PermissionPolicy::Allow),
            Capability::NetDns => app_config.net_dns = Some(PermissionPolicy::Allow),
            Capability::ClipboardRead => app_config.clipboard_read = Some(PermissionPolicy::Allow),
            Capability::ClipboardWrite => app_config.clipboard_write = Some(PermissionPolicy::Allow),
            Capability::Notifications => app_config.notifications = Some(PermissionPolicy::Allow),
            Capability::SystemPower => app_config.system_power = Some(PermissionPolicy::Allow),
            Capability::SystemAudio => app_config.system_audio = Some(PermissionPolicy::Allow),
            Capability::WindowList => app_config.window_list = Some(PermissionPolicy::Allow),
            Capability::WindowControl => app_config.window_control = Some(PermissionPolicy::Allow),
            _ => bail!("Cannot grant permission for capability: {:?}", capability),
        }
        
        self.invalidate_cache(Some(app_name));
        info!("Granted {:?} to app {}", capability, app_name);
        Ok(())
    }
    
    /// Deny permission permanently for an app
    pub fn deny_permission(&self, capability: Capability, app_name: &str) -> Result<()> {
        let mut config = self.config.write();
        
        let app_config = config.apps.entry(app_name.to_string()).or_default();
        
        match capability {
            Capability::ScreenCapture => app_config.screen_capture = Some(PermissionPolicy::Deny),
            Capability::ScreenRecord => app_config.screen_record = Some(PermissionPolicy::Deny),
            Capability::KeyboardInput => app_config.keyboard_input = Some(PermissionPolicy::Deny),
            Capability::MouseInput => app_config.mouse_input = Some(PermissionPolicy::Deny),
            Capability::FsRead => app_config.fs_read = Some(PermissionPolicy::Deny),
            Capability::FsWrite => app_config.fs_write = Some(PermissionPolicy::Deny),
            Capability::FsDelete => app_config.fs_delete = Some(PermissionPolicy::Deny),
            Capability::FsExecute => app_config.fs_execute = Some(PermissionPolicy::Deny),
            Capability::FsList => app_config.fs_list = Some(PermissionPolicy::Deny),
            Capability::ProcessSpawn => app_config.process_spawn = Some(PermissionPolicy::Deny),
            Capability::ProcessKill => app_config.process_kill = Some(PermissionPolicy::Deny),
            Capability::ProcessList => app_config.process_list = Some(PermissionPolicy::Deny),
            Capability::ShellExec => app_config.shell_exec = Some(PermissionPolicy::Deny),
            Capability::NetHttp => app_config.net_http = Some(PermissionPolicy::Deny),
            Capability::NetWebsocket => app_config.net_websocket = Some(PermissionPolicy::Deny),
            Capability::NetTcp => app_config.net_tcp = Some(PermissionPolicy::Deny),
            Capability::NetUdp => app_config.net_udp = Some(PermissionPolicy::Deny),
            Capability::NetDns => app_config.net_dns = Some(PermissionPolicy::Deny),
            Capability::ClipboardRead => app_config.clipboard_read = Some(PermissionPolicy::Deny),
            Capability::ClipboardWrite => app_config.clipboard_write = Some(PermissionPolicy::Deny),
            Capability::Notifications => app_config.notifications = Some(PermissionPolicy::Deny),
            Capability::SystemPower => app_config.system_power = Some(PermissionPolicy::Deny),
            Capability::SystemAudio => app_config.system_audio = Some(PermissionPolicy::Deny),
            Capability::WindowList => app_config.window_list = Some(PermissionPolicy::Deny),
            Capability::WindowControl => app_config.window_control = Some(PermissionPolicy::Deny),
            _ => bail!("Cannot deny permission for capability: {:?}", capability),
        }
        
        self.invalidate_cache(Some(app_name));
        info!("Denied {:?} for app {}", capability, app_name);
        Ok(())
    }
    
    /// Reset permission to default for an app
    pub fn reset_permission(&self, capability: Capability, app_name: &str) -> Result<()> {
        let mut config = self.config.write();
        
        if let Some(app_config) = config.apps.get_mut(app_name) {
            match capability {
                Capability::ScreenCapture => app_config.screen_capture = None,
                Capability::ScreenRecord => app_config.screen_record = None,
                Capability::KeyboardInput => app_config.keyboard_input = None,
                Capability::MouseInput => app_config.mouse_input = None,
                Capability::FsRead => app_config.fs_read = None,
                Capability::FsWrite => app_config.fs_write = None,
                Capability::FsDelete => app_config.fs_delete = None,
                Capability::FsExecute => app_config.fs_execute = None,
                Capability::FsList => app_config.fs_list = None,
                Capability::ProcessSpawn => app_config.process_spawn = None,
                Capability::ProcessKill => app_config.process_kill = None,
                Capability::ProcessList => app_config.process_list = None,
                Capability::ShellExec => app_config.shell_exec = None,
                Capability::NetHttp => app_config.net_http = None,
                Capability::NetWebsocket => app_config.net_websocket = None,
                Capability::NetTcp => app_config.net_tcp = None,
                Capability::NetUdp => app_config.net_udp = None,
                Capability::NetDns => app_config.net_dns = None,
                Capability::ClipboardRead => app_config.clipboard_read = None,
                Capability::ClipboardWrite => app_config.clipboard_write = None,
                Capability::Notifications => app_config.notifications = None,
                Capability::SystemPower => app_config.system_power = None,
                Capability::SystemAudio => app_config.system_audio = None,
                Capability::WindowList => app_config.window_list = None,
                Capability::WindowControl => app_config.window_control = None,
                _ => bail!("Cannot reset permission for capability: {:?}", capability),
            }
            
            self.invalidate_cache(Some(app_name));
            info!("Reset {:?} for app {}", capability, app_name);
        }
        
        Ok(())
    }
    
    /// Get all permissions for an app
    pub fn get_app_permissions(&self, app_name: &str) -> HashMap<Capability, CapabilityPolicy> {
        let config = self.config.read();
        let mut perms = HashMap::new();
        
        if let Some(app_config) = config.apps.get(app_name) {
            for cap in Capability::iter() {
                if let Some(policy) = self.get_app_policy(app_config, cap) {
                    perms.insert(cap, policy);
                }
            }
        }
        
        perms
    }
    
    /// Get effective permission (considering all overrides)
    pub fn get_effective_permission(&self, capability: Capability, app_name: Option<&str>, skill_id: Option<&str>) -> CapabilityPolicy {
        self.check_permission(capability, app_name, skill_id)
    }
}

impl Default for PermissionManager {
    fn default() -> Self {
        Self::new(PermissionsConfig::default())
    }
}

/// Convert PermissionPolicy to CapabilityPolicy
impl From<PermissionPolicy> for CapabilityPolicy {
    fn from(p: PermissionPolicy) -> Self {
        match p {
            PermissionPolicy::Allow => CapabilityPolicy::Allow,
            PermissionPolicy::Deny => CapabilityPolicy::Deny,
            PermissionPolicy::Ask => CapabilityPolicy::Ask,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::schema::{PermissionsConfig, CapabilitiesConfig, PermissionPolicy};
    
    #[test]
    fn test_permission_manager() {
        let config = PermissionsConfig {
            default_policy: PermissionPolicy::Ask,
            capabilities: CapabilitiesConfig {
                fs_read: PermissionPolicy::Allow,
                fs_write: PermissionPolicy::Ask,
                ..Default::default()
            },
            ..Default::default()
        };
        
        let manager = PermissionManager::new(config);
        
        // Global allow
        assert_eq!(manager.check_permission(Capability::FsRead, None, None), CapabilityPolicy::Allow);
        
        // Global ask
        assert_eq!(manager.check_permission(Capability::FsWrite, None, None), CapabilityPolicy::Ask);
        
        // Global deny (default)
        assert_eq!(manager.check_permission(Capability::FsDelete, None, None), CapabilityPolicy::Deny);
    }
    
    #[test]
    fn test_app_override() {
        let mut config = PermissionsConfig::default();
        config.apps.insert("test.exe".to_string(), AppPermissionsConfig {
            fs_write: Some(PermissionPolicy::Allow),
            ..Default::default()
        });
        
        let manager = PermissionManager::new(config);
        
        // App override
        assert_eq!(manager.check_permission(Capability::FsWrite, Some("test.exe"), None), CapabilityPolicy::Allow);
        // Other apps still use global
        assert_eq!(manager.check_permission(Capability::FsWrite, Some("other.exe"), None), CapabilityPolicy::Ask);
    }
}