# -*- coding: utf-8 -*-
"""Headless CODESYS V3.5 Scripting API batch exporter (.project, .export, .xml).

Intended to be invoked via CODESYS.exe --noUI --runscript=export_codesys_batch.py
on a user's licensed Windows CODESYS V3.5 installation. Optional environment
variables:
  CODESYS_IN_DIR  - root folder to scan (default: script directory)
  CODESYS_OUT_DIR - output folder (default: <CODESYS_IN_DIR>/exported)
"""
from __future__ import print_function

import errno
import hashlib
import os
import re
import stat
import sys
import time
import traceback
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from plcopen_export import export_plcopen_xml  # noqa: E402

IN_DIR = os.environ.get("CODESYS_IN_DIR") or SCRIPT_DIR
OUT_DIR = os.environ.get("CODESYS_OUT_DIR") or os.path.join(IN_DIR, "exported")
LOG_PATH = os.path.join(OUT_DIR, "batch_report.txt")
KEEP_EXTS = (".project", ".export", ".xml")
COPY_RE = re.compile(r"\s*\(copy(?:\s+\d+)?\)\s*$", re.IGNORECASE)


def _ensure_dir(path):
    if os.path.isdir(path):
        return
    try:
        os.makedirs(path)
    except OSError as exc:
        if getattr(exc, "errno", None) == errno.EEXIST or getattr(exc, "winerror", None) == 183:
            return
        if os.path.isdir(path):
            return
        raise


_ensure_dir(OUT_DIR)


def _ts():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log(level, msg):
    line = "[{}] [{}] {}".format(_ts(), level, msg)
    try:
        print(line)
        sys.stdout.flush()
    except Exception:
        pass
    try:
        with open(LOG_PATH, "a") as fh:
            fh.write(line + "\n")
            fh.flush()
    except Exception:
        pass


def _file_info(path):
    if not os.path.isfile(path):
        return "MISSING"
    size = os.path.getsize(path)
    try:
        with open(path, "rb") as fh:
            head = fh.read(4)
        magic = " ".join("{:02X}".format(ord(b) if isinstance(b, str) else b) for b in head)
    except Exception:
        magic = "ERR"
    return "{} bytes (magic={})".format(size, magic)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _target_sort_key(path):
    name = os.path.basename(path)
    stem, ext = os.path.splitext(name)
    is_copy = 1 if COPY_RE.search(stem) else 0
    base_stem = COPY_RE.sub("", stem).lower()
    return (base_stem, is_copy, ext.lower(), path.lower())


def configure_prompts():
    try:
        system.script_prompt_handling = ScriptPromptHandling.LogPrompts  # noqa: F821
        log("INFO", "Prompt handling set to ScriptPromptHandling.LogPrompts")
    except Exception as exc:
        log("WARN", "Could not set script_prompt_handling: {}".format(exc))


try:
    _REPORTER_BASE = ExportReporter
except NameError:
    _REPORTER_BASE = object


def clear_readonly(path):
    if os.path.isfile(path):
        try:
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        except Exception:
            pass


def zip_project_outputs(target_dir, stem):
    zip_path = os.path.join(os.path.dirname(target_dir), stem + ".zip")
    added = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in sorted(os.listdir(target_dir)):
            low = fname.lower()
            if not low.endswith(KEEP_EXTS) or low.endswith("_extracted.project"):
                continue
            full = os.path.join(target_dir, fname)
            if os.path.isfile(full):
                zf.write(full, arcname=os.path.join(stem, fname))
                added += 1
    log("STEP", "Zipped {} file(s) -> {} ({})".format(added, zip_path, _file_info(zip_path)))
    return zip_path


