# Copyright (c) 2026 Khalid Salman. SPDX-License-Identifier: Apache-2.0
"""Offline classical image services (0.3.0a3): quality metrics, enhancement, transforms, hashing, skew.

Needs the 'vision' extra (Pillow + NumPy via OpenCV). No model weights, no network. These are classical
signal-processing methods; they are not learned models and make no accuracy claim beyond the tests shipped.
"""
from __future__ import annotations
from pathlib import Path
from .core import Result, ValidationError, Capability, input_file, fingerprint, require


def _load(image, config):
    p = input_file(image, config)
    Image = require('PIL.Image', 'vision')
    np = require('numpy', 'vision')
    Image.MAX_IMAGE_PIXELS = 100_000_000  # decompression-bomb guard
    try:
        with Image.open(p) as im:
            im.load()
            return Image, np, im.convert('RGB'), p
    except Exception as exc:  # unreadable / corrupt / not an image
        raise ValidationError(f'Not a readable image: {p.name} ({type(exc).__name__})') from exc


def _gray(np, rgb):
    a = np.asarray(rgb, dtype='float64')
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def _new_png(output, config):
    path = Path(output)
    if path.suffix.lower() != '.png':
        raise ValidationError('Output must be a new .png file')
    if path.exists():
        raise ValidationError(f'Refusing to overwrite existing file: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _save(im, path):
    with path.open('xb') as stream:
        im.save(stream, format='PNG')


def image_quality(*, image, config):
    """Sharpness (variance of the Laplacian), brightness, contrast, entropy, noise (Immerkaer), clipping."""
    Image, np, rgb, p = _load(image, config)
    g = _gray(np, rgb)
    if min(g.shape) < 3:
        raise ValidationError('Image must be at least 3x3 pixels')
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    h, w = g.shape
    # Immerkaer fast noise-variance estimator (sigma), valid for h,w >= 3
    mask = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype='float64')
    acc = np.zeros((h - 2, w - 2))
    for i in range(3):
        for j in range(3):
            acc += mask[i, j] * g[i:h - 2 + i, j:w - 2 + j]
    sigma = float(np.sqrt(np.pi / 2) * np.abs(acc).sum() / (6 * (w - 2) * (h - 2)))
    hist = np.bincount(g.astype('uint8').ravel(), minlength=256).astype('float64')
    prob = hist[hist > 0] / hist.sum()
    entropy = float(-(prob * np.log2(prob)).sum())
    sharp = float(lap.var())
    data = {
        'width': w, 'height': h,
        'sharpness_laplacian_var': round(sharp, 3),
        'brightness_mean': round(float(g.mean()), 3),
        'contrast_std': round(float(g.std()), 3),
        'entropy_bits': round(entropy, 4),
        'noise_sigma': round(sigma, 4),
        'underexposed_fraction': round(float((g < 10).mean()), 5),
        'overexposed_fraction': round(float((g > 245).mean()), 5),
    }
    notes = ['Metrics are relative: sharpness and noise depend on content and resolution; compare images of the same scene/size.']
    return Result('image.quality', data, 'numpy.classical', notes, {'input_sha256': fingerprint(p)})


def image_enhance(*, image, output, operations, config):
    """Apply an ordered list of operations to a copy: autocontrast, gamma:<g>, sharpen, denoise, clahe, grayscale."""
    Image, np, rgb, p = _load(image, config)
    if not isinstance(operations, (list, tuple)) or not operations:
        raise ValidationError('operations must be a non-empty list')
    path = _new_png(output, config)
    ImageOps = require('PIL.ImageOps', 'vision')
    ImageFilter = require('PIL.ImageFilter', 'vision')
    im = rgb
    for op in operations:
        name, _, arg = str(op).partition(':')
        if name == 'autocontrast':
            im = ImageOps.autocontrast(im, cutoff=1)
        elif name == 'gamma':
            try:
                gamma = float(arg or 1.0)
            except ValueError as exc:
                raise ValidationError('gamma needs a number, e.g. gamma:0.7') from exc
            if not 0.1 <= gamma <= 5:
                raise ValidationError('gamma must be within 0.1..5')
            lut = [round(255 * (i / 255) ** gamma) for i in range(256)]
            im = im.point(lut * 3)
        elif name == 'sharpen':
            im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=2))
        elif name == 'denoise':
            im = im.filter(ImageFilter.MedianFilter(3))
        elif name == 'clahe':
            cv2 = require('cv2', 'vision')
            lab = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2LAB)
            lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
            im = Image.fromarray(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB))
        elif name == 'grayscale':
            im = im.convert('L').convert('RGB')
        else:
            raise ValidationError(f'Unknown operation {op!r}; use autocontrast, gamma:<g>, sharpen, denoise, clahe, grayscale')
    _save(im, path)
    return Result('image.enhance', {'output': str(path), 'operations': list(operations), 'width': im.width, 'height': im.height},
                  'pillow+numpy', ['Enhancement changes pixels; the original file is untouched. It may help OCR but is not guaranteed to.'],
                  {'input_sha256': fingerprint(p)})


