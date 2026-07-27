//! PC Pilot - AI-powered PC autopilot
//!
//! A full-stack desktop application that acts as an AI assistant capable of controlling
//! your computer through natural language commands. Supports multiple AI providers
//! (OpenAI, NVIDIA NIM, Ollama, OpenRouter, Groq, Together, local GGUF) with
//! granular permissions, audit logging, and a configurable behavior system.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod ai;
mod audit;
mod automation;
mod config;
mod ipc;
mod notifications;
mod permissions;
mod skills;
mod state;
mod system;
mod tray;

use std::sync::Arc;
use anyhow::Result;
use tauri::{Manager, State, WindowEvent};
use tauri_plugin_log::{Target, TargetKind};
use tracing::{info, warn, error};
use tracing_subscriber::{layer::SubscriberExt, util::SubscriberInitExt};

use crate::{
    config::AppConfig,
    state::AppState,
    system::SystemManager,
    tray::TrayManager,
};

/// Application entry point
fn main() -> Result<()> {
    // Initialize tracing early
    init_tracing()?;

    info!("Starting PC Pilot v{}", env!("CARGO_PKG_VERSION"));

    // Load configuration
    let config = AppConfig::load()?;
    info!("Configuration loaded from: {}", config.path.display());

    // Build Tauri application
    let builder = tauri::Builder::default()
        .plugin(tauri_plugin_log::Builder::new()
            .targets([
                Target::new(TargetKind::Stdout),
                Target::new(TargetKind::LogDir { file_name: Some("pcpilot.log".into()) }),
                Target::new(TargetKind::Webview),
            ])
            .level(log::LevelFilter::Info)
            .build())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_global_shortcut::Builder::new()
            .with_handler(handle_global_shortcut)
            .build())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_clipboard::init())
        .plugin(tauri_plugin_os_info::init())
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.set_focus();
                let _ = window.unminimize();
                let _ = window.show();
            }
        }))
        .plugin(tauri_plugin_store::Builder::new().build())
        .plugin(tauri_plugin_sql::Builder::new().add_migrations("sqlite:pcpilot.db", crate::audit::migrations()).build())
        .setup(move |app| {
            let app_handle = app.handle().clone();

            // Initialize application state
            let state = AppState::new(app_handle.clone(), config)?;
            let state_arc = Arc::new(state);
            app.manage(state_arc.clone());

            // Initialize system manager
            let system_manager = SystemManager::new(app_handle.clone(), state_arc.clone())?;
            app.manage(system_manager);

            // Initialize tray
            let tray_manager = TrayManager::new(app_handle.clone(), state_arc.clone())?;
            app.manage(tray_manager);

            // Setup window event handlers
            if let Some(window) = app.get_webview_window("main") {
                let state_clone = state_arc.clone();
                window.on_window_event(move |event| {
                    handle_window_event(event, &state_clone);
                });
            }

            // Start background services
            state_arc.start_background_services();

            info!("PC Pilot initialized successfully");
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            // Config commands
            config::get_config,
            config::update_config,
            config::validate_config,
            config::reset_config,
            config::export_config,
            config::import_config,

            // AI commands
            ai::chat::send_message,
            ai::chat::stream_message,
            ai::chat::get_conversations,
            ai::chat::create_conversation,
            ai::chat::delete_conversation,
            ai::chat::rename_conversation,
            ai::providers::list_providers,
            ai::providers::get_provider_status,
            ai::providers::test_provider,
            ai::providers::set_default_provider,
            ai::models::list_models,
            ai::models::pull_model,
            ai::models::delete_model,
            ai::router::route_request,
            ai::safety::scan_prompt,

            // Automation commands
            automation::screen::capture_screen,
            automation::screen::capture_region,
            automation::screen::capture_window,
            automation::screen::list_monitors,
            automation::input::mouse_move,
            automation::input::mouse_click,
            automation::input::mouse_scroll,
            automation::input::keyboard_type,
            automation::input::keyboard_press,
            automation::input::keyboard_hotkey,
            automation::window::list_windows,
            automation::window::focus_window,
            automation::window::move_window,
            automation::window::resize_window,
            automation::window::get_window_info,
            automation::accessibility::get_accessibility_tree,
            automation::accessibility::find_element,
            automation::ocr::extract_text,
            automation::cv::find_template,
            automation::cv::detect_captcha,

            // Autopilot commands
            automation::autopilot::start_autopilot,
            automation::autopilot::stop_autopilot,
            automation::autopilot::pause_autopilot,
            automation::autopilot::resume_autopilot,
            automation::autopilot::get_autopilot_status,
            automation::autopilot::get_autopilot_history,
            automation::autopilot::execute_skill,

            // Permission commands
            permissions::get_permissions,
            permissions::request_permission,
            permissions::grant_permission,
            permissions::deny_permission,
            permissions::revoke_permission,
            permissions::get_permission_status,
            permissions::export_permissions,
            permissions::import_permissions,

            // Audit commands
            audit::get_audit_log,
            audit::search_audit_log,
            audit::export_audit_log,
            audit::verify_audit_integrity,
            audit::get_audit_stats,

            // Skill commands
            skills::list_skills,
            skills::get_skill_info,
            skills::enable_skill,
            skills::disable_skill,
            skills::install_skill,
            skills::uninstall_skill,
            skills::update_skill,
            skills::validate_skill,

            // Notification commands
            notifications::send_notification,
            notifications::get_notification_history,
            notifications::clear_notification_history,
            notifications::set_notification_preferences,
            notifications::get_notification_preferences,

            // System commands
            system::get_system_info,
            system::get_processes,
            system::get_windows,
            system::run_benchmark,
            system::check_updates,
            system::install_update,

            // State commands
            state::get_app_state,
            state::set_ui_preferences,
            state::get_ui_preferences,
        ])
        .build(tauri::generate_context!())
        .expect("Failed to build Tauri application");

    builder.run(|_app_handle, event| match event {
        tauri::RunEvent::ExitRequested { api, .. } => {
            api.prevent_exit();
            // Handle graceful shutdown
        }
        tauri::RunEvent::WindowEvent { label, event, .. } => {
            if label == "main" {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    if let Some(window) = _app_handle.get_webview_window("main") {
                        let _ = window.hide();
                        api.prevent_close();
                    }
                }
            }
        }
        _ => {}
    });

    Ok(())
}

