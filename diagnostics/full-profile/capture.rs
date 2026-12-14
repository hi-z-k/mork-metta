//! Capture harness types and metadata structures.
//! 
//! This module provides the data structures for capturing diagnostic
//! information during WAM execution, as specified in ticket 15 of the
//! WAM timeout-fixes project.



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
    /// Source diff (patch) - None if no source changes
    pub source_diff: Option<String>,
    /// Exact command line used to run the binary
    pub command: String,
    /// Raw stdout from the run
    pub stdout: String,
    /// Raw stderr from the run
    pub stderr: String,
    /// Exit status of the process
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
    /// Outputs/results produced (e.g., theorem results, answers)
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
/// 
/// Inclusive timers cover the full duration of a phase including any
/// nested work. Exclusive timers only cover the direct work of the phase.
/// This harness uses inclusive timers by default, but documents when
/// timers are disjoint.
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
    /// whether this timer overlaps with children (true = inclusive,
    /// false = exclusive/disjoint)
    pub inclusive: bool,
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
    /// Final output/results as strings
    pub outputs: Vec<String>,
}

/// Counter metrics collected during profiling.
#[derive(Debug, Clone, Default)]
pub struct CaptureCounters {
    /// Number of match calls attempted
    pub match_calls: u64,
    /// Number of ground hits (proven existence checks)
    pub ground_hits: u64,
    /// Number of ground misses (proven non-existence checks)
    pub ground_misses: u64,
    /// Number of variable snapshot operations
    pub var_snapshots: u64,
    /// Number of rule dispatches
    pub rule_dispatches: u64,
    /// Number of heap cells alive at measurement points
    pub heap_cells: u64,
    /// Number of heap allocation events
    pub heap_allocations: u64,
    /// Number of cells copied during traversal
    pub cells_copied: u64,
    /// Number of arithmetic guards evaluated
    pub arithmetic_guards: u64,
    /// Number of cells returned as answers
    pub cells_returned: u64,
    /// Number of conjunction attempts (proven + unproven)
    pub conjunction_attempts: u64,
    /// Number of trie candidates visited during lookup
    pub trie_candidates: u64,
    /// Number of rows returned (for tabled/multi-row results)
    pub rows_returned: u64,
    /// Number of secondary conjunction attempts
    pub conjunction_attempts2: u64,
}

/// A profiling session that manages multiple fixtures and captures data.
/// 
/// This is the main entry point for the capture harness. It collects
/// results from individual fixture runs and provides summary output.
#[derive(Debug)]
pub struct ProfilingSession {
    /// Collected results from all fixtures
    results: Vec<CaptureResult>,
    /// Whether the profile feature is enabled
    enabled: bool,
}

impl ProfilingSession {
    /// Create a new profiling session.
    /// 
    /// # Arguments
    /// 
    /// * `enabled` - Whether profiling is active. When false, the session
    ///   collects no data but can still be used as a no-op.
    pub fn new(enabled: bool) -> Self {
        Self {
            results: Vec::new(),
            enabled,
        }
    }

    /// Add a profiling result.
    /// 
    /// # Arguments
    /// 
    /// * `result` - The capture result from a single fixture run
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

    /// Add counters to the most recent result.
    /// 
    /// This is a convenience method for incrementally collecting counter
    /// data across multiple measurement steps.
    pub fn add_counters(&mut self, match_calls: u64, ground_hits: u64,
                        ground_misses: u64, var_snapshots: u64,
                        rule_dispatches: u64, heap_cells: u64,
                        heap_allocations: u64, cells_copied: u64,
                        arithmetic_guards: u64, cells_returned: u64,
                        conjunction_attempts: u64, trie_candidates: u64,
                        rows_returned: u64, conjunction_attempts2: u64)
    {
        if let Some(last) = self.results.last_mut() {
            last.counters.match_calls += match_calls;
            last.counters.ground_hits += ground_hits;
            last.counters.ground_misses += ground_misses;
            last.counters.var_snapshots += var_snapshots;
            last.counters.rule_dispatches += rule_dispatches;
            last.counters.heap_cells += heap_cells;
            last.counters.heap_allocations += heap_allocations;
            last.counters.cells_copied += cells_copied;
            last.counters.arithmetic_guards += arithmetic_guards;
            last.counters.cells_returned += cells_returned;
            last.counters.conjunction_attempts += conjunction_attempts;
            last.counters.trie_candidates += trie_candidates;
            last.counters.rows_returned += rows_returned;
            last.counters.conjunction_attempts2 += conjunction_attempts2;
        }
    }

