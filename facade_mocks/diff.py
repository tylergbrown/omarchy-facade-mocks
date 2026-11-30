"""Diff a Facade Mocks recording against a real Omarchy recording (both made by probe/)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# The probe's event names -> which object produced them (order is compared per object)
EVENT_SOURCES = [
    (re.compile(r"^(started|runningChanged|split\.|collector\.|exited)"), "process"),
    (re.compile(r"^re\."), "restart-process"),
    (re.compile(r"^writer\."), "writer FileView"),
    (re.compile(r"^watcher\."), "watcher FileView"),
    (re.compile(r"^missing\."), "missing-file FileView"),
    (re.compile(r"^step"), "timers"),
]


@dataclass
class Finding:
    level: str          # "FAIL" | "documented" | "info"
    area: str           # shapes / behaviour / events / lifecycle
    path: str
    message: str


@dataclass
class Report:
    findings: list = field(default_factory=list)
    compared: dict = field(default_factory=dict)

    def add(self, *a):
        self.findings.append(Finding(*a))

    @property
    def failures(self):
        return [f for f in self.findings if f.level == "FAIL"]

    def ok(self):
        return not self.failures


def load_deviations(path):
    if not path or not Path(path).exists():
        return []
    return json.loads(Path(path).read_text()).get("deviations", [])


def _documented(devs, area, path):
    for d in devs:
        if d.get("area") == area and re.fullmatch(d["path"], path):
            return d
    return None


def _diff_desc(real, mock, path, rep, devs, counters):
    rt, mt = real.get("t"), mock.get("t")
    counters["members"] += 1
    if rt != mt:
        d = _documented(devs, "shapes", path)
        rep.add("documented" if d else "FAIL", "shapes", path,
                f"kind differs: real {rt}, mock {mt}" + (f" ({d['reason']})" if d else ""))
        return
    if "v" in real and real.get("v") != mock.get("v"):
        counters["value_diffs"] += 1
        rep.add("info", "values", path, f"value: real {json.dumps(real.get('v'))[:60]}, mock {json.dumps(mock.get('v'))[:60]}")
    if "m" in real and "m" in mock:
        _diff_members(real["m"], mock["m"], path, rep, devs, counters)


def _diff_members(rm, mm, path, rep, devs, counters):
    rnames = {k for k in rm if not k.startswith("__fm")}
    mnames = {k for k in mm if not k.startswith("__fm")}
    for k in sorted(rnames - mnames):
        p = f"{path}.{k}"
        d = _documented(devs, "shapes", p)
        rep.add("documented" if d else "FAIL", "shapes", p, "missing in mock" + (f" ({d['reason']})" if d else ""))
    for k in sorted(mnames - rnames):
        p = f"{path}.{k}"
        d = _documented(devs, "shapes", p)
        rep.add("documented" if d else "FAIL", "shapes", p, "extra in mock (not in real API)" + (f" ({d['reason']})" if d else ""))
    for k in sorted(rnames & mnames):
        _diff_desc(rm[k], mm[k], f"{path}.{k}", rep, devs, counters)


def _source(ev):
    for rx, name in EVENT_SOURCES:
        if rx.search(ev):
            return name
    return "other"


def _apply_event_deviations(seq, devs, source):
    out = list(seq)
    for d in devs:
        if d.get("area") != "events" or d.get("source") != source:
            continue
        a, b = re.compile(d["real"][0]), re.compile(d["real"][1])
        # mock has the pair swapped relative to real: normalize the mock side to real order
        for i in range(len(out) - 1):
            if b.fullmatch(out[i]) and a.fullmatch(out[i + 1]):
                out[i], out[i + 1] = out[i + 1], out[i]
    return out


def diff(real: dict, mock: dict, deviations=()) -> Report:
    rep = Report()
    devs = list(deviations)
    counters = {"members": 0, "value_diffs": 0}
    # shapes
    for key in sorted(real["shapes"]):
        if key not in mock["shapes"]:
            rep.add("FAIL", "shapes", key, "facade not recorded under mocks")
            continue
        _diff_desc(real["shapes"][key], mock["shapes"][key], key, rep, devs, counters)
    rep.compared["facades"] = len(real["shapes"])
    rep.compared["members"] = counters["members"]
    rep.compared["value_diffs_info"] = counters["value_diffs"]
    # behaviour
    rb, mb = real.get("behaviour", {}), mock.get("behaviour", {})
    for k in sorted(rb):
        if k not in mb:
            rep.add("FAIL", "behaviour", k, "case missing under mocks")
        elif rb[k] != mb[k]:
            d = _documented(devs, "behaviour", k)
            rep.add("documented" if d else "FAIL", "behaviour", k,
                    f"real {json.dumps(rb[k])[:80]} vs mock {json.dumps(mb[k])[:80]}" + (f" ({d['reason']})" if d else ""))
    rep.compared["behaviour_cases"] = len(rb)
    # events, per source
    rs, ms = {}, {}
    for e in real.get("events", []):
        rs.setdefault(_source(e), []).append(e)
    for e in mock.get("events", []):
        ms.setdefault(_source(e), []).append(e)
    for src in sorted(set(rs) | set(ms)):
        r, m = rs.get(src, []), ms.get(src, [])
        mn = _apply_event_deviations(m, devs, src)
        if r != mn:
            rep.add("FAIL", "events", src, f"real {r} vs mock {m}")
        elif mn != m:
            d = [d for d in devs if d.get("area") == "events" and d.get("source") == src][0]
            rep.add("documented", "events", src, d["reason"])
    rep.compared["event_sources"] = len(set(rs) | set(ms))
    rep.compared["events"] = len(real.get("events", []))
    # lifecycle
    rl, ml = real.get("lifecycle", {}), mock.get("lifecycle", {})
    if rl.get("atCompleted") != ml.get("atCompleted"):
        rep.add("FAIL", "lifecycle", "atCompleted", f"real {rl.get('atCompleted')} vs mock {ml.get('atCompleted')}")
    ra, ma = rl.get("atRecord", {}), ml.get("atRecord", {})
    for k in ("barIsNull", "moduleName", "settings"):
        if ra.get(k) != ma.get(k):
            rep.add("FAIL", "lifecycle", f"atRecord.{k}", f"real {ra.get(k)} vs mock {ma.get(k)}")
    for k in ("barChanges", "settingsChanges", "moduleNameChanges"):
        if ra.get(k) != ma.get(k):
            rep.add("info", "lifecycle", f"atRecord.{k}", f"real {ra.get(k)} vs mock {ma.get(k)} (injection count)")
    return rep


def render_text(rep: Report, real_meta=None, verbose=False) -> str:
    lines = []
    if real_meta:
        lines.append("Real recording: Omarchy " + ", ".join(f"{k} {v}" for k, v in real_meta.items()))
    c = rep.compared
    lines.append(f"Compared {c.get('facades')} facades / {c.get('members')} members, {c.get('behaviour_cases')} behaviour "
                 f"cases, {c.get('events')} events in {c.get('event_sources')} sources, plus injection lifecycle.")
    by = {"FAIL": [], "documented": [], "info": []}
    for f in rep.findings:
        by[f.level].append(f)
    lines.append(f"Result: {'MATCH' if rep.ok() else 'MISMATCH'} - {len(by['FAIL'])} failures, "
                 f"{len(by['documented'])} documented deviations, {len(by['info'])} informational differences "
                 f"({c.get('value_diffs_info', 0)} of them theme/sandbox values)")
    for level in ("FAIL", "documented"):
        if by[level]:
            lines.append(f"\n{level}:")
            for f in by[level]:
                lines.append(f"  [{f.area}] {f.path}: {f.message}")
    infos = [f for f in by["info"] if f.area != "values" or verbose]
    if infos:
        lines.append("\ninfo:")
        for f in infos:
            lines.append(f"  [{f.area}] {f.path}: {f.message}")
    return "\n".join(lines)


def render_markdown(rep: Report, real_meta=None) -> str:
    out = ["# Facade Mocks vs real Omarchy", ""]
    if real_meta:
        out.append("Real recording: " + ", ".join(f"{k} **{v}**" for k, v in real_meta.items()))
        out.append("")
    c = rep.compared
    out.append(f"**Result: {'MATCH' if rep.ok() else 'MISMATCH'}** — {len(rep.failures)} failures. Compared "
               f"{c.get('facades')} facades ({c.get('members')} members), {c.get('behaviour_cases')} behaviour cases, "
               f"{c.get('events')} events in {c.get('event_sources')} sources, and the injection lifecycle.")
    out.append("")
    for level, title in (("FAIL", "Failures"), ("documented", "Documented deviations"), ("info", "Informational")):
        rows = [f for f in rep.findings if f.level == level and (level != "info" or f.area != "values")]
        if level == "info":
            nvals = len([f for f in rep.findings if f.level == "info" and f.area == "values"])
        if rows or level == "info":
            out.append(f"## {title}")
            out.append("")
            for f in rows:
                out.append(f"- `[{f.area}] {f.path}` — {f.message}")
            if level == "info":
                out.append(f"- {nvals} property values differ (theme colours, sandbox paths, label widths): shapes "
                           "and kinds are what is compared; values are listed with `fmock diff --verbose`.")
            out.append("")
    return "\n".join(out)
