//! Audit Log
//! 
//! Append-only, tamper-evident audit logging for all security-relevant events.

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::fs::{File, OpenOptions};
use std::io::{BufWriter, Write, BufReader, Seek, SeekFrom};
use parking_lot::RwLock;
use serde::{Deserialize, Serialize};
use chrono::{DateTime, Utc};
use ulid::Ulid;
use blake3;
use ed25519_dalek::{SigningKey, VerifyingKey, Signer, Verifier, Signature};
use tracing::{info, warn, error};
use anyhow::{Result, Context, bail};
use regex::Regex;

/// Audit log entry
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuditEntry {
    /// Unique entry ID (ULID with timestamp)
    pub id: Ulid,
    /// Entry timestamp
    pub timestamp: DateTime<Utc>,
    /// Event type
    pub event_type: AuditEventType,
    /// Capability involved (if applicable)
    pub capability: Option<String>,
    /// Application name (if applicable)
    pub app_name: Option<String>,
    /// Skill ID (if applicable)
    pub skill_id: Option<String>,
    /// User ID / session ID
    pub user_id: Option<String>,
    /// Action performed
    pub action: String,
    /// Action parameters (sanitized)
    pub params: serde_json::Value,
    /// Result of action
    pub result: AuditResult,
    /// Permission decision (if applicable)
    pub permission_decision: Option<PermissionDecision>,
    /// Request ID (for correlation)
    pub request_id: Option<Ulid>,
    /// Parent entry ID (for nested actions)
    pub parent_id: Option<Ulid>,
    /// Hash of previous entry (chain)
    pub prev_hash: Option<String>,
    /// This entry's hash
    pub hash: String,
    /// Digital signature
    pub signature: Option<String>,
}

/// Audit event types
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AuditEventType {
    PermissionCheck,
    PermissionGranted,
    PermissionDenied,
    PermissionRequested,
    PermissionResolved,
    ConfigChange,
    ConfigReset,
    ConfigImport,
    ConfigExport,
    AiRequest,
    AiResponse,
    ToolCall,
    ToolResult,
    ScreenCapture,
    InputEvent,
    FileOperation,
    ProcessSpawn,
    NetworkRequest,
    AutopilotStart,
    AutopilotStep,
    AutopilotPause,
    AutopilotResume,
    AutopilotStop,
    AutopilotError,
    CaptchaDetected,
    CaptchaResolved,
    SkillEnabled,
    SkillDisabled,
    SkillInstalled,
    SkillUninstalled,
    SkillError,
    NotificationSent,
    NotificationClicked,
    UpdateCheck,
    UpdateInstalled,
    SystemStart,
    SystemShutdown,
    Error,
}

/// Audit result
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "status", rename_all = "lowercase")]
pub enum AuditResult {
    Success { details: Option<String> },
    Failure { error: String },
    Pending,
    Blocked { reason: String },
}

/// Permission decision for audit
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "decision", rename_all = "lowercase")]
pub enum PermissionDecision {
    Allowed { reason: Option<String> },
    Denied { reason: String },
    Ask { request_id: Ulid },
}

/// Audit log configuration
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuditConfig {
    pub enabled: bool,
    pub path: PathBuf,
    pub max_size_mb: u64,
    pub retention_days: u32,
    pub compress_after_days: u32,
    pub sign_entries: bool,
    pub signing_key_path: Option<PathBuf>,
    pub log_level: AuditLogLevel,
    pub log_ai_requests: bool,
    pub log_ai_responses: bool,
    pub log_tool_calls: bool,
    pub log_permission_checks: bool,
    pub log_file_operations: bool,
    pub log_process_spawns: bool,
    pub log_network_requests: bool,
    pub log_screen_captures: bool,
    pub log_input_events: bool,
}

