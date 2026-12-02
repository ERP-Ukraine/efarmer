# Copyright 2026 VentorTech OU
# See LICENSE file for full copyright and licensing details.

import base64
import io
import logging
import math
import re

from PIL import Image, ImageOps
# Odoo leaves Pillow only BMP, GIF, ICO, JPEG, PNG and PPM, while product forms store uploaded
# pictures as WebP
import PIL.WebPImagePlugin  # noqa: F401 pylint: disable=unused-import

from odoo.tools.image import IMAGE_MAX_RESOLUTION, Resampling


_logger = logging.getLogger(__name__)

# Conversion modes of image fields: greys as a density of dots for photos, every point black or
# white for black and white graphics (logos, icons, text)
PHOTO_MODE = 'photo'
GRAPHICS_MODE = 'graphics'
IMAGE_MODES = (PHOTO_MODE, GRAPHICS_MODE)
# Clockwise rotations of an image field frame, in degrees
IMAGE_ROTATIONS = (0, 90, 180, 270)
# Bound canvas allocation independently of the source image size.
IMAGE_MAX_FRAME_SIZE = 6000

# A large image is first shrunk by a whole factor while it stays at least this many times larger
# than the frame: several times faster than LANCZOS over all its points, the same after dithering
REDUCING_GAP = 2.0
# Lighter points are printed white, or dithering covers a light photo background with dots
WHITE_THRESHOLD = 235
# Threshold of the graphics mode for an image with little contrast
UNIFORM_THRESHOLD = 128
# Below this grey-level range, a fixed threshold keeps background noise from turning black.
MIN_CONTRAST = 32
# ^GF takes at most 99 999 bytes of image data, printers cut off the rest
GF_MAX_BYTES = 99999
# ZPL compression: G..Y repeat the next character 1..19 times, g..z 20..400 times
REPEAT_ONES = 'GHIJKLMNOPQRSTUVWXY'
REPEAT_TWENTIES = 'ghijklmnopqrstuvwxyz'
# The ZPL manual combines one count of each kind only, so 'zY' is the longest repeat
MAX_REPEAT = 419
REPEAT_REGEX = re.compile(r'(.)\1+')
# ZPL compression: the character that fills the rest of a row with white (0) or black (F)
ROW_FILLS = {'0': ',', 'F': '!'}


def get_image_value(record, image_field):
    """
    Value of an image field by its path, like "product_id.image_1920". False if the image or
    a many2one field on the way is empty.

    The path comes from the text of a template, so it is read with mapped(), which follows fields
    only, unlike getattr() or attrgetter(), which would follow any Python attribute.
    """
    return next(iter(record.mapped(image_field)), False)


def is_printable_image(value):
    """
    Whether a Binary field value is an image in a format that can be printed.
    Image.open reads only the header.
    """
    if not value:
        return False

    try:
        Image.open(io.BytesIO(base64.b64decode(value)))
    except Exception:
        return False

    return True


def image_to_zpl(value, x, y, width, height, mode=PHOTO_MODE, rotation=0):
    """
    ZPL of an image from a Binary field, turned clockwise by rotation degrees and fitted into
    the width x height frame at (x, y), in black and white: in the photo mode greys are a density
    of dots, in the graphics mode each point is black or white.

    Returns ^FO + ^GFA commands, or '' when the field is empty or holds no printable image: an image
    must never break the print job.
    """
    if not value:
        return ''

    # The Designer writes only known modes and rotations, but a template edited by hand must
    # still print
    if mode not in IMAGE_MODES:
        _logger.warning('Image is printed as a photo: unknown image mode %r', mode)
        mode = PHOTO_MODE
    if rotation not in IMAGE_ROTATIONS:
        _logger.warning('Image is printed unrotated: unknown image rotation %r', rotation)
        rotation = 0

    try:
        if any(type(size) is not int or not 1 <= size <= IMAGE_MAX_FRAME_SIZE for size in (width, height)):
            _logger.warning(
                'Image is not printed: invalid frame size %sx%s (maximum %s dots per side)',
                width, height, IMAGE_MAX_FRAME_SIZE,
            )
            return ''

        image = Image.open(io.BytesIO(base64.b64decode(value)))

        # Image.open reads only the header, so a huge image is not decoded.
        # Odoo checks the size of Image fields, but not of Binary ones
        if image.width * image.height > IMAGE_MAX_RESOLUTION:
            _logger.warning(
                'Image is not printed: %sx%s pixels is more than %s Mpx',
                image.width, image.height, IMAGE_MAX_RESOLUTION / 1e6,
            )
            return ''

        return _to_graphic_fields(_to_bitmap(image, width, height, mode, rotation), x, y)
    except Exception as e:
        _logger.warning('Image is not printed: %s: %s', type(e).__name__, e)
        return ''


