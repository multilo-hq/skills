"""A skill's test cases and results, in the Agent Skills format.

    python evals.py check <skill folder>        list the test cases; exit 1 on a problem
    python evals.py convert <skill folder>      write evals/evals.json from older forms
    python evals.py benchmark <iteration dir>   grading.json + timing.json -> benchmark.json

The format is agentskills.io's (skill-creation/evaluating-skills):

    <skill>/evals/evals.json
      {"skill_name": "...", "evals": [{"id": 1, "prompt": "...",
        "expected_output": "...", "files": ["evals/files/x.csv"],
        "assertions": ["...", "..."]}]}
    <skill>-workspace/iteration-<N>/eval-<name>/<config>/
        outputs/  timing.json {"total_tokens", "duration_ms"}
        grading.json {"assertion_results": [{"text", "passed", "evidence"}],
                      "summary": {"passed", "failed", "total", "pass_rate"}}
    <skill>-workspace/iteration-<N>/benchmark.json {"run_summary": {...}}

Read as well, so older tests keep working:
  - "expectations" in place of "assertions" (an earlier skill-creator schema);
  - case folders, evals/<case>/prompt.md or case.yaml (the
    plugin-eval case-folder layout, which Multilo's skill-creator wrote before):
    the body (or `execution.prompt`) is the prompt, `expected_outcome` the
    expected output, files/ the input files, and every grader an assertion:
    `llm` and `baseline` by their criteria; `regex`, `tool_used`,
    `tool_order` and `file_exists` as an exact check (pattern, tool, counts,
    path), written so the grader can verify it with a script. case.yaml needs
    PyYAML; without it `check` says so.
`convert` writes those into evals.json and leaves the folders in place, so
tools that read that layout still can. Stdlib only.
"""
import json
import math
import os
import re
import sys


def _front(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)(.*)$", text, re.S)
    if not m:
        return {}, text.strip()
    try:
        import yaml  # optional: nested fields (`target: {source: file, path: x}`)
        data = yaml.safe_load(m.group(1))
        if isinstance(data, dict):
            return data, m.group(2).strip()
    except Exception:
        pass
    fields = {}
    for line in m.group(1).split("\n"):
        km = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if km:
            v = km.group(2).strip()
            # Quoted as YAML quotes it: "…" takes \\ and \" escapes, '…' takes ''.
            if len(v) >= 2 and v[0] == v[-1] == '"':
                v = re.sub(r'\\(["\\/])', r"\1", v[1:-1])
            elif len(v) >= 2 and v[0] == v[-1] == "'":
                v = v[1:-1].replace("''", "'")
            fields[km.group(1)] = v
    return fields, m.group(2).strip()


_TARGETS = {"last_message": "the final response", "trace": "the run's transcript",
            "files": "the paths of the files the run created", "mock_calls": "the calls made to the mocked MCP servers"}


def _target(t):
    if isinstance(t, dict) and t.get("source") == "file" and t.get("path"):
        return f"the file {t['path']}"
    if isinstance(t, str) and t.strip().startswith("{"):
        pm = re.search(r"path\s*:\s*([^,}]+)", t)
        if pm:
            return f"the file {pm.group(1).strip()}"
    return _TARGETS.get(str(t or "last_message").strip(), "the final response")


def _int(v, default=None):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def _tool_ref(v):
    if isinstance(v, dict):
        im = v.get("input_match")
        return f"`{v.get('tool', '')}`" + (f" (with input matching /{im}/)" if im else "")
    return f"`{str(v or '').strip()}`"