impl Default for AuditConfig {
    fn default() -> Self {
        Self {
            enabled: true,
            path: dirs::data_local_dir().unwrap_or_default().join("pcpilot").join("audit.log"),
            max_size_mb: 100,
            retention_days: 90,
            compress_after_days: 7,
            sign_entries: true,
            signing_key_path: None,
            log_level: AuditLogLevel::Info,
            log_ai_requests: true,
            log_ai_responses: true,
            log_tool_calls: true,
            log_permission_checks: true,
            log_file_operations: true,
            log_process_spawns: true,
            log_network_requests: true,
            log_screen_captures: false,
            log_input_events: false,
        }
    }
}

/// Audit log levels
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum AuditLogLevel {
    Trace,
    Debug,
    Info,
    Warn,
    Error,
}

/// Tamper-evident audit log
pub struct AuditLog {
    config: AuditConfig,
    writer: RwLock<Option<BufWriter<File>>>,
    current_size: RwLock<u64>,
    last_hash: RwLock<Option<String>>,
    signing_key: RwLock<Option<SigningKey>>,
    verifying_key: RwLock<Option<VerifyingKey>>,
    entry_count: RwLock<u64>,
}

impl AuditLog {
    /// Create a new audit log
    pub fn new(config: AuditConfig) -> Result<Self> {
        // Ensure parent directory exists
        if let Some(parent) = config.path.parent() {
            std::fs::create_dir_all(parent)
                .context("Failed to create audit log directory")?;
        }
        
        // Load or generate signing key
        let (signing_key, verifying_key) = if config.sign_entries {
            if let Some(key_path) = &config.signing_key_path {
                if key_path.exists() {
                    let key_bytes = std::fs::read(key_path)?;
                    if key_bytes.len() == 32 {
                        let sk = SigningKey::from_bytes(&key_bytes.try_into().unwrap());
                        let vk = sk.verifying_key();
                        (Some(sk), Some(vk))
                    } else {
                        bail!("Invalid signing key length");
                    }
                } else {
                    // Generate new key
                    let mut csprng = rand::rngs::OsRng;
                    let sk = SigningKey::generate(&mut csprng);
                    let vk = sk.verifying_key();
                    
                    // Save key
                    std::fs::write(key_path, sk.to_bytes())?;
                    
                    (Some(sk), Some(vk))
                }
            } else {
                // Generate ephemeral key
                let mut csprng = rand::rngs::OsRng;
                let sk = SigningKey::generate(&mut csprng);
                let vk = sk.verifying_key();
                (Some(sk), Some(vk))
            }
        } else {
            (None, None)
        };
        
        let mut log = Self {
            config,
            writer: RwLock::new(None),
            current_size: RwLock::new(0),
            last_hash: RwLock::new(None),
            signing_key: RwLock::new(signing_key),
            verifying_key: RwLock::new(verifying_key),
            entry_count: RwLock::new(0),
        };
        
        // Open existing log or create new
        log.open_log_file()?;
        
        // Verify existing entries if signing enabled
        if log.config.sign_entries {
            log.verify_chain()?;
        }
        
        Ok(log)
    }
    
    /// Open log file for appending
    fn open_log_file(&mut self) -> Result<()> {
        let file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&self.config.path)
            .context("Failed to open audit log file")?;
        
        // Get current size
        let metadata = file.metadata()?;
        *self.current_size.write() = metadata.len();
        
        // Read last entry to get hash
        if metadata.len() > 0 {
            let mut reader = BufReader::new(file.try_clone()?);
            if let Some(last_line) = Self::read_last_line(&mut reader)? {
                if let Ok(entry) = serde_json::from_str::<AuditEntry>(&last_line) {
                    *self.last_hash.write() = Some(entry.hash);
                    *self.entry_count.write() = self.count_lines(&mut BufReader::new(file.try_clone()?))?;
                }
            }
        }
        
        *self.writer.write() = Some(BufWriter::new(file));
        