    /// Record a phase timer for the most recent result.
    pub fn add_phase_timer(&mut self, name: &str, wall_time_ms: u128,
                           user_time_ms: u128, sys_time_ms: u128,
                           inclusive: bool)
    {
        if let Some(last) = self.results.last_mut() {
            last.phase_timers.push(PhaseTimer {
                name: name.to_string(),
                wall_time_ms,
                user_time_ms,
                sys_time_ms,
                active: true,
                inclusive,
            });
        }
    }

    /// Print a summary of all collected results.
    /// 
    /// This formats the data for review, showing per-fixture metadata,
    /// phase timers, counters, and any failures.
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
                let show = &diff[..std::cmp::min(diff.len(), 100)];
                println!("  Source diff:     {}...", show);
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
                let inc_str = if timer.inclusive { "incl" } else { "excl" };
                println!("    - {}: {} ms (user: {} ms, sys: {} ms) [{}]",
                    timer.name, timer.wall_time_ms, timer.user_time_ms,
                    timer.sys_time_ms, inc_str);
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

        // Summary stats across all fixtures
        let total_wall: u128 = self.results.iter().map(|r| r.metadata.wall_time_ms).sum();
        let avg_wall = total_wall / self.results.len() as u128;
        let total_match_calls: u64 = self.results.iter().map(|r| r.counters.match_calls).sum();
        let total_ground_hits: u64 = self.results.iter().map(|r| r.counters.ground_hits).sum();
        let total_ground_misses: u64 = self.results.iter().map(|r| r.counters.ground_misses).sum();
        let total_var_snapshots: u64 = self.results.iter().map(|r| r.counters.var_snapshots).sum();
        let total_rule_dispatches: u64 = self.results.iter().map(|r| r.counters.rule_dispatches).sum();

        println!("\n=== Cross-fixture Summary ===");
        println!("Total fixtures: {}", self.results.len());
        println!("Average wall time: {} ms", avg_wall);
        println!("Total match_calls across all fixtures: {}", total_match_calls);
        println!("Total ground_hits: {}", total_ground_hits);
        println!("Total ground_misses: {}", total_ground_misses);
        println!("Total var_snapshots: {}", total_var_snapshots);
        println!("Total rule_dispatches: {}", total_rule_dispatches);

        let timed_out_count = self.results.iter().filter(|r| r.metadata.timed_out).count();
        if timed_out_count > 0 {
            println!("Fixtures that timed out: {}", timed_out_count);
        }