def grader_assertion(g, body=""):
    """One case-folder grader as an assertion the grader can check.

    The machine checks keep their exact pattern, tool, counts and path, so a
    grading script can verify them; `arm: with-only` is said too (such a
    grader is not scored in a with/without comparison)."""
    kind = str(g.get("type", "llm")).strip()
    text = ""
    if kind == "llm":
        crit = str(g.get("criteria") or body or "").strip()
        if crit:
            focus = g.get("focus")
            text = crit if not focus or focus == "last_message" else f"{crit} (judged on {_target(focus)})"
    elif kind == "regex":
        pat = str(g.get("pattern") or body or "").strip()
        if pat:
            flags = str(g.get("flags") or "").strip()
            rx = f"/{pat}/{flags}"
            match = str(g.get("match") or "contains").strip()
            where = _target(g.get("target"))
            if match == "not_contains":
                text = f"{where[0].upper() + where[1:]} has no match for the regular expression {rx}."
            elif match.startswith("count:"):
                text = f"{where[0].upper() + where[1:]} has exactly {match.split(':', 1)[1].strip()} matches for the regular expression {rx}."
            else:
                text = f"{where[0].upper() + where[1:]} has a match for the regular expression {rx}."
    elif kind == "tool_used":
        tool = str(g.get("tool") or "").strip()
        if tool:
            lo = _int(g.get("min"), 1)
            hi = _int(g.get("max"))
            im = g.get("input_match")
            what = f"The `{tool}` tool" + (f" (with input matching /{im}/)" if im else "")
            if lo == 0 and hi == 0:
                text = f"{what} is never called."
            elif hi is not None and lo == hi:
                text = f"{what} is called exactly {lo} time{'s' if lo != 1 else ''}."
            elif hi is not None:
                text = f"{what} is called between {lo} and {hi} times."
            else:
                text = f"{what} is called at least {lo} time{'s' if lo != 1 else ''}."
    elif kind == "tool_order":
        if g.get("before") and g.get("after"):
            text = f"{_tool_ref(g['before'])} is called, and its first call comes before the first call of {_tool_ref(g['after'])}."
    elif kind == "file_exists":
        pth = str(g.get("path") or "").strip()
        if pth:
            gone = str(g.get("exists", "true")).strip().lower() in ("false", "no", "0")
            text = f"No file matching `{pth}` is created by the run." if gone else f"The run creates a file matching `{pth}`."
    elif kind == "baseline":
        ref = str(g.get("baseline_file") or "").strip()
        crit = str(g.get("criteria") or body or "").strip()
        if ref:
            text = f"The run is at least as good as the reference run in {ref}" + (f": {crit}" if crit else ".")
    if text and str(g.get("arm") or "").strip() == "with-only":
        text += " (Shows the skill was used; not scored when comparing with and without the skill.)"
    return text


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _strings(value):
    return [str(x).strip() for x in value if str(x).strip()] if isinstance(value, list) else []


def from_json(skill):
    """evals/evals.json, with "expectations" read as "assertions"."""
    path = os.path.join(skill, "evals", "evals.json")
    if not os.path.isfile(path):
        return None, []
    try:
        data = json.loads(_read(path))
    except ValueError as e:
        return None, [f"evals/evals.json is not valid JSON: {e}"]
    if not isinstance(data, dict) or not isinstance(data.get("evals"), list):
        return None, ['evals/evals.json needs an "evals" list']
    cases, problems, seen, next_id = [], [], set(), 1
    for n, raw in enumerate(data["evals"], 1):
        if not isinstance(raw, dict) or not str(raw.get("prompt", "")).strip():
            problems.append(f"eval {n} has no prompt")
            continue
        cid = raw.get("id") if isinstance(raw.get("id"), int) else next_id
        if cid in seen:
            problems.append(f"eval id {cid} is used twice")
        seen.add(cid)
        next_id = max(next_id, cid + 1)
        case = {"id": cid, "prompt": str(raw["prompt"]).strip()}
        if str(raw.get("expected_output", "")).strip():
            case["expected_output"] = str(raw["expected_output"]).strip()
        files = _strings(raw.get("files"))
        for f in files:
            if not os.path.exists(os.path.join(skill, f)):
                problems.append(f"eval {cid}: input file {f} is not in the skill folder")
        if files:
            case["files"] = files
        assertions = _strings(raw.get("assertions")) or _strings(raw.get("expectations"))
        if assertions:
            case["assertions"] = assertions
        cases.append(case)
    return {"skill_name": str(data.get("skill_name") or os.path.basename(os.path.abspath(skill))), "evals": cases}, problems