        Ok(())
    }
    
    /// Read last line of file
    fn read_last_line(reader: &mut BufReader<File>) -> Result<Option<String>> {
        let mut last_line = String::new();
        let mut line = String::new();
        
        while reader.read_line(&mut line)? > 0 {
            last_line = line.trim_end().to_string();
            line.clear();
        }
        
        if last_line.is_empty() {
            Ok(None)
        } else {
            Ok(Some(last_line))
        }
    }
    
    /// Count lines in file
    fn count_lines(&self, reader: &mut BufReader<File>) -> Result<u64> {
        let mut count = 0;
        let mut line = String::new();
        while reader.read_line(&mut line)? > 0 {
            count += 1;
            line.clear();
        }
        Ok(count)
    }
    
    /// Write an audit entry
    pub fn write(&self, mut entry: AuditEntry) -> Result<()> {
        if !self.config.enabled {
            return Ok(());
        }
        
        // Set timestamp and ID
        entry.timestamp = Utc::now();
        entry.id = Ulid::new();
        
        // Chain to previous entry
        entry.prev_hash = self.last_hash.read().clone();
        
        // Serialize to JSON (without hash and signature for hashing)
        let hash_data = serde_json::json!({
            "id": entry.id,
            "timestamp": entry.timestamp,
            "event_type": entry.event_type,
            "capability": entry.capability,
            "app_name": entry.app_name,
            "skill_id": entry.skill_id,
            "user_id": entry.user_id,
            "action": entry.action,
            "params": entry.params,
            "result": entry.result,
            "permission_decision": entry.permission_decision,
            "request_id": entry.request_id,
            "parent_id": entry.parent_id,
            "prev_hash": entry.prev_hash,
        });
        
        // Compute hash
        let hash = blake3::hash(serde_json::to_vec(&hash_data)?.as_slice());
        entry.hash = hash.to_hex().to_string();
        
        // Sign entry
        if let Some(sk) = self.signing_key.read().as_ref() {
            let signature = sk.sign(serde_json::to_vec(&hash_data)?.as_slice());
            entry.signature = Some(hex::encode(signature.to_bytes()));
        }
        
        // Serialize full entry
        let line = serde_json::to_string(&entry)?;
        
        // Write to file
        let mut writer = self.writer.write();
        if let Some(w) = writer.as_mut() {
            w.write_all(line.as_bytes())?;
            w.write_all(b"\n")?;
            w.flush()?;
            
            // Update state
            *self.current_size.write() += line.len() as u64 + 1;
            *self.last_hash.write() = Some(entry.hash.clone());
            *self.entry_count.write() += 1;
            
            // Check rotation
            if *self.current_size.read() > self.config.max_size_mb * 1024 * 1024 {
                drop(writer); // Release lock before rotation
                self.rotate()?;
            }
        }
        
        Ok(())
    }
    
    /// Rotate log file
    fn rotate(&self) -> Result<()> {
        info!("Rotating audit log");
        
        // Close current writer
        let mut writer = self.writer.write();
        *writer = None;
        
        // Rename current file
        let timestamp = Utc::now().format("%Y%m%d_%H%M%S");
        let rotated_path = self.config.path.with_file_name(format!("audit_{}.log", timestamp));
        std::fs::rename(&self.config.path, &rotated_path)
            .context("Failed to rotate audit log")?;
        
        // Compress if old enough
        if self.config.compress_after_days > 0 {
            // TODO: Implement compression
        }
        
        // Open new log file
        drop(writer);
        self.open_log_file()?;
        
        // Delete old rotated logs beyond retention
        self.cleanup_old_logs()?;
        
        Ok(())
    }
    
    /// Clean up old rotated logs
    fn cleanup_old_logs(&self) -> Result<()> {
        let dir = self.config.path.parent().unwrap_or(Path::new("."));
        let pattern = Regex::new(r"audit_(\d{8}_\d{6})\.log")?;
        let cutoff = Utc::now() - chrono::Duration::days(self.config.retention_days as i64);
        
        for entry in std::fs::read_dir(dir)? {
            let entry = entry?;
            let path = entry.path();
            if let Some(name) = path.file_name().and_then(|n| n.to_str()) {
                if let Some(caps) = pattern.captures(name) {
                    if let Ok(date) = chrono::NaiveDateTime::parse_from_str(&caps[1], "%Y%m%d_%H%M%S") {
                        let log_date = DateTime::<Utc>::from_naive_utc_and_offset(date, Utc);
                        if log_date < cutoff {
                            std::fs::remove_file(&path)?;
                            info!("Deleted old audit log: {}", path.display());
                        }
                    }
                }
            }
        }
        
        Ok(())
    }
    
    /// Verify hash chain integrity
    pub fn verify_chain(&self) -> Result<()> {
        info!("Verifying audit log chain");
        
        let file = File::open(&self.config.path)?;
        let reader = BufReader::new(file);
        let mut prev_hash: Option<String> = None;
        let mut count = 0;
        let mut errors = 0;
        
        for line in std::io::BufRead::lines(reader) {
            let line = line?;
            if line.trim().is_empty() {
                continue;
            }
            
            let entry: AuditEntry = match serde_json::from_str(&line) {
                Ok(e) => e,
                Err(e) => {
                    error!("Failed to parse audit entry: {}", e);
                    errors += 1;
                    continue;
                }
            };
            
            // Verify chain
            if entry.prev_hash != prev_hash {
                error!("Hash chain broken at entry {}: expected {:?}, got {:?}", entry.id, prev_hash, entry.prev_hash);
                errors += 1;
            }
            
            // Verify hash
            let hash_data = serde_json::json!({
                "id": entry.id,
                "timestamp": entry.timestamp,
                "event_type": entry.event_type,
                "capability": entry.capability,
                "app_name": entry.app_name,
                "skill_id": entry.skill_id,
                "user_id": entry.user_id,
                "action": entry.action,
                "params": entry.params,
                "result": entry.result,
                "permission_decision": entry.permission_decision,
                "request_id": entry.request_id,
                "parent_id": entry.parent_id,
                "prev_hash": entry.prev_hash,
            });
            
            let computed_hash = blake3::hash(serde_json::to_vec(&hash_data)?.as_slice());
            if entry.hash != computed_hash.to_hex().to_string() {
                error!("Hash mismatch for entry {}: expected {}, got {}", entry.id, computed_hash.to_hex(), entry.hash);
                errors += 1;
            }
            
            // Verify signature
            if let (Some(sig_str), Some(vk)) = (&entry.signature, self.verifying_key.read().as_ref()) {
                if let Ok(sig_bytes) = hex::decode(sig_str) {
                    if sig_bytes.len() == 64 {
                        let signature = Signature::from_bytes(&sig_bytes.try_into().unwrap());
                        let hash_data_bytes = serde_json::to_vec(&hash_data)?;
                        if vk.verify(&hash_data_bytes, &signature).is_err() {
                            error!("Signature verification failed for entry {}", entry.id);
                            errors += 1;
                        }
                    }
                }
            }
            
            prev_hash = Some(entry.hash);
            count += 1;
        }
        
        if errors > 0 {
            error!("Audit log verification failed: {} errors in {} entries", errors, count);
            bail!("Audit log integrity check failed: {} errors", errors);
        } else {
            info!("Audit log verification passed: {} entries verified", count);
        }
        
        Ok(())
    }
    
    /// Query audit log
    pub fn query(&self, filter: AuditFilter) -> Result<Vec<AuditEntry>> {
        let file = File::open(&self.config.path)?;
        let reader = BufReader::new(file);
        let mut results = Vec::new();
        
        for line in std::io::BufRead::lines(reader) {
            let line = line?;
            if line.trim().is_empty() {
                continue;
            }
            
            let entry: AuditEntry = match serde_json::from_str(&line) {
                Ok(e) => e,
                Err(_) => continue,
            };
            
            if filter.matches(&entry) {
                results.push(entry);
                if let Some(limit) = filter.limit {
                    if results.len() >= limit {
                        break;
                    }
                }
            }
        }
        
        // Reverse to get most recent first
        results.reverse();
        
        Ok(results)
    }
    
    /// Get audit statistics
    pub fn stats(&self) -> Result<AuditStats> {
        let file = File::open(&self.config.path)?;
        let reader = BufReader::new(file);
        let mut stats = AuditStats::default();
        
        for line in std::io::BufRead::lines(reader) {
            let line = line?;
            if line.trim().is_empty() {
                continue;
            }
            
            stats.total_entries += 1;
            
            if let Ok(entry) = serde_json::from_str::<AuditEntry>(&line) {
                *stats.events_by_type.entry(entry.event_type).or_insert(0) += 1;
                
                match entry.result {
                    AuditResult::Success { .. } => stats.success_count += 1,
                    AuditResult::Failure { .. } => stats.failure_count += 1,
                    AuditResult::Blocked { .. } => stats.blocked_count += 1,
                    AuditResult::Pending => stats.pending_count += 1,
                }
                
                if entry.capability.is_some() {
                    stats.capability_events += 1;
                }
            }
        }
        
        stats.file_size_bytes = *self.current_size.read();
        stats.entry_count = *self.entry_count.read();
        
        Ok(stats)
    }
    
    /// Export audit log to file
    pub fn export(&self, path: &Path, format: ExportFormat, filter: AuditFilter) -> Result<()> {
        let entries = self.query(filter)?;
        
        let mut file = File::create(path)?;
        
        match format {
            ExportFormat::JsonLines => {
                for entry in entries {
                    let line = serde_json::to_string(&entry)?;
                    file.write_all(line.as_bytes())?;
                    file.write_all(b"\n")?;
                }
            }
            ExportFormat::Json => {
                file.write_all(b"[\n")?;
                for (i, entry) in entries.iter().enumerate() {
                    let line = serde_json::to_string(entry)?;
                    file.write_all(b"  ")?;
                    file.write_all(line.as_bytes())?;
                    if i < entries.len() - 1 {
                        file.write_all(b",")?;
                    }
                    file.write_all(b"\n")?;
                }
                file.write_all(b"]\n")?;
            }
            ExportFormat::Csv => {
                // Write header
                file.write_all(b"id,timestamp,event_type,capability,app_name,action,result\n")?;
                for entry in entries {
                    let result_str = match &entry.result {
                        AuditResult::Success { .. } => "success",
                        AuditResult::Failure { error } => error,
                        AuditResult::Blocked { reason } => reason,
                        AuditResult::Pending => "pending",
                    };
                    
                    let line = format!(
                        "{},{},{},{},{},{},{}\n",
                        entry.id,
                        entry.timestamp.to_rfc3339(),
                        serde_json::to_string(&entry.event_type)?.trim_matches('"'),
                        entry.capability.unwrap_or_default(),
                        entry.app_name.unwrap_or_default(),
                        entry.action.replace(',', ";"),
                        result_str
                    );
                    file.write_all(line.as_bytes())?;
                }
            }
        }
        
        info!("Exported {} audit entries to {}", entries.len(), path.display());
        Ok(())
    }
    
    /// Get verification key for external verification
    pub fn verifying_key(&self) -> Option<VerifyingKey> {
        self.verifying_key.read().clone()
    }
    
    /// Flush pending writes
    pub fn flush(&self) -> Result<()> {
        if let Some(w) = self.writer.write().as_mut() {
            w.flush()?;
        }
        Ok(())
    }
    
    /// Close audit log
    pub fn close(&self) -> Result<()> {
        self.flush()?;
        let mut writer = self.writer.write();
        *writer = None;
        Ok(())
    }
}

