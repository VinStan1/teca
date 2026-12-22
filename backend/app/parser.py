import re, unicodedata
from pathlib import PurePosixPath
from collections import Counter


def norm(s):
    return " ".join(
        re.sub(r"[\W_]+", "", x)
        for x in re.findall(
            r"[^\W_]+",
            unicodedata.normalize("NFKD", str(s or "").casefold())
            .encode("ascii", "ignore")
            .decode(),
        )
    )


def numkey(s):
    return re.sub(
        r"\d+", lambda m: str(int(m[0])), str(s or "").casefold().replace(" ", "")
    )


def natural(s):
    return re.sub(r"\d+", lambda m: m[0].zfill(16), numkey(s)) or "~"


def clean(s):
    return re.sub(r"[_\s]+", " ", s).strip(" .-")


def label(s):
    s = clean(s)
    return s.title() if s.isupper() or s.islower() else s


ROLE = {
    "cover": "fronte",
    "front": "fronte",
    "fronte": "fronte",
    "back": "retro",
    "retro": "retro",
    "dorso": "dorso",
    "detail": "dettaglio",
    "dettaglio": "dettaglio",
    "firma": "firma",
    "interno": "interno",
    "difetto": "difetto",
}
NUM = r"(\d+(?:\s*(?:bis|ter)|[A-Za-z]|/\d+)?)\b"
CAM = r"^(?:img|dscn?|scan(?:ner)?|pict|photo|foto|p)\s*[- ]?\d{3,}|^\d{6,}|^(?:19|20)\d\d[- ]\d{2}[- ]\d{2}"
GENERIC = r"^(?:foto.*|scan.*|immagini|fumetti|varie.*|misti|albi|copertine|comics|.* files|.* file|[0-9 ]+)$"


def parse(path, rules=None):
    f = PurePosixPath(path.replace("\\", "/"))
    directory = str(f.parent)
    folder = label(f.parent.name)
    s = clean(f.stem)
    raw = s
    evidence = {}
    out = {
        "kind": "unknown",
        "title": f.stem,
        "series": "",
        "number": "",
        "role": "altro",
        "page": "",
        "reference": "",
        "edition": "",
        "variant": "",
        "warnings": [],
        "evidence": evidence,
        "version": 1,
    }

    def setfield(k, v, source, why, confidence="alta"):
        out[k] = v
        evidence[k] = {"fragment": source, "rule": why, "confidence": confidence}

    prefix = next(
        (
            x
            for x in sorted(rules or {}, key=len, reverse=True)
            if directory == x or directory.startswith(x + "/")
        ),
        None,
    )
    mapping = (rules or {}).get(prefix, {})
    art = bool(re.search(r"tavol|original[i e]*\b", directory, re.I))
    if re.search(r"\(\d+\)|\bcopia\b", s, re.I):
        out["warnings"].append("Possibile ripetizione del file")
        s = re.sub(r"\(\d+\)|\bcopia\b", "", s, flags=re.I).strip()
    role = re.search(r"\b(" + "|".join(ROLE) + r")\b", s, re.I)
    if role:
        setfield("role", ROLE[role[1].lower()], role[0], "Indicatore di vista")
        s = clean(s[: role.start()] + " " + s[role.end() :])
    if art:
        setfield("kind", "art", directory, "Cartella di tavole")
        if not role:
            setfield("role", "tavola intera", directory, "Contesto cartella", "media")
    page = re.search(r"\b(?:tav(?:ola)?|pag(?:ina)?)\.?\s*(\d+)\b", s, re.I)
    if page:
        setfield("page", page[1], page[0], "Numero di pagina")
        s = clean(s[: page.start()] + s[page.end() :])
    for key, rx in [
        ("edition", r"\b(?:ristampa|rist\.?|riedizione)(?:\s+\d+)?\b"),
        ("variant", r"\bvariant(?:e)?(?:\s+[a-z0-9])?\b"),
    ]:
        m = re.search(rx, s, re.I)
        if m:
            setfield(key, m[0], m[0], "Qualificatore editoriale", "media")
            s = clean(s[: m.start()] + s[m.end() :])
    explicit = re.search(r"(?:\bn(?:umero|um)?[.°º]?|#)\s*" + NUM, s, re.I)
    camera = re.search(CAM, s, re.I)
    match = explicit
    if not match and not camera:
        s = re.sub(
            r"\b(?:serie|vol(?:ume)?|foto|scansione|pag)\.?\s*\d+\b", "", s, flags=re.I
        ).strip()
        match = next(
            (
                x
                for x in re.finditer(r"(?<!\w)" + NUM, s, re.I)
                if not re.fullmatch(r"(?:19|20)\d\d|\d{5,}", x[1])
            ),
            None,
        )
    if match:
        name = clean(re.sub(r"\b(?:19|20)\d\d\b", "", s[: match.start()]))
        if re.search(r"\b(?:19|20)\d\d\b", s):
            out["warnings"].append("Possibile anno da verificare")
        usable = folder and not re.fullmatch(GENERIC, norm(folder)) and not art
        candidate = (
            label(name)
            if name and re.search("[a-z]", name, re.I)
            else (folder if usable else "")
        )
        if (
            candidate
            and usable
            and norm(candidate) != norm(folder)
            and norm(candidate) not in norm(folder)
            and norm(folder) not in norm(candidate)
        ):
            out["warnings"].append(
                "Nome e cartella diversi: " + candidate + " / " + folder
            )
        if art:
            if explicit:
                setfield(
                    "reference",
                    candidate + " " + match[1],
                    match[0],
                    "Riferimento editoriale proposto",
                    "media",
                )
        elif candidate or explicit or mapping.get("series"):
            setfield(
                "kind",
                "book",
                raw,
                "Numerazione editoriale",
                "alta" if explicit or role else "media",
            )
            setfield(
                "number",
                match[1],
                match[0],
                "Indicatore esplicito" if explicit else "Testata e numero",
                "alta" if explicit or role else "media",
            )
            if candidate:
                setfield(
                    "series",
                    candidate,
                    name or folder,
                    "Prefisso del nome" if name else "Cartella",
                    "media",
                )
            out["title"] = ""
    elif camera:
        out["warnings"].append("Progressivo fotografico")
    if prefix:
        for k in ("kind", "series"):
            if mapping.get(k):
                setfield(k, mapping[k], prefix, "Regola del percorso")
        if out["kind"] == "art":
            out["number"] = ""
    if out["kind"] == "unknown":
        out["warnings"].append("Classificazione incerta")
    return out


def suggestions(items):
    counts = Counter(
        (norm(x["series"]), numkey(x["number"]))
        for x in items
        if x["series"] and x["number"]
    )
    return sum(v for v in counts.values() if v > 1)
