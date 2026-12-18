"""Bounded, optional Tesseract OCR over an explicitly selected snapshot."""
import csv
import io
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess


def find_tesseract():
    for candidate in (shutil.which('tesseract'), '/opt/homebrew/bin/tesseract', '/usr/local/bin/tesseract'):
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK): return candidate
    return None


def parse_tsv(raw):
    if len(raw) > 1_000_000: raise ValueError('OCR output is too large.')
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8', errors='replace')), delimiter='\t')
    words, width, height = [], None, None
    for row in reader:
        try:
            level = int(row['level']); left = int(row['left']); top = int(row['top'])
            w = int(row['width']); h = int(row['height'])
            if level == 1:
                if not (0 < w <= 20000 and 0 < h <= 20000 and w * h <= 40_000_000): raise ValueError('Invalid image dimensions.')
                width, height = w, h
            elif level == 5 and width and height:
                text = ''.join(ch for ch in row.get('text', '') if ch.isprintable()).strip()[:200]
                confidence = float(row['conf'])
                if text and math.isfinite(confidence) and 0 <= confidence <= 100 and 0 <= left < width and 0 <= top < height and 0 < w <= width - left and 0 < h <= height - top:
                    words.append({'text': text, 'confidence': round(confidence, 1), 'left': left, 'top': top, 'width': w, 'height': h})
                    if len(words) >= 200: break
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    if not width or not height: raise ValueError('OCR did not return valid dimensions.')
    return {'width': width, 'height': height, 'words': words, 'truncated': len(words) == 200}


def run_ocr(image, register, timeout=45):
    executable = find_tesseract()
    if not executable: raise ValueError('Tesseract was not found. Install it separately before using local OCR.')
    if not isinstance(image, bytes) or not image.startswith(b'\x89PNG\r\n\x1a\n') or len(image) > 8_000_000 or len(image) < 24 or image[12:16] != b'IHDR':
        raise ValueError('OCR requires a PNG snapshot under 8 MB.')
    width, height = struct.unpack('!II', image[16:24])
    if not 0 < width <= 20000 or not 0 < height <= 20000 or width * height > 40_000_000:
        raise ValueError('Snapshot dimensions exceed the OCR limit.')
    # No shell, file arguments, network or automatic language downloads.
    process = subprocess.Popen([executable, 'stdin', 'stdout', '-l', 'eng', '--psm', '11', 'tsv'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if not register(process):
        process.terminate(); process.communicate(); raise ValueError('OCR cancelled.')
    try:
        output, _ = process.communicate(input=image, timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill(); process.communicate(); raise ValueError('OCR timed out.')
    if process.returncode != 0: raise ValueError('OCR failed. Check that Tesseract and its English data are available.')
    return parse_tsv(output)