/// Audit log filter
#[derive(Debug, Clone, Default)]
pub struct AuditFilter {
    pub event_types: Option<Vec<AuditEventType>>,
    pub capabilities: Option<Vec<String>>,
    pub apps: Option<Vec<String>>,
    pub skills: Option<Vec<String>>,
    pub users: Option<Vec<String>>,
    pub start_time: Option<DateTime<Utc>>,
    pub end_time: Option<DateTime<Utc>>,
    pub result_filter: Option<AuditResultFilter>,
    pub limit: Option<usize>,
}

impl AuditFilter {
    pub fn matches(&self, entry: &AuditEntry) -> bool {
        if let Some(types) = &self.event_types {
            if !types.contains(&entry.event_type) {
                return false;
            }
        }
        
        if let Some(caps) = &self.capabilities {
            if let Some(ref cap) = entry.capability {
                if !caps.contains(cap) {
                    return false;
                }
            } else {
                return false;
            }
        }
        
        if let Some(apps) = &self.apps {
            if let Some(ref app) = entry.app_name {
                if !apps.contains(app) {
                    return false;
                }
            } else {
                return false;
            }
        }
        
        if let Some(skills) = &self.skills {
            if let Some(ref skill) = entry.skill_id {
                if !skills.contains(skill) {
                    return false;
                }
            } else {
                return false;
            }
        }
        
        if let Some(users) = &self.users {
            if let Some(ref user) = entry.user_id {
                if !users.contains(user) {
                    return false;
                }
            } else {
                return false;
            }
        }
        
        if let Some(start) = self.start_time {
            if entry.timestamp < start {
                return false;
            }
        }
        
        if let Some(end) = self.end_time {
            if entry.timestamp > end {
                return false;
            }
        }
        
        if let Some(ref filter) = self.result_filter {
            if !filter.matches(&entry.result) {
                return false;
            }
        }
        
        true
    }
}

