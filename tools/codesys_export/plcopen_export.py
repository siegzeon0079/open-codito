# -*- coding: utf-8 -*-
"""Populated PLCopenXML export helpers for CODESYS V3.5 Scripting API (IronPython)."""
from __future__ import print_function

import os

SKIP_XML_ROOT_NAMES = set([
    "project settings",
    "project information",
    "library manager",
])


def _safe_name(obj):
    try:
        return (obj.get_name() or "").strip()
    except Exception:
        return ""


def _xml_counts(path):
    if not os.path.isfile(path):
        return (0, 0, 0, 0, 0)
    size = os.path.getsize(path)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else raw
    except Exception:
        return (size, 0, 0, 0, 0)
    low = text.lower()
    pous = low.count("<pou ") + low.count("<pou>")
    dtypes = low.count("<datatype ") + low.count("<datatype>")
    gvls = low.count("<globalvars")
    tasks = low.count("<task ") + low.count("<task>")
    return (size, pous, dtypes, gvls, tasks)


def _xml_is_populated(counts):
    size, pous, dtypes, gvls, tasks = counts
    return size > 0 and (pous + dtypes + gvls + tasks) > 0


def _make_reporter(log_fn, reporter_base):
    class _XmlReporter(reporter_base):
        def __init__(self):
            self.errors = 0
            self.warnings = 0
            self.nonexportable_count = 0

        def error(self, obj, message=None):
            self.errors += 1
            if message is None:
                log_fn("WARN", "PLCopenXML error: {}".format(obj))
            else:
                log_fn("WARN", "PLCopenXML error on {}: {}".format(obj, message))

        def warning(self, obj, message=None):
            self.warnings += 1

        def nonexportable(self, obj=None):
            self.nonexportable_count += 1

        @property
        def aborting(self):
            return False


    return _XmlReporter()


def _try_export_xml_objects(proj, objects, dst_xml, log_fn, reporter_base):
    if not objects:
        return (False, None, None, ["empty object list"])
    reporter = _make_reporter(log_fn, reporter_base)
    attempts = [
        ("sp9-6 (reporter, objects, path, rec, folders, plaintext)",
         lambda: proj.export_xml(reporter, objects, dst_xml, True, True, True)),
        ("sp9-5 (objects, path, rec, folders, plaintext)",
         lambda: proj.export_xml(objects, dst_xml, True, True, True)),
        ("sp2-5 (reporter, objects, path, rec, folders)",
         lambda: proj.export_xml(reporter, objects, dst_xml, True, True)),
        ("legacy-4 (reporter, objects, path, rec)",
         lambda: proj.export_xml(reporter, objects, dst_xml, True)),
    ]
    last_errors = []
    for label, fn in attempts:
        try:
            if os.path.isfile(dst_xml):
                try:
                    os.remove(dst_xml)
                except Exception:
                    pass
            res = fn()
            if os.path.isfile(dst_xml) and os.path.getsize(dst_xml) > 0:
                return (True, label, reporter, last_errors)
            if isinstance(res, str) and len(res) > 0:
                with open(dst_xml, "wb") as xf:
                    xf.write(res.encode("utf-8") if not isinstance(res, bytes) else res)
                return (True, label + " [ret]", reporter, last_errors)
            last_errors.append("{}: output file empty/missing".format(label))
        except Exception as exc:
            last_errors.append("{}: {}".format(label, exc))
    return (False, None, reporter, last_errors)


def _collect_xml_fallback_targets(roots):
    apps = []
    other_roots = []

    def _walk_for_apps(node):
        found_here = False
        if getattr(node, "is_application", False) or _safe_name(node).lower() == "application":
            apps.append(node)
            return True
        try:
            children = node.get_children(False)
        except Exception:
            return False

        for ch in children:
            if _walk_for_apps(ch):
                found_here = True
        return found_here

    for root_obj in roots:
        has_app = _walk_for_apps(root_obj)
        if (
            not has_app
            and not getattr(root_obj, "is_device", False)
            and _safe_name(root_obj).lower() not in SKIP_XML_ROOT_NAMES
        ):
            other_roots.append(root_obj)

    app_children = []
    for app in apps:
        try:
            children = app.get_children(False)
        except Exception:
            continue
        for ch in children:
            if _safe_name(ch).lower() not in SKIP_XML_ROOT_NAMES:
                app_children.append(ch)

    return (apps + other_roots, app_children + other_roots)


def export_plcopen_xml(proj, roots, dst_xml, log_fn, reporter_base=object):
    """Export populated PLCopenXML using 3-tier + per-child fallback."""
    app_targets, app_children = _collect_xml_fallback_targets(roots)
    tiers = [
        ("full-roots", list(roots)),
        ("app-subtree", app_targets),
        ("app-children", app_children),
    ]

    all_errors = []
    for tier_name, objs in tiers:
        if not objs:
            continue
        ok, label, reporter, errs = _try_export_xml_objects(
            proj, objs, dst_xml, log_fn, reporter_base
        )
        if ok:
            counts = _xml_counts(dst_xml)
            size, pous, dtypes, gvls, tasks = counts
            if _xml_is_populated(counts):
                log_fn(
                    "DEBUG",
                    (
                        "Saved .xml via [{}/{}]: {} bytes "
                        "(pous={} dtypes={} gvls={} tasks={} err={} warn={} nonexp={})"
                    ).format(
                        tier_name, label, size, pous, dtypes, gvls, tasks,
                        reporter.errors if reporter else 0,
                        reporter.warnings if reporter else 0,
                        reporter.nonexportable_count if reporter else 0,
                    ),
                )
                return True
            log_fn(
                "DEBUG",
                "Tier [{}] produced empty PLCopenXML shell ({} bytes); trying next fallback".format(
                    tier_name, size
                ),
            )
            all_errors.append("{}: empty PLCopenXML shell ({} bytes)".format(tier_name, size))
        elif errs:
            all_errors.append("{}: {}".format(tier_name, errs[0]))

    if app_children:
        probe_xml = dst_xml + ".probe"
        good_children = []
        skipped_names = []
        for ch in app_children:
            ok, _, _, _ = _try_export_xml_objects(proj, [ch], probe_xml, log_fn, reporter_base)
            if ok and _xml_is_populated(_xml_counts(probe_xml)):
                good_children.append(ch)
            else:
                skipped_names.append(_safe_name(ch) or "?")
        if os.path.isfile(probe_xml):
            try:
                os.remove(probe_xml)
            except Exception:
                pass
        if good_children:
            ok, label, _, errs = _try_export_xml_objects(
                proj, good_children, dst_xml, log_fn, reporter_base
            )
            if ok and _xml_is_populated(_xml_counts(dst_xml)):
                size, pous, dtypes, gvls, tasks = _xml_counts(dst_xml)
                log_fn(
                    "DEBUG",
                    (
                        "Saved .xml via [filtered-children/{}]: {} bytes "
                        "(pous={} dtypes={} gvls={} tasks={} skipped={})"
                    ).format(
                        label, size, pous, dtypes, gvls, tasks, ",".join(skipped_names)
                    ),
                )
                return True
            if errs:
                all_errors.append("filtered-children: {}".format(errs[0]))

    if os.path.isfile(dst_xml):
        try:
            os.remove(dst_xml)
        except Exception:
            pass

    log_fn("WARN", "export_xml produced no populated PLCopenXML:")
    for err in all_errors:
        log_fn("WARN", "  - {}".format(err))
    return False
