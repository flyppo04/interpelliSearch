"""Filtro a parole chiave (config/filters.yaml). Maiuscole e trattini non contano: "A-041" = "a041"."""
import re

# codici delle classi di concorso e dei profili ATA: A041, AB24, AI55, AM2B, B016, BC02, ADSS, EEEE, AR02...
CODE = re.compile(r"\b(a\d{2,3}|a[a-z]\d{2}|a[a-z]2[a-z]|b\d{2,3}|b[a-z]\d{2}|ad(?:ss|mm|ee|aa)|eeee|aaaa)\b")


def _norm(text):
    # "A-041" -> "a041", ma "A040-SCIENZE" -> "a040 scienze" (altrimenti il codice non è più una parola a sé)
    return " ".join(re.sub(r"-(?=\d)", "", text.lower()).replace("-", " ").split())


def _code(c):
    """a41 -> A041, b16 -> B016: stessa forma per lo stesso codice."""
    m = re.fullmatch(r"([ab])(\d{2})", c)
    return (m[1] + "0" + m[2] if m else c).upper()


def classes(text, rules):
    """Etichette delle classi di concorso trovate nel testo. Lista vuota = avviso da scartare."""
    t = _norm(text)

    def has(words):
        return any(_norm(w) in t for w in words or [])

    if rules.get("must_any") and not has(rules["must_any"]):
        return []
    if has(rules.get("exclude_any")):
        return []
    # prima i sinonimi del yaml ("laboratorio di informatica" = B016), poi ogni codice scritto nel testo
    found = [label for label, words in (rules.get("classes") or {}).items() if has(words)]
    found += [c for c in dict.fromkeys(_code(c) for c in CODE.findall(t)) if c not in found]
    if not found:
        found = ["informatica, classe da verificare" if has(rules.get("other")) else "classe non indicata"]
    return found
