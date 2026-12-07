"""Übersetzungen prüfen: python ci/i18n_check.py [--missing]

- Jeder Text in _("…") und ngettext("…", "…", n) braucht eine englische Übersetzung in mhsfm/lang_en.py.
- Übersetzung und Original haben dieselben Platzhalter ({name}).
- _("…").format(…) füllt alle Platzhalter des Textes (sonst KeyError erst beim Anzeigen).
- Übersetzungen, die im Code nicht mehr vorkommen, werden gemeldet.

--missing gibt die fehlenden Texte als Python-Wörterbuch aus (Vorlage zum Übersetzen).
Rückgabewert 1 bei Fehlern.
"""
import ast
import glob
import os
import string
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def fields(text):
    """Namen der Platzhalter ({name}, {name:spec}); {{ }} zählen nicht."""
    return {f[1].split(".")[0].split("[")[0] for f in string.Formatter().parse(text) if f[1] is not None}


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def collect():
    """{text: [orte]} und Fehlerliste (z.B. _() mit nicht-literalem Argument, fehlende format-Argumente)."""
    texts, errors = {}, []
    for path in sorted(glob.glob(os.path.join(ROOT, "mhsfm", "*.py"))):
        rel = os.path.relpath(path, ROOT)
        tree = ast.parse(open(path, encoding="utf-8").read())
        parents = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("_", "ngettext")):
                continue
            where = f"{rel}:{node.lineno}"
            n = 1 if node.func.id == "_" else 2
            lits = [literal(a) for a in node.args[:n]]
            if len(node.args) < n or None in lits:
                if not (rel.endswith("i18n.py") and node.func.id == "_"):
                    errors.append(f"{where}: {node.func.id}() ohne festen Text")
                continue
            for t in lits:
                texts.setdefault(t, []).append(where)
            # _("…").format(…) / ngettext(…).format(…): alle Platzhalter versorgt?
            p = parents.get(node)
            if isinstance(p, ast.Attribute) and p.attr == "format" and isinstance(parents.get(p), ast.Call):
                call = parents[p]
                if any(isinstance(k, ast.keyword) and k.arg is None for k in call.keywords):
                    continue  # **kwargs: nicht prüfbar
                given = {k.arg for k in call.keywords} | {str(i) for i in range(len(call.args))}
                for t in lits:
                    missing = fields(t) - given
                    if missing:
                        errors.append(f"{where}: format() ohne {', '.join(sorted(missing))} für {t!r}")
    return texts, errors


def main():
    from mhsfm.lang_en import EN
    texts, errors = collect()
    missing = [t for t in texts if t not in EN]
    for t, tr in EN.items():
        if t in texts and fields(t) != fields(tr):
            errors.append(f"Platzhalter weichen ab: {t!r} → {tr!r}")
        if not tr.strip() and t.strip():
            errors.append(f"Leere Übersetzung: {t!r}")
    unused = [t for t in EN if t not in texts]
    if "--missing" in sys.argv:
        print("MISSING = {")
        for t in missing:
            print(f"    {t!r}: '',  # {texts[t][0]}")
        print("}")
        return 0
    for t in missing:
        errors.append(f"{texts[t][0]}: keine Übersetzung für {t!r}")
    for t in unused:
        print(f"Hinweis: Übersetzung wird nicht mehr verwendet: {t!r}")
    for e in errors:
        print(e)
    print(f"{len(texts)} Texte, {len(EN)} Übersetzungen, {len(errors)} Fehler")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
