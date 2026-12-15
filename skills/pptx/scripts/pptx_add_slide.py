"""pptx_add_slide.py — add a slide to an unpacked .pptx: a copy of one, or a new
one from a layout, with all of PowerPoint's bookkeeping kept in step.

    python pptx_add_slide.py DIR --copy SLIDE [--at N]
    python pptx_add_slide.py DIR --layout LAYOUT [--at N]

DIR is the folder office_unpack.py made. SLIDE is a show number (3) or a file
(slide7.xml). LAYOUT is a layout's name ("Title and Content"), a show-order
number in the master's list (2), or a file (slideLayout2.xml). --at is the show
position of the new slide (default: right after the copied slide, or last).

What a new slide needs, all done here:
    ppt/slides/slideN.xml + _rels   the slide (a copy keeps its layout and images)
    ppt/presentation.xml            a <p:sldId> in the show order
    ppt/_rels/presentation.xml.rels the relationship that names the file
    [Content_Types].xml             the part's content type
    notes and charts                a copied slide gets its OWN notes and charts
                                    (two slides sharing one chart breaks PowerPoint)
    docProps/app.xml                the slide count

Then: Edit the new slide's text, and python office_pack.py DIR OUT.pptx.
"""

import argparse
import os
import re
import shutil
import sys

from office_unpack import lxml

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
EP = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
SLIDE_CT = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
NOTES_CT = "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"


def fail(msg):
    print(f"FAILED: {msg}")
    sys.exit(1)


class Pkg:
    """The unpacked package: parts by path, relationships, content types."""

    def __init__(self, etree, root):
        self.etree = etree
        self.root = root
        self.ct = self.load("[Content_Types].xml")

    def path(self, part):
        return os.path.join(self.root, *part.split("/"))

    def load(self, part):
        return self.etree.parse(self.path(part), self.etree.XMLParser(remove_blank_text=False))

    def save(self, tree, part):
        os.makedirs(os.path.dirname(self.path(part)), exist_ok=True)
        tree.write(self.path(part), xml_declaration=True, encoding="UTF-8", standalone=True)

    @staticmethod
    def rels_of(part):
        d, f = os.path.split(part)
        return f"{d}/_rels/{f}.rels" if d else f"_rels/{f}.rels"

    @staticmethod
    def resolve(part, target):
        """A relationship target, relative to the part that owns it, as a package path."""
        base = os.path.dirname(part)
        return os.path.normpath(os.path.join(base, target)).replace("\\", "/")

    @staticmethod
    def relative(part, target_part):
        return os.path.relpath(target_part, os.path.dirname(part)).replace("\\", "/")

    def override(self, part):
        for o in self.ct.getroot():
            if o.get("PartName") == f"/{part}":
                return o.get("ContentType")
        return None

    def add_override(self, part, content_type):
        if self.override(part):
            return
        o = self.etree.SubElement(self.ct.getroot(), f"{{{CT}}}Override")
        o.set("PartName", f"/{part}")
        o.set("ContentType", content_type)

    def next_name(self, folder, stem, ext=".xml"):
        n = 1
        while os.path.exists(self.path(f"{folder}/{stem}{n}{ext}")):
            n += 1
        return f"{folder}/{stem}{n}{ext}"


def presentation_rels(pkg):
    part = "ppt/_rels/presentation.xml.rels"
    return pkg.load(part), part


def slide_order(pkg):
    """[(sldId element, slide part)] in show order."""
    pres = pkg.load("ppt/presentation.xml")
    rels, _ = presentation_rels(pkg)
    by_id = {r.get("Id"): pkg.resolve("ppt/presentation.xml", r.get("Target")) for r in rels.getroot()}
    lst = pres.getroot().find(f"{{{P}}}sldIdLst")
    out = [] if lst is None else [(s, by_id.get(s.get(f"{{{R}}}id"))) for s in lst]
    return pres, out


def copy_with_rels(pkg, src, dst, retarget, extra=None):
    """Copy part `src` to `dst`, and its relationships; `retarget(rel, target_part)`
    may return a different target part for a relationship (a copied chart)."""
    shutil.copyfile(pkg.path(src), pkg.path(dst))
    src_rels = Pkg.rels_of(src)
    if not os.path.exists(pkg.path(src_rels)):
        return
    rels = pkg.load(src_rels)
    for r in rels.getroot():
        if r.get("TargetMode") == "External":
            continue
        tp = Pkg.resolve(src, r.get("Target"))
        new_tp = retarget(r, tp)
        if new_tp != tp:
            r.set("Target", Pkg.relative(dst, new_tp))
    if extra:
        extra(rels)
    pkg.save(rels, Pkg.rels_of(dst))