/// Initialize tracing subscriber
fn init_tracing() -> Result<()> {
    let env_filter = tracing_subscriber::EnvFilter::try_from_default_env()
        .unwrap_or_else(|_| "pcpilot=info,tauri=info".into());

    tracing_subscriber::registry()
        .with(env_filter)
        .with(tracing_subscriber::fmt::layer()
            .with_target(true)
            .with_thread_ids(true)
            .with_thread_names(true)
            .with_file(true)
            .with_line_number(true)
        )
        .init();

    Ok(())
}

/// Handle global shortcut events
fn handle_global_shortcut(app: &tauri::AppHandle, shortcut: &str, _event: tauri_plugin_global_shortcut::ShortcutState) {
    let state = app.state::<Arc<AppState>>();

    match shortcut {
        "ctrl+shift+p" => {
            let _ = state.toggle_autopilot();
        }
        "ctrl+shift+c" => {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }
        "ctrl+shift+s" => {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.emit("open-settings", ());
            }
        }
        _ => {}
    }
}

/// Handle window events
fn handle_window_event(event: &tauri::WindowEvent, state: &Arc<AppState>) {
    match event {
        tauri::WindowEvent::Focused(focused) => {
            state.set_window_focused(*focused);
        }
        tauri::WindowEvent::Resized(size) => {
            state.set_window_size(size.width, size.height);
        }
        tauri::WindowEvent::Moved(pos) => {
            state.set_window_position(pos.x, pos.y);
        }
        tauri::WindowEvent::ThemeChanged(theme) => {
            state.set_theme(theme.clone());
        }
        _ => {}
    }
}