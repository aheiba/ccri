# Recovered repository validation — 3 November 2026

The source recovered from the original chat was tested in an isolated Windows CPython **3.12.14** environment with the exact pinned packages in `requirements.txt`.

- All **24 unittest cases passed**, including the full small GUI-job workflow, provider HTTP contract checks, calibration, paired question bootstrap, annotation validation and leakage controls.
- The browser-page test also verifies that the session token is embedded in the page and that the rebuilt `/app.js` asset is served with the expected task and CSRF-token handling.
- JavaScript syntax validation passed. A binding audit confirmed that all **53** controls referenced directly by the browser script exist in the recovered HTML.
- The native Windows launcher was compiled from `scripts/Launcher.cs` as `Start_CCRI.exe`.
- Python source compilation passed and `pip check` reported no broken requirements.
- A fresh full offline run completed **60 question groups, 540 answers and 2,160 pair comparisons**, with 42 development and 18 held-out questions. The analysis used 378 development and 162 held-out responses.
- The fresh run reproduced the original full-demo hashes: simulated ratings `a2c5258ab9a0c0ce6bc86930ef52c18e7f87bf5614a2f9c1bf63cbdde0b211be` and feature CSV `8ea1288a6dbc334c05b011fabea68010b8e8e2399b36f8e386268e367f01afa8`.

Newly generated simulated example reports, charts and the Excel workbook are in `examples/simulated/`. They are demonstration results, not observations from human participants. The original validation reports remain as historical records of the earlier implementation; the recovered browser asset was checked through syntax, binding and HTTP tests in this run. A new interactive visual browser test was not performed during repository recovery.

Actual Ollama inference, independent paraphrase approvals and real human annotation are not claimed. Local virtual environments, backups, session files and machine-specific runtime paths are excluded from the repository.
