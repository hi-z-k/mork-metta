//! Capture harness for WAM timeout-fix tickets 15–17.
//! 
//! This module provides the infrastructure for capturing diagnostic data
//! during WAM execution, including timers, counters, hashes, and metadata.
//! 
//! # Design
//! 
//! - Ticket 15: Implement the capture harness framework
//! - Ticket 16: Instrument WAM phases and run the profile matrix
//! - Ticket 17: Isolated callable specialization prototype
//!
//! # Usage
//! 
//! ```rust
//! use diagnostics::full_profile::{
//!     CaptureMetadata, CaptureResult, PhaseTimer, ProfilingSession,
//! };
//! ```

/// Metadata captured for each profiling run.
#[derive(Debug, Clone)]
pub struct CaptureMetadata {
    /// Image/hash identifier (binary, input, git rev)
    pub image_hash: String,
    /// Toolchain identifier (rustc, flags, CPU)
    pub toolchain: String,
    /// CPU specification
    pub cpu: String,
    /// Input file/hash
    pub input_hash: String,
    /// Git revisions (app, core, scryer)
    pub git_revisions: GitRevisions,
    /// Source diff (patch)
    pub source_diff: Option<String>,
    /// Exact command line used
    pub command: String,
    /// Raw stdout from the run
    pub stdout: String,
    /// Raw stderr from the run
    pub stderr: String,
    /// Exit status
    pub exit_status: i32,
    /// Whether the run timed out
    pub timed_out: bool,
    /// Wall time in milliseconds
    pub wall_time_ms: u128,
    /// User CPU time in milliseconds
    pub user_time_ms: u128,
    /// System CPU time in milliseconds
    pub sys_time_ms: u128,
    /// Peak RSS in KiB
    pub peak_rss_kib: u64,
    /// Outputs/results produced
    pub outputs: Vec<String>,
    /// Which measurements failed and why
    pub failures: Vec<String>,
}

/// Git revisions for the application, core, and dependencies.
#[derive(Debug, Clone)]
pub struct GitRevisions {
    /// Application revision
    pub app_rev: String,
    /// WAM-Core revision
    pub core_rev: String,
    /// Scryer-Prolog revision (if applicable)
    pub scryer_rev: Option<String>,
}

/// A timer that measures a specific phase of execution.
/// 
/// Timers are designed to be disjoint (non-overlapping) where possible,
/// allowing accurate attribution of total execution time.
#[derive(Debug, Clone)]
pub struct PhaseTimer {
    /// Name of the phase being timed
    pub name: String,
    /// Wall time in milliseconds
    pub wall_time_ms: u128,
    /// User CPU time in milliseconds
    pub user_time_ms: u128,
    /// System CPU time in milliseconds
    pub sys_time_ms: u128,
    /// Whether this timer was active/included in totals
    pub active: bool,
}

/// Results from a single profiling run/fixture.
#[derive(Debug, Clone)]
pub struct CaptureResult {
    /// The fixture name/input
    pub fixture: String,
    /// Overall metadata about the run
    pub metadata: CaptureMetadata,
    /// Per-phase timers
    pub phase_timers: Vec<PhaseTimer>,
    /// Counter metrics (call counts, row counts, etc.)
    pub counters: CaptureCounters,
    /// Final output/results
    pub outputs: Vec<String>,
}

/// Counter metrics collected during profiling.
#[derive(Debug, Clone, Default)]
pub struct CaptureCounters {
    /// Number of match calls attempted
    pub match_calls: u64,
    /// Number of ground hits
    pub ground_hits: u64,
    /// Number of ground misses
    pub ground_misses: u64,
    /// Number of variable snapshots
    pub var_snapshots: u64,
    /// Number of rule dispatches
    pub rule_dispatches: u64,
    /// Number of heap cells allocated
    pub heap_cells: u64,
    /// Number of heap allocations
    pub heap_allocations: u64,
    /// Number of cells copied
    pub cells_copied: u64,
    /// Number of arithmetic guards evaluated
    pub arithmetic_guards: u64,
    /// Number of cells returned
    pub cells_returned: u64,
    /// Number of conjunction attempts
    pub conjunction_attempts: u64,
    /// Number of trie candidates visited
    pub trie_candidates: u64,
    /// Number of rows returned
    pub rows_returned: u64,
    /// Number of conjunction attempts (duplicate)
    pub conjunction_attempts2: u64,
}

