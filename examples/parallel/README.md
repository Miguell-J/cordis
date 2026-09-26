# Parallel local execution acceptance fixture

From an installed checkout, run:

```sh
python examples/parallel/run.py --runs-dir /tmp/parallel-demo-runs
```

The driver creates a disposable Git repository in the system temporary directory,
separate from this checkout and persisted run state. It launches three real Python
subprocesses in isolated Git worktrees with `max_workers=3`. Timestamp intervals
verify their execution overlapped. `T001` and `T002` succeed; `T003` deliberately exits 3.
Explicit recovery does not rerun any settled command. A distinct illustrative
failure analyst classifies `T003`, then new corrected argv evidence authorizes its
retry. Only `T003` runs again; `T001` and `T002` retain their attempt IDs and result references.

The real CLI persists every workflow mutation and each invocation reloads state.
Git integration combines the three successful commits in a separate worktree.
A fresh isolated Python subprocess validates its actual files against fixed
reference values. Validation and final audit reports complete the required gates.
Attempts to enter `done` before those gates are rejected without state mutation.

The JSON output names the retained repository, integrated worktree, immutable
outcomes, gates and diagnostic report. The sibling `<run-id>-example-report.json`
also records CLI arguments and exit codes. Keep these paths to inspect the run;
remove the disposable repository and run directory when inspection is complete.
The driver uses bounded subprocess timeouts and does not change the tracked checkout.

The workers perform actual local computation. Reviewer IDs and approval reports
are fixture declarations demonstrating authority rules; they do not establish
real independent human or model review. Worktree scope checks are not an OS sandbox.
