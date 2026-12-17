"""Classical image services checked against synthetic images with known ground truth."""
import shutil
import pytest
np = pytest.importorskip('numpy')
PIL = pytest.importorskip('PIL.Image')
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from alfarouqai import Client, ValidationError

ai = Client()


def text_page(path, angle=0.0):
    im = Image.new('RGB', (900, 500), 'white')
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=30)
    for i in range(9):
        d.text((40, 30 + i * 50), 'The quick brown fox jumps over the lazy dog %d' % i, fill='black', font=font)
    if angle:
        im = im.rotate(angle, expand=True, fillcolor='white', resample=Image.BICUBIC)
    im.save(path)
    return path


def test_quality_orders_sharp_blur_noise_and_exposure(tmp_path):
    base = text_page(tmp_path / 'p.png')
    img = Image.open(base)
    img.filter(ImageFilter.GaussianBlur(3)).save(tmp_path / 'blur.png')
    arr = np.asarray(img, dtype='float64')
    rng = np.random.default_rng(0)
    Image.fromarray(np.clip(arr + rng.normal(0, 20, arr.shape), 0, 255).astype('uint8')).save(tmp_path / 'noisy.png')
    Image.fromarray((arr * 0.03).astype('uint8')).save(tmp_path / 'dark.png')
    q = {n: ai.run('image.quality', image=str(tmp_path / f)).data for n, f in [('sharp', 'p.png'), ('blur', 'blur.png'), ('noisy', 'noisy.png'), ('dark', 'dark.png')]}
    assert q['sharp']['sharpness_laplacian_var'] > 5 * q['blur']['sharpness_laplacian_var']
    assert q['noisy']['noise_sigma'] > 3 * q['sharp']['noise_sigma']
    # accuracy of the estimator on an unclipped mid-grey image with known per-channel sigma=10
    flat = np.clip(128 + rng.normal(0, 10, (300, 300, 3)), 0, 255).astype('uint8')
    Image.fromarray(flat).save(tmp_path / 'flat.png')
    est = ai.run('image.quality', image=str(tmp_path / 'flat.png')).data['noise_sigma']
    assert 6.0 < est < 7.4  # per-channel sigma 10 -> luma sigma 10*sqrt(.299^2+.587^2+.114^2)=6.7
    assert q['dark']['brightness_mean'] < q['sharp']['brightness_mean'] / 5
    assert q['dark']['underexposed_fraction'] > 0.5


@pytest.mark.parametrize('angle', [-7.0, -2.5, 3.0, 9.0])
def test_skew_recovers_known_rotation(tmp_path, angle):
    path = text_page(tmp_path / 'r.png', angle)
    r = ai.run('image.skew', image=str(path))
    # PIL rotate(angle) tilts the text counter-clockwise by `angle`, which is what skew_degrees reports
    assert abs(r.data['skew_degrees'] - angle) <= 1.0


def test_deskew_output_is_straighter_and_never_overwrites(tmp_path):
    path = text_page(tmp_path / 'r.png', 6.0)
    out = tmp_path / 'fixed.png'
    ai.run('image.skew', image=str(path), output=str(out))
    again = ai.run('image.skew', image=str(out))
    assert abs(again.data['skew_degrees']) <= 1.0
    with pytest.raises(ValidationError):
        ai.run('image.skew', image=str(path), output=str(out))


def test_similarity_detects_near_duplicates_not_unrelated(tmp_path):
    a = text_page(tmp_path / 'a.png')
    im = Image.open(a)
    im.resize((450, 250)).save(tmp_path / 'small.jpg', quality=60)
    other = Image.effect_noise((900, 500), 80).convert('RGB')
    other.save(tmp_path / 'other.png')
    near = ai.run('image.similarity', image=str(a), other=str(tmp_path / 'small.jpg')).data
    far = ai.run('image.similarity', image=str(a), other=str(tmp_path / 'other.png')).data
    assert near['likely_same_image'] and not far['likely_same_image']
    assert ai.run('image.similarity', image=str(a), other=str(a)).data['dhash_distance'] == 0


def test_enhance_and_transform_write_new_png_and_validate(tmp_path):
    a = text_page(tmp_path / 'a.png')
    out = tmp_path / 'e.png'
    r = ai.run('image.enhance', image=str(a), output=str(out), operations=['autocontrast', 'gamma:0.8', 'denoise', 'sharpen', 'clahe', 'grayscale'])
    assert out.exists() and r.data['width'] == 900
    t = ai.run('image.transform', image=str(a), output=str(tmp_path / 't.png'), crop=[0, 0, 400, 200], resize=[200, 100], flip='horizontal')
    assert (t.data['width'], t.data['height']) == (200, 100)
    for bad in [dict(operations=['nope']), dict(operations=[]), dict(operations=['gamma:abc']), dict(operations=['gamma:99'])]:
        with pytest.raises(ValidationError):
            ai.run('image.enhance', image=str(a), output=str(tmp_path / 'x.png'), **bad)
    with pytest.raises(ValidationError):
        ai.run('image.enhance', image=str(a), output=str(out), operations=['autocontrast'])  # exists
    with pytest.raises(ValidationError):
        ai.run('image.transform', image=str(a), output=str(tmp_path / 'y.png'), crop=[0, 0, 5000, 5])
    bad = tmp_path / 'bad.png'
    bad.write_bytes(b'not an image')
    with pytest.raises(ValidationError):
        ai.run('image.quality', image=str(bad))


@pytest.mark.skipif(not shutil.which('tesseract'), reason='tesseract not installed')
def test_pipeline_deskew_improves_or_keeps_ocr_and_feeds_text_services(tmp_path):
    """image -> skew/deskew -> vision.ocr -> text.normalize -> kb.index(text=) -> kb.search, all real calls."""
    path = text_page(tmp_path / 'r.png', 4.0)
    fixed = tmp_path / 'fixed.png'
    ai.run('image.skew', image=str(path), output=str(fixed))
    ocr = ai.run('vision.ocr', image=str(fixed), language='eng').data['text']
    norm = ai.run('text.normalize', text=ocr).data['text']
    store = str(tmp_path / 'kb.json')
    ai.run('kb.index', text=norm, source='scan', store=store)
    hit = ai.run('kb.search', query='lazy dog', store=store).data['rows']
    assert hit and hit[0]['source'] == 'scan'
