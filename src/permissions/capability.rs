//! PC Pilot Capabilities
//! 
//! Defines all atomic capabilities that can be granted or denied.

use std::collections::HashSet;
use serde::{Deserialize, Serialize};
use schemars::JsonSchema;
use strum::{EnumIter, IntoStaticStr};

/// Unique identifier for a capability
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize, JsonSchema)]
#[serde(transparent)]
pub struct CapabilityId(pub String);

impl CapabilityId {
    pub fn new(s: impl Into<String>) -> Self {
        Self(s.into())
    }
    
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl std::fmt::Display for CapabilityId {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.0)
    }
}

/// All available capabilities in the system
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, JsonSchema, EnumIter, IntoStaticStr)]
#[serde(rename_all = "kebab-case")]
#[strum(serialize_all = "kebab-case")]
pub enum Capability {
    // Screen & Input
    ScreenCapture,
    ScreenRecord,
    KeyboardInput,
    MouseInput,
    TouchInput,
    
    // File System
    FsRead,
    FsWrite,
    FsDelete,
    FsExecute,
    FsList,
    
    // Process & Shell
    ProcessSpawn,
    ProcessKill,
    ProcessList,
    ShellExec,
    
    // Network
    NetHttp,
    NetWebsocket,
    NetTcp,
    NetUdp,
    NetDns,
    
    // System
    ClipboardRead,
    ClipboardWrite,
    Notifications,
    SystemPower,
    SystemAudio,
    
    // Window Management
    WindowList,
    WindowControl,
    
    // Browser Automation
    BrowserNavigate,
    BrowserClick,
    BrowserType,
    BrowserExtract,
    BrowserScreenshot,
    BrowserCookies,
    BrowserStorage,
    
    // AI & ML
    AiChat,
    AiVision,
    AiEmbeddings,
    AiTools,
    AiLocalModels,
    
    // Skills (high-level capabilities)
    SkillsBrowser,
    SkillsFiles,
    SkillsTerminal,
    SkillsCode,
    SkillsOs,
    SkillsMedia,
}

impl Capability {
    /// Get the capability ID string
    pub fn id(&self) -> CapabilityId {
        CapabilityId(self.into())
    }
    