def zip_all_outputs():
    master_zip = os.path.join(OUT_DIR, "all_exported_projects.zip")
    added = 0
    with zipfile.ZipFile(master_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(OUT_DIR):
            for fname in sorted(files):
                full = os.path.join(root, fname)
                if os.path.abspath(full) == os.path.abspath(master_zip):
                    continue
                low = fname.lower()
                if low.endswith("_extracted.project"):
                    continue
                if low.endswith(KEEP_EXTS) or fname == "batch_report.txt":
                    zf.write(full, arcname=os.path.relpath(full, OUT_DIR))
                    added += 1
    log("INFO", "Master archive ready: {} ({} files, {})".format(master_zip, added, _file_info(master_zip)))
    return master_zip


def process_file(src, idx, total, stats):
    rel_src = os.path.relpath(src, IN_DIR)
    name = os.path.basename(src)
    stem, ext = os.path.splitext(name)
    ext_low = ext.lower()
    t0 = time.time()

    log("INFO", "------------------------------------------------------------")
    log("INFO", "[{}/{}] START: {} ({})".format(idx, total, rel_src, _file_info(src)))

    rel_dir = os.path.relpath(os.path.dirname(src), IN_DIR)
    target_dir = (
        os.path.join(OUT_DIR, stem)
        if rel_dir == "."
        else os.path.join(OUT_DIR, rel_dir, stem)
    )

    proj = None
    succeeded = False
    is_zip = False
    try:
        _ensure_dir(target_dir)
        dst_proj = os.path.join(target_dir, stem + ".project")
        dst_export = os.path.join(target_dir, stem + ".export")
        dst_xml = os.path.join(target_dir, stem + ".xml")

        if ext_low == ".projectarchive":
            extract_proj = os.path.join(target_dir, stem + "_extracted.project")
            clear_readonly(extract_proj)
            log("STEP", "projects.open_archive -> {}".format(extract_proj))
            proj = projects.open_archive(  # noqa: F821
                src,
                extract_proj,
                overwrite=True,
                update_flags=VersionUpdateFlags.NoUpdates,  # noqa: F821
            )
        else:
            log("STEP", "projects.open -> {}".format(src))
            proj = projects.open(  # noqa: F821
                src,
                update_flags=VersionUpdateFlags.NoUpdates,  # noqa: F821
            )

        try:
            info = proj.get_project_info()
            if getattr(info, "released", False):
                log("STEP", "Clearing Project Information 'released' read-only flag")
                info.released = False
        except Exception as exc:
            log("DEBUG", "get_project_info().released check skipped: {}".format(exc))

        try:
            proj.disable_encryption()
        except Exception as exc:
            log("WARN", "disable_encryption() raised: {}".format(exc))

        clear_readonly(dst_proj)
        log("STEP", "proj.save_as -> {}".format(dst_proj))
        proj.save_as(dst_proj, password="")
        log("DEBUG", "Saved .project: {}".format(_file_info(dst_proj)))

        roots = proj.get_children(False)
        log("DEBUG", "Top-level children count: {}".format(len(roots)))

        try:
            log("STEP", "proj.export_native -> {}".format(dst_export))
            proj.export_native(roots, destination=dst_export, recursive=True)
            log("DEBUG", "Saved .export: {}".format(_file_info(dst_export)))
        except Exception as exc:
            log("WARN", "export_native failed: {}".format(exc))

        log("STEP", "proj.export_xml -> {}".format(dst_xml))
        if export_plcopen_xml(proj, roots, dst_xml, log, _REPORTER_BASE):
            stats["xml_ok"] += 1

        with open(dst_proj, "rb") as pf:
            is_zip = pf.read(4) == b"PK\x03\x04"
        if is_zip:
            stats["zip_ok"] += 1
        else:
            stats["non_zip"] += 1
        stats["ok"] += 1
        succeeded = True
    except Exception as exc:
        stats["skip"] += 1
        elapsed = time.time() - t0
        log("ERROR", "[{}/{}] SKIP in {:.2f}s | {} | {}".format(idx, total, elapsed, rel_src, exc))
        for tb_line in traceback.format_exc().splitlines():
            log("TRACE", tb_line)
    finally:
        if proj is not None:
            try:
                proj.close()
            except Exception as exc:
                log("WARN", "proj.close() raised: {}".format(exc))

    if succeeded:
        try:
            zip_project_outputs(target_dir, stem)
        except Exception as exc:
            log("WARN", "Per-project zip failed: {}".format(exc))
        elapsed = time.time() - t0
        log("OK", "[{}/{}] DONE in {:.2f}s | zip={} | {}".format(idx, total, elapsed, is_zip, rel_src))


def main():
    t_start = time.time()
    log("INFO", "============================================================")
    log("INFO", "CODESYS V3.5 batch export START")
    log("INFO", "Python : {}".format(sys.version.replace("\n", " ")))
    log("INFO", "IN_DIR : {}".format(IN_DIR))
    log("INFO", "OUT_DIR: {}".format(OUT_DIR))
    configure_prompts()

    out_abs = os.path.abspath(OUT_DIR)
    raw_targets = []
    for root, dirs, files in os.walk(IN_DIR):
        dirs[:] = sorted(
            d for d in dirs if os.path.abspath(os.path.join(root, d)) != out_abs
        )
        for fname in sorted(files):
            if os.path.splitext(fname)[1].lower() in (".project", ".projectarchive"):
                raw_targets.append(os.path.join(root, fname))

    raw_targets.sort(key=_target_sort_key)

    seen_hashes = {}
    targets = []
    dup_count = 0
    empty_count = 0
    for path in raw_targets:
        rel = os.path.relpath(path, IN_DIR)
        try:
            if os.path.getsize(path) == 0:
                empty_count += 1
                log("INFO", "SKIP-EMPTY (0 bytes): {}".format(rel))
                continue
            digest = _sha256(path)
        except Exception as exc:
            log("WARN", "Pre-check failed for {} ({}); keeping in queue".format(rel, exc))
            targets.append(path)
            continue
        if digest in seen_hashes:
            dup_count += 1
            log("INFO", "SKIP-DUP: {} == {} (sha256={})".format(rel, seen_hashes[digest], digest[:12]))
        else:
            seen_hashes[digest] = rel
            targets.append(path)

    log(
        "INFO",
        "Discovered {} candidate file(s): {} unique queued, {} duplicate(s) skipped, {} empty skipped".format(
            len(raw_targets), len(targets), dup_count, empty_count
        ),
    )

    stats = {
        "ok": 0, "zip_ok": 0, "non_zip": 0, "xml_ok": 0,
        "skip": 0, "dup": dup_count, "empty": empty_count,
    }
    for i, path in enumerate(targets, 1):
        process_file(path, i, len(targets), stats)

    total_elapsed = time.time() - t_start
    log("INFO", "============================================================")
    log(
        "INFO",
        (
            "SUMMARY: scanned={} unique={} dup_skipped={} empty_skipped={} "
            "ok={} (zip={} non_zip={} xml={}) skip={} elapsed={:.2f}s"
        ).format(
            len(raw_targets), len(targets), stats["dup"], stats["empty"],
            stats["ok"], stats["zip_ok"], stats["non_zip"], stats["xml_ok"],
            stats["skip"], total_elapsed,
        ),
    )

    try:
        zip_all_outputs()
    except Exception as exc:
        log("WARN", "Master zip failed: {}".format(exc))

    log("INFO", "CODESYS V3.5 batch export END")


main()