        println!(
            "=================================================================\n"
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_capture_metadata_default() {
        let md = CaptureMetadata::default();
        // Verify all fields have reasonable defaults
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
    fn test_git_revisions_default() {
        let git = GitRevisions::default();
        assert!(git.app_rev.is_empty());
        assert!(git.core_rev.is_empty());
        assert!(git.scryer_rev.is_none());
    }

    #[test]
    fn test_phase_timer_default() {
        let timer = PhaseTimer::default();
        assert!(timer.name.is_empty());
        assert_eq!(timer.wall_time_ms, 0);
        assert_eq!(timer.user_time_ms, 0);
        assert_eq!(timer.sys_time_ms, 0);
        assert!(timer.active);
        assert!(timer.inclusive);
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

        // Test add_counters
        session.add_counters(100, 95, 5, 10, 50, 200, 50, 30, 40, 30, 10, 5, 8, 2);
        assert_eq!(session.results()[0].counters.match_calls, 100);
        assert_eq!(session.results()[0].counters.ground_hits, 95);
        assert_eq!(session.results()[0].counters.ground_misses, 5);
        assert_eq!(session.results()[0].counters.var_snapshots, 10);
        assert_eq!(session.results()[0].counters.rule_dispatches, 50);
        assert_eq!(session.results()[0].counters.heap_cells, 200);
        assert_eq!(session.results()[0].counters.heap_allocations, 50);
        assert_eq!(session.results()[0].counters.cells_copied, 30);
        assert_eq!(session.results()[0].counters.arithmetic_guards, 40);
        assert_eq!(session.results()[0].counters.cells_returned, 30);
        assert_eq!(session.results()[0].counters.conjunction_attempts, 10);
        assert_eq!(session.results()[0].counters.trie_candidates, 5);
        assert_eq!(session.results()[0].counters.rows_returned, 8);
        assert_eq!(session.results()[0].counters.conjunction_attempts2, 2);

        // Test add_phase_timer
        session.add_phase_timer("match", 1000, 800, 200, true);
        session.add_phase_timer("eval", 500, 400, 100, true);
        assert_eq!(session.results()[0].phase_timers.len(), 2);

        // Test print_summary (should not panic)
        session.print_summary();
    }

    #[test]
    fn test_capture_result_with_data() {
        use CaptureMetadata::default;
        use GitRevisions::default;

        let mut metadata = CaptureMetadata::default();
        metadata.image_hash = "abc123".to_string();
        metadata.toolchain = "rustc 1.70".to_string();
        metadata.cpu = "x86_64".to_string();
        metadata.input_hash = "def456".to_string();
        metadata.git_revisions = GitRevisions {
            app_rev: "cc8207d".to_string(),
            core_rev: "82d2901".to_string(),
            scryer_rev: Some("main".to_string()),
        };
        metadata.source_diff = Some("--- a/src/wam/mork_space.rs\n+++ b/src/wam/mork_space.rs\n@@ -100,7 +100,7 @@".to_string());
        metadata.command = "./mork-metta --wam examples/peano.metta".to_string();
        metadata.stdout = "[true]\n".to_string();
        metadata.stderr = "".to_string();
        metadata.exit_status = 0;
        metadata.timed_out = false;
        metadata.wall_time_ms = 32000;
        metadata.user_time_ms = 41000;
        metadata.sys_time_ms = 1000;
        metadata.peak_rss_kib = 118352;
        metadata.outputs = vec!["[true]".to_string()];
        metadata.failures = Vec::new();

        let mut counters = CaptureCounters::default();
        counters.match_calls = 11_325;
        counters.ground_hits = 11_175;
        counters.ground_misses = 150;
        counters.var_snapshots = 200;
        counters.rule_dispatches = 500;
        counters.heap_cells = 50_000;
        counters.heap_allocations = 30_000;
        counters.cells_copied = 1_000;
        counters.arithmetic_guards = 750;
        counters.cells_returned = 1;
        counters.conjunction_attempts = 1_200;
        counters.trie_candidates = 500;
        counters.rows_returned = 1;
        counters.conjunction_attempts2 = 100;

        let result = CaptureResult {
            fixture: "peano_K150".to_string(),
            metadata,
            phase_timers: vec![
                PhaseTimer {
                    name: "match".to_string(),
                    wall_time_ms: 20_000,
                    user_time_ms: 28_000,
                    sys_time_ms: 500,
                    active: true,
                    inclusive: true,
                },
                PhaseTimer {
                    name: "eval".to_string(),
                    wall_time_ms: 8_000,
                    user_time_ms: 8_000,
                    sys_time_ms: 300,
                    active: true,
                    inclusive: true,
                },
            ],
            counters,
            outputs: vec!["[true]".to_string()],
        };

        assert_eq!(result.fixture, "peano_K150");
        assert_eq!(result.metadata.image_hash, "abc123");
        assert_eq!(result.metadata.toolchain, "rustc 1.70");
        assert_eq!(result.metadata.cpu, "x86_64");
        assert_eq!(result.metadata.input_hash, "def456");
        assert_eq!(result.metadata.git_revisions.app_rev, "cc8207d");
        assert_eq!(result.metadata.git_revisions.core_rev, "82d2901");
        assert_eq!(result.metadata.git_revisions.scryer_rev.is_some(), true);
        assert!(result.metadata.source_diff.is_some());
        assert_eq!(result.metadata.command, "./mork-metta --wam examples/peano.metta");
        assert_eq!(result.metadata.stdout, "[true]\n");
        assert_eq!(result.metadata.stderr, "");
        assert_eq!(result.metadata.exit_status, 0);
        assert!(!result.metadata.timed_out);
        assert_eq!(result.metadata.wall_time_ms, 32000);
        assert_eq!(result.metadata.user_time_ms, 41000);
        assert_eq!(result.metadata.sys_time_ms, 1000);
        assert_eq!(result.metadata.peak_rss_kib, 118352);
        assert_eq!(result.outputs, vec!["[true]"]);
        assert_eq!(result.phase_timers.len(), 2);
        assert_eq!(result.counters.match_calls, 11_325);
        assert_eq!(result.counters.ground_hits, 11_175);
    }
}