/// A profiling session that manages multiple fixtures and captures data.
#[derive(Debug)]
pub struct ProfilingSession {
    /// Collected results from all fixtures
    results: Vec<CaptureResult>,
    /// Whether the profile feature is enabled
    enabled: bool,
}

impl ProfilingSession {
    /// Create a new profiling session.
    pub fn new(enabled: bool) -> Self {
        Self {
            results: Vec::new(),
            enabled,
        }
    }

    /// Add a profiling result.
    pub fn add_result(&mut self, result: CaptureResult) {
        self.results.push(result);
    }

    /// Get all collected results.
    pub fn results(&self) -> &[CaptureResult] {
        &self.results
    }

    /// Get the number of results collected.
    pub fn count(&self) -> usize {
        self.results.len()
    }

    /// Print a summary of all collected results.
    pub fn print_summary(&self) {
        if self.results.is_empty() {
            println!("No profiling results collected.");
            return;
        }

        println!(
            "======================== PROFILE SUMMARY ========================"
        );
        println!(
            "Total fixtures: {} | Results: {}",
            self.results.len(),
            self.results.len()
        );
        println!(
            "{}",
            "-".repeat(87)
        );

        for (i, result) in self.results.iter().enumerate() {
            println!("\n--- Fixture {} ---", i + 1);
            println!("Fixture: {}", result.fixture);
            println!("");

            // Metadata
            let md = &result.metadata;
            println!("  Image hash:      {}", md.image_hash);
            println!("  Toolchain:       {}", md.toolchain);
            println!("  CPU:             {}", md.cpu);
            println!("  Input hash:      {}", md.input_hash);
            println!("  Git revisions:   app={}, core={}, scryer={:?}",
                md.git_revisions.app_rev,
                md.git_revisions.core_rev,
                md.git_revisions.scryer_rev
            );
            if let Some(ref diff) = md.source_diff {
                println!("  Source diff:     {}...", &diff[..std::cmp::min(diff.len(), 50)]);
            }
            println!("  Command:         {}", md.command);
            println!("  Exit status:     {}", md.exit_status);
            println!("  Timed out:       {}", md.timed_out);
            println!("  Wall time (ms):  {}", md.wall_time_ms);
            println!("  User time (ms):  {}", md.user_time_ms);
            println!("  Sys time (ms):   {}", md.sys_time_ms);
            println!("  Peak RSS (KiB):  {}", md.peak_rss_kib);
            println!("  Outputs ({}): {}",
                result.outputs.len(),
                result.outputs.iter()
                    .take(3)
                    .map(|o| o.trim())
                    .collect::<Vec<_>>()
                    .join(", ")
            );

            // Phase timers
            println!("  Phase timers:");
            for timer in &result.phase_timers {
                println!("    - {}: {} ms (user: {} ms, sys: {} ms)",
                    timer.name,
                    timer.wall_time_ms,
                    timer.user_time_ms,
                    timer.sys_time_ms
                );
            }

            // Counters
            let caps = &result.counters;
            println!("  Counters:");
            println!("    - match_calls:       {}", caps.match_calls);
            println!("    - ground_hits:       {}", caps.ground_hits);
            println!("    - ground_misses:     {}", caps.ground_misses);
            println!("    - var_snapshots:     {}", caps.var_snapshots);
            println!("    - rule_dispatches:   {}", caps.rule_dispatches);
            println!("    - heap_cells:        {}", caps.heap_cells);
            println!("    - heap_allocations:  {}", caps.heap_allocations);
            println!("    - cells_copied:      {}", caps.cells_copied);
            println!("    - arithmetic_guards: {}", caps.arithmetic_guards);
            println!("    - cells_returned:    {}", caps.cells_returned);
            println!("    - conjunction_attempts: {}", caps.conjunction_attempts);
            println!("    - trie_candidates:   {}", caps.trie_candidates);
            println!("    - rows_returned:     {}", caps.rows_returned);
            println!("    - conjunction_attempts2: {}", caps.conjunction_attempts2);

            // Failures
            if !result.metadata.failures.is_empty() {
                println!("  Failures:");
                for f in &result.metadata.failures {
                    println!("    - {f}");
                }
            } else {
                println!("  Failures: none");
            }
        }

        let overhead_ms: u128 = self.results
            .iter()
            .map(|r| r.metadata.wall_time_ms)
            .sum::<u128>()
            / self.results.len() as u128;
        println!(
            "\nAccumulated overhead: {} ms (median wall time per fixture)",
            overhead_ms
        );
        println!(
            "=================================================================\n"
        );
    }
}

