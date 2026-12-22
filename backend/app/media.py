from pathlib import Path
import os, hashlib, shutil, warnings
import threading
from PIL import Image, ImageOps
from .db import uid, js, now, one
from .catalog import check, card, copy, cover

Image.MAX_IMAGE_PIXELS = 85000000
_decode = threading.Semaphore(1)


def full_image(root, h):
    dest = cache(root, h, "full")
    with _decode:
        if not dest.is_file():
            tmp = root / "tmp" / uid()
            try:
                with Image.open(original(root, h)) as im:
                    check(
                        im.width * im.height <= Image.MAX_IMAGE_PIXELS,
                        "Risoluzione non supportata",
                    )
                    ImageOps.exif_transpose(im).convert("RGB").save(
                        tmp, "JPEG", quality=96
                    )
                tmp.replace(dest)
            finally:
                tmp.unlink(missing_ok=True)
    return dest


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def original(root, h):
    return root / "originals" / h[:2] / h


def cache(root, h, size):
    return root / "cache" / (h + "-" + size + ".jpg")


def preview(root, h, force=False):
    file = original(root, h)
    details = {
        "format": None,
        "width": None,
        "height": None,
        "pages": None,
        "status": "Illeggibile",
    }
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(file) as im:
                details.update(
                    format=im.format,
                    width=im.width,
                    height=im.height,
                    pages=getattr(im, "n_frames", 1),
                )
                if im.format not in (
                    "JPEG",
                    "TIFF",
                    "PNG",
                    "GIF",
                    "BMP",
                    "WEBP",
                    "AVIF",
                    "MPO",
                ):
                    return details
                im.draft("RGB", (1800, 1800))
                im.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
                img = ImageOps.exif_transpose(im)
                if img.mode in ("P", "RGBA", "LA"):
                    rgba = img.convert("RGBA")
                    img = Image.new("RGB", rgba.size, "white")
                    img.paste(rgba, mask=rgba.getchannel("A"))
                else:
                    img = img.convert("RGB")
                for name, width in (("large", 1800), ("small", 440)):
                    dest = cache(root, h, name)
                    if dest.exists() and not force:
                        continue
                    img.thumbnail((width, width), Image.Resampling.LANCZOS)
                    tmp = root / "tmp" / uid()
                    img.save(tmp, "JPEG", quality=88)
                    tmp.replace(dest)
                details["status"] = "ok"
    except (
        OSError,
        ValueError,
        TypeError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        MemoryError,
        OverflowError,
        IndexError,
    ):
        pass
    return details


def stage(root, stream):
    tmp = root / "tmp" / uid()
    h = hashlib.sha256()
    size = 0
    try:
        with tmp.open("xb") as f:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                if size > 2**31:
                    raise ValueError("File oltre 2 GB")
                h.update(chunk)
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())
        key = h.hexdigest()
        dest = original(root, key)
        dest.parent.mkdir(exist_ok=True)
        if dest.exists():
            check(
                digest(dest) == key, "Originale già presente con contenuto danneggiato"
            )
        else:
            check(digest(tmp) == key, "Copia non verificata")
            tmp.replace(dest)
        info = preview(root, key)
        return key, size, info
    finally:
        tmp.unlink(missing_ok=True)


def register(c, source, name, batch, proposal, prepared, target=None):
    h, size, meta = prepared
    key = name.casefold() if os.getenv("TECA_CASE", "windows") == "windows" else name
    previous = one(
        c, "select id from occurrences where source=? and pathkey=?", (source, key)
    )
    if previous and one(
        c,
        "select id from occurrences where source=? and pathkey=? and hash=?",
        (source, key, h),
    ):
        return "unchanged", False, False
    repeated = bool(one(c, "select 1 from blobs where hash=?", (h,)))
    c.execute(
        "insert or ignore into blobs values(?,?,?,?,?,?,?)",
        (
            h,
            size,
            meta["format"],
            meta["width"],
            meta["height"],
            meta["pages"],
            meta["status"],
        ),
    )
    oid = c.execute(
        "insert into occurrences(source,path,pathkey,name,hash,batch,created,proposal) values(?,?,?,?,?,?,?,?)",
        (source, name, key, Path(name).name, h, batch, now(), js(proposal)),
    ).lastrowid
    manual = target is not None
    if not manual:
        data = {**proposal, "referenceText": proposal.get("reference", "")}
        cid = card(c, data)
        target = copy(c, cid, {}, state="pending")
    c.execute(
        "insert into photos(copy,occurrence,role,position,cover) values(?,?,?,(select count(*) from photos where copy=?),?)",
        (target, oid, proposal.get("role", "altro"), target, int(not manual)),
    )
    if manual:
        cover(c, target)
    return "version" if previous else "new", repeated, meta["status"] != "ok"


def enough(folder, size):
    check(
        shutil.disk_usage(folder).free > size + 128 * 1024 * 1024,
        "Spazio insufficiente, libera spazio e riprova.",
    )