def image_transform(*, image, output, config, resize=None, rotate=None, crop=None, flip=None, max_pixels=50_000_000):
    """resize=[w,h] | rotate=degrees (expand) | crop=[left,top,right,bottom] | flip='horizontal'|'vertical'."""
    Image, np, rgb, p = _load(image, config)
    path = _new_png(output, config)
    im = rgb
    if crop is not None:
        if not (isinstance(crop, (list, tuple)) and len(crop) == 4 and all(isinstance(v, int) for v in crop)):
            raise ValidationError('crop must be [left, top, right, bottom] integers')
        l, t, r, b = crop
        if not (0 <= l < r <= im.width and 0 <= t < b <= im.height):
            raise ValidationError('crop box lies outside the image')
        im = im.crop(tuple(crop))
    if rotate is not None:
        if isinstance(rotate, bool) or not isinstance(rotate, (int, float)):
            raise ValidationError('rotate must be a number of degrees')
        im = im.rotate(-float(rotate), expand=True, fillcolor=(255, 255, 255), resample=Image.BICUBIC)
    if resize is not None:
        if not (isinstance(resize, (list, tuple)) and len(resize) == 2 and all(isinstance(v, int) and v > 0 for v in resize)):
            raise ValidationError('resize must be [width, height] positive integers')
        if resize[0] * resize[1] > max_pixels:
            raise ValidationError('Requested size exceeds max_pixels')
        im = im.resize(tuple(resize), Image.LANCZOS)
    if flip is not None:
        if flip not in ('horizontal', 'vertical'):
            raise ValidationError("flip must be 'horizontal' or 'vertical'")
        im = im.transpose(Image.FLIP_LEFT_RIGHT if flip == 'horizontal' else Image.FLIP_TOP_BOTTOM)
    _save(im, path)
    return Result('image.transform', {'output': str(path), 'width': im.width, 'height': im.height}, 'pillow', [], {'input_sha256': fingerprint(p)})


def _hashes(Image, np, rgb):
    g = rgb.convert('L')
    d = np.asarray(g.resize((9, 8), Image.LANCZOS), dtype='float64')
    dhash = (d[:, 1:] > d[:, :-1]).ravel()
    s = np.asarray(g.resize((32, 32), Image.LANCZOS), dtype='float64')
    n = 32
    k = np.arange(n)
    dct = np.cos(np.pi * (2 * k[None, :] + 1) * k[:, None] / (2 * n))  # DCT-II basis
    low = (dct @ s @ dct.T)[:8, :8]
    phash = (low > np.median(low.ravel()[1:])).ravel()
    return dhash, phash


def image_similarity(*, image, other, config):
    """Perceptual similarity via 64-bit dHash and pHash Hamming distances (0 = identical)."""
    Image, np, a, pa = _load(image, config)
    _, _, b, pb = _load(other, config)
    da, pa_h = _hashes(Image, np, a)
    db, pb_h = _hashes(Image, np, b)
    dd, dp = int((da != db).sum()), int((pa_h != pb_h).sum())
    return Result('image.similarity', {'dhash_distance': dd, 'phash_distance': dp, 'similarity': round(1 - (dd + dp) / 128, 4),
                                       'likely_same_image': bool(dd <= 10 and dp <= 10)},
                  'numpy.classical', ['Perceptual hashes detect near-duplicates (resize, recompression, mild blur); they are not semantic similarity.'],
                  {'input_sha256': fingerprint(pa)})


def image_skew(*, image, config, output=None, max_angle=15.0, step=0.25):
    """Estimate document skew by projection-profile variance; optionally write a deskewed PNG."""
    Image, np, rgb, p = _load(image, config)
    if not (0 < max_angle <= 45 and 0.05 <= step <= 2):
        raise ValidationError('max_angle must be in (0,45] and step in [0.05,2]')
    g = rgb.convert('L')
    scale = 600 / max(g.size)
    small = g.resize((max(1, int(g.width * scale)), max(1, int(g.height * scale)))) if scale < 1 else g
    arr = np.asarray(small, dtype='float64')
    ink = Image.fromarray(((arr < arr.mean() - 0.5 * arr.std()) * 255).astype('uint8'))
    best, best_score = 0.0, -1.0
    a = -max_angle
    while a <= max_angle + 1e-9:
        prof = np.asarray(ink.rotate(a, resample=Image.BILINEAR), dtype='float64').sum(axis=1)
        score = float(np.var(prof))
        if score > best_score:
            best, best_score = a, score
        a += step
    data = {'skew_degrees': round(-best, 3), 'searched': [-max_angle, max_angle]}
    if output is not None:
        path = _new_png(output, config)
        _save(rgb.rotate(best, expand=True, fillcolor=(255, 255, 255), resample=Image.BICUBIC), path)
        data['output'] = str(path)
    return Result('image.skew', data, 'numpy.projection-profile',
                  ['Works for mostly-horizontal text lines within the search range; skew_degrees is the counter-clockwise tilt of the text lines (negative = clockwise); the deskew output rotates by the opposite amount.'],
                  {'input_sha256': fingerprint(p)})


def register_imagekit(registry):
    for name, handler, description, required in [
        ('image.quality', image_quality, 'Sharpness/brightness/contrast/noise/exposure metrics (classical, offline)', ('image',)),
        ('image.enhance', image_enhance, 'Ordered enhancement operations written to a new PNG', ('image', 'output', 'operations')),
        ('image.transform', image_transform, 'Resize/rotate/crop/flip to a new PNG', ('image', 'output')),
        ('image.similarity', image_similarity, 'Perceptual-hash near-duplicate detection', ('image', 'other')),
        ('image.skew', image_skew, 'Document skew estimation and optional deskew', ('image',)),
    ]:
        registry.register(Capability(name, handler, description, required, 'vision'))
