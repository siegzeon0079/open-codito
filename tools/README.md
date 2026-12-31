# Companion Tools

## `tools/codesys_export/` — Headless CODESYS V3.5 Batch Exporter

Optional **Windows-only** companion script that automates batch exporting CODESYS
V3.5 projects (`.project`, `.projectarchive`) using a user's own licensed
CODESYS V3.5 Scripting API (`CODESYS.exe --noUI --runscript=...`).

> **Not required by `open-codito` core.** The `open-co3` CLI and browser viewer
> remain 100% offline, pure-stdlib Python, and zero-dependency. This helper is
> only for users who already have a licensed CODESYS V3.5 installation on
> Windows and want to generate unencrypted `.project`, native `.export`, and
> populated PLCopen `.xml` artifacts in bulk.

### Files

| File | Purpose |
| --- | --- |
| `run_codesys_export.bat` | Windows launcher that locates `CODESYS.exe` and a profile, then invokes `--noUI --runscript=export_codesys_batch.py`. |
| `export_codesys_batch.py` | IronPython 2.7/3.x script that opens each unique `.project` / `.projectarchive`, clears read-only/released flags, disables encryption, saves `.project`, exports native `.export`, calls `export_plcopen_xml`, and zips outputs. |
| `plcopen_export.py` | IronPython helper implementing a 3-tier + per-child fallback to produce populated PLCopen `.xml` files across CODESYS V3.5 SP2–SP22+ API signatures. |

### Usage

Place `tools/codesys_export/` alongside your projects (or set `CODESYS_IN_DIR`)
and run from a Windows Command Prompt:

```bat
run_codesys_export.bat
```

### Optional Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `CODESYS_IN_DIR` | Script directory (`%~dp0`) | Root folder scanned recursively for `.project` and `.projectarchive` files. |
| `CODESYS_OUT_DIR` | `<CODESYS_IN_DIR>\exported` | Destination folder for exported artifacts, logs, and ZIP archives. |
| `CODESYS_DIR` | Auto-detected under `C:\Program Files\CODESYS 3.5.*` | Path to the CODESYS folder containing `Common\CODESYS.exe`. |
| `CODESYS_PROFILE` | Auto-detected from `.profile` files or folder name | Exact CODESYS profile name passed to `--profile="..."`. |

### Outputs

Under `CODESYS_OUT_DIR`:

- `<project>/<project>.project` — unencrypted re-saved CODESYS V3.5 project
- `<project>/<project>.export` — native CODESYS XML export (recursive)
- `<project>/<project>.xml` — populated PLCopen XML export (omitted if empty)
- `<project>.zip` — per-project archive containing `.project`, `.export`, and `.xml`
- `all_exported_projects.zip` — master archive bundling all exported artifacts and `batch_report.txt`
- `batch_report.txt` and `launcher.log` — execution reports

### Privacy Note

CODESYS automatically writes per-user option files named `*-<user>-<host>.opt`
alongside opened projects. Do **not** commit `.opt` files to git — they can
contain local usernames, hostnames, and workspace paths. `*.opt` is listed in
this repository's `.gitignore`.