/// Result filter
#[derive(Debug, Clone)]
pub enum AuditResultFilter {
    Success,
    Failure,
    Blocked,
    Pending,
}

impl AuditResultFilter {
    pub fn matches(&self, result: &AuditResult) -> bool {
        match (self, result) {
            (AuditResultFilter::Success, AuditResult::Success { .. }) => true,
            (AuditResultFilter::Failure, AuditResult::Failure { .. }) => true,
            (AuditResultFilter::Blocked, AuditResult::Blocked { .. }) => true,
            (AuditResultFilter::Pending, AuditResult::Pending) => true,
            _ => false,
        }
    }
}

/// Export format
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum ExportFormat {
    JsonLines,
    Json,
    Csv,
}

/// Audit statistics
#[derive(Debug, Default, Serialize, Deserialize)]
pub struct AuditStats {
    pub total_entries: u64,
    pub success_count: u64,
    pub failure_count: u64,
    pub blocked_count: u64,
    pub pending_count: u64,
    pub capability_events: u64,
    pub events_by_type: HashMap<AuditEventType, u64>,
    pub file_size_bytes: u64,
    pub entry_count: u64,
}

/// Builder for audit entries
pub struct AuditEntryBuilder {
    entry: AuditEntry,
}

impl AuditEntryBuilder {
    pub fn new(event_type: AuditEventType, action: String) -> Self {
        Self {
            entry: AuditEntry {
                id: Ulid::new(),
                timestamp: Utc::now(),
                event_type,
                capability: None,
                app_name: None,
                skill_id: None,
                user_id: None,
                action,
                params: serde_json::Value::Null,
                result: AuditResult::Pending,
                permission_decision: None,
                request_id: None,
                parent_id: None,
                prev_hash: None,
                hash: String::new(),
                signature: None,
            },
        }
    }
    
