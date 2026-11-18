# GUI validation — CCRI Lab 0.2.0

The browser-based interface wraps the existing experiment functions. It introduces no third-party runtime dependencies. The Windows launcher uses the existing prepared Python 3.12 interpreter through `python-runtime.txt`, without PowerShell activation or a change to execution policies.

The automated suite now has **24 passing tests**: the original 17 pipeline/provider cases plus seven GUI cases. The GUI tests cover the session token and same-origin requirement, dataset delivery, constrained result paths, independent reviewer slots and backups, actual-approval gating, single-job execution, safe shutdown while busy and a complete graphical-job workflow with downloadable Excel results. Python source compilation and JavaScript syntax were checked separately.

The actual browser interface was also exercised: clicking Run small demo completed 108 answers and 432 comparisons, View this experiment showed all four methods, and the result charts and download links rendered. The full experiment remains the same function path as the validated command-line workflow, with optional progress callbacks added. Actual Ollama inference and actual human rating collection remain unexecuted prerequisites for empirical validation.

The server binds to 127.0.0.1 using an automatically assigned port. It uses a per-launch token and same-origin checks for state-changing requests, rejects downloads outside the experiment's directory and serves no project-wide arbitrary files. It runs one background experiment at a time and leaves existing results untouched. Run names are generated automatically, so novice users do not need to invent output paths.

Paraphrase-review changes preserve a copy of the previous CSV in `work/gui`. The GUI displays no previous person's per-candidate decision. Installing a GUI update does not edit corpus files, review labels, experiment outputs, configuration files or the virtual environment. Existing replaced code/document files are copied to a timestamped backup first.

The application does not install Ollama/model weights, recruit raters, contact reviewers or fabricate approvals. Users can collect and score actual model answers and import completed human CSV ratings through the interface once those prerequisites are satisfied. Rating forms and the blinded review packet are downloadable from each run.
