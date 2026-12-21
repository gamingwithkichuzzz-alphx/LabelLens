"""ocr_engine.py - turns a photo of a label into text.

Order of attempts:
  1. Tesseract (pytesseract)  - needs the free Tesseract program installed (see README)
  2. RapidOCR                 - optional pip-only fallback:  pip install rapidocr-onnxruntime
Settings (optional environment variables):
  TESSERACT_CMD = full path to tesseract.exe   (Windows, if not found automatically)
  OCR_LANGS     = eng  (or eng+kan+hin if those language packs are installed)
"""
import os

from expiry_parser import parse_label


class OCRUnavailable(Exception):
    pass


def _prepare(data):
    """Make the photo easier to read: grey, bigger, two versions (soft + high contrast)."""
    try:
        import cv2
        import numpy as np
    except ImportError as e:
        raise OCRUnavailable("OpenCV is missing. Run: pip install -r requirements.txt") from e
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("That file is not a readable image.")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    longest = max(gray.shape)
    if longest < 1600:
        f = 1600 / longest
        gray = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    hard = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    return [gray, hard]


def _tesseract(images):
    import pytesseract
    if os.environ.get("TESSERACT_CMD"):
        pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
    langs = os.environ.get("OCR_LANGS", "eng")
    return [pytesseract.image_to_string(im, lang=langs, config="--psm 6") for im in images]


def _rapid(images):
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    out = []
    for im in images[:1]:
        res, _ = engine(im)
        out.append("\n".join(r[1] for r in (res or [])))
    return out


def image_to_text(data):
    """Returns the best text found in the photo (the version where a date was understood best)."""
    images = _prepare(data)
    texts = None
    for engine in (_tesseract, _rapid):
        try:
            texts = engine(images)
            break
        except Exception:  # not installed / program missing -> try the next engine
            continue
    if texts is None:
        raise OCRUnavailable("No OCR engine found. Install Tesseract (see README step 3) and restart the app. "
                             "Meanwhile you can paste the label text instead.")
    score = {"ok": 3, "review": 2, "not_found": 0}
    return max(texts, key=lambda tx: score[parse_label(tx)["status"]] * 1000 + len(tx.strip()))


def read_barcode(data):
    """Reads a barcode number from a photo (works for any browser/device). Returns the digits or None."""
    try:
        import cv2
        import numpy as np
        detector = cv2.barcode.BarcodeDetector()
    except Exception as e:
        raise OCRUnavailable("Barcode reading needs opencv-python-headless 4.8 or newer.") from e
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("That file is not a readable image.")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    tries = [img, gray]
    for scale in (0.5, 1.5, 2.0):
        tries.append(cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC))
    tries.append(cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE))
    tries.append(cv2.rotate(gray, cv2.ROTATE_90_COUNTERCLOCKWISE))
    for im in tries:
        try:
            ok, infos, _types, _pts = detector.detectAndDecodeWithType(im)
        except cv2.error:
            continue
        if ok:
            for code in infos:
                if code:
                    return code
    return None