def from_folders(skill):
    """Case folders, evals/<case>/prompt.md (the plugin-eval case-folder layout)."""
    base = os.path.join(skill, "evals")
    cases = []
    if not os.path.isdir(base):
        return cases
    for name in sorted(os.listdir(base)):
        folder = os.path.join(base, name)
        prompt_md = os.path.join(folder, "prompt.md")
        if not os.path.isfile(prompt_md) and not os.path.isfile(os.path.join(folder, "case.yaml")):
            continue
        meta, body = _front(_read(prompt_md)) if os.path.isfile(prompt_md) else ({}, "")
        inline = []
        case_yaml = os.path.join(folder, "case.yaml")
        if os.path.isfile(case_yaml):
            try:
                import yaml
                y = yaml.safe_load(_read(case_yaml)) or {}
            except ImportError:
                y = None
            except Exception:
                y = {}
            if isinstance(y, dict):
                meta = {**y, **meta}
                body = body or str((y.get("execution") or {}).get("prompt") or "").strip()
                inline = [g for g in (y.get("graders") or []) if isinstance(g, dict)]
        if not body:
            continue
        case = {"name": name, "prompt": body}
        if meta.get("expected_outcome"):
            case["expected_output"] = str(meta["expected_outcome"]).strip()
        graders = os.path.join(folder, "graders")
        assertions = []
        for g in inline:
            a = grader_assertion(g, str(g.get("criteria") or ""))
            if a:
                assertions.append(a)
        if os.path.isdir(graders):
            for g in sorted(os.listdir(graders)):
                if g.endswith(".md"):
                    gm, gb = _front(_read(os.path.join(graders, g)))
                    a = grader_assertion(gm, gb)
                    if a:
                        assertions.append(a)
        if assertions:
            case["assertions"] = assertions
        files = os.path.join(folder, "files")
        if os.path.isdir(files):
            case["files"] = sorted(
                os.path.relpath(os.path.join(r, f), skill).replace(os.sep, "/")
                for r, _, fs in os.walk(files) for f in fs)
        cases.append(case)
    return cases


def load(skill):
    """Every test case of a skill: evals.json first, then folders it does not already have."""
    data, problems = from_json(skill)
    data = data or {"skill_name": os.path.basename(os.path.abspath(skill)), "evals": []}
    have = {c["prompt"] for c in data["evals"]}
    next_id = max([c["id"] for c in data["evals"]] + [0]) + 1
    old = []
    for c in from_folders(skill):
        if c["prompt"] in have:
            continue
        case = {"id": next_id, **{k: v for k, v in c.items() if k != "name"}}
        next_id += 1
        data["evals"].append(case)
        old.append(c["name"])
    return data, problems, old


def cmd_check(skill):
    data, problems, old = load(skill)
    if not data["evals"]:
        problems.append("no test cases: write evals/evals.json")
    for c in data["evals"]:
        line = f'{c["id"]}. {c["prompt"][:70]}'
        line += f' ({len(c.get("assertions", []))} assertions)' if c.get("assertions") else " (no assertions yet)"
        print(line)
    if old:
        print(f"read from older case folders: {', '.join(old)} (run `convert` to write them into evals.json)")
    base = os.path.join(skill, "evals")
    yamls = [n for n in (sorted(os.listdir(base)) if os.path.isdir(base) else [])
             if os.path.isfile(os.path.join(base, n, "case.yaml"))]
    if yamls:
        try:
            import yaml  # noqa: F401
        except ImportError:
            problems.append(f"case.yaml in {', '.join(yamls)} needs PyYAML to read (pip install pyyaml)")
    for p in problems:
        print(f"problem: {p}")
    return 1 if problems else 0