def duplicate_chart(pkg, chart_part):
    """A chart part copied under a new name, with its own copies of what it embeds."""
    folder = os.path.dirname(chart_part)
    new = pkg.next_name(folder, "chart")

    def sub(rel, tp):
        if rel.get("Type", "").endswith(("/package", "/oleObject")):
            ext = os.path.splitext(tp)[1]
            stem = re.sub(r"\d*$", "", os.path.splitext(os.path.basename(tp))[0]) or "embed"
            dup = pkg.next_name(os.path.dirname(tp), stem, ext)
            shutil.copyfile(pkg.path(tp), pkg.path(dup))
            ct = pkg.override(tp)
            if ct:
                pkg.add_override(dup, ct)
            return dup
        if rel.get("Type", "").endswith(("/chartStyle", "/chartColorStyle")):
            ext = os.path.splitext(tp)[1]
            stem = re.sub(r"\d*$", "", os.path.splitext(os.path.basename(tp))[0])
            dup = pkg.next_name(os.path.dirname(tp), stem, ext)
            shutil.copyfile(pkg.path(tp), pkg.path(dup))
            ct = pkg.override(tp)
            if ct:
                pkg.add_override(dup, ct)
            return dup
        return tp

    copy_with_rels(pkg, chart_part, new, sub)
    ct = pkg.override(chart_part)
    if ct:
        pkg.add_override(new, ct)
    return new


def layout_part(pkg, which):
    """A layout by name, master-list number or file name."""
    layouts = sorted(f for f in os.listdir(pkg.path("ppt/slideLayouts")) if f.endswith(".xml"))
    if which.endswith(".xml") and which in layouts:
        return f"ppt/slideLayouts/{which}"
    names = {}
    for f in layouts:
        root = pkg.load(f"ppt/slideLayouts/{f}").getroot()
        csld = root.find(f"{{{P}}}cSld")
        names[f] = (csld.get("name") if csld is not None else "") or ""
    for f, n in names.items():
        if n.lower() == which.lower():
            return f"ppt/slideLayouts/{f}"
    if which.isdigit():
        master = pkg.load("ppt/slideMasters/slideMaster1.xml").getroot()
        mrels = pkg.load("ppt/slideMasters/_rels/slideMaster1.xml.rels").getroot()
        by_id = {r.get("Id"): Pkg.resolve("ppt/slideMasters/slideMaster1.xml", r.get("Target")) for r in mrels}
        lst = master.find(f"{{{P}}}sldLayoutIdLst")
        order = [by_id.get(x.get(f"{{{R}}}id")) for x in (lst if lst is not None else [])]
        i = int(which)
        if 1 <= i <= len(order) and order[i - 1]:
            return order[i - 1]
    fail(f'no layout "{which}". Layouts: ' + "; ".join(f'{n or "(unnamed)"} ({f})' for f, n in names.items()))


def slide_from_layout(etree, layout_root):
    """A new slide with the layout's placeholders, empty — PowerPoint shows their prompts."""
    nsmap = {"a": A, "r": R, "p": P}
    sld = etree.Element(f"{{{P}}}sld", nsmap=nsmap)
    csld = etree.SubElement(sld, f"{{{P}}}cSld")
    tree = etree.SubElement(csld, f"{{{P}}}spTree")
    tree.append(etree.fromstring(
        f'<p:nvGrpSpPr xmlns:p="{P}"><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'))
    tree.append(etree.fromstring(
        f'<p:grpSpPr xmlns:p="{P}" xmlns:a="{A}"><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
        '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'))
    next_id = 2
    for sp in layout_root.iter(f"{{{P}}}sp"):
        ph = sp.find(f"{{{P}}}nvSpPr/{{{P}}}nvPr/{{{P}}}ph")
        if ph is None or ph.get("type") in ("dt", "ftr", "sldNum"):
            continue
        name = sp.find(f"{{{P}}}nvSpPr/{{{P}}}cNvPr").get("name", "Placeholder")
        new = etree.SubElement(tree, f"{{{P}}}sp")
        nv = etree.SubElement(new, f"{{{P}}}nvSpPr")
        c = etree.SubElement(nv, f"{{{P}}}cNvPr")
        c.set("id", str(next_id)); c.set("name", name)
        next_id += 1
        cnv = etree.SubElement(nv, f"{{{P}}}cNvSpPr")
        etree.SubElement(cnv, f"{{{A}}}spLocks").set("noGrp", "1")
        nvpr = etree.SubElement(nv, f"{{{P}}}nvPr")
        nph = etree.SubElement(nvpr, f"{{{P}}}ph")
        for k, v in ph.attrib.items():
            nph.set(k, v)
        etree.SubElement(new, f"{{{P}}}spPr")
        body = etree.SubElement(new, f"{{{P}}}txBody")
        etree.SubElement(body, f"{{{A}}}bodyPr")
        etree.SubElement(body, f"{{{A}}}lstStyle")
        etree.SubElement(body, f"{{{A}}}p")
    clr = etree.SubElement(sld, f"{{{P}}}clrMapOvr")
    etree.SubElement(clr, f"{{{A}}}masterClrMapping")
    return etree.ElementTree(sld)


