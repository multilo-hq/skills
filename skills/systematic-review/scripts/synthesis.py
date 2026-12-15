"""synthesis.py — extraction, risk of bias, meta-analysis and certainty, on review.py's record.

    python synthesis.py form set FILE [--lock] | lock | show
    python synthesis.py work --stage study            what is still to do, as worker prompts
    python synthesis.py task --stage study --id ID --worker A|B
    python synthesis.py save --stage study --id ID --worker A 'FIELD=VALUE ## QUOTE' 'D1=low ## QUOTE ## WHY' ...
    python synthesis.py save --stage extract --id ID --worker A 'FIELD=VALUE ## QUOTE' ...
    python synthesis.py save --stage rob --id ID --worker A 'D1=low ## QUOTE ## WHY' ...
    python synthesis.py conflicts --stage extract|rob
    python synthesis.py resolve --stage extract --id ID --field F --value V --why TEXT [--override]
    python synthesis.py resolve --stage rob --id ID --field D1 --value low --why TEXT
    python synthesis.py rob-assign ID TOOL
    python synthesis.py rob-show                      every draft judgement with its quote
    python synthesis.py rob-confirm ID [--overall LEVEL --why TEXT]
    python synthesis.py rob-plot
    python synthesis.py table
    python synthesis.py meta OUTCOME [--model random|fixed] [--tau REML|DL] [--subgroup FIELD]
                         [--exclude-high-rob] [--leave-one-out]
    python synthesis.py grade set OUTCOME FILE | confirm OUTCOME | table
    python synthesis.py status
    python synthesis.py report
    python synthesis.py evidence [--from N]          the included studies, paged, to write the review from
    python synthesis.py narrative set NAME FILE | list | remove NAME   a written section, saved only when every
                         citation, quote and number checks out (summary, discussion, limitations, or a theme)
    python synthesis.py final                         report.md + report.docx + review.xlsx + PRISMA, always;
                         marked DRAFT with what is still open

Run from the project folder, after review.py has finished screening. Nothing here
calls a model. The workers read the papers; every statistic comes from this script,
and from the checked values in the record, never from a number typed in chat.

Random-effects defaults follow the Cochrane Handbook's current chapter 10: REML for
tau-squared, Hartung-Knapp intervals when tau-squared is above zero and there are
more than two studies, otherwise Wald. Results are tested against R's metafor.

Exit 0 = done, 1 = failed or refused, 2 = bad usage.
"""

import csv
import glob
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review as R  # noqa: E402

SELF = os.path.abspath(__file__)

FORM = os.path.join(R.ROOT, "extraction", "form.json")
EX_DIR = os.path.join(R.ROOT, "extraction")
ROB_DIR = os.path.join(R.ROOT, "risk-of-bias")
META_DIR = os.path.join(R.ROOT, "meta-analysis")
GRADE = os.path.join(R.ROOT, "grade.json")
NOT_REPORTED = "NR"
WORKERS = R.SCREENERS
Z95 = 1.959963984540054
RATIO = {"RR", "OR", "HR"}
OUTCOME_FIELDS = {
    "binary": ["events_i", "n_i", "events_c", "n_c"],
    "continuous": ["mean_i", "sd_i", "n_i", "mean_c", "sd_c", "n_c"],
    "generic": ["effect", "ci_lo", "ci_hi"],
}
MEASURES = {"binary": {"RR", "OR", "RD"}, "continuous": {"MD", "SMD"}, "generic": {"RR", "OR", "HR", "MD", "SMD", "RD"}}

# Names and short paraphrased guides only. The official tools' wording is licensed
# by their authors, so the researcher works from the official documents for the
# signalling questions.
TOOLS = {
    "rob2": {"name": "RoB 2 (randomised trials)", "levels": ["low", "some", "high"], "labels": {"low": "Low", "some": "Some concerns", "high": "High"}, "domains": [
        ("D1", "Randomisation process", "Was the sequence random and concealed? Do baseline differences suggest a problem?"),
        ("D2", "Deviations from intended interventions", "Did participants or staff know the assignment, and did that change care in a way that could affect the result?"),
        ("D3", "Missing outcome data", "Were data available for nearly everyone? If not, could missingness depend on the true outcome?"),
        ("D4", "Measurement of the outcome", "Was the measure appropriate and the same across groups? Could knowing the assignment affect it?"),
        ("D5", "Selection of the reported result", "Was there a pre-specified plan? Could this result have been picked from several?")]},
    "robins-i": {"name": "ROBINS-I (non-randomised studies)", "levels": ["low", "moderate", "serious", "critical", "ni"],
                 "labels": {"low": "Low", "moderate": "Moderate", "serious": "Serious", "critical": "Critical", "ni": "No information"}, "domains": [
        ("D1", "Confounding", "Were the important confounders measured and controlled?"),
        ("D2", "Selection of participants", "Was entry into the study related to both intervention and outcome?"),
        ("D3", "Classification of interventions", "Were intervention groups clearly defined, and recorded at the start?"),
        ("D4", "Deviations from intended interventions", "Were there deviations beyond usual practice that were unbalanced?"),
        ("D5", "Missing data", "Were outcome data available for nearly all participants, in similar proportions?"),
        ("D6", "Measurement of outcomes", "Could measurement have been affected by knowing the intervention received?"),
        ("D7", "Selection of the reported result", "Could this result have been picked from several measurements or analyses?")]},
    "quadas-2": {"name": "QUADAS-2 (diagnostic accuracy)", "levels": ["low", "unclear", "high"], "labels": {"low": "Low", "unclear": "Unclear", "high": "High"}, "domains": [
        ("D1", "Patient selection", "Could the way patients were selected have introduced bias?"),
        ("D2", "Index test", "Could the conduct or interpretation of the index test have introduced bias?"),
        ("D3", "Reference standard", "Could the reference standard or its interpretation have introduced bias?"),
        ("D4", "Flow and timing", "Could patient flow or timing have introduced bias?")]},
}
GRADE_DOWN = ("risk_of_bias", "inconsistency", "indirectness", "imprecision", "publication_bias")
GRADE_UP = ("large_effect", "dose_response", "opposing_confounding")
CERTAINTY = ("Very low", "Low", "Moderate", "High")
ESCAPES = {"{lt}": "<", "{gt}": ">", "{amp}": "&", "{semi}": ";", "{pipe}": "|", "{apos}": "'", "{bt}": "`", "{dollar}": "$"}

SAVE_RULES = (
    "Save with ONE command on ONE line: no heredoc, pipe, redirect or file. Put each item in single quotes. "
    "Inside the single quotes, leave out these characters from quotes: ; & | < > ` $ ' \" and line breaks. "
    "The quote check ignores punctuation, so a quote is still found without them. "
    "If a VALUE needs one of them, write {lt} {gt} {amp} {semi} {pipe} {apos} {bt} {dollar} instead.")


# ── statistics, tested against R's metafor ─

def _betacf(a, b, x):
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 500):
        for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)), -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1.0 + num * d
            d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
            c = 1.0 + num / c
            c = c if abs(c) > 1e-300 else 1e-300
            h *= d * c
        if abs(d * c - 1.0) < 1e-14:
            break
    return h