// Implement default for CaptureMetadata
impl Default for CaptureMetadata {
    fn default() -> Self {
        Self {
            image_hash: String::new(),
            toolchain: String::new(),
            cpu: String::new(),
            input_hash: String::new(),
            git_revisions: GitRevisions {
                app_rev: String::new(),
                core_rev: String::new(),
                scryer_rev: None,
            },
            source_diff: None,
            command: String::new(),
            stdout: String::new(),
            stderr: String::new(),
            exit_status: 0,
            timed_out: false,
            wall_time_ms: 0,
            user_time_ms: 0,
            sys_time_ms: 0,
            peak_rss_kib: 0,
            outputs: Vec::new(),
            failures: Vec::new(),
        }
    }
}

// Implement default for GitRevisions
impl Default for GitRevisions {
    fn default() -> Self {
        Self {
            app_rev: String::new(),
            core_rev: String::new(),
            scryer_rev: None,
        }
    }
}

// Implement default for PhaseTimer
impl Default for PhaseTimer {
    fn default() -> Self {
        Self {
            name: String::new(),
            wall_time_ms: 0,
            user_time_ms: 0,
            sys_time_ms: 0,
            active: true,
        }
    }
}

// Implement default for CaptureResult
impl Default for CaptureResult {
    fn default() -> Self {
        Self {
            fixture: String::new(),
            metadata: CaptureMetadata::default(),
            phase_timers: Vec::new(),
            counters: CaptureCounters::default(),
            outputs: Vec::new(),
        }
    }
}

// Note: Default implemented via derive on CaptureCounters in capture.rs

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_capture_metadata_default() {
        let md = CaptureMetadata::default();
        assert!(md.image_hash.is_empty());
        assert!(md.toolchain.is_empty());
        assert!(md.cpu.is_empty());
        assert!(md.input_hash.is_empty());
        assert!(md.git_revisions.app_rev.is_empty());
        assert!(md.git_revisions.core_rev.is_empty());
        assert!(md.git_revisions.scryer_rev.is_none());
        assert!(md.source_diff.is_none());
        assert!(md.command.is_empty());
        assert!(md.stdout.is_empty());
        assert!(md.stderr.is_empty());
        assert_eq!(md.exit_status, 0);
        assert!(!md.timed_out);
        assert_eq!(md.wall_time_ms, 0);
        assert_eq!(md.user_time_ms, 0);
        assert_eq!(md.sys_time_ms, 0);
        assert_eq!(md.peak_rss_kib, 0);
        assert!(md.outputs.is_empty());
        assert!(md.failures.is_empty());
    }

    #[test]
    fn test_capture_counters_default() {
        let caps = CaptureCounters::default();
        assert_eq!(caps.match_calls, 0);
        assert_eq!(caps.ground_hits, 0);
        assert_eq!(caps.ground_misses, 0);
        assert_eq!(caps.var_snapshots, 0);
        assert_eq!(caps.rule_dispatches, 0);
        assert_eq!(caps.heap_cells, 0);
        assert_eq!(caps.heap_allocations, 0);
        assert_eq!(caps.cells_copied, 0);
        assert_eq!(caps.arithmetic_guards, 0);
        assert_eq!(caps.cells_returned, 0);
        assert_eq!(caps.conjunction_attempts, 0);
        assert_eq!(caps.trie_candidates, 0);
        assert_eq!(caps.rows_returned, 0);
        assert_eq!(caps.conjunction_attempts2, 0);
    }

    #[test]
    fn test_phase_timer_default() {
        let timer = PhaseTimer::default();
        assert!(timer.name.is_empty());
        assert_eq!(timer.wall_time_ms, 0);
        assert_eq!(timer.user_time_ms, 0);
        assert_eq!(timer.sys_time_ms, 0);
        assert!(timer.active);
    }

    #[test]
    fn test_capture_result_default() {
        let result = CaptureResult::default();
        assert!(result.fixture.is_empty());
        assert!(result.metadata.image_hash.is_empty());
        assert!(result.phase_timers.is_empty());
        assert!(result.counters.match_calls == 0);
        assert!(result.outputs.is_empty());
    }

    #[test]
    fn test_profiling_session() {
        let mut session = ProfilingSession::new(true);
        assert!(session.enabled);
        assert_eq!(session.count(), 0);

        let result = CaptureResult::default();
        session.add_result(result);
        assert_eq!(session.count(), 1);

        session.print_summary();
    }
}