def main():
    ap = argparse.ArgumentParser(description="Add a slide to an unpacked .pptx.")
    ap.add_argument("dir")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--copy", help="show number or slideN.xml to duplicate")
    g.add_argument("--layout", help="layout name, master-list number or slideLayoutN.xml")
    ap.add_argument("--at", type=int, default=None, help="show position of the new slide (1 = first)")
    a = ap.parse_args()

    etree = lxml()
    if not os.path.exists(os.path.join(a.dir, "ppt", "presentation.xml")):
        fail(f"{a.dir} is not an unpacked .pptx (no ppt/presentation.xml). Run office_unpack.py first.")
    pkg = Pkg(etree, a.dir)
    pres, order = slide_order(pkg)
    new_slide = pkg.next_name("ppt/slides", "slide")

    if a.copy:
        src = None
        if a.copy.isdigit() and 1 <= int(a.copy) <= len(order):
            src = order[int(a.copy) - 1][1]
        elif a.copy.endswith(".xml"):
            src = next((p for _, p in order if p and p.endswith("/" + a.copy)), None)
        if not src:
            fail(f'no slide "{a.copy}" in the show (it has {len(order)}: use a number from 1 to {len(order)} or a slideN.xml).')
        made_notes = []

        def sub(rel, tp):
            t = rel.get("Type", "")
            if t.endswith("/notesSlide"):
                notes = pkg.next_name("ppt/notesSlides", "notesSlide")

                def point_back(nrels):
                    for nr in nrels.getroot():
                        if nr.get("Type", "").endswith("/slide"):
                            nr.set("Target", Pkg.relative(notes, new_slide))

                copy_with_rels(pkg, tp, notes, lambda r2, t2: t2, point_back)
                pkg.add_override(notes, NOTES_CT)
                made_notes.append(notes)
                return notes
            if t.endswith("/chart"):
                return duplicate_chart(pkg, tp)
            return tp

        copy_with_rels(pkg, src, new_slide, sub)
        at = a.at if a.at else [p for _, p in order].index(src) + 2
        what = f"a copy of slide {[p for _, p in order].index(src) + 1} ({os.path.basename(src)})"
    else:
        layout = layout_part(pkg, a.layout)
        slide_from_layout(etree, pkg.load(layout).getroot()).write(
            pkg.path(new_slide), xml_declaration=True, encoding="UTF-8", standalone=True)
        rels = etree.Element(f"{{{PR}}}Relationships", nsmap={None: PR})
        r = etree.SubElement(rels, f"{{{PR}}}Relationship")
        r.set("Id", "rId1"); r.set("Type", f"{REL}/slideLayout"); r.set("Target", Pkg.relative(new_slide, layout))
        pkg.save(etree.ElementTree(rels), Pkg.rels_of(new_slide))
        at = a.at if a.at else len(order) + 1
        what = f"a new slide from layout {os.path.basename(layout)}"

    # The show order, the relationship that names the file, its content type.
    prels, prels_part = presentation_rels(pkg)
    used = {x.get("Id") for x in prels.getroot()}
    n = 1
    while f"rId{n}" in used:
        n += 1
    rid = f"rId{n}"
    rel = etree.SubElement(prels.getroot(), f"{{{PR}}}Relationship")
    rel.set("Id", rid); rel.set("Type", f"{REL}/slide"); rel.set("Target", Pkg.relative("ppt/presentation.xml", new_slide))
    pkg.save(prels, prels_part)
    lst = pres.getroot().find(f"{{{P}}}sldIdLst")
    if lst is None:
        lst = etree.Element(f"{{{P}}}sldIdLst")
        pres.getroot().find(f"{{{P}}}sldMasterIdLst").addnext(lst)
    sid = max([int(s.get("id")) for s in lst] + [255]) + 1
    new = etree.Element(f"{{{P}}}sldId")
    new.set("id", str(sid)); new.set(f"{{{R}}}id", rid)
    at = max(1, min(at, len(lst) + 1))
    lst.insert(at - 1, new)
    pkg.save(pres, "ppt/presentation.xml")
    pkg.add_override(new_slide, SLIDE_CT)
    pkg.save(pkg.ct, "[Content_Types].xml")
    app = "docProps/app.xml"
    if os.path.exists(pkg.path(app)):
        t = pkg.load(app)
        s = t.getroot().find(f"{{{EP}}}Slides")
        if s is not None:
            s.text = str(len(lst))
            pkg.save(t, app)

    print(f"ADDED {what} as {new_slide} at show position {at} of {len(lst)}. "
          "Edit its text in that file, then rebuild with office_pack.py.")


if __name__ == "__main__":
    main()
