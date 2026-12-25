# This file was generated with the assistance of an AI coding tool.
"""A QR code as the path of an SVG, for the address a phone's authenticator app reads (ISO/IEC 18004).

Only what that address needs: bytes, error correction level L, versions 4 to 9 (up to 230 bytes) and mask 0. The
address holds the key of the second step, so it is drawn here, on the server, and given to nothing else.
"""

from __future__ import annotations

# version: (blocks, data codewords of a block, error correction codewords of a block, centres of the alignment marks)
VERSIONS = {
    4: (1, 80, 20, (6, 26)),
    5: (1, 108, 26, (6, 30)),
    6: (2, 68, 18, (6, 34)),
    7: (2, 78, 20, (6, 22, 38)),
    8: (2, 97, 24, (6, 24, 42)),
    9: (2, 116, 30, (6, 26, 46)),
}
QUIET = 4  # the light border a reader needs

_EXP, _LOG = [0] * 512, [0] * 256
_value = 1
for _i in range(255):
    _EXP[_i] = _EXP[_i + 255] = _value
    _LOG[_value] = _i
    _value = _value << 1 ^ (0x11D if _value & 0x80 else 0)


def _times(a: int, b: int) -> int:
    return _EXP[_LOG[a] + _LOG[b]] if a and b else 0


def _correction(data: list[int], count: int) -> list[int]:
    """Reed-Solomon: the remainder of the data divided by the generator polynomial."""
    generator = [1]
    for i in range(count):
        generator = [a ^ _times(b, _EXP[i]) for a, b in zip([*generator, 0], [0, *generator], strict=True)]
    rest = data + [0] * count
    for i in range(len(data)):
        factor = rest[i]
        for j, term in enumerate(generator):
            rest[i + j] ^= _times(term, factor)
    return rest[-count:]


def _codewords(raw: bytes, blocks: int, size: int, correction: int) -> list[int]:
    """The bytes with their mode and length, padded, corrected and interleaved."""
    bits = "0100" + f"{len(raw):08b}" + "".join(f"{byte:08b}" for byte in raw) + "0000"
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i : i + 8], 2) for i in range(0, len(bits), 8)]
    data = data[: blocks * size]
    data += [0xEC if i % 2 == 0 else 0x11 for i in range(blocks * size - len(data))]
    parts = [data[i * size : (i + 1) * size] for i in range(blocks)]
    checks = [_correction(part, correction) for part in parts]
    return [word for group in (parts, checks) for column in zip(*group, strict=True) for word in column]


def _remainder(value: int, polynomial: int) -> int:
    """``value`` followed by its BCH code."""
    degree = polynomial.bit_length() - 1
    rest = value << degree
    while rest.bit_length() > degree:
        rest ^= polynomial << rest.bit_length() - degree - 1
    return value << degree | rest


def matrix(text: str) -> list[list[bool]] | None:
    """The modules, row by row, True for a dark one; None for a text too long for the versions above."""
    raw = text.encode()
    version = next((v for v, (blocks, size, _, _) in VERSIONS.items() if len(raw) + 2 <= blocks * size), None)
    if version is None:
        return None
    blocks, size, correction, centres = VERSIONS[version]
    side = 17 + 4 * version
    grid: list[list[bool | None]] = [[None] * side for _ in range(side)]

    def finder(top: int, left: int) -> None:
        for r in range(-1, 8):
            for c in range(-1, 8):
                if 0 <= top + r < side and 0 <= left + c < side:
                    ring = max(abs(r - 3), abs(c - 3))
                    grid[top + r][left + c] = ring in (0, 1, 3)

    for top, left in ((0, 0), (0, side - 7), (side - 7, 0)):
        finder(top, left)
    for row in centres:
        for column in centres:
            if grid[row][column] is None:
                for r in range(-2, 3):
                    for c in range(-2, 3):
                        grid[row + r][column + c] = max(abs(r), abs(c)) != 1
    for i in range(8, side - 8):
        grid[6][i] = grid[i][6] = i % 2 == 0

    form = _remainder(0b01000, 0b10100110111) ^ 0b101010000010010  # level L, mask 0
    for i in range(15):
        dark = bool(form >> i & 1)
        grid[i if i < 6 else i + 1 if i < 8 else side - 15 + i][8] = dark
        grid[8][side - 1 - i if i < 8 else 7 if i == 8 else 14 - i] = dark
    grid[side - 8][8] = True
    if version >= 7:
        about = _remainder(version, 0b1111100100101)
        for i in range(18):
            grid[side - 11 + i % 3][i // 3] = grid[i // 3][side - 11 + i % 3] = bool(about >> i & 1)

    bits = iter("".join(f"{word:08b}" for word in _codewords(raw, blocks, size, correction)))
    rows = list(range(side))
    for right in [column if column > 6 else column - 1 for column in range(side - 1, 0, -2)]:
        rows.reverse()  # upwards first, then down
        for row in rows:
            for column in (right, right - 1):
                if grid[row][column] is None:
                    grid[row][column] = (next(bits, "0") == "1") != ((row + column) % 2 == 0)
    return [[bool(dark) for dark in line] for line in grid]


def picture(text: str) -> dict[str, str | int] | None:
    """What a page draws: ``side``, the width with its light border, and ``path``, the dark modules."""
    found = matrix(text)
    if found is None:
        return None
    path = "".join(
        f"M{column + QUIET} {row + QUIET}h1v1h-1z"
        for row, line in enumerate(found)
        for column, dark in enumerate(line)
        if dark
    )
    return {"side": len(found) + 2 * QUIET, "path": path}