def _betainc(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    return front * _betacf(a, b, x) / a if x < (a + 1) / (a + b + 2) else 1 - front * _betacf(b, a, 1 - x) / b


def t_p_two_sided(t, df):
    return _betainc(df / 2.0, 0.5, df / (df + t * t))


def t_quantile_975(df):
    lo, hi = 0.0, 1000.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_p_two_sided(mid, df) > 0.05:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def z_p_two_sided(z):
    return math.erfc(abs(z) / math.sqrt(2))


def chi2_sf(x, df):
    """Upper tail of the chi-square distribution, by the regularised incomplete gamma."""
    if x <= 0:
        return 1.0
    a, y = df / 2.0, x / 2.0
    if y < a + 1:
        term = total = 1.0 / a
        n = a
        for _ in range(2000):
            n += 1
            term *= y / n
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(-y + a * math.log(y) - math.lgamma(a)))
    b, c = y + 1 - a, 1e300
    d = 1.0 / b
    h = d
    for i in range(1, 2000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = b + an / c
        c = c if abs(c) > 1e-300 else 1e-300
        h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return math.exp(-y + a * math.log(y) - math.lgamma(a)) * h


def effect_binary(measure, a, n1, c, n2):
    """(yi, vi, note). None when the study cannot give this effect."""
    b, d = n1 - a, n2 - c
    if min(a, b, c, d) < 0 or n1 <= 0 or n2 <= 0:
        return None, None, "events and totals are not possible"
    if measure in ("RR", "OR") and ((a == 0 and c == 0) or (b == 0 and d == 0)):
        return None, None, "no events (or all events) in both arms gives no estimate"
    note = None
    if measure == "RD":
        p1, p2 = a / n1, c / n2
        v = p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2
        if v <= 0:
            return None, None, "no variance in either arm"
        return p1 - p2, v, None
    if min(a, b, c, d) == 0:
        a, b, c, d = a + .5, b + .5, c + .5, d + .5
        n1, n2, note = a + b, c + d, "0.5 added to every cell (a zero cell)"
    if measure == "RR":
        return math.log((a / n1) / (c / n2)), 1 / a - 1 / n1 + 1 / c - 1 / n2, note
    return math.log(a * d / (b * c)), 1 / a + 1 / b + 1 / c + 1 / d, note


def effect_continuous(measure, m1, sd1, n1, m2, sd2, n2):
    if sd1 <= 0 or sd2 <= 0 or n1 < 2 or n2 < 2:
        return None, None, "SDs must be above zero and each arm needs at least two people"
    if measure == "MD":
        return m1 - m2, sd1 ** 2 / n1 + sd2 ** 2 / n2, None
    df = n1 + n2 - 2
    pooled = math.sqrt(((n1 - 1) * sd1 ** 2 + (n2 - 1) * sd2 ** 2) / df)
    j = math.exp(math.lgamma(df / 2.0) - math.lgamma((df - 1) / 2.0)) / math.sqrt(df / 2.0)
    g = j * (m1 - m2) / pooled
    return g, 1 / n1 + 1 / n2 + g * g / (2 * (n1 + n2)), None


def effect_generic(measure, est, lo, hi):
    if measure in RATIO:
        if min(est, lo, hi) <= 0:
            return None, None, "a ratio and its interval must be above zero"
        est, lo, hi = math.log(est), math.log(lo), math.log(hi)
    if not lo < hi:
        return None, None, "the interval's lower limit must be below its upper limit"
    return est, ((hi - lo) / (2 * Z95)) ** 2, None


def tau2_dl(y, v):
    w = [1 / x for x in v]
    sw = sum(w)
    mu = sum(a * b for a, b in zip(w, y)) / sw
    q = sum(a * (b - mu) ** 2 for a, b in zip(w, y))
    c = sw - sum(a * a for a in w) / sw
    return max(0.0, (q - (len(y) - 1)) / c) if c > 0 else 0.0


def tau2_reml(y, v):
    tau = tau2_dl(y, v)
    for _ in range(5000):
        w = [1 / (x + tau) for x in v]
        sw = sum(w)
        mu = sum(a * b for a, b in zip(w, y)) / sw
        new = sum(a * a * ((b - mu) ** 2 - c) for a, b, c in zip(w, y, v)) / sum(a * a for a in w) + 1 / sw
        new = max(0.0, new)
        if abs(new - tau) < 1e-12:
            return new
        tau = new
    return tau


def meta_analyse(y, v, model="random", tau_method="REML"):
    k = len(y)
    if k < 2:
        raise ValueError("a meta-analysis needs at least two studies")
    fw = [1 / x for x in v]
    sfw = sum(fw)
    fixed_mu = sum(a * b for a, b in zip(fw, y)) / sfw
    q = sum(a * (b - fixed_mu) ** 2 for a, b in zip(fw, y))
    tau2 = 0.0
    if model == "random":
        tau2 = tau2_reml(y, v) if tau_method == "REML" else tau2_dl(y, v)
    w = [1 / (x + tau2) for x in v]
    sw = sum(w)
    mu = sum(a * b for a, b in zip(w, y)) / sw
    wald_se = math.sqrt(1 / sw)
    s2 = (k - 1) * sfw / (sfw * sfw - sum(a * a for a in fw))
    # Fixed-effect I-squared comes from Q, as metafor reports it; random-effects from tau-squared.
    i2 = 100 * tau2 / (tau2 + s2) if model == "random" and tau_method == "REML" else max(0.0, 100 * (q - (k - 1)) / q) if q > 0 else 0.0
    use_hk = model == "random" and tau2 > 0 and k > 2
    if use_hk:
        hk_q = sum(a * (b - mu) ** 2 for a, b in zip(w, y)) / (k - 1)
        se, crit, method = math.sqrt(hk_q / sw), t_quantile_975(k - 1), "Hartung-Knapp"
        p = t_p_two_sided(mu / se, k - 1) if se > 0 else 0.0
    else:
        se, crit, method = wald_se, Z95, "Wald"
        p = z_p_two_sided(mu / se)
    out = {"k": k, "estimate": mu, "se": se, "lo": mu - crit * se, "hi": mu + crit * se, "p": p, "tau2": tau2, "i2": i2, "q": q, "qDf": k - 1, "qP": chi2_sf(q, k - 1),
           "model": model, "tauMethod": tau_method if model == "random" else None, "ciMethod": method, "waldLo": mu - Z95 * wald_se, "waldHi": mu + Z95 * wald_se, "weights": [100 * a / sw for a in w]}
    if model == "random" and k >= 5:
        half = t_quantile_975(k - 2) * math.sqrt(tau2 + wald_se ** 2)
        out["piLo"], out["piHi"] = mu - half, mu + half
    return out


def egger(y, v):
    """Egger's regression: slope on the standard error, weighted by 1/variance."""
    k = len(y)
    if k < 10:
        return None
    w = [1 / x for x in v]
    x = [math.sqrt(a) for a in v]
    sw, swx, swy = sum(w), sum(a * b for a, b in zip(w, x)), sum(a * b for a, b in zip(w, y))
    swxx, swxy = sum(a * b * b for a, b in zip(w, x)), sum(a * b * c for a, b, c in zip(w, x, y))
    det = sw * swxx - swx * swx
    if det <= 0:
        return None
    b0, b1 = (swxx * swy - swx * swxy) / det, (sw * swxy - swx * swy) / det
    rss = sum(a * (c - b0 - b1 * d) ** 2 for a, c, d in zip(w, y, x))
    se = math.sqrt(rss / (k - 2) * sw / det)
    t = b1 / se
    return {"t": t, "df": k - 2, "p": t_p_two_sided(t, k - 2)}


def subgroup_test(groups):
    """Between-subgroup Q on each subgroup's own pooled estimate. Needs independent subgroups."""
    w = [1 / (g["se"] ** 2) for g in groups]
    mu = sum(a * g["estimate"] for a, g in zip(w, groups)) / sum(w)
    q = sum(a * (g["estimate"] - mu) ** 2 for a, g in zip(w, groups))
    df = len(groups) - 1
    return {"q": q, "df": df, "p": chi2_sf(q, df)}


# ── the record ────────────────────────────

def need_form(locked=True):
    R.need_review()
    form = R.read_json(FORM, None)
    if not form:
        R.fail("No extraction form yet: agree it with the researcher, then `form set FILE`.")
    if locked and not form.get("lockedAt"):
        R.fail("The extraction form is not locked. Once the researcher approves it, run `form lock`.")
    return form


def check_form(form):
    problems = []
    names = []
    for f in form.get("fields") or []:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", str(f.get("name") or "")):
            problems.append(f"bad field name {f.get('name')!r}")
        names.append(f.get("name"))
        if f.get("type", "text") not in ("text", "number", "integer", "choice"):
            problems.append(f"{f.get('name')}: type must be text, number, integer or choice")
        if f.get("type") == "choice" and not f.get("choices"):
            problems.append(f"{f.get('name')}: a choice field needs choices")
    if len(set(names)) != len(names):
        problems.append("field names must be unique")
    for o in form.get("outcomes") or []:
        name, kind, measure = o.get("name"), o.get("type"), o.get("measure")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", str(name or "")):
            problems.append(f"bad outcome name {name!r}")
        if kind not in OUTCOME_FIELDS:
            problems.append(f"{name}: type must be binary, continuous or generic")
        elif measure not in MEASURES[kind]:
            problems.append(f"{name}: measure for {kind} must be one of {', '.join(sorted(MEASURES[kind]))}")
    tool = form.get("rob", "rob2")
    if tool not in TOOLS and tool != "custom":
        problems.append(f"rob must be one of {', '.join(TOOLS)} or custom")
    if tool == "custom" and not (form.get("robCustom") or {}).get("domains"):
        problems.append("rob custom needs robCustom with name, levels (best to worst) and domains")
    if problems:
        R.fail("Form refused: " + "; ".join(problems) + ".")


def cmd_form(args):
    R.need_review()
    sub = args[0] if args else ""
    form = R.read_json(FORM, None)
    if sub == "show":
        print(json.dumps(form, indent=1, ensure_ascii=False) if form else "No form yet.")
    elif sub == "set":
        if form and form.get("lockedAt"):
            R.fail("The form is locked: extraction may have started. Any change must be agreed and logged with `protocol amend`.")
        new = R.load_input(args[1] if len(args) > 1 else R.usage("form set FILE"))
        check_form(new)
        R.write_json(FORM, new)
        print("Form saved, not locked yet.")
        if "--lock" in args:
            cmd_form(["lock"])
    elif sub == "lock":
        if not form:
            R.fail("No form yet.")
        check_form(form)
        form["lockedAt"] = form.get("lockedAt") or R.now()
        R.write_json(FORM, form)
        print(f"Form locked at {form['lockedAt']}.")
        cmd_work(["--stage", "study"])
    else:
        R.usage("form set FILE | lock | show")


def all_fields(form):
    """Every field a worker fills, outcome numbers included."""
    out = [dict(f, type=f.get("type", "text")) for f in form.get("fields") or []]
    for o in form.get("outcomes") or []:
        for part in OUTCOME_FIELDS[o["type"]]:
            out.append({"name": f"{o['name']}.{part}", "type": "number", "required": True, "description": f"{o.get('label', o['name'])}: {part}" + _part_hint(o, part)})
        if o["type"] == "continuous":
            for part in ("se_i", "se_c"):
                out.append({"name": f"{o['name']}.{part}", "type": "number", "required": False, "description": f"{o.get('label', o['name'])}: {part}, only if the paper gives a standard error instead of an SD"})
    return out


def _part_hint(o, part):
    if o["type"] != "generic":
        return " (i = intervention arm, c = comparison arm)"
    return f" ({o['measure']}, on its natural scale, not logged)"


def included_studies():
    """Study id -> its report files. One study can have several reports."""
    f = R.flow()
    rep = R.read_json(R.REPORTS, {})
    out = {}
    for rid in f["box"]["reports_included"]:
        main = rep.get(rid, {}).get("studyOf") or rid
        out.setdefault(main, [])
        if rep.get(rid, {}).get("file"):
            out[main].append(rep[rid]["file"])
    return out


def report_ids(sid):
    """Every report of a study, by the id `review.py paper` takes."""
    rep = R.read_json(R.REPORTS, {})
    return [rid for rid, e in rep.items() if e.get("file") and (rid == sid or e.get("studyOf") == sid)]


def rob_tool_for(form, sid):
    assigned = R.read_json(os.path.join(ROB_DIR, "assign.json"), {})
    return assigned.get(sid) or form.get("rob", "rob2")


def tool_def(form, name):
    if name == "custom":
        c = form["robCustom"]
        return {"name": c.get("name", "Custom tool"), "levels": c["levels"], "labels": {x: x.capitalize() for x in c["levels"]},
                "domains": [(d["id"], d["name"], d.get("guide", "")) for d in c["domains"]]}
    return TOOLS[name]


def path_for(stage, worker, sid):
    return os.path.join(EX_DIR if stage == "extract" else ROB_DIR, f"{worker}-{sid}.json")


def workers_of():
    return WORKERS[: int((R.protocol() or {}).get("screeners", 2))]


def worker_prompt(stage, sid, worker):
    return f'Your task: {R.script_cmd(SELF)} task --stage {stage} --id {sid} --worker {worker}'


def is_done(stage, worker, sid):
    stages = ("extract", "rob") if stage == "study" else (stage,)
    return all(os.path.exists(path_for(s, worker, sid)) for s in stages)


def cmd_work(args):
    need_form()
    stage = R.opt(args, "--stage")
    if stage not in ("study", "extract", "rob"):
        R.usage("work --stage study")
    pending = [(s, w) for s in included_studies() for w in workers_of() if not is_done(stage, w, s)]
    print(json.dumps({"pending": len(pending), "next": [{"id": s, "worker": w, "subagent_type": "systematic-worker", "prompt": worker_prompt(stage, s, w)} for s, w in pending[:6]]}, indent=1))


EXTRACT_RULES = [
    "Each extraction item is 'FIELD=VALUE ## QUOTE'. QUOTE is the sentence or table row in the paper that gives the value, copied word for word. The save checks that it is in the paper, and that a number's digits are in the quote.",
    "If the paper does not report a field, write 'FIELD=NR', but only after reading all of it: tables are often near the end, and a save with NR is refused until you have. If you already have every value, you can skip the rest. Never estimate, read a value off a graph or remember one.",
    "If you had to calculate a value, such as adding two arms, put ~ before it: 'n_total=~120 ## QUOTE' with the numbers you used in the quote. These are checked by a person.",
    "Numbers contain only digits, a decimal point and a minus sign. Use the time point and analysis named in the field's description; if it is ambiguous, use the primary analysis and say so in your reply."]
ROB_RULES = [
    "Each risk-of-bias item is 'DOMAIN=LEVEL ## QUOTE ## WHY'. QUOTE is the sentence your judgement rests on, copied word for word. WHY is one sentence.",
    "If the paper says nothing relevant, write 'DOMAIN=LEVEL ## ## WHY' with no quote and say what is missing. Do not assume good practice from silence. A trial not stating how it concealed allocation does not get low risk for it.",
    "Judge the methods, not the size or direction of the result, the journal or the authors. A person reviews your draft."]


def cmd_task(args):
    form = need_form()
    stage, sid, worker = R.opt(args, "--stage"), R.opt(args, "--id"), R.opt(args, "--worker")
    studies = included_studies()
    if stage not in ("study", "extract", "rob") or worker not in WORKERS or sid not in studies:
        R.usage("task --stage study --id ID --worker A|B, for a study included in the review")
    task = {"task": "You are one of two independent workers. Read the paper below once, then save everything on one line.", "question": R.protocol()["question"], "rules": []}
    if stage in ("study", "extract"):
        task["fields"] = all_fields(form)
        task["rules"] += EXTRACT_RULES
    if stage in ("study", "rob"):
        tool = tool_def(form, rob_tool_for(form, sid))
        task.update(tool=tool["name"], levels=tool["levels"], domains=[{"id": a, "name": b, "consider": c} for a, b, c in tool["domains"]])
        task["rules"] += ROB_RULES
    task["rules"] += [SAVE_RULES, "Every field and domain needs an item. If a save is refused, nothing was saved: fix what it names and send the whole line again."]
    task["save"] = f"{R.script_cmd(SELF)} save --stage {stage} --id {sid} --worker {worker} 'ITEM' 'ITEM' ..."
    task["papers"] = []
    # The whole task must fit the shell's inline limit (R.SHOW_MAX): the paper
    # text gets what the fields and rules leave. A 24,000-character piece plus the
    # form, printed indented, passes 30,000 and the worker sees only a
    # truncated preview. The rest of a paper is read with `paper --from`.
    ids = report_ids(sid)
    room = max(4000, (R.SHOW_MAX - len(R.compact(task)) - 600 * max(1, len(ids))) // max(1, len(ids)))
    room = min(R.PAPER_PIECE, room)

    def papers(size, who):
        out = []
        for rid in ids:
            text = R.paper_text(rid, 0, size, worker=who)
            out.append({"id": rid, "text": text} if text is not None else {"id": rid, "file": R.read_json(R.REPORTS, {})[rid].get("file"), "text": None,
                                                                           "note": "No readable text here. Use Read on this file, and say so in your reply."})
        return out
    # Size it without recording the worker's reading progress (which keeps the
    # furthest point shown), then build it once, recorded, at the size that fits.
    while room > 4000 and len(R.compact(dict(task, papers=papers(room, None)))) > R.SHOW_MAX:
        room = int(room * 0.85)   # JSON escaping (newlines, quotes) grows the text
    task["papers"] = papers(room, worker)
    print(R.compact(task))


def unescape(s):
    for a, b in ESCAPES.items():
        s = s.replace(a, b)
    return s.strip()


squash = R.squash


def pages_of(files):
    """[(file, page, squashed text)], or None for a file with no readable text."""
    pages = []
    for path in files:
        pts = R.page_texts(path)
        if pts is None:
            return None
        pages += [(path, i + 1, squash(t)) for i, t in enumerate(pts)]
    return pages if any(p[2] for p in pages) else None


def find_quote(quote, pages):
    """(file, page) of a quote, also across a page break. None when it is not there."""
    want = squash(quote)
    for i, (path, page, text) in enumerate(pages):
        if want in text:
            return path, page
        if i + 1 < len(pages) and pages[i + 1][0] == path and want in (text + pages[i + 1][2]):
            return path, page
    return None


def number_digits(value):
    v = str(value).lstrip("-+")
    if "." in v:
        v = v.rstrip("0").rstrip(".")
    return re.sub(r"\D", "", v)


def cmd_save(args):
    form = need_form()
    valued = {"--stage", "--id", "--worker"}
    stage, sid, worker = R.opt(args, "--stage"), R.opt(args, "--id"), R.opt(args, "--worker")
    items = R.positional(args, valued)
    studies = included_studies()
    if stage not in ("study", "extract", "rob") or worker not in workers_of() or sid not in studies or not items:
        R.usage("save --stage study --id ID --worker A|B 'ITEM' ...")
    pages = pages_of(studies[sid])
    domains = {d[0] for d in tool_def(form, rob_tool_for(form, sid))["domains"]}
    problems, done = [], []
    if stage in ("study", "extract"):
        chosen = [i for i in items if split_item(i)[0] not in domains] if stage == "study" else items
        saved, bad = parse_extract(form, chosen, pages)
        problems += bad
        # "Not reported" is a claim about the whole paper, so the whole paper must be read.
        missing = sorted(k for k, v in saved.items() if v["value"] == NOT_REPORTED and next((f for f in all_fields(form) if f["name"] == k), {}).get("required", True))
        unread = [c for c in (R.unread_command(worker, rid) for rid in report_ids(sid)) if c]
        if missing and unread:
            problems.append(f"you wrote NR for {', '.join(missing)} before reading the whole paper. Read the rest first, then save again: {unread[0]}")
        done.append(("extract", saved))
    if stage in ("study", "rob"):
        chosen = [i for i in items if split_item(i)[0] in domains] if stage == "study" else items
        saved, bad = parse_rob(form, sid, chosen, pages)
        problems += bad
        done.append(("rob", saved))
    if problems:
        R.fail("Nothing saved: " + "; ".join(problems) + ".")
    for name, saved in done:
        R.write_json(path_for(name, worker, sid), {"worker": worker, "at": R.now(), "items": saved, "textChecked": pages is not None})
    print(f"Saved {sum(len(s) for _, s in done)} item(s) for {sid}, worker {worker}.")


def split_item(item):
    head, *rest = [x.strip() for x in item.split("##")]
    field, eq, value = head.partition("=")
    return field.strip(), unescape(value) if eq else None, rest


def locate(quote, pages):
    """(verified, file, page, problem)."""
    if pages is None:
        return False, None, None, None
    hit = find_quote(quote, pages)
    return (True, hit[0], hit[1], None) if hit else (False, None, None, "that quote is not in the paper, word for word")


def parse_extract(form, items, pages):
    fields = {f["name"]: f for f in all_fields(form)}
    saved, problems = {}, []
    for item in items:
        name, value, rest = split_item(item)
        spec = fields.get(name)
        if not spec or value is None:
            problems.append(f"{name}: not a field on this form")
            continue
        if value.upper() == NOT_REPORTED:
            saved[name] = {"value": NOT_REPORTED}
            continue
        derived = value.startswith("~")
        value = value[1:].strip() if derived else value
        quote = R.clean(rest[0]) if rest else ""
        if spec["type"] in ("number", "integer"):
            try:
                num = float(value.replace(",", ""))
            except ValueError:
                problems.append(f"{name}: {value!r} is not a number")
                continue
            if spec["type"] == "integer" and num != int(num):
                problems.append(f"{name}: {value!r} is not a whole number")
                continue
            value = int(num) if num == int(num) else num
        elif spec["type"] == "choice":
            match = next((c for c in spec["choices"] if str(c).lower() == value.lower()), None)
            if match is None:
                problems.append(f"{name}: must be one of {', '.join(map(str, spec['choices']))}")
                continue
            value = match
        if len(quote) < R.MIN_QUOTE_CHARS:
            problems.append(f"{name}: needs a quote from the paper")
            continue
        verified, path, page, err = locate(quote, pages)
        if err:
            problems.append(f"{name}: {err}")
            continue
        if spec["type"] in ("number", "integer") and not derived and number_digits(value) not in re.sub(r"\D", "", quote):
            problems.append(f"{name}: {value} is not in its quote. If you calculated it, write ~{value}")
            continue
        saved[name] = {"value": value, "quote": quote, "verified": verified, "file": path, "page": page, "derived": derived}
    for name, spec in fields.items():
        if spec.get("required", True) and name not in saved and not any(split_item(i)[0] == name for i in items):
            problems.append(f"{name}: missing (write {name}=NR if it is not reported)")
    return saved, problems


def parse_rob(form, sid, items, pages):
    tool = tool_def(form, rob_tool_for(form, sid))
    domains = {d[0] for d in tool["domains"]}
    saved, problems = {}, []
    for item in items:
        name, value, rest = split_item(item)
        if name not in domains:
            problems.append(f"{name}: not a domain of {tool['name']}")
            continue
        if value not in tool["levels"]:
            problems.append(f"{name}: must be one of {', '.join(tool['levels'])}")
            continue
        quote = R.clean(rest[0]) if rest else ""
        why = R.clean(rest[1]) if len(rest) > 1 else ""
        if not why:
            problems.append(f"{name}: needs a reason after a second ##")
            continue
        verified, path, page = False, None, None
        if quote:
            verified, path, page, err = locate(quote, pages)
            if err:
                problems.append(f"{name}: {err}")
                continue
        saved[name] = {"value": value, "quote": quote or None, "why": why, "verified": verified, "file": path, "page": page}
    for d in sorted(domains - set(saved)):
        if not any(split_item(i)[0] == d for i in items):
            problems.append(f"{d}: missing")
    return saved, problems


def worker_saved(stage, sid):
    return {w: R.read_json(path_for(stage, w, sid), {}).get("items") for w in workers_of()}


def resolved_of(stage):
    return R.read_json(os.path.join(EX_DIR if stage == "extract" else ROB_DIR, "resolved.json"), {})


def same_value(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-9
    return str(a).strip().lower() == str(b).strip().lower()


def merged(stage, sid, names, compared):
    """Final items for a study: {name: item}, plus conflicts and names still pending."""
    saved = worker_saved(stage, sid)
    res = resolved_of(stage).get(sid, {})
    final, conflicts, pending = {}, [], []
    if any(v is None for v in saved.values()):
        return final, conflicts, list(names)
    who = list(saved)
    for name in names:
        if name in res:
            final[name] = dict(res[name], resolved=True, verified=True)
            continue
        # A field a worker left out of an optional group means the same as NR.
        got = [saved[w].get(name) or {"value": NOT_REPORTED} for w in who]
        if name in compared and not all(same_value(got[0]["value"], g["value"]) for g in got):
            conflicts.append({"field": name, **{w: g for w, g in zip(who, got)}})
            continue
        # Prefer the entry with a value and its evidence.
        final[name] = next((g for g in got if g["value"] != NOT_REPORTED), got[0])
    return final, conflicts, pending


def ex_merged(form, sid):
    fields = all_fields(form)
    names = [f["name"] for f in fields]
    compared = {f["name"] for f in fields if f["type"] != "text"}
    return merged("extract", sid, names, compared)


def rob_merged(form, sid):
    tool = tool_def(form, rob_tool_for(form, sid))
    names = [d[0] for d in tool["domains"]]
    return merged("rob", sid, names, set(names))


def cmd_conflicts(args):
    form = need_form()
    stage = R.opt(args, "--stage")
    if stage not in ("extract", "rob"):
        R.usage("conflicts --stage extract|rob")
    out = []
    for sid in included_studies():
        _, conflicts, pending = (ex_merged(form, sid) if stage == "extract" else rob_merged(form, sid))
        if pending:
            out.append({"id": sid, "pending": True})
        out += [dict(c, id=sid) for c in conflicts]
    print(json.dumps({"conflicts": out}, indent=1, ensure_ascii=False))


def cmd_resolve(args):
    form = need_form()
    stage, sid, field, value, why = (R.opt(args, n) for n in ("--stage", "--id", "--field", "--value", "--why"))
    if stage not in ("extract", "rob") or not (sid and field and value is not None and why):
        R.usage("resolve --stage extract|rob --id ID --field F --value V --why TEXT")
    if sid not in included_studies():
        R.fail(f"{sid} is not an included study.")
    if "--override" not in args:
        # Settling a dispute or a value flagged for checking is routine. Replacing
        # something both workers agreed and the paper backs is a researcher's call.
        final, conflicts, _ = (ex_merged(form, sid) if stage == "extract" else rob_merged(form, sid))
        item = final.get(field)
        open_item = any(c["field"] == field for c in conflicts) or item is None or item.get("resolved") or not item.get("verified", True) or item.get("derived")
        if not open_item and stage == "extract":
            R.fail(f"Both workers agree on {field} ({item['value']}) and the paper backs it. Only the researcher can replace that: ask them, then add --override.")
    if stage == "extract":
        spec = next((f for f in all_fields(form) if f["name"] == field), None)
        if not spec:
            R.fail(f"{field} is not on the form.")
        if spec["type"] in ("number", "integer") and value.upper() != NOT_REPORTED:
            try:
                value = float(value)
                value = int(value) if value == int(value) else value
            except ValueError:
                R.fail(f"{field} needs a number.")
        elif value.upper() == NOT_REPORTED:
            value = NOT_REPORTED
    else:
        tool = tool_def(form, rob_tool_for(form, sid))
        if field not in {d[0] for d in tool["domains"]} or value not in tool["levels"]:
            R.fail(f"Use a domain of {tool['name']} and one of: {', '.join(tool['levels'])}.")
    path = os.path.join(EX_DIR if stage == "extract" else ROB_DIR, "resolved.json")
    data = R.read_json(path, {})
    data.setdefault(sid, {})[field] = {"value": value, "why": why, "at": R.now()}
    R.write_json(path, data)
    print(f"{sid} {field}: {value}.")


# ── risk of bias ──────────────────────────

def overall_of(tool_name, tool, final):
    values = [final[d[0]]["value"] for d in tool["domains"] if d[0] in final]
    if len(values) < len(tool["domains"]):
        return None
    if tool_name == "robins-i":
        for level in ("critical", "serious"):
            if level in values:
                return level
        if "ni" in values:
            return "ni"
        return "moderate" if "moderate" in values else "low"
    order = tool["levels"]
    if tool_name == "quadas-2":
        order = ["low", "unclear", "high"]
    return max(values, key=order.index)


def rob_summary(form, sid):
    """(overall, domains, confirmed) with a person's override taken into account."""
    name = rob_tool_for(form, sid)
    tool = tool_def(form, name)
    final, conflicts, pending = rob_merged(form, sid)
    if conflicts or pending:
        return None, final, False
    conf = R.read_json(os.path.join(ROB_DIR, "confirmed.json"), {}).get(sid)
    overall = (conf or {}).get("overall") or overall_of(name, tool, final)
    return overall, final, bool(conf)


def cmd_rob_show(args):
    """Every draft judgement with its evidence, in one place, for the researcher to review."""
    form = need_form()
    out = []
    for sid in included_studies():
        final, conflicts, pending = rob_merged(form, sid)
        overall, _, confirmed = rob_summary(form, sid)
        out.append({"id": sid, "study": study_label(sid), "tool": rob_tool_for(form, sid), "overall": overall, "confirmed": confirmed, "pending": bool(pending),
                    "disagreements": conflicts, "domains": {k: {"level": v["value"], "quote": v.get("quote"), "why": v.get("why")} for k, v in final.items()}})
    print(json.dumps(out, indent=1, ensure_ascii=False))


def cmd_rob_assign(args):
    form = need_form()
    if len(args) < 2 or args[1] not in list(TOOLS) + ["custom"]:
        R.usage("rob-assign ID " + "|".join(list(TOOLS) + ["custom"]))
    if args[0] not in included_studies():
        R.fail(f"{args[0]} is not an included study.")
    if args[1] == "custom":
        tool_def(form, "custom")
    path = os.path.join(ROB_DIR, "assign.json")
    data = R.read_json(path, {})
    data[args[0]] = args[1]
    R.write_json(path, data)
    print(f"{args[0]}: {args[1]}.")


def cmd_rob_confirm(args):
    form = need_form()
    if not args:
        R.usage("rob-confirm ID [--overall LEVEL --why TEXT]")
    sid = args[0]
    if sid not in included_studies():
        R.fail(f"{sid} is not an included study.")
    tool = tool_def(form, rob_tool_for(form, sid))
    final, conflicts, pending = rob_merged(form, sid)
    if pending or conflicts:
        R.fail(f"{sid} still has unfinished or disagreeing domains. Settle them with `resolve` first.")
    overall, why = R.opt(args, "--overall"), R.opt(args, "--why")
    if overall and (overall not in tool["levels"] or not why):
        R.fail(f"--overall must be one of {', '.join(tool['levels'])}, with --why.")
    path = os.path.join(ROB_DIR, "confirmed.json")
    data = R.read_json(path, {})
    data[sid] = {"at": R.now(), "overall": overall, "why": why}
    R.write_json(path, data)
    print(f"{sid}: confirmed by the researcher.")


ROB_COLOURS = {"good": "#2e8b57", "mid": "#e0a800", "bad": "#c0392b", "worst": "#7b241c", "none": "#9aa0a6"}
ROB_SYMBOLS = {"good": "+", "mid": "-", "bad": "x", "worst": "!", "none": "?"}


def rob_band(level):
    return {"low": "good", "some": "mid", "moderate": "mid", "unclear": "mid", "high": "bad", "serious": "bad", "critical": "worst", "ni": "none"}.get(level, "mid")


def dot(x, y, level, r=9):
    band = rob_band(level)
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="{ROB_COLOURS[band]}"/>'
            f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">{ROB_SYMBOLS[band]}</text>')


def study_label(sid):
    """"Lee 2020" from "Lee, A", "Lee A", "Lee AB" or "Ann Lee"."""
    r = next((x for x in R.read_json(R.RECORDS, []) if x["id"] == sid), {})
    author = (r.get("authors") or ["Unknown"])[0].strip()
    if "," in author:
        surname = author.split(",")[0]
    else:
        parts = author.split()
        # PubMed style puts initials last: "Finberg RW".
        surname = " ".join(parts[:-1]) if len(parts) > 1 and re.fullmatch(r"[A-Z]{1,4}", parts[-1]) else parts[-1]
    return f"{surname.strip()} {r.get('year') or ''}".strip()


def cmd_rob_plot(args):
    form = need_form()
    rows = []
    for sid in included_studies():
        overall, final, confirmed = rob_summary(form, sid)
        if overall:
            rows.append((sid, rob_tool_for(form, sid), overall, final, confirmed))
    if not rows:
        R.fail("No finished risk-of-bias assessments yet.")
    outs = []
    for name in sorted({r[1] for r in rows}):
        tool = tool_def(form, name)
        group = [r for r in rows if r[1] == name]
        cols = [d[0] for d in tool["domains"]]
        x0, step = 190, 46
        width = x0 + step * (len(cols) + 1) + 30
        legend = len(tool["domains"]) + len(tool["levels"]) + 2
        height = 62 + 28 * len(group) + 19 * legend + 20
        p = [f'<rect width="{width}" height="{height}" fill="#fff"/>', f'<text x="14" y="24" font-size="14" font-weight="bold">{R.esc(tool["name"])}</text>']
        for i, c in enumerate(cols + ["All"]):
            p.append(f'<text x="{x0 + i * step}" y="50" text-anchor="middle" font-size="12" font-weight="bold">{c}</text>')
        y = 74
        for sid, _, overall, final, confirmed in group:
            p.append(f'<text x="14" y="{y + 4}" font-size="12">{R.esc(study_label(sid))}{"" if confirmed else " *"}</text>')
            for i, c in enumerate(cols):
                p.append(dot(x0 + i * step, y, final[c]["value"]))
            p.append(dot(x0 + len(cols) * step, y, overall))
            y += 28
        y += 6
        for d in tool["domains"]:
            p.append(f'<text x="14" y="{y}" font-size="11">{d[0]}: {R.esc(d[1])}</text>')
            y += 19
        for level in tool["levels"]:
            p.append(dot(23, y - 4, level, 7) + f'<text x="38" y="{y}" font-size="11">{R.esc(tool["labels"][level])}</text>')
            y += 19
        if any(not r[4] for r in group):
            p.append(f'<text x="14" y="{y}" font-size="11" fill="#b00020">* AI draft, not yet confirmed by a person</text>')
        out = os.path.join(ROB_DIR, f"traffic-light-{name}.svg")
        R.write_figure(out, svg_doc(width, height, p))
        outs.append(out)
    print("Wrote " + ", ".join(outs))


def svg_doc(width, height, parts):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Arial, Helvetica, sans-serif">'
            + "".join(parts) + "</svg>")


# ── evidence table ────────────────────────

def cmd_table(args):
    form = need_form()
    fields = [f for f in all_fields(form)]
    rows, open_items, seen = [], 0, []
    for sid in included_studies():
        final, conflicts, pending = ex_merged(form, sid)
        seen.append({"label": study_label(sid), "values": final})
        open_items += len(conflicts) + (1 if pending else 0)
        row = {"study": study_label(sid), "id": sid}
        for f in fields:
            row[f["name"]] = "(disagreement)" if any(c["field"] == f["name"] for c in conflicts) else final.get(f["name"], {}).get("value", "")
        overall = rob_summary(form, sid)[0]
        row["risk_of_bias"] = overall or ""
        rows.append(row)
    os.makedirs(EX_DIR, exist_ok=True)
    out = os.path.join(EX_DIR, "evidence-table.csv")
    with open(out + ".tmp", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["study", "id"] + [f["name"] for f in fields] + ["risk_of_bias"])
        w.writeheader()
        w.writerows(rows)
    os.replace(out + ".tmp", out)
    print(f"Wrote {out}" + (f" ({open_items} item(s) still unsettled)" if open_items else ""))
    for o in form.get("outcomes") or []:
        for m in matching_rows(o, seen):
            print(f"Check ({o['name']}): {m}. Look at both papers before reporting; say what you find neutrally.")


# ── meta-analysis ─────────────────────────

def study_effect(outcome, values):
    """(yi, vi, display, note), or (None, None, None, why not)."""
    get = lambda part: values.get(f"{outcome['name']}.{part}", {}).get("value")
    kind, measure = outcome["type"], outcome["measure"]
    missing = [p for p in OUTCOME_FIELDS[kind] if get(p) in (None, NOT_REPORTED)]
    notes = []
    if kind == "continuous":
        adj = {}
        for arm in ("i", "c"):
            se, n = get(f"se_{arm}"), get(f"n_{arm}")
            if get(f"sd_{arm}") in (None, NOT_REPORTED) and se not in (None, NOT_REPORTED) and n not in (None, NOT_REPORTED):
                adj[arm] = se * math.sqrt(n)
                missing = [m for m in missing if m != f"sd_{arm}"]
                notes.append(f"SD ({arm}) from SE")
    if missing:
        return None, None, None, "not reported: " + ", ".join(missing)
    if kind == "binary":
        y, v, note = effect_binary(measure, get("events_i"), get("n_i"), get("events_c"), get("n_c"))
        display = [f"{get('events_i')}/{get('n_i')}", f"{get('events_c')}/{get('n_c')}"]
    elif kind == "continuous":
        sd1, sd2 = adj.get("i", get("sd_i")), adj.get("c", get("sd_c"))
        y, v, note = effect_continuous(measure, get("mean_i"), sd1, get("n_i"), get("mean_c"), sd2, get("n_c"))
        display = [f"{get('mean_i')} ({sd1:.3g}) n={get('n_i')}", f"{get('mean_c')} ({sd2:.3g}) n={get('n_c')}"]
    else:
        y, v, note = effect_generic(measure, get("effect"), get("ci_lo"), get("ci_hi"))
        display = ["", ""]
    if y is None:
        return None, None, None, note
    if note:
        notes.append(note)
    return y, v, display, "; ".join(notes) or None


def fmt_effect(measure, y):
    return math.exp(y) if measure in RATIO else y


def num(x):
    return f"{x:.2f}" if abs(x) < 100 else f"{x:.1f}"


def forest_svg(outcome, rows, res, title):
    measure = outcome["measure"]
    ratio = measure in RATIO
    has_rob = any(r.get("rob") for r in rows)
    k = len(rows)
    x_study, x_i, x_c = 16, 170, 290
    plot_l, plot_w = 410, 300
    x_eff, x_wt = plot_l + plot_w + 16, plot_l + plot_w + 142
    x_rob = x_wt + 58
    width = x_rob + (30 if has_rob else 0) + 10
    row_h, top = 24, 74
    bottom_y = top + row_h * (k + 1 + (1 if "piLo" in res else 0)) + 6
    height = bottom_y + 76
    los = [r["y"] - Z95 * math.sqrt(r["v"]) for r in rows] + [res["lo"]] + ([res["piLo"]] if "piLo" in res else [])
    his = [r["y"] + Z95 * math.sqrt(r["v"]) for r in rows] + [res["hi"]] + ([res["piHi"]] if "piHi" in res else [])
    lo, hi = min(los + [0.0]), max(his + [0.0])
    pad = (hi - lo) * 0.06 or 1
    lo, hi = lo - pad, hi + pad
    sx = lambda v: plot_l + (v - lo) / (hi - lo) * plot_w
    p = [f'<rect width="{width}" height="{height}" fill="#fff"/>', f'<text x="{x_study}" y="24" font-size="14" font-weight="bold">{R.esc(title)}</text>']
    arm_i, arm_c = outcome.get("arm_i", "Intervention"), outcome.get("arm_c", "Comparison")
    heads = [(x_study, "Study", "start"), (x_i, R.esc(arm_i), "start"), (x_c, R.esc(arm_c), "start"), (plot_l + plot_w // 2, f"{measure} (95% CI)", "middle"), (x_wt - 8, "Weight", "end")]
    for x, t, anchor in heads:
        p.append(f'<text x="{x}" y="56" font-size="12" font-weight="bold" text-anchor="{anchor}">{t}</text>')
    if has_rob:
        p.append(f'<text x="{x_rob}" y="56" font-size="12" font-weight="bold" text-anchor="middle">RoB</text>')
    p.append(f'<line x1="{x_study}" y1="62" x2="{width - 10}" y2="62" stroke="#000"/>')
    p.append(f'<line x1="{sx(0):.1f}" y1="64" x2="{sx(0):.1f}" y2="{bottom_y}" stroke="#555"/>')
    max_w = max(res["weights"])
    for i, r in enumerate(rows):
        y = top + row_h * i + 6
        se = math.sqrt(r["v"])
        ci_l, ci_h = r["y"] - Z95 * se, r["y"] + Z95 * se
        size = 3 + 7 * math.sqrt(res["weights"][i] / max_w)
        p.append(f'<text x="{x_study}" y="{y + 4}" font-size="12">{R.esc(r["label"])}</text>')
        p.append(f'<text x="{x_i}" y="{y + 4}" font-size="11">{R.esc(r["display"][0])}</text><text x="{x_c}" y="{y + 4}" font-size="11">{R.esc(r["display"][1])}</text>')
        p.append(f'<line x1="{sx(ci_l):.1f}" y1="{y}" x2="{sx(ci_h):.1f}" y2="{y}" stroke="#000"/>')
        p.append(f'<rect x="{sx(r["y"]) - size / 2:.1f}" y="{y - size / 2:.1f}" width="{size:.1f}" height="{size:.1f}" fill="#1f4e8c"/>')
        p.append(f'<text x="{x_eff}" y="{y + 4}" font-size="12">{num(fmt_effect(measure, r["y"]))} [{num(fmt_effect(measure, ci_l))}, {num(fmt_effect(measure, ci_h))}]</text>')
        p.append(f'<text x="{x_wt + 8}" y="{y + 4}" font-size="12" text-anchor="end">{res["weights"][i]:.1f}%</text>')
        if r.get("rob"):
            p.append(dot(x_rob, y, r["rob"], 8))
    y = top + row_h * k + 14
    p.append(f'<line x1="{x_study}" y1="{y - 12}" x2="{width - 10}" y2="{y - 12}" stroke="#bbb"/>')
    cx, l, h = sx(res["estimate"]), sx(res["lo"]), sx(res["hi"])
    p.append(f'<polygon points="{l:.1f},{y} {cx:.1f},{y - 8} {h:.1f},{y} {cx:.1f},{y + 8}" fill="#111"/>')
    p.append(f'<text x="{x_study}" y="{y + 4}" font-size="12" font-weight="bold">Pooled ({"random" if res["model"] == "random" else "fixed"} effect)</text>')
    p.append(f'<text x="{x_eff}" y="{y + 4}" font-size="12" font-weight="bold">{num(fmt_effect(measure, res["estimate"]))} [{num(fmt_effect(measure, res["lo"]))}, {num(fmt_effect(measure, res["hi"]))}]</text>')
    p.append(f'<text x="{x_wt + 8}" y="{y + 4}" font-size="12" font-weight="bold" text-anchor="end">100%</text>')
    if "piLo" in res:
        y += row_h
        p.append(f'<line x1="{sx(res["piLo"]):.1f}" y1="{y}" x2="{sx(res["piHi"]):.1f}" y2="{y}" stroke="#b00020" stroke-width="2"/>')
        p.append(f'<text x="{x_study}" y="{y + 4}" font-size="12">95% prediction interval</text>')
        p.append(f'<text x="{x_eff}" y="{y + 4}" font-size="12">{num(fmt_effect(measure, res["piLo"]))}, {num(fmt_effect(measure, res["piHi"]))}</text>')
    axis_y = bottom_y
    p.append(f'<line x1="{plot_l}" y1="{axis_y}" x2="{plot_l + plot_w}" y2="{axis_y}" stroke="#000"/>')
    for t in axis_ticks(lo, hi, ratio):
        p.append(f'<line x1="{sx(t):.1f}" y1="{axis_y}" x2="{sx(t):.1f}" y2="{axis_y + 5}" stroke="#000"/>')
        p.append(f'<text x="{sx(t):.1f}" y="{axis_y + 18}" font-size="11" text-anchor="middle">{tick_label(t, ratio)}</text>')
    if outcome.get("favours_left"):
        p.append(f'<text x="{sx(0) - 6:.1f}" y="{axis_y + 34}" font-size="11" text-anchor="end">Favours {R.esc(outcome["favours_left"])}</text>')
    if outcome.get("favours_right"):
        p.append(f'<text x="{sx(0) + 6:.1f}" y="{axis_y + 34}" font-size="11">Favours {R.esc(outcome["favours_right"])}</text>')
    method = f"{res['tauMethod']}, {res['ciMethod']} CI" if res["model"] == "random" else f"inverse variance, {res['ciMethod']} CI"
    line = f"Heterogeneity: tau2 = {res['tau2']:.3f}; Q = {res['q']:.2f}, df = {res['qDf']} ({peq(res['qP'])}); I2 = {res['i2']:.0f}%. Overall: {peq(res['p'])}. {method}."
    p.append(f'<text x="{x_study}" y="{height - 14}" font-size="11">{R.esc(line)}</text>')
    return svg_doc(width, height, p)


def peq(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def axis_ticks(lo, hi, ratio):
    if ratio:
        c = [0.01, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100]
        out = [math.log(x) for x in c if lo <= math.log(x) <= hi]
        if len(out) > 7:
            keep = {0.01, 0.1, 0.5, 1, 2, 10, 100}
            out = [math.log(x) for x in c if x in keep and lo <= math.log(x) <= hi]
        return out
    span = hi - lo
    step = 10 ** math.floor(math.log10(span / 4))
    for m in (1, 2, 5, 10):
        if span / (m * step) <= 6:
            step *= m
            break
    n = math.ceil(lo / step)
    out = []
    while n * step <= hi:
        out.append(n * step)
        n += 1
    return out


def tick_label(t, ratio):
    v = math.exp(t) if ratio else t
    return f"{v:g}" if ratio else f"{round(v, 6):g}"


def funnel_svg(outcome, rows, res, eg):
    ratio = outcome["measure"] in RATIO
    fixed_like = res["estimate"]
    ses = [math.sqrt(r["v"]) for r in rows]
    max_se = max(ses) * 1.1 or 1
    l, t, w, h = 70, 44, 430, 300
    span = max(max(abs(r["y"] - fixed_like) for r in rows), Z95 * max_se) * 1.08
    sx = lambda v: l + (v - (fixed_like - span)) / (2 * span) * w
    sy = lambda s: t + s / max_se * h
    width, height = l + w + 30, t + h + 88
    p = [f'<rect width="{width}" height="{height}" fill="#fff"/>', f'<text x="{l}" y="24" font-size="14" font-weight="bold">Funnel plot: {R.esc(outcome.get("label", outcome["name"]))}</text>',
         f'<rect x="{l}" y="{t}" width="{w}" height="{h}" fill="none" stroke="#000"/>',
         f'<line x1="{sx(fixed_like):.1f}" y1="{t}" x2="{sx(fixed_like):.1f}" y2="{t + h}" stroke="#555"/>',
         f'<line x1="{sx(fixed_like):.1f}" y1="{t}" x2="{sx(fixed_like - Z95 * max_se):.1f}" y2="{t + h}" stroke="#555" stroke-dasharray="5,4"/>',
         f'<line x1="{sx(fixed_like):.1f}" y1="{t}" x2="{sx(fixed_like + Z95 * max_se):.1f}" y2="{t + h}" stroke="#555" stroke-dasharray="5,4"/>']
    for r, s in zip(rows, ses):
        p.append(f'<circle cx="{sx(r["y"]):.1f}" cy="{sy(s):.1f}" r="4.5" fill="#1f4e8c"/>')
    for i in range(5):
        s = max_se * i / 4
        p.append(f'<text x="{l - 8}" y="{sy(s) + 4:.1f}" font-size="11" text-anchor="end">{s:.2f}</text>')
    p.append(f'<text transform="translate(18,{t + h / 2}) rotate(-90)" font-size="12" text-anchor="middle">Standard error</text>')
    for x in axis_ticks(fixed_like - span, fixed_like + span, ratio):
        p.append(f'<text x="{sx(x):.1f}" y="{t + h + 18}" font-size="11" text-anchor="middle">{tick_label(x, ratio)}</text>')
    p.append(f'<text x="{l + w / 2}" y="{t + h + 38}" font-size="12" text-anchor="middle">{outcome["measure"]}{" (log scale)" if ratio else ""}</text>')
    note = f"Egger's test: t = {eg['t']:.2f}, df = {eg['df']}, {peq(eg['p'])}. Asymmetry has causes other than publication bias." if eg else f"{len(rows)} studies: too few to test for asymmetry (10 or more are needed)."
    p.append(f'<text x="{l}" y="{height - 16}" font-size="11">{R.esc(note)}</text>')
    return svg_doc(width, height, p)


def matching_rows(outcome, rows):
    """Pairs of studies whose numbers for this outcome match where chance rarely makes them match.

    Two trials from different places reporting the same mean AND SD in an arm
    (e.g. 24.8 ± 6.4 in both) can be a copy slip in extraction, two reports of
    one study, or nothing at all. The trustworthiness checks reviewers use ask
    about it; this only finds it, as a question to check against the papers."""
    get = lambda r, part: r["values"].get(f"{outcome['name']}.{part}", {}).get("value")
    def key(r, arm):
        if outcome["type"] == "continuous":
            m, sd = get(r, f"mean_{arm}"), get(r, f"sd_{arm}")
            return None if NOT_REPORTED in (m, sd) or None in (m, sd) else ("mean ± SD", f"{m} ± {sd}")
        if outcome["type"] == "binary":
            e, n = get(r, f"events_{arm}"), get(r, f"n_{arm}")
            return None if NOT_REPORTED in (e, n) or None in (e, n) or int(n) < 20 else ("events/n", f"{e}/{n}")
        return None
    out = []
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            same = [f"{arm_name} {key(a, arm)[0]} {key(a, arm)[1]}" for arm, arm_name in (("i", outcome.get("arm_i", "intervention")), ("c", outcome.get("arm_c", "comparison")))
                    if key(a, arm) and key(a, arm) == key(b, arm)]
            if outcome["type"] == "binary" and len(same) < 2:
                continue   # one matching arm of counts is common; both is not
            if same:
                out.append(f"{a['label']} and {b['label']} report the same {'; '.join(same)}")
    return out


def cmd_meta(args):
    form = need_form()
    valued = {"--model", "--tau", "--subgroup"}
    names = R.positional(args, valued)
    outcome = next((o for o in form.get("outcomes") or [] if names and o["name"] == names[0]), None)
    if not outcome:
        R.usage("meta OUTCOME, one of: " + ", ".join(o["name"] for o in form.get("outcomes") or []))
    model, tau = R.opt(args, "--model", "random"), R.opt(args, "--tau", "REML")
    if model not in ("random", "fixed") or tau not in ("REML", "DL"):
        R.usage("--model random|fixed, --tau REML|DL")
    subgroup = R.opt(args, "--subgroup")
    studies, left_out, blockers, rows = included_studies(), [], [], []
    for sid in studies:
        values, conflicts, pending = ex_merged(form, sid)
        label = study_label(sid)
        if pending:
            blockers.append(f"{label} ({sid}): extraction not finished")
            continue
        ours = [c["field"] for c in conflicts if c["field"].startswith(outcome["name"] + ".")]
        if ours:
            blockers.append(f"{label} ({sid}): disagreement on {', '.join(ours)}")
            continue
        unchecked = [k for k, v in values.items() if k.startswith(outcome["name"] + ".") and (not v.get("verified") or v.get("derived")) and not v.get("resolved") and v.get("value") != NOT_REPORTED]
        if unchecked:
            blockers.append(f"{label} ({sid}): {', '.join(unchecked)} needs a person's check (calculated, or the paper has no readable text); settle with `resolve`")
            continue
        y, v, display, note = study_effect(outcome, values)
        if y is None:
            left_out.append({"id": sid, "study": label, "why": note})
            continue
        overall = rob_summary(form, sid)[0]
        group = values.get(subgroup, {}).get("value") if subgroup else None
        rows.append({"id": sid, "label": label, "y": y, "v": v, "display": display, "note": note, "rob": overall, "group": group, "values": values})
    if blockers:
        R.fail("Meta-analysis refused until these are settled: " + "; ".join(blockers) + ".")
    if "--exclude-high-rob" in args:
        high = [r for r in rows if rob_band(r["rob"] or "") in ("bad", "worst")]
        rows = [r for r in rows if r not in high]
        left_out += [{"id": r["id"], "study": r["label"], "why": "high risk of bias (sensitivity analysis)"} for r in high]
    if len(rows) < 2:
        R.fail(f"Only {len(rows)} study can be analysed for {outcome['name']}, so there is nothing to pool. Report it in a narrative synthesis. Left out: {left_out}")
    rows.sort(key=lambda r: r["label"])
    y, v = [r["y"] for r in rows], [r["v"] for r in rows]
    res = meta_analyse(y, v, model, tau)
    measure = outcome["measure"]
    tag = outcome["name"] + ("-no-high-rob" if "--exclude-high-rob" in args else "") + ("-fixed" if model == "fixed" else "") + ("-dl" if tau == "DL" else "")
    os.makedirs(META_DIR, exist_ok=True)
    title = outcome.get("label", outcome["name"]) + (" (excluding high risk of bias)" if "--exclude-high-rob" in args else "")
    R.write_figure(os.path.join(META_DIR, f"forest-{tag}.svg"), forest_svg(outcome, rows, res, title))
    eg = egger(y, v)
    R.write_figure(os.path.join(META_DIR, f"funnel-{tag}.svg"), funnel_svg(outcome, rows, res, eg))
    summary = {"outcome": outcome["name"], "measure": measure, "at": R.now(), "studies": [{"id": r["id"], "study": r["label"], "yi": r["y"], "vi": r["v"], "weight": w, "note": r["note"], "rob": r["rob"]} for r, w in zip(rows, res["weights"])],
               "leftOut": left_out, "egger": eg,
               "pooled": {k: fmt_effect(measure, res[k]) for k in ("estimate", "lo", "hi") }, "result": {k: res[a] for k, a in (("p", "p"), ("tau2", "tau2"), ("i2", "i2"), ("q", "q"), ("qP", "qP"))},
               "model": model, "tauMethod": res["tauMethod"], "ciMethod": res["ciMethod"], "k": res["k"]}
    summary["pooled"]["waldLo"], summary["pooled"]["waldHi"] = fmt_effect(measure, res["waldLo"]), fmt_effect(measure, res["waldHi"])
    if "piLo" in res:
        summary["predictionInterval"] = [fmt_effect(measure, res["piLo"]), fmt_effect(measure, res["piHi"])]
    if "--leave-one-out" in args and len(rows) > 2:
        summary["leaveOneOut"] = []
        for i, r in enumerate(rows):
            one = meta_analyse(y[:i] + y[i + 1:], v[:i] + v[i + 1:], model, tau)
            summary["leaveOneOut"].append({"without": r["label"], "estimate": fmt_effect(measure, one["estimate"]), "lo": fmt_effect(measure, one["lo"]), "hi": fmt_effect(measure, one["hi"]), "i2": one["i2"]})
    if subgroup:
        groups, by, too_small = [], {}, []
        for r in rows:
            by.setdefault(str(r["group"]), []).append(r)
        for g, rs in by.items():
            if len(rs) >= 2:
                one = meta_analyse([r["y"] for r in rs], [r["v"] for r in rs], model, tau)
                groups.append(dict(one, name=g))
            else:
                too_small.append(f"{g} (one study)")
        summary["subgroupsNotPooled"] = too_small
        summary["subgroups"] = [{"group": g["name"], "k": g["k"], "estimate": fmt_effect(measure, g["estimate"]), "lo": fmt_effect(measure, g["lo"]), "hi": fmt_effect(measure, g["hi"]), "i2": g["i2"]} for g in groups]
        summary["subgroupTest"] = subgroup_test(groups) if len(groups) >= 2 else None
    notes = []
    if res["k"] <= 3 and model == "random":
        notes.append(f"Only {res['k']} studies: also report the Wald interval ({num(summary['pooled']['waldLo'])}, {num(summary['pooled']['waldHi'])}) as a sensitivity analysis.")
    if res["k"] < 5:
        notes.append("No prediction interval: fewer than five studies.")
    if left_out:
        notes.append("Left out: " + "; ".join(f"{x['study']} ({x['why']})" for x in left_out) + ".")
    for m in matching_rows(outcome, rows):
        notes.append(f"Check: {m}. Look at both papers: it may be an extraction slip, two reports of one study, or a coincidence. "
                     "Say what you found as a neutral observation, never as an accusation.")
    summary["notes"] = notes
    R.write_json(os.path.join(META_DIR, f"result-{tag}.json"), summary)
    print(f"{outcome.get('label', outcome['name'])}: {measure} {num(summary['pooled']['estimate'])} (95% CI {num(summary['pooled']['lo'])} to {num(summary['pooled']['hi'])}), {peq(res['p'])}, {res['k']} studies; "
          f"I2 = {res['i2']:.0f}%, tau2 = {res['tau2']:.3f}; {res['tauMethod'] or 'inverse variance'}, {res['ciMethod']}.")
    if "predictionInterval" in summary:
        print(f"95% prediction interval: {num(summary['predictionInterval'][0])} to {num(summary['predictionInterval'][1])}.")
    for n in notes:
        print(n)
    print(f"Wrote {META_DIR}/forest-{tag}.svg, funnel-{tag}.svg and result-{tag}.json")


# ── certainty ─────────────────────────────

def grade_level(g):
    start = 3 if g.get("start") == "high" else 1
    down = sum(int((g.get("downgrades") or {}).get(k, {}).get("levels", 0)) for k in GRADE_DOWN)
    up = sum(int((g.get("upgrades") or {}).get(k, {}).get("levels", 0)) for k in GRADE_UP)
    return CERTAINTY[max(0, min(3, start - down + up))]


def cmd_grade(args):
    need_form()
    sub = args[0] if args else ""
    data = R.read_json(GRADE, {})
    if sub == "set":
        if len(args) < 3:
            R.usage("grade set OUTCOME FILE")
        g = R.load_input(args[2])
        if g.get("start") not in ("high", "low"):
            R.fail('`start` must be "high" (randomised trials, or a study set assessed with ROBINS-I) or "low" (other observational evidence).')
        for key, known in (("downgrades", GRADE_DOWN), ("upgrades", GRADE_UP)):
            for k, v in (g.get(key) or {}).items():
                if k not in known:
                    R.fail(f"{k} is not a GRADE {key[:-1]}: use {', '.join(known)}.")
                if int(v.get("levels", 0)) and not v.get("why"):
                    R.fail(f"{k}: a change needs a `why`.")
        g["confirmed"] = False
        data[args[1]] = g
        R.write_json(GRADE, data)
        print(f"{args[1]}: {grade_level(g)} (draft, until the researcher confirms).")
    elif sub == "confirm":
        if len(args) < 2 or args[1] not in data:
            R.usage("grade confirm OUTCOME, after grade set")
        data[args[1]]["confirmed"] = True
        R.write_json(GRADE, data)
        print(f"{args[1]}: confirmed.")
    elif sub == "table":
        print(evidence_summary(need_form(), data))
    else:
        R.usage("grade set OUTCOME FILE | confirm OUTCOME | table")


def evidence_summary(form, data):
    lines = ["| Outcome | Effect (95% CI) | Studies | Certainty | Why |", "|---|---|---|---|---|"]
    for o in form.get("outcomes") or []:
        res = R.read_json(os.path.join(META_DIR, f"result-{o['name']}.json"), None)
        effect = f"{o['measure']} {num(res['pooled']['estimate'])} ({num(res['pooled']['lo'])} to {num(res['pooled']['hi'])})" if res else "not pooled"
        g = data.get(o["name"])
        cert = (grade_level(g) + ("" if g.get("confirmed") else " (draft)")) if g else "not assessed"
        why = "; ".join(f"{k.replace('_', ' ')}: {v.get('why')}" for k, v in ((g or {}).get("downgrades") or {}).items() if int(v.get("levels", 0)))
        lines.append(f"| {o.get('label', o['name'])} | {effect} | {res['k'] if res else ''} | {cert} | {why} |")
    return "\n".join(lines)


# ── status and record ─────────────────────

def counts(form):
    out = {"studies": 0, "extractPending": 0, "extractConflicts": 0, "needsCheck": 0, "robPending": 0, "robConflicts": 0, "robUnconfirmed": 0}
    for sid in included_studies():
        out["studies"] += 1
        values, conflicts, pending = ex_merged(form, sid)
        out["extractPending"] += bool(pending)
        out["extractConflicts"] += len(conflicts)
        out["needsCheck"] += sum(1 for v in values.values() if (not v.get("verified") or v.get("derived")) and not v.get("resolved") and v.get("value") != NOT_REPORTED)
        _, rc, rp = rob_merged(form, sid)
        out["robPending"] += bool(rp)
        out["robConflicts"] += len(rc)
        out["robUnconfirmed"] += not rob_summary(form, sid)[2]
    return out


def cmd_status(args):
    print(json.dumps(counts(need_form()), indent=1))


def cmd_report(args):
    form = need_form()
    c = counts(form)
    grades = R.read_json(GRADE, {})
    lines = ["# Systematic review: synthesis record", "", "## Data extraction", "",
             f"{c['studies']} studies. {'Two independent AI extractors' if int(R.protocol().get('screeners', 2)) == 2 else 'One AI extractor'} worked from the locked form; every value carries a quote checked against the paper.",
             f"Disagreements on numbers and categories were settled by a researcher. Still open: {c['extractConflicts']} disagreements, {c['needsCheck']} values needing a person's check.", "",
             "## Risk of bias", "", f"Assessed as AI drafts and reviewed by a researcher. Not yet confirmed: {c['robUnconfirmed']} of {c['studies']} studies. One judgement was made per study, not per outcome.", "",
             "## Meta-analysis", ""]
    results = sorted(glob.glob(os.path.join(META_DIR, "result-*.json")))
    for path in results:
        r = R.read_json(path, {})
        lines.append(f"- **{os.path.basename(path)[7:-5]}**: {r['measure']} {num(r['pooled']['estimate'])} (95% CI {num(r['pooled']['lo'])} to {num(r['pooled']['hi'])}), {r['k']} studies, I2 {r['result']['i2']:.0f}%, {r['model']}-effects, {r['tauMethod'] or 'inverse variance'}, {r['ciMethod']}.")
        lines += [f"  - {n}" for n in r.get("notes") or []]
    if not results:
        lines.append("No meta-analysis was run.")
    lines += ["", "## Certainty of evidence", "", evidence_summary(form, grades), "", "## Software", "",
              "Screening, extraction and draft appraisal used Multilo's AI workers. Statistics were calculated by Multilo's script (REML with Hartung-Knapp intervals by default), checked against R's metafor package."]
    out = os.path.join(R.ROOT, "synthesis-record.md")
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(out + ".tmp", out)
    print(f"Wrote {out}")



# ── the write-up: one report, one workbook, always ───────────────────────────
#
# A review must never end as a bare spreadsheet with "This is not a completed
# SLR". `final` always writes the review as it stands:
# report.md (and a Word copy), review.xlsx, the PRISMA figure. Anything still
# open is listed at the top under DRAFT. The prose sections are written by the
# model from `evidence`, but `narrative set` saves one only when every citation
# is an included study, every quoted passage is in that study's text, and every
# number is in a cited paper, the record or the meta-analysis.

NARRATIVE_DIR = os.path.join(R.ROOT, "narrative")
NARRATIVE_INDEX = os.path.join(NARRATIVE_DIR, "index.json")
REPORT_MD = os.path.join(R.ROOT, "report.md")
REPORT_DOCX = os.path.join(R.ROOT, "report.docx")
WORKBOOK = os.path.join(R.ROOT, "review.xlsx")
CITE = re.compile(r"\[(R\d{5}(?:\s*[,;]\s*R\d{5})*)\]")
QUOTED = re.compile(r"[\"\u201c]([^\"\u201d]{30,})[\"\u201d]")
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?(?![\w])")
SPECIAL = ("summary", "discussion", "limitations")
WORD_SCRIPT = os.path.join(os.path.dirname(SELF), "..", "..", "word-document", "scripts", "word_convert.py")


def form_or_none():
    return R.read_json(FORM, None) if os.path.exists(FORM) else None


def study_of(rid, rep):
    return (rep.get(rid) or {}).get("studyOf") or rid


def included_ids():
    """{citable id: study id}: every included report and its study."""
    rep = R.read_json(R.REPORTS, {})
    out = {}
    for rid in R.flow()["box"]["reports_included"]:
        out[rid] = study_of(rid, rep)
        out[study_of(rid, rep)] = study_of(rid, rep)
    return out


def study_texts(sid):
    """The raw text pages of every report of a study (its abstract when it was judged on that)."""
    pages = []
    for rid in report_ids(sid) or [sid]:
        got = R.page_texts((R.read_json(R.REPORTS, {}).get(rid) or {}).get("file"))
        pages += got or []
    return pages


def cmd_evidence(args):
    """What the write-up rests on, study by study, paged under the shell's
    limit: id, label, title, year, journal, whether it was read in full, the
    settled extraction values (when there is a form) and the abstract."""
    form = form_or_none()
    rep = R.read_json(R.REPORTS, {})
    by_id = {r["id"]: r for r in R.live_records()}
    items = []
    for sid in sorted(included_studies(), key=study_label):
        r = by_id.get(sid, {})
        item = {"cite": f"[{sid}]", "label": study_label(sid), "title": r.get("title"), "year": r.get("year"), "journal": r.get("journal"),
                "read": "abstract only" if (rep.get(sid) or {}).get("abstractOnly") else "full text"}
        if form:
            final, _, _ = ex_merged(form, sid)
            item["extracted"] = {k: v.get("value") for k, v in final.items() if v.get("value") not in (None, "", NOT_REPORTED)}
            item["riskOfBias"] = rob_summary(form, sid)[0]
        a = r.get("abstract") or ""
        item["abstract"] = a if len(a) <= 1500 else a[:1500] + " [cut]"
        items.append(item)
    start = int(R.opt(args, "--from", 0))
    page, size = [], 2
    for item in items[start:]:
        if size + len(R.compact(item)) > R.BATCH_CHARS and page:
            break
        page.append(item)
        size += len(R.compact(item)) + 1
    end = start + len(page)
    out = {"studies": len(items), "from": start, "to": end, "items": page}
    if end < len(items):
        out["more"] = f"{R.script_cmd(SELF)} evidence --from {end}"
    print(R.compact(out))


STOP = set("about after again among and are been before being between both but by can could did does during each from had has have "
           "higher however into its lower more most much not only other over same some such than that their them then there these "
           "they this those through under very were what when where which while with within without would studies study".split())


def content_words(text):
    return {w for w in re.findall(r"[a-z][a-z-]{4,}", text.lower()) if w not in STOP}


UNITS = {"%", "ng/l", "ug/l", "mg/l", "g/l", "ng/g", "ug/g", "mg/g", "mg/kg", "ug/kg", "ng/kg", "ng", "ug", "mg", "g", "kg", "ml", "l",
         "nm", "um", "mm", "cm", "m", "km", "h", "hr", "hrs", "hours", "d", "days", "weeks", "months", "years", "min", "s", "c", "°c", "k", "ppm", "ppb"}


def unit_after(text, end):
    """The measurement unit written right after a number ending at `end`, or '',
    in one spelling: "μg/L", "µg L-1", "μg L−1" and "ug l⁻¹" are all "ug/l"
    (so a paper's "31 ± 5 μg L-1" matches "31 μg/L").
    A "± 5" between the number and its unit is skipped."""
    tail = re.sub(r"^\s*(?:±|\+/-)\s*\d+(?:[.,]\d+)?", "", text[end:end + 30])
    m = re.match(r"\s?(%|[°a-zA-Zµμ]+)(?:\s?/\s?([a-zA-Z]+)|\s([a-zA-Z]+)\s?(?:-1|−1|⁻¹)(?![\d]))?", tail)
    if not m:
        return ""
    base = m.group(1).lower().replace("µ", "u").replace("μ", "u")
    per = (m.group(2) or m.group(3) or "").lower()
    u = f"{base}/{per}" if per else base
    return u if u in UNITS else (base if base in UNITS else "")


def same_unit(a, b):
    """Same unit, or one names only the numerator ("31 μg" against "31 μg/L")."""
    return a == b or (a.split("/")[0] == b.split("/")[0] and ("/" not in a or "/" not in b))


def number_ok(tok, allowed_text, small, claim_words=None, unit=""):
    """A number is fine when it is a year, a small count, or it is in the
    allowed text near one of the sentence's own content words, with the same
    unit: "95" in a paper (a 95% CI, or "41-95 ng/L" next to the word salmon)
    does not back "95% of salmon died"."""
    t = tok.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return True
    if not unit and v.is_integer() and (1900 <= v <= 2100 or 0 <= v <= small):
        return True
    for form in {tok, t, t.rstrip("0").rstrip(".") if "." in t else t}:
        if not form:
            continue
        for m in re.finditer(r"(?<![\d.])" + re.escape(form) + r"(?![\d])", allowed_text):
            if unit and not same_unit(unit_after(allowed_text, m.end()), unit):
                continue
            if claim_words is None:
                return True
            near = content_words(allowed_text[max(0, m.start() - 250):m.end() + 250])
            if not claim_words or near & claim_words:
                return True
    return False


def check_narrative(text):
    """The problems that keep a section from being saved (empty = fine)."""
    ids = included_ids()
    small = max(20, len(set(ids.values())))
    meta_text = " ".join(open(p_, encoding="utf-8").read() for p_ in glob.glob(os.path.join(META_DIR, "result-*.json")))
    problems = []
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    for b in blocks:
        lines = [b] if not b.lstrip().startswith(("- ", "* ")) else [l for l in b.splitlines() if l.strip()]
        for para in lines:
            if para.lstrip().startswith(("#", "|")):
                continue
            cited = []
            for m in CITE.finditer(para):
                for rid in re.split(r"\s*[,;]\s*", m.group(1)):
                    if rid not in ids:
                        problems.append(f"[{rid}] is not an included study")
                    else:
                        cited.append(ids[rid])
            texts = {sid: study_texts(sid) for sid in set(cited)}
            for q in QUOTED.findall(para):
                if not any(R.quote_in_paper(q, pg) for pg in texts.values() if pg):
                    problems.append(f'the quote "{q[:60]}..." is not in the studies this sentence cites')
            plain = CITE.sub(" ", para)
            nums = [n for n in NUMBER.findall(plain)]
            if not nums:
                continue
            allowed = meta_text + " " + " ".join("\n".join(pg) for pg in texts.values())
            form = form_or_none()
            if form:
                for sid in set(cited):
                    allowed += " " + " ".join(str(v.get("value")) for v in ex_merged(form, sid)[0].values())
            # Each number is checked against the words of its own sentence.
            bad = []
            for sentence in re.split(r"(?<=[.!?])\s+", plain):
                words = content_words(sentence)
                bad += [m.group(0) for m in NUMBER.finditer(sentence)
                        if not number_ok(m.group(0), allowed, small, words, unit_after(sentence, m.end()))]
            if bad and not cited:
                problems.append(f"a sentence with numbers ({', '.join(bad[:3])}) cites no study: \"{plain.strip()[:70]}...\"")
            elif bad:
                problems.append(f"{', '.join(bad[:3])} is not in the studies cited, the record or the meta-analysis: \"{plain.strip()[:70]}...\"")
    return problems


def cmd_narrative(args):
    R.need_review()
    sub = args[0] if args else ""
    index = R.read_json(NARRATIVE_INDEX, {"order": []})
    if sub == "set":
        if len(args) < 3 or not re.fullmatch(r"[a-z0-9-]{1,40}", args[1]):
            R.usage("narrative set NAME FILE   (NAME: summary, discussion, limitations, or a theme like aging-and-toxicity)")
        name, text = args[1], open(args[2], encoding="utf-8").read().strip()
        if not text:
            R.fail("That file is empty.")
        problems = check_narrative(text)
        if problems:
            R.fail("Not saved: " + "; ".join(dict.fromkeys(problems)) + ". Fix the text from `evidence` and the papers, then save again.")
        os.makedirs(NARRATIVE_DIR, exist_ok=True)
        dest = os.path.join(NARRATIVE_DIR, f"{name}.md")
        with open(dest + ".tmp", "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        os.replace(dest + ".tmp", dest)
        if name not in index["order"]:
            index["order"].append(name)
        index.setdefault("checked", {})[name] = R.now()
        R.write_json(NARRATIVE_INDEX, index)
        print(f"Saved section {name}: every citation, quote and number checked.")
    elif sub == "list":
        print(json.dumps(index, indent=1))
    elif sub == "remove":
        if len(args) < 2 or args[1] not in index["order"]:
            R.usage("narrative remove NAME")
        index["order"].remove(args[1])
        R.write_json(NARRATIVE_INDEX, index)
        print(f"Removed {args[1]} from the report (its file stays in {NARRATIVE_DIR}).")
    else:
        R.usage("narrative set NAME FILE | list | remove NAME")


def narrative(name):
    path = os.path.join(NARRATIVE_DIR, f"{name}.md")
    return open(path, encoding="utf-8").read().strip() if os.path.exists(path) else None


def render_cites(text):
    def one(m):
        labels = [study_label(i) for i in re.split(r"\s*[,;]\s*", m.group(1))]
        return "(" + "; ".join(dict.fromkeys(labels)) + ")"
    return CITE.sub(one, text)


def md_cell(v):
    return str(v if v is not None else "").replace("|", "\\|").replace("\n", " ")


def reference_line(r):
    authors = r.get("authors") or []
    who = ", ".join(authors[:6]) + (", et al." if len(authors) > 6 else "")
    tail = f" https://doi.org/{r['doi']}" if r.get("doi") else (f" PMID {r['pmid']}." if r.get("pmid") else "")
    title = str(r.get("title") or "").rstrip(". ")
    journal = str(r.get("journal") or "").rstrip(". ")
    return f"- {who or 'Unknown'} ({r.get('year') or 'n.d.'}). {title}." + (f" *{journal}*." if journal else "") + tail


def fig(path, alt):
    """A figure link relative to report.md, PNG when there is one (Word), else SVG."""
    png = path[:-4] + ".png"
    use = png if os.path.exists(png) else path
    return f"![{alt}]({os.path.relpath(use, R.ROOT)})" if os.path.exists(use) else ""


def what_is_open(form):
    f = R.flow()
    out = list(f["open"])
    if f["problems"]:
        out += [f"the record does not add up: {x}" for x in f["problems"]]
    if form:
        c = counts(form)
        for key, label in (("extractPending", "studies still to extract"), ("extractConflicts", "extraction disagreements"),
                           ("needsCheck", "extracted values needing a person's check"), ("robPending", "studies still to assess for risk of bias"),
                           ("robConflicts", "risk-of-bias disagreements"), ("robUnconfirmed", "risk-of-bias judgements not confirmed by the researcher")):
            if c[key]:
                out.append(f"{c[key]} {label}")
    elif f["box"]["reports_included"] and f["protocol"].get("synthesis") != "narrative":
        out.append("no extraction form yet (`form set`, or `\"synthesis\": \"narrative\"` in the protocol for a review "
                   "written from the papers without one): the included studies are listed, not extracted")
    if not narrative("summary"):
        out.append("no summary written yet (`narrative set summary FILE`)")
    if f["partial"]:
        out.append("searches not imported in full: " + ", ".join(f"{s['source']} {s['imported']} of {s['reported']}" for s in f["partial"]))
    return f, out


def workbook(f, form):
    """review.xlsx: every record and decision, the full texts, the included
    studies, extraction and risk of bias (when there is a form), the missing papers."""
    p = f["protocol"]
    rec_by = {r["id"]: r for r in R.read_json(R.RECORDS, [])}
    rep = R.read_json(R.REPORTS, {})
    searches = {s["id"]: s for s in f["searches"]}
    ta_state = R.stage_state("ta", p, R.stage_ids("ta", p))
    ta = {s: R.decisions("ta", s) for s in R.SCREENERS}
    ft_state = R.stage_state("ft", p, R.stage_ids("ft", p))
    ft = {s: R.decisions("ft", s) for s in R.SCREENERS}
    res_ta, res_ft = R.resolved("ta"), R.resolved("ft")

    def dec(d):
        return "" if not d else d["decision"] + (f": {d['reason']}" if d.get("reason") else "")
    recs = [["Record", "Title", "First author", "Year", "Journal", "Link", "Source", "Duplicate of",
             "Screener A", "Screener B", "Researcher", "Title/abstract result"]]
    for r in R.read_json(R.RECORDS, []):
        st = ta_state.get(r["id"], ("", None))
        out_of_limits = None if r.get("duplicateOf") else R.limit_reason(r, p)
        result = ("duplicate" if r.get("duplicateOf") else f"removed by the protocol's limits: {out_of_limits}" if out_of_limits
                  else "no abstract: to full text" if not r.get("abstract") and r["kind"] != "other"
                  else "found another way: to full text" if r["kind"] == "other" else
                  {"pass": "to full text", "excluded": f"excluded: {st[1] or ''}", "conflict": "conflict", "pending": "not screened yet"}.get(st[0], ""))
        recs.append([r["id"], r["title"], (r.get("authors") or [""])[0], r.get("year") or "", r.get("journal") or "", R.doi_link(r),
                     (searches.get(r.get("search")) or {}).get("source", r.get("source", "")), r.get("duplicateOf") or "",
                     dec(ta["A"].get(r["id"])), dec(ta["B"].get(r["id"])), dec(res_ta.get(r["id"])), result])
    fts = [["Record", "Title", "Full text", "Screener A", "A quote", "Screener B", "B quote", "Researcher", "Result"]]
    for r in R.ft_candidates(p):
        e = rep.get(r["id"], {})
        basis = ("abstract only" if e.get("abstractOnly") else f"not retrieved: {e['notRetrieved']}" if e.get("notRetrieved")
                 else "full text" if e.get("file") else "no PDF yet")
        st = ft_state.get(r["id"], ("", None))
        a, b = ft["A"].get(r["id"]), ft["B"].get(r["id"])
        fts.append([r["id"], r["title"], basis, dec(a), (a or {}).get("quote") or "", dec(b), (b or {}).get("quote") or "", dec(res_ft.get(r["id"])),
                    {"pass": "included", "excluded": f"excluded: {st[1] or ''}", "conflict": "conflict", "pending": "not screened yet"}.get(st[0], "")])
    inc = [["Study", "Record", "Title", "Year", "Journal", "Link", "Read"]]
    for sid in sorted(included_studies(), key=study_label):
        r = rec_by.get(sid, {})
        inc.append([study_label(sid), sid, r.get("title"), r.get("year") or "", r.get("journal") or "", R.doi_link(r),
                    "abstract only" if rep.get(sid, {}).get("abstractOnly") else "full text"])
    sheets = [("Records", recs), ("Full texts", fts), ("Included studies", inc)]
    if form:
        fields = all_fields(form)
        ex = [["Study", "Record"] + [x["name"] for x in fields] + ["Risk of bias"]]
        rob = [["Study", "Record", "Tool", "Overall", "Confirmed", "Domains"]]
        for sid in sorted(included_studies(), key=study_label):
            final, conflicts, _ = ex_merged(form, sid)
            ex.append([study_label(sid), sid] + ["(disagreement)" if any(c["field"] == x["name"] for c in conflicts)
                                                 else final.get(x["name"], {}).get("value", "") for x in fields] + [rob_summary(form, sid)[0] or ""])
            overall, doms, ok = rob_summary(form, sid)
            rob.append([study_label(sid), sid, rob_tool_for(form, sid), overall or "", "yes" if ok else "no",
                        "; ".join(f"{k}={(v or {}).get('value', '')}" for k, v in (doms or {}).items())])
        sheets += [("Extraction", ex), ("Risk of bias", rob)]
    sheets.append(("Missing full texts", R.missing_rows(p)))
    R.write_xlsx(WORKBOOK, sheets)


def cmd_final(args):
    """The review as it stands, always: report.md (+ report.docx), review.xlsx
    and the PRISMA figure. DRAFT, with what is open, until nothing is."""
    R.need_review()
    form = form_or_none()
    f, open_items = what_is_open(form)
    p, c = f["protocol"], {k: len(v) for k, v in f["box"].items()}
    draft = bool(open_items)
    R.write_figure(os.path.join(R.ROOT, "prisma-2020.svg"), R.prisma_svg(f, draft))
    by_id = {r["id"]: r for r in R.live_records()}
    studies = sorted(included_studies(), key=study_label)
    rep = R.read_json(R.REPORTS, {})
    L = [f"# Systematic review: {p['question']}", ""]
    if draft:
        L += ["> **DRAFT.** This is the review as it stands, not a finished review. Still open:", ">"] + [f"> - {x}" for x in open_items] + [""]
    L += ["## Summary", "", render_cites(narrative("summary") or "_Not written yet._"), "",
          "## Methods", "", "### Protocol", "", f"Question: {p['question']}", "", "Included when:", ""]
    L += [f"- {x}" for x in p["include"]] + ["", "Excluded for:", ""] + [f"- {e['text']} (`{e['code']}`)" for e in p["exclude"]]
    L += ["", f"The protocol was locked on {p['lockedAt'][:10]} before screening."]
    devs = p.get("deviations") or []
    L += ([f"Deviations: " + "; ".join(f"{d['at'][:10]} {d['reason']}" for d in devs) + "."] if devs else ["There were no deviations from it."])
    L += ["", "### Searches", "", "| Source | Date | Query | Reported | Imported |", "|---|---|---|---|---|"]
    for s_ in f["searches"]:
        L.append(f"| {md_cell(s_['source'])} | {s_['date']} | `{md_cell(s_['query']) or '(not recorded)'}` | "
                 f"{s_['reported'] if s_['reported'] is not None else 'not recorded'} | {s_['imported']} |")
    two = int(p.get("screeners", 2)) == 2
    L += ["", "### Screening and full texts", "",
          f"Records were screened on title and abstract, then on full text, by {'two independent AI screeners' if two else 'one AI screener'} "
          "in Multilo working from the locked criteria; a researcher settled every disagreement. Each full-text decision carries a quote "
          "checked against the paper. Free full texts were looked for in Europe PMC, Unpaywall and OpenAlex and on publishers' pages."]
    if R.limits_sentence(f):
        L.append(R.limits_sentence(f))
    if f.get("abstractOnly"):
        L.append(f"Reports with no free full text were judged on their title and abstract, as the protocol set out ({len(f['abstractOnly'])} reports).")
    if f["kappa"] and two:
        L.append(f"Agreement between the two AI screeners (Cohen's kappa): title and abstract {f['kappa']['ta']}, full text {f['kappa']['ft']}.")
    if form:
        L += ["", "### Data extraction and risk of bias", "",
              f"Data were extracted with a locked form by {'two independent AI extractors' if two else 'one AI extractor'}; every value carries "
              "a quote checked against the paper, and disagreements were settled by a researcher. Risk of bias was drafted by AI and reviewed "
              "by a researcher."]
    results = sorted(glob.glob(os.path.join(META_DIR, "result-*.json")))
    L += ["", "### Synthesis", "", ("Effects were pooled with random-effects meta-analysis (REML, Hartung-Knapp intervals) where studies "
                                    "were similar enough; otherwise the evidence is described narratively." if results else
                                    "The studies were synthesised narratively; no meta-analysis was run.")]
    L += ["", "## Results", "", "### Study selection", "",
          f"{c['databases'] + c['registers']} records were found and {c['duplicates']} duplicates removed; {c['screened']} were screened and "
          f"{c['records_excluded']} excluded on title and abstract. Of {c['sought']} reports sought, {c['not_retrieved']} could not be retrieved "
          f"and {c['assessed']} were assessed; {c['studies_included']} studies ({c['reports_included']} reports) were included.", "",
          fig(os.path.join(R.ROOT, "prisma-2020.svg"), "PRISMA 2020 flow diagram"), "", "### Included studies", ""]
    if studies:
        if form:
            fields = [x for x in all_fields(form) if x["type"] != "text"][:6]
            L += ["| Study | " + " | ".join(x["name"] for x in fields) + " | Risk of bias |", "|---|" + "---|" * (len(fields) + 1)]
            for sid in studies:
                final, _, _ = ex_merged(form, sid)
                L.append(f"| {study_label(sid)} | " + " | ".join(md_cell(final.get(x["name"], {}).get("value", "")) for x in fields)
                         + f" | {md_cell(rob_summary(form, sid)[0] or '')} |")
        else:
            L += ["| Study | Title | Journal | Read |", "|---|---|---|---|"]
            for sid in studies:
                r = by_id.get(sid, {})
                L.append(f"| {study_label(sid)} | {md_cell(r.get('title'))} | {md_cell(r.get('journal'))} | "
                         f"{'abstract only' if rep.get(sid, {}).get('abstractOnly') else 'full text'} |")
        L.append("")
        L.append("The full table, with every record and decision, is in `review.xlsx`.")
    else:
        L.append("No study has been included yet.")
    for path in sorted(glob.glob(os.path.join(ROB_DIR, "traffic-light-*.svg"))):
        L += ["", "### Risk of bias", "", fig(path, "Risk of bias")]
    for path in results:
        r = R.read_json(path, {})
        name = os.path.basename(path)[7:-5]
        L += ["", f"### {name}", "", f"{r['measure']} {num(r['pooled']['estimate'])} (95% CI {num(r['pooled']['lo'])} to {num(r['pooled']['hi'])}), "
              f"{r['k']} studies, I² {r['result']['i2']:.0f}%."] + [f"- {n}" for n in r.get("notes") or []]
        L += ["", fig(os.path.join(META_DIR, f"forest-{name}.svg"), f"Forest plot: {name}")]
    if form and form.get("outcomes"):
        L += ["", "### Certainty of evidence (GRADE)", "", evidence_summary(form, R.read_json(GRADE, {}))]
    themes = [n for n in R.read_json(NARRATIVE_INDEX, {"order": []})["order"] if n not in SPECIAL]
    if themes:
        L += ["", "### What the studies found", ""]
        for n in themes:
            L += [f"#### {n.replace('-', ' ').capitalize()}", "", render_cites(narrative(n)), ""]
    if narrative("discussion"):
        L += ["", "## Discussion", "", render_cites(narrative("discussion"))]
    L += ["", "## Limitations", ""]
    auto = []
    if c["not_retrieved"]:
        auto.append(f"{c['not_retrieved']} reports could not be retrieved and were not assessed.")
    if f.get("abstractOnly"):
        auto.append(f"{len(f['abstractOnly'])} reports were judged on their abstract only; conclusions that rest on them are less certain.")
    auto.append("Screening and extraction were done by AI and checked by a researcher; the researcher's checks are the safeguard, "
                "and this use of AI must be reported.")
    L += [f"- {x}" for x in auto]
    if narrative("limitations"):
        L += ["", render_cites(narrative("limitations"))]
    L += ["", "## References (included studies)", ""] + [reference_line(by_id.get(sid, {"title": sid})) for sid in studies]
    os.makedirs(R.ROOT, exist_ok=True)
    with open(REPORT_MD + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    os.replace(REPORT_MD + ".tmp", REPORT_MD)
    workbook(f, form)
    word = "not made"
    if os.path.exists(WORD_SCRIPT):
        import subprocess
        # Run inside the review folder, so the figure links in report.md resolve.
        # report.docx is this command's own output, rebuilt each time (like report.md).
        r = subprocess.run([sys.executable, os.path.abspath(WORD_SCRIPT), "to-docx", os.path.basename(REPORT_MD), os.path.basename(REPORT_DOCX),
                            "--overwrite"], capture_output=True, text=True, cwd=R.ROOT)
        word = REPORT_DOCX if r.returncode == 0 and os.path.exists(REPORT_DOCX) else f"not made ({(r.stdout + r.stderr).strip()[:160]})"
    print(json.dumps({"draft": draft, "open": open_items, "report": REPORT_MD, "word": word, "workbook": WORKBOOK,
                      "figure": os.path.join(R.ROOT, "prisma-2020.svg"), "studies": len(studies)}, indent=1))


def main(argv):
    if argv and argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    argv = R.take_root(argv)
    if not argv:
        R.usage(__doc__)
    table = {"form": cmd_form, "work": cmd_work, "task": cmd_task, "save": cmd_save, "conflicts": cmd_conflicts, "resolve": cmd_resolve, "rob-assign": cmd_rob_assign,
             "rob-show": cmd_rob_show, "rob-confirm": cmd_rob_confirm, "rob-plot": cmd_rob_plot, "table": cmd_table, "meta": cmd_meta, "grade": cmd_grade, "status": cmd_status, "report": cmd_report,
             "evidence": cmd_evidence, "narrative": cmd_narrative, "final": cmd_final}
    fn = table.get(argv[0])
    if not fn:
        R.usage(__doc__)
    fn(argv[1:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