def cmd_convert(skill):
    data, problems, old = load(skill)
    if problems:
        for p in problems:
            print(f"problem: {p}")
        return 1
    if not old:
        print("nothing to convert")
        return 0
    path = os.path.join(skill, "evals", "evals.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
    print(f"wrote evals/evals.json with {len(data['evals'])} cases ({', '.join(old)} added)")
    return 0


def _stats(values):
    if not values:
        return {"mean": 0.0, "stddev": 0.0}
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / (len(values) - 1) if len(values) > 1 else 0.0
    return {"mean": round(mean, 4), "stddev": round(math.sqrt(var), 4)}


def _grading(path):
    """pass rate of one run's grading.json; "expectations" read as "assertion_results"."""
    try:
        g = json.loads(_read(path))
    except (OSError, ValueError):
        return None
    s = g.get("summary") or {}
    if isinstance(s.get("pass_rate"), (int, float)):
        return float(s["pass_rate"])
    results = g.get("assertion_results") or g.get("expectations") or []
    return sum(1 for r in results if r.get("passed")) / len(results) if results else None


def cmd_benchmark(iteration):
    configs = {}
    for case in sorted(os.listdir(iteration)):
        case_dir = os.path.join(iteration, case)
        if not os.path.isdir(case_dir):
            continue
        for config in sorted(os.listdir(case_dir)):
            run = os.path.join(case_dir, config)
            rate = _grading(os.path.join(run, "grading.json"))
            if rate is None:
                continue
            c = configs.setdefault(config, {"pass_rate": [], "time_seconds": [], "tokens": [], "cases": {}})
            c["pass_rate"].append(rate)
            c["cases"][case] = rate
            try:
                t = json.loads(_read(os.path.join(run, "timing.json")))
                if isinstance(t.get("duration_ms"), (int, float)):
                    c["time_seconds"].append(t["duration_ms"] / 1000)
                if isinstance(t.get("total_tokens"), (int, float)):
                    c["tokens"].append(t["total_tokens"])
            except (OSError, ValueError):
                pass
    if not configs:
        print("no grading.json found under eval-*/<config>/")
        return 1
    summary = {k: {m: _stats(v[m]) for m in ("pass_rate", "time_seconds", "tokens")} for k, v in configs.items()}
    base = next((k for k in ("without_skill", "old_skill") if k in summary), None)
    if "with_skill" in summary and base:
        summary["delta"] = {m: round(summary["with_skill"][m]["mean"] - summary[base][m]["mean"], 4)
                            for m in ("pass_rate", "time_seconds", "tokens")}
    out = os.path.join(iteration, "benchmark.json")
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"run_summary": summary}, f, indent=2)
        f.write("\n")
    os.replace(tmp, out)
    names = sorted({c for v in configs.values() for c in v["cases"]})
    cols = [k for k in ("with_skill", base) if k] or sorted(configs)
    print("| Test | " + " | ".join(cols) + " |")
    print("|---|" + "---|" * len(cols))
    for n in names:
        cells = [f'{configs[k]["cases"][n]:.0%}' if n in configs.get(k, {}).get("cases", {}) else "-" for k in cols]
        print(f"| {n} | " + " | ".join(cells) + " |")
    if "delta" in summary:
        print(f'pass rate {summary["with_skill"]["pass_rate"]["mean"]:.0%} with the skill, '
              f'{summary[base]["pass_rate"]["mean"]:.0%} without (delta {summary["delta"]["pass_rate"]:+.0%})')
    try:
        shown = os.path.relpath(out)
    except ValueError:  # Windows: `out` is on another drive than the cwd (no relative path exists)
        shown = os.path.abspath(out)
    print(f"wrote {shown}")
    return 0


def main(argv):
    if len(argv) != 3 or argv[1] not in ("check", "convert", "benchmark") or not os.path.isdir(argv[2]):
        print(__doc__.split("\n\n")[1])
        return 2
    return {"check": cmd_check, "convert": cmd_convert, "benchmark": cmd_benchmark}[argv[1]](argv[2])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
