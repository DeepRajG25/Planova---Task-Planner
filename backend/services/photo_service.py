"""Validate and normalize browser-generated, 256px profile PNGs without extra dependencies."""
import struct
import zlib

from ..errors import AppError

PHOTO_SIZE = 256
MAX_PHOTO_BYTES = 512 * 1024
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def _chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def normalize_photo(raw):
    """Accept only a bounded, valid RGB/RGBA PNG. Strip ancillary metadata."""
    error = AppError('Please upload a valid profile image (PNG, 256 × 256).', 400)
    if not isinstance(raw, bytes) or len(raw) > MAX_PHOTO_BYTES or not raw.startswith(PNG_SIGNATURE):
        raise error
    offset = len(PNG_SIGNATURE)
    header = None
    compressed = bytearray()
    ended = False
    idat_ended = False
    while offset + 12 <= len(raw):
        length, kind = struct.unpack_from('>I4s', raw, offset)
        end = offset + 12 + length
        if end > len(raw):
            raise error
        data = raw[offset + 8:end - 4]
        if zlib.crc32(kind + data) != struct.unpack_from('>I', raw, end - 4)[0]:
            raise error
        if header is None:
            if kind != b'IHDR' or length != 13:
                raise error
            width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', data)
            if (width, height) != (PHOTO_SIZE, PHOTO_SIZE) or depth != 8 or color not in (2, 6) or (compression, filtering, interlace) != (0, 0, 0):
                raise error
            header = data
            stride = 1 + width * (3 if color == 2 else 4)
        elif kind == b'IDAT':
            if idat_ended:
                raise error
            compressed.extend(data)
        elif kind == b'IEND':
            if length or not compressed or end != len(raw):
                raise error
            ended = True
            break
        elif kind == b'PLTE' and not compressed:
            if not length or length % 3 or length > 768:
                raise error
        elif kind[0] & 32:  # Ancillary data (metadata), discarded by reconstruction.
            if compressed:
                idat_ended = True
        else:
            raise error
        offset = end
    if not ended:
        raise error
    try:
        inflater = zlib.decompressobj()
        expected = stride * PHOTO_SIZE
        pixels = inflater.decompress(bytes(compressed), expected + 1)
        if len(pixels) != expected or not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
            raise error
        if any(pixels[i] > 4 for i in range(0, expected, stride)):
            raise error
    except zlib.error:
        raise error
    return PNG_SIGNATURE + _chunk(b'IHDR', header) + _chunk(b'IDAT', zlib.compress(pixels)) + _chunk(b'IEND', b'')
