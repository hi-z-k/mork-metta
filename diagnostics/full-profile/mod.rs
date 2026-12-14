//! Diagnostics full-profile module.
//! 
//! Captures diagnostic data for WAM timeout-fix tickets 15–17.
//! 
//! # Submodules
//! 
//! - `profile` — Profiling guards and summary functions
//! - `capture` — Capture harness metadata and result structures

/// Re-export the profile module for convenience.
pub use self::profile::{
    ProfileGuard, ProfilingInterval, print_profile_summary, FuncStats,
};

/// Re-export the capture harness types for convenience.
pub use self::capture::{
    CaptureMetadata, CaptureResult, PhaseTimer, CaptureCounters,
    GitRevisions, ProfilingSession,
};

mod capture;
mod profile;
