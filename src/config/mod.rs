//! PC Pilot Configuration Module
//! 
//! Provides strongly-typed configuration with validation via serde + schemars.
//! Configuration is loaded from pcpilot.toml with environment variable expansion.

pub mod schema;
pub mod loader;
pub mod validator;

pub use schema::*;
pub use loader::*;
pub use validator::*;