// PC Pilot Python Sidecar Integration
// Manages the Python sidecar process and JSON-RPC communication

use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use anyhow::{Result, Context, bail};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use tokio::sync::mpsc;
use tokio::time::timeout;
use tracing::{info, warn, error, debug};
use uuid::Uuid;

/// JSON-RPC request/response structures
#[derive(Debug, Serialize, Deserialize)]
pub struct JsonRpcRequest {
    pub jsonrpc: String,
    pub method: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub params: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub id: Option<Value>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct JsonRpcResponse {
    pub jsonrpc: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub result: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<JsonRpcError>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub id: Option<Value>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct JsonRpcError {
    pub code: i32,
    pub message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub data: Option<Value>,
}

/// Sidecar process manager
pub struct PythonSidecar {
    process: Option<Child>,
    stdin: Option<Arc<Mutex<ChildStdin>>>,
    request_id: Arc<Mutex<u64>>,
    pending: Arc<Mutex<std::collections::HashMap<u64, tokio::sync::oneshot::Sender<Result<Value>>>>>,
    reader_handle: Option<tokio::task::JoinHandle<()>>,
    config: SidecarConfig,
}

#[derive(Debug, Clone)]
pub struct SidecarConfig {
    pub python_path: String,
    pub sidecar_path: String,
    pub args: Vec<String>,
    pub env: std::collections::HashMap<String, String>,
    pub startup_timeout: Duration,
    pub request_timeout: Duration,
}

impl Default for SidecarConfig {
    fn default() -> Self {
        Self {
            python_path: "python".to_string(),
            sidecar_path: "".to_string(),
            args: vec!["--stdio".to_string()],
            env: std::collections::HashMap::new(),
            startup_timeout: Duration::from_secs(30),
            request_timeout: Duration::from_secs(60),
        }
    }
}

impl PythonSidecar {
    /// Create a new sidecar manager
    pub fn new(config: SidecarConfig) -> Self {
        Self {
            process: None,
            stdin: None,
            request_id: Arc::new(Mutex::new(0)),
            pending: Arc::new(Mutex::new(std::collections::HashMap::new())),
            reader_handle: None,
            config,
        }
    }
    
    /// Start the Python sidecar process
    pub async fn start(&mut self) -> Result<()> {
        info!("Starting Python sidecar...");
        
        let mut cmd = Command::new(&self.config.python_path);
        cmd.arg(&self.config.sidecar_path);
        cmd.args(&self.config.args);
        cmd.stdin(Stdio::piped());
        cmd.stdout(Stdio::piped());
        cmd.stderr(Stdio::piped());
        
        // Set environment variables
        for (key, value) in &self.config.env {
            cmd.env(key, value);
        }
        
        // On Windows, use CREATE_NO_WINDOW to hide console
        #[cfg(target_os = "windows")]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }
        
        let mut child = cmd.spawn()
            .context("Failed to spawn Python sidecar process")?;
        
        let stdin = child.stdin.take().context("Failed to get stdin")?;
        let stdout = child.stdout.take().context("Failed to get stdout")?;
        let stderr = child.stderr.take().context("Failed to get stderr")?;
        
        self.stdin = Some(Arc::new(Mutex::new(stdin)));
        self.process = Some(child);
        
        // Start stderr reader (for logging)
        let stderr_reader = tokio::task::spawn_blocking(move || {
            let reader = BufReader::new(stderr);
            for line in reader.lines() {
                if let Ok(line) = line {
                    // Forward Python logs to Rust tracing
                    if line.contains("ERROR") || line.contains("error") {
                        error!("[Python] {}", line);
                    } else if line.contains("WARNING") || line.contains("warn") {
                        warn!("[Python] {}", line);
                    } else {
                        info!("[Python] {}", line);
                    }
                }
            }
        });
        
        // Start stdout reader for JSON-RPC responses
        let pending = self.pending.clone();
        let reader_handle = tokio::task::spawn_blocking(move || {
            let reader = BufReader::new(stdout);
            for line in reader.lines() {
                if let Ok(line) = line {
                    if line.trim().is_empty() {
                        continue;
                    }
                    
                    debug!("Received from Python: {}", line);
                    
                    // Parse JSON-RPC response
                    if let Ok(response) = serde_json::from_str::<JsonRpcResponse>(&line) {
                        if let Some(id) = response.id {
                            if let Some(id_num) = id.as_u64() {
                                let mut pending = pending.lock().unwrap();
                                if let Some(sender) = pending.remove(&id_num) {
                                    let result = if let Some(error) = response.error {
                                        Err(anyhow::anyhow!("RPC Error {}: {}", error.code, error.message))
                                    } else {
                                        Ok(response.result.unwrap_or(Value::Null))
                                    };
                                    let _ = sender.send(result);
                                }
                            }
                        }
                    }
                }
            }
        });
        
        self.reader_handle = Some(reader_handle);
        
        // Wait for startup with ping
        let start = std::time::Instant::now();
        while start.elapsed() < self.config.startup_timeout {
            match self.call("ping", json!({})).await {
                Ok(_) => {
                    info!("Python sidecar started successfully");
                    return Ok(());
                }
                Err(e) => {
                    debug!("Waiting for sidecar: {}", e);
                    tokio::time::sleep(Duration::from_millis(500)).await;
                }
            }
        }
        
        bail!("Sidecar startup timeout");
    }
    
    /// Stop the sidecar process
    pub async fn stop(&mut self) {
        info!("Stopping Python sidecar...");
        
        // Cancel pending requests
        let mut pending = self.pending.lock().unwrap();
        for (_, sender) in pending.drain() {
            let _ = sender.send(Err(anyhow::anyhow!("Sidecar stopped")));
        }
        drop(pending);
        
        // Send shutdown signal if needed
        if let Some(stdin) = &self.stdin {
            let shutdown_request = JsonRpcRequest {
                jsonrpc: "2.0".to_string(),
                method: "shutdown".to_string(),
                params: None,
                id: Some(json!(0)),
            };
            if let Ok(data) = serde_json::to_string(&shutdown_request) {
                let mut stdin = stdin.lock().unwrap();
                let _ = stdin.write_all(format!("{}\n", data).as_bytes());
                let _ = stdin.flush();
            }
        }
        
        // Wait for process to exit
        if let Some(mut process) = self.process.take() {
            // Give it a moment to shutdown gracefully
            tokio::time::sleep(Duration::from_millis(500)).await;
            
            // Force kill if needed
            let _ = process.kill();
            let _ = process.wait();
        }
        
        // Abort reader
        if let Some(handle) = self.reader_handle.take() {
            handle.abort();
        }
        
        info!("Python sidecar stopped");
    }
    
    /// Call a JSON-RPC method
    pub async fn call(&self, method: &str, params: Value) -> Result<Value> {
        let id = {
            let mut counter = self.request_id.lock().unwrap();
            *counter += 1;
            *counter
        };
        
        let request = JsonRpcRequest {
            jsonrpc: "2.0".to_string(),
            method: method.to_string(),
            params: Some(params),
            id: Some(json!(id)),
        };
        
        let data = serde_json::to_string(&request)?;
        
        // Send request
        if let Some(stdin) = &self.stdin {
            let mut stdin = stdin.lock().unwrap();
            stdin.write_all(format!("{}\n", data).as_bytes())?;
            stdin.flush()?;
        } else {
            bail!("Sidecar not started");
        }
        
        // Wait for response
        let (tx, rx) = tokio::sync::oneshot::channel();
        {
            let mut pending = self.pending.lock().unwrap();
            pending.insert(id, tx);
        }
        
        match timeout(self.config.request_timeout, rx).await {
            Ok(Ok(result)) => result,
            Ok(Err(e)) => Err(e),
            Err(_) => {
                // Timeout - remove pending
                let mut pending = self.pending.lock().unwrap();
                pending.remove(&id);
                bail!("Request timeout: {}", method)
            }
        }
    }
    
    /// Call a method with no parameters
    pub async fn call_simple(&self, method: &str) -> Result<Value> {
        self.call(method, json!({})).await
    }
    
    /// Check if sidecar is running
    pub fn is_running(&self) -> bool {
        self.process.is_some()
    }
    
    /// Get process ID
    pub fn process_id(&self) -> Option<u32> {
        self.process.as_ref().map(|p| p.id())
    }
}

/// High-level sidecar API methods
impl PythonSidecar {
    // System
    pub async fn get_system_info(&self) -> Result<Value> {
        self.call("get_system_info", json!({})).await
    }
    
    // Screen capture
    pub async fn capture_screen(&self, region: Option<Value>, monitor: Option<i32>) -> Result<Value> {
        self.call("capture_screen", json!({
            "region": region,
            "monitor": monitor.unwrap_or(0),
            "format": "png",
            "quality": 85
        })).await
    }
    
    pub async fn capture_window(&self, hwnd: i32) -> Result<Value> {
        self.call("capture_window", json!({ "hwnd": hwnd })).await
    }
    
    pub async fn list_monitors(&self) -> Result<Value> {
        self.call("list_monitors", json!({})).await
    }
    
    // Input automation
    pub async fn mouse_move(&self, x: i32, y: i32, duration: Option<f64>) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "mouse_move",
            "params": { "x": x, "y": y, "duration": duration.unwrap_or(0.1) }
        })).await
    }
    
    pub async fn mouse_click(&self, x: Option<i32>, y: Option<i32>, button: Option<String>, clicks: Option<i32>) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "mouse_click",
            "params": {
                "x": x,
                "y": y,
                "button": button.unwrap_or("left".to_string()),
                "clicks": clicks.unwrap_or(1)
            }
        })).await
    }
    
    pub async fn keyboard_type(&self, text: String, interval: Option<f64>) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "keyboard_type",
            "params": { "text": text, "interval": interval.unwrap_or(0.01) }
        })).await
    }
    
    pub async fn keyboard_press(&self, key: String, presses: Option<i32>, interval: Option<f64>) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "keyboard_press",
            "params": { "key": key, "presses": presses.unwrap_or(1), "interval": interval.unwrap_or(0.0) }
        })).await
    }
    
    pub async fn keyboard_hotkey(&self, keys: Vec<String>) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "keyboard_hotkey",
            "params": { "keys": keys }
        })).await
    }
    
    // Window management
    pub async fn list_windows(&self, visible_only: bool) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "list_windows",
            "params": { "filter_visible": visible_only }
        })).await
    }
    
    pub async fn focus_window(&self, hwnd: i32) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "focus_window",
            "params": { "hwnd": hwnd }
        })).await
    }
    
    pub async fn move_window(&self, hwnd: i32, x: i32, y: i32, width: Option<i32>, height: Option<i32>) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "move_window",
            "params": { "hwnd": hwnd, "x": x, "y": y, "width": width, "height": height }
        })).await
    }
    
    // Process management
    pub async fn list_processes(&self) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "list_processes",
            "params": {}
        })).await
    }
    
    pub async fn execute_command(&self, command: String, cwd: Option<String>) -> Result<Value> {
        self.call("execute_action", json!({
            "action": "execute_command",
            "params": { "command": command, "cwd": cwd }
        })).await
    }
    
    // Vision
    pub async fn analyze_vision(&self, image_base64: String, task: String, model: Option<String>) -> Result<Value> {
        self.call("analyze_vision", json!({
            "image_base64": image_base64,
            "task": task,
            "model": model
        })).await
    }
    
    pub async fn detect_captcha(&self, image_base64: String) -> Result<Value> {
        self.call("detect_captcha", json!({
            "image_base64": image_base64
        })).await
    }
    
    pub async fn extract_text(&self, image_base64: String, lang: Option<String>) -> Result<Value> {
        self.call("extract_text", json!({
            "image_base64": image_base64,
            "lang": lang.unwrap_or("eng".to_string())
        })).await
    }
    
    pub async fn detect_ui_elements(&self, image_base64: String) -> Result<Value> {
        self.call("detect_ui_elements", json!({
            "image_base64": image_base64
        })).await
    }
    
    // AI Providers
    pub async fn provider_chat(&self, provider: String, model: String, messages: Vec<Value>, temperature: Option<f32>, max_tokens: Option<i32>) -> Result<Value> {
        self.call("provider_chat", json!({
            "provider": provider,
            "model": model,
            "messages": messages,
            "temperature": temperature.unwrap_or(0.7),
            "max_tokens": max_tokens.unwrap_or(4096),
            "stream": false
        })).await
    }
    
    pub async fn list_providers(&self) -> Result<Value> {
        self.call("list_providers", json!({})).await
    }
    
    pub async fn list_models(&self, provider: String) -> Result<Value> {
        self.call("list_models", json!({ "provider": provider })).await
    }
    
    // Skills
    pub async fn execute_skill(&self, skill: String, action: String, params: Value) -> Result<Value> {
        self.call("execute_skill", json!({
            "skill": skill,
            "action": action,
            "params": params
        })).await
    }
    
    pub async fn list_skills(&self) -> Result<Value> {
        self.call("list_skills", json!({})).await
    }
    
    // Autopilot
    pub async fn start_autopilot(&self, task: String) -> Result<Value> {
        self.call("start_autopilot", json!({
            "task": task
        })).await
    }
    
    pub async fn stop_autopilot(&self) -> Result<Value> {
        self.call("stop_autopilot", json!({})).await
    }
    
    pub async fn get_autopilot_status(&self) -> Result<Value> {
        self.call("get_autopilot_status", json!({})).await
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    
    #[tokio::test]
    async fn test_sidecar_lifecycle() {
        // This would require a real Python environment
        // Skipping in unit tests
    }
}