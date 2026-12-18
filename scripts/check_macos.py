"""Verify the shipped Swift executables, including both inside runtime.zip."""
from io import BytesIO
from struct import unpack_from
from zipfile import ZipFile

CONTENTS = 'Semantic Search Engine Installer.app/Contents/'
INSTALLER = CONTENTS + 'MacOS/semantic-search-installer'
COREML = 'coreml/semantic-search-coreml'
PHOTOS = 'photos/Semantic Search Photos.app/Contents/MacOS/semantic-search-photos'
LC_BUILD_VERSION = 0x32


def check_executable(name, data):
    # The release is a single little-endian Mach-O arm64 executable.
    magic, cpu, _, kind, count, size, _, _ = unpack_from('<8I', data)
    if (magic, cpu, kind) != (0xfeedfacf, 0x0100000c, 2):
        raise ValueError(f'{name}: expected an arm64 Mach-O executable')
    offset, end = 32, 32 + size
    versions = []
    for _ in range(count):
        if offset + 8 > end or end > len(data):
            raise ValueError(f'{name}: truncated Mach-O commands')
        cmd, length = unpack_from('<II', data, offset)
        if length < 8 or offset + length > end:
            raise ValueError(f'{name}: invalid Mach-O command size')
        if cmd == LC_BUILD_VERSION:
            if length < 24:
                raise ValueError(f'{name}: truncated LC_BUILD_VERSION')
            versions.append(unpack_from('<II', data, offset + 8))
        offset += length
    # PLATFORM_MACOS = 1. minos encodes major, minor and patch in 16/8/8 bits.
    if offset != end or versions != [(1, 26 << 16)]:
        raise ValueError(f'{name}: expected one LC_BUILD_VERSION for macOS 26.0, got {versions}')


def check_installer(archive, payload):
    check_executable(INSTALLER, archive.read(INSTALLER))
    with ZipFile(BytesIO(payload)) as runtime:
        for name in (COREML, PHOTOS):
            check_executable(name, runtime.read(name))