def _to_bitmap(image, width, height, mode=PHOTO_MODE, rotation=0):
    """
    Black and white bitmap of the frame with the image fitted in its center.
    A set bit is a black dot.
    """
    # Binary fields keep a phone photo as uploaded: sideways, with an EXIF rotation
    image = ImageOps.exif_transpose(image)

    # Scale before RGBA conversion, which clips 16-bit values.
    if image.mode.startswith('I'):
        transparency = image.info.pop('transparency', None)
        if transparency is not None:
            # Whiten transparent pixels before scaling can merge their shade with an opaque one.
            mask = [0] * 65536
            mask[transparency] = 255
            image.paste(65535, mask=image.convert('I').point(mask, 'L'))
        image = image.point(lambda value: value * (1 / 256))

    # Transparent points still have a colour, often black: lay the image on white
    if image.mode in ('RGBA', 'LA', 'PA') or 'transparency' in image.info:
        image = image.convert('RGBA')
        image = Image.alpha_composite(Image.new('RGBA', image.size, 'white'), image)
    image = image.convert('L')

    # The printer does not turn ^GF, so the image is turned clockwise, as the frame in the Designer,
    # and fitted into the area of the frame on the label. A multiple of 90 degrees turns losslessly
    if rotation:
        image = image.rotate(-rotation, expand=True)

    scale = min(width / image.width, height / image.height)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    image = image.resize(size, Resampling.LANCZOS, reducing_gap=REDUCING_GAP)
    frame = Image.new('L', (width, height), 255)
    frame.paste(image, ((width - size[0]) // 2, (height - size[1]) // 2))

    # A set bit is a black dot in ZPL but a white one in Pillow, so dark points become set bits
    # before the conversion: inverting the bytes after it would turn the padding bits at the end
    # of each row black
    if mode == GRAPHICS_MODE:
        # The threshold is found on the image only: the white padding of the frame is not a part
        # of it. point() to '1' takes the values as they are, without dithering
        threshold = _find_threshold(image)
        return frame.point(lambda value: 255 if value <= threshold else 0, '1')

    frame = frame.point(lambda value: 255 if value > WHITE_THRESHOLD else value)

    # convert('1') dithers the greys
    return ImageOps.invert(frame).convert('1')


def _find_threshold(image):
    """
    Grey level that splits the points of the image into dark and light ones best (Otsu's method):
    the split with the largest variance between the two groups. Points up to it are dark
    """
    # Almost one grey level, like a blank scan: the split would turn its noise into black points.
    lowest, highest = image.getextrema()
    if highest - lowest < MIN_CONTRAST:
        return UNIFORM_THRESHOLD

    histogram = image.histogram()
    total = sum(histogram)
    total_sum = sum(level * count for level, count in enumerate(histogram))

    threshold, best_variance = UNIFORM_THRESHOLD, 0
    dark_count = dark_sum = 0
    for level, count in enumerate(histogram[:-1]):
        dark_count += count
        dark_sum += level * count
        light_count = total - dark_count
        if not dark_count or not light_count:
            continue

        mean_difference = dark_sum / dark_count - (total_sum - dark_sum) / light_count
        variance = dark_count * light_count * mean_difference ** 2
        if variance > best_variance:
            threshold, best_variance = level, variance

    return threshold


def _to_graphic_fields(bitmap, x, y):
    """
    ^FO + ^GFA commands of the bitmap, compressed, cut into stripes that fit the ^GF data limit
    """
    bytes_per_row = math.ceil(bitmap.width / 8)
    data = bitmap.tobytes().hex().upper()
    rows = [data[i:i + 2 * bytes_per_row] for i in range(0, len(data), 2 * bytes_per_row)]
    rows_per_stripe = GF_MAX_BYTES // bytes_per_row

    commands = []
    for start in range(0, len(rows), rows_per_stripe):
        stripe = rows[start:start + rows_per_stripe]
        size = len(stripe) * bytes_per_row
        commands.append(
            f'^FO{x},{y + start}^GFA,{size},{size},{bytes_per_row},{_compress(stripe)}^FS'
        )

    return ''.join(commands)


def _compress(rows):
    """
    Hex rows in the ZPL compression: ',' and '!' fill the rest of a row with 0 or F, ':' repeats
    the previous row, letters count repeated characters
    """
    result = []
    for i, row in enumerate(rows):
        if i and row == rows[i - 1]:
            result.append(':')
            continue
        tail = ROW_FILLS.get(row[-1], '')
        if tail:
            row = row.rstrip(row[-1])
        result.append(REPEAT_REGEX.sub(_repeat, row) + tail)

    return ''.join(result)


def _repeat(match):
    """
    A run of one character as repeat counts, split into parts of at most MAX_REPEAT
    """
    char, count = match.group(1), len(match.group(0))
    code = ''
    while count:
        part = min(count, MAX_REPEAT)
        twenties, ones = divmod(part, 20)
        if twenties:
            code += REPEAT_TWENTIES[twenties - 1]
        if ones:
            code += REPEAT_ONES[ones - 1]
        code += char
        count -= part

    return code