    /// Get human-readable name
    pub fn name(&self) -> &'static str {
        match self {
            Capability::ScreenCapture => "Screen Capture",
            Capability::ScreenRecord => "Screen Recording",
            Capability::KeyboardInput => "Keyboard Input",
            Capability::MouseInput => "Mouse Input",
            Capability::TouchInput => "Touch Input",
            Capability::FsRead => "File Read",
            Capability::FsWrite => "File Write",
            Capability::FsDelete => "File Delete",
            Capability::FsExecute => "File Execute",
            Capability::FsList => "File List",
            Capability::ProcessSpawn => "Process Spawn",
            Capability::ProcessKill => "Process Kill",
            Capability::ProcessList => "Process List",
            Capability::ShellExec => "Shell Execute",
            Capability::NetHttp => "Network HTTP",
            Capability::NetWebsocket => "Network WebSocket",
            Capability::NetTcp => "Network TCP",
            Capability::NetUdp => "Network UDP",
            Capability::NetDns => "Network DNS",
            Capability::ClipboardRead => "Clipboard Read",
            Capability::ClipboardWrite => "Clipboard Write",
            Capability::Notifications => "Notifications",
            Capability::SystemPower => "System Power",
            Capability::SystemAudio => "System Audio",
            Capability::WindowList => "Window List",
            Capability::WindowControl => "Window Control",
            Capability::BrowserNavigate => "Browser Navigate",
            Capability::BrowserClick => "Browser Click",
            Capability::BrowserType => "Browser Type",
            Capability::BrowserExtract => "Browser Extract",
            Capability::BrowserScreenshot => "Browser Screenshot",
            Capability::BrowserCookies => "Browser Cookies",
            Capability::BrowserStorage => "Browser Storage",
            Capability::AiChat => "AI Chat",
            Capability::AiVision => "AI Vision",
            Capability::AiEmbeddings => "AI Embeddings",
            Capability::AiTools => "AI Tools",
            Capability::AiLocalModels => "AI Local Models",
            Capability::SkillsBrowser => "Browser Skills",
            Capability::SkillsFiles => "File Skills",
            Capability::SkillsTerminal => "Terminal Skills",
            Capability::SkillsCode => "Code Skills",
            Capability::SkillsOs => "OS Skills",
            Capability::SkillsMedia => "Media Skills",
        }
    }
    
    /// Get description
    pub fn description(&self) -> &'static str {
        match self {
            Capability::ScreenCapture => "Capture screenshots of the screen or specific windows",
            Capability::ScreenRecord => "Record screen video",
            Capability::KeyboardInput => "Simulate keyboard input",
            Capability::MouseInput => "Simulate mouse input (move, click, scroll)",
            Capability::TouchInput => "Simulate touch input",
            Capability::FsRead => "Read files from the filesystem",
            Capability::FsWrite => "Write files to the filesystem",
            Capability::FsDelete => "Delete files from the filesystem",
            Capability::FsExecute => "Execute files on the filesystem",
            Capability::FsList => "List directory contents",
            Capability::ProcessSpawn => "Spawn new processes",
            Capability::ProcessKill => "Terminate running processes",
            Capability::ProcessList => "List running processes",
            Capability::ShellExec => "Execute shell commands",
            Capability::NetHttp => "Make HTTP/HTTPS requests",
            Capability::NetWebsocket => "Establish WebSocket connections",
            Capability::NetTcp => "Make raw TCP connections",
            Capability::NetUdp => "Send UDP packets",
            Capability::NetDns => "Resolve DNS names",
            Capability::ClipboardRead => "Read from system clipboard",
            Capability::ClipboardWrite => "Write to system clipboard",
            Capability::Notifications => "Show desktop notifications",
            Capability::SystemPower => "Control system power (shutdown, sleep, etc.)",
            Capability::SystemAudio => "Access system audio (record/playback)",
            Capability::WindowList => "List open windows",
            Capability::WindowControl => "Control windows (focus, move, resize, close)",
            Capability::BrowserNavigate => "Navigate browser to URLs",
            Capability::BrowserClick => "Click elements in browser",
            Capability::BrowserType => "Type text in browser",
            Capability::BrowserExtract => "Extract data from browser",
            Capability::BrowserScreenshot => "Take browser screenshots",
            Capability::BrowserCookies => "Access browser cookies",
            Capability::BrowserStorage => "Access browser localStorage/sessionStorage",
            Capability::AiChat => "Use AI chat completion",
            Capability::AiVision => "Use AI vision (image analysis)",
            Capability::AiEmbeddings => "Generate AI embeddings",
            Capability::AiTools => "Call AI tools/functions",
            Capability::AiLocalModels => "Use local AI models",
            Capability::SkillsBrowser => "High-level browser automation skills",
            Capability::SkillsFiles => "High-level file operation skills",
            Capability::SkillsTerminal => "High-level terminal/command skills",
            Capability::SkillsCode => "High-level code editing skills",
            Capability::SkillsOs => "High-level OS interaction skills",
            Capability::SkillsMedia => "High-level media handling skills",
        }
    }
    
    /// Get category
    pub fn category(&self) -> CapabilityCategory {
        match self {
            Capability::ScreenCapture | Capability::ScreenRecord => CapabilityCategory::Screen,
            Capability::KeyboardInput | Capability::MouseInput | Capability::TouchInput => CapabilityCategory::Input,
            Capability::FsRead | Capability::FsWrite | Capability::FsDelete | Capability::FsExecute | Capability::FsList => CapabilityCategory::Filesystem,
            Capability::ProcessSpawn | Capability::ProcessKill | Capability::ProcessList | Capability::ShellExec => CapabilityCategory::Process,
            Capability::NetHttp | Capability::NetWebsocket | Capability::NetTcp | Capability::NetUdp | Capability::NetDns => CapabilityCategory::Network,
            Capability::ClipboardRead | Capability::ClipboardWrite | Capability::Notifications | Capability::SystemPower | Capability::SystemAudio => CapabilityCategory::System,
            Capability::WindowList | Capability::WindowControl => CapabilityCategory::Window,
            Capability::BrowserNavigate | Capability::BrowserClick | Capability::BrowserType | Capability::BrowserExtract | Capability::BrowserScreenshot | Capability::BrowserCookies | Capability::BrowserStorage => CapabilityCategory::Browser,
            Capability::AiChat | Capability::AiVision | Capability::AiEmbeddings | Capability::AiTools | Capability::AiLocalModels => CapabilityCategory::AI,
            Capability::SkillsBrowser | Capability::SkillsFiles | Capability::SkillsTerminal | Capability::SkillsCode | Capability::SkillsOs | Capability::SkillsMedia => CapabilityCategory::Skills,
        }
    }
    
    /// Check if this is a destructive capability
    pub fn is_destructive(&self) -> bool {
        matches!(
            self,
            Capability::FsDelete
            | Capability::FsExecute
            | Capability::ProcessKill
            | Capability::ShellExec
            | Capability::SystemPower
            | Capability::BrowserCookies
            | Capability::BrowserStorage
        )
    }
    
    /// Check if this capability requires explicit user confirmation by default
    pub fn requires_confirmation(&self) -> bool {
        self.is_destructive() || matches!(
            self,
            Capability::ProcessSpawn
            | Capability::NetHttp
            | Capability::NetWebsocket
            | Capability::NetTcp
            | Capability::NetUdp
            | Capability::WindowControl
            | Capability::BrowserNavigate
        )
    }
}