    pub fn capability(mut self, cap: impl Into<String>) -> Self {
        self.entry.capability = Some(cap.into());
        self
    }
    
    pub fn app(mut self, app: impl Into<String>) -> Self {
        self.entry.app_name = Some(app.into());
        self
    }
    
    pub fn skill(mut self, skill: impl Into<String>) -> Self {
        self.entry.skill_id = Some(skill.into());
        self
    }
    
    pub fn user(mut self, user: impl Into<String>) -> Self {
        self.entry.user_id = Some(user.into());
        self
    }
    
    pub fn params(mut self, params: serde_json::Value) -> Self {
        self.entry.params = params;
        self
    }
    
    pub fn result(mut self, result: AuditResult) -> Self {
        self.entry.result = result;
        self
    }
    
    pub fn permission_decision(mut self, decision: PermissionDecision) -> Self {
        self.entry.permission_decision = Some(decision);
        self
    }
    
    pub fn request_id(mut self, id: Ulid) -> Self {
        self.entry.request_id = Some(id);
        self
    }
    
    pub fn parent_id(mut self, id: Ulid) -> Self {
        self.entry.parent_id = Some(id);
        self
    }
    
    pub fn build(self) -> AuditEntry {
        self.entry
    }
}

/// Convenience functions for common audit events
pub mod events {
    use super::*;
    