/// Capability categories for UI grouping
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "kebab-case")]
pub enum CapabilityCategory {
    Screen,
    Input,
    Filesystem,
    Process,
    Network,
    System,
    Window,
    Browser,
    AI,
    Skills,
}

impl CapabilityCategory {
    pub fn name(&self) -> &'static str {
        match self {
            CapabilityCategory::Screen => "Screen & Recording",
            CapabilityCategory::Input => "Input Simulation",
            CapabilityCategory::Filesystem => "File System",
            CapabilityCategory::Process => "Process & Shell",
            CapabilityCategory::Network => "Network",
            CapabilityCategory::System => "System",
            CapabilityCategory::Window => "Window Management",
            CapabilityCategory::Browser => "Browser Automation",
            CapabilityCategory::AI => "AI & ML",
            CapabilityCategory::Skills => "Skills",
        }
    }
    
    pub fn capabilities(&self) -> Vec<Capability> {
        Capability::iter().filter(|c| c.category() == *self).collect()
    }
}

/// A set of capabilities
#[derive(Debug, Clone, Default, Serialize, Deserialize, JsonSchema)]
pub struct CapabilitySet {
    capabilities: HashSet<Capability>,
}

impl CapabilitySet {
    pub fn new() -> Self {
        Self::default()
    }
    
    pub fn from_iter(iter: impl IntoIterator<Item = Capability>) -> Self {
        Self {
            capabilities: iter.into_iter().collect(),
        }
    }
    
    pub fn insert(&mut self, cap: Capability) -> bool {
        self.capabilities.insert(cap)
    }
    
    pub fn remove(&mut self, cap: &Capability) -> bool {
        self.capabilities.remove(cap)
    }
    
    pub fn contains(&self, cap: &Capability) -> bool {
        self.capabilities.contains(cap)
    }
    
    pub fn union(&self, other: &CapabilitySet) -> CapabilitySet {
        CapabilitySet {
            capabilities: self.capabilities.union(&other.capabilities).copied().collect(),
        }
    }
    
    pub fn intersection(&self, other: &CapabilitySet) -> CapabilitySet {
        CapabilitySet {
            capabilities: self.capabilities.intersection(&other.capabilities).copied().collect(),
        }
    }
    
    pub fn difference(&self, other: &CapabilitySet) -> CapabilitySet {
        CapabilitySet {
            capabilities: self.capabilities.difference(&other.capabilities).copied().collect(),
        }
    }
    
    pub fn is_empty(&self) -> bool {
        self.capabilities.is_empty()
    }
    
    pub fn len(&self) -> usize {
        self.capabilities.len()
    }
    
    pub fn iter(&self) -> impl Iterator<Item = &Capability> {
        self.capabilities.iter()
    }
    
    pub fn to_vec(&self) -> Vec<Capability> {
        self.capabilities.iter().copied().collect()
    }
}

impl From<Vec<Capability>> for CapabilitySet {
    fn from(v: Vec<Capability>) -> Self {
        Self::from_iter(v)
    }
}

impl FromIterator<Capability> for CapabilitySet {
    fn from_iter<T: IntoIterator<Item = Capability>>(iter: T) -> Self {
        Self::from_iter(iter)
    }
}

impl Extend<Capability> for CapabilitySet {
    fn extend<T: IntoIterator<Item = Capability>>(&mut self, iter: T) {
        self.capabilities.extend(iter);
    }
}

/// Predefined capability sets for common use cases
pub mod presets {
    use super::*;
    
    /// Minimal capabilities for basic chat
    pub fn chat_only() -> CapabilitySet {
        vec![
            Capability::AiChat,
            Capability::AiEmbeddings,
        ].into()
    }
    
    /// Capabilities for file operations skill
    pub fn file_ops() -> CapabilitySet {
        vec![
            Capability::FsRead,
            Capability::FsWrite,
            Capability::FsList,
            Capability::SkillsFiles,
        ].into()
    }
    
    /// Capabilities for terminal skill
    pub fn terminal() -> CapabilitySet {
        vec![
            Capability::ShellExec,
            Capability::ProcessSpawn,
            Capability::ProcessList,
            Capability::SkillsTerminal,
        ].into()
    }
    
    /// Capabilities for browser automation
    pub fn browser() -> CapabilitySet {
        vec![
            Capability::NetHttp,
            Capability::ScreenCapture,
            Capability::KeyboardInput,
            Capability::MouseInput,
            Capability::BrowserNavigate,
            Capability::BrowserClick,
            Capability::BrowserType,
            Capability::BrowserExtract,
            Capability::BrowserScreenshot,
            Capability::SkillsBrowser,
        ].into()
    }
    
    /// Capabilities for window management
    pub fn window_management() -> CapabilitySet {
        vec![
            Capability::WindowList,
            Capability::WindowControl,
            Capability::SkillsOs,
        ].into()
    }
    
    /// All AI capabilities
    pub fn all_ai() -> CapabilitySet {
        vec![
            Capability::AiChat,
            Capability::AiVision,
            Capability::AiEmbeddings,
            Capability::AiTools,
            Capability::AiLocalModels,
        ].into()
    }
    
    /// All capabilities (for admin/trusted contexts)
    pub fn all() -> CapabilitySet {
        Capability::iter().collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    
    #[test]
    fn test_capability_properties() {
        assert!(Capability::FsDelete.is_destructive());
        assert!(Capability::FsRead.is_destructive() == false);
        assert!(Capability::ShellExec.requires_confirmation());
        assert!(Capability::AiChat.requires_confirmation() == false);
    }
    
    #[test]
    fn test_capability_set() {
        let mut set = CapabilitySet::new();
        assert!(set.is_empty());
        
        set.insert(Capability::FsRead);
        set.insert(Capability::FsWrite);
        assert!(set.contains(&Capability::FsRead));
        assert!(set.len() == 2);
        
        let other = vec![Capability::FsWrite, Capability::FsDelete].into();
        let union = set.union(&other);
        assert!(union.len() == 3);
        
        let intersection = set.intersection(&other);
        assert!(intersection.len() == 1);
        assert!(intersection.contains(&Capability::FsWrite));
    }
    
    #[test]
    fn test_categories() {
        assert_eq!(Capability::FsRead.category(), CapabilityCategory::Filesystem);
        assert_eq!(Capability::ShellExec.category(), CapabilityCategory::Process);
        assert_eq!(Capability::BrowserNavigate.category(), CapabilityCategory::Browser);
    }
}