    pub fn permission_check(capability: &str, app: Option<&str>, decision: PermissionDecision) -> AuditEntry {
        AuditEntryBuilder::new(AuditEventType::PermissionCheck, format!("Permission check for {}", capability))
            .capability(capability)
            .app(app.unwrap_or("system"))
            .result(AuditResult::Success { details: None })
            .permission_decision(decision)
            .build()
    }
    
    pub fn tool_call(tool: &str, params: serde_json::Value, result: AuditResult) -> AuditEntry {
        AuditEntryBuilder::new(AuditEventType::ToolCall, format!("Tool call: {}", tool))
            .params(params)
            .result(result)
            .build()
    }
    
    pub fn ai_request(provider: &str, model: &str, prompt_tokens: u32) -> AuditEntry {
        AuditEntryBuilder::new(AuditEventType::AiRequest, format!("AI request to {}:{}", provider, model))
            .params(serde_json::json!({ "provider": provider, "model": model, "prompt_tokens": prompt_tokens }))
            .result(AuditResult::Success { details: None })
            .build()
    }
    
    pub fn autopilot_step(step: u32, action: &str, result: AuditResult) -> AuditEntry {
        AuditEntryBuilder::new(AuditEventType::AutopilotStep, format!("Autopilot step {}: {}", step, action))
            .params(serde_json::json!({ "step": step, "action": action }))
            .result(result)
            .build()
    }
    
    pub fn captcha_detected(app: &str, confidence: f32) -> AuditEntry {
        AuditEntryBuilder::new(AuditEventType::CaptchaDetected, "CAPTCHA detected")
            .app(app)
            .params(serde_json::json!({ "confidence": confidence }))
            .result(AuditResult::Blocked { reason: "CAPTCHA requires manual resolution".to_string() })
            .build()
    }
    
    pub fn config_change(setting: &str, old_value: serde_json::Value, new_value: serde_json::Value) -> AuditEntry {
        AuditEntryBuilder::new(AuditEventType::ConfigChange, format!("Config changed: {}", setting))
            .params(serde_json::json!({ "setting": setting, "old": old_value, "new": new_value }))
            .result(AuditResult::Success { details: None })
            .build()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tempfile::TempDir;
    
    #[test]
    fn test_audit_log() {
        let temp_dir = TempDir::new().unwrap();
        let config = AuditConfig {
            path: temp_dir.path().join("audit.log"),
            sign_entries: false,
            ..Default::default()
        };
        
        let log = AuditLog::new(config).unwrap();
        
        let entry = events::permission_check("fs.read", Some("test.exe"), PermissionDecision::Allowed { reason: None });
        log.write(entry).unwrap();
        
        let entry = events::tool_call("read_file", serde_json::json!({ "path": "/test.txt" }), AuditResult::Success { details: Some("OK".to_string()) });
        log.write(entry).unwrap();
        
        let stats = log.stats().unwrap();
        assert_eq!(stats.total_entries, 2);
        assert_eq!(stats.success_count, 2);
    }
    
    #[test]
    fn test_audit_filter() {
        let temp_dir = TempDir::new().unwrap();
        let config = AuditConfig {
            path: temp_dir.path().join("audit.log"),
            sign_entries: false,
            ..Default::default()
        };
        
        let log = AuditLog::new(config).unwrap();
        
        log.write(events::permission_check("fs.read", Some("app1.exe"), PermissionDecision::Allowed { reason: None })).unwrap();
        log.write(events::permission_check("fs.write", Some("app2.exe"), PermissionDecision::Denied { reason: "Policy".to_string() })).unwrap();
        log.write(events::tool_call("test", serde_json::json!({}), AuditResult::Success { details: None })).unwrap();
        
        let filter = AuditFilter {
            event_types: Some(vec![AuditEventType::PermissionCheck]),
            apps: Some(vec!["app1.exe".to_string()]),
            ..Default::default()
        };
        
        let results = log.query(filter).unwrap();
        assert_eq!(results.len(), 1);
        assert_eq!(results[0].app_name, Some("app1.exe".to_string()));
    }
}