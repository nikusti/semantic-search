from io import BytesIO
from struct import pack
from zipfile import ZipFile

import pytest

from scripts.check_macos import COREML, INSTALLER, PHOTOS, check_installer


def executable(minos):
    header = pack('<8I', 0xfeedfacf, 0x0100000c, 0, 2, 1, 24, 0, 0)
    return header + pack('<6I', 0x32, 24, 1, minos, 0x1b0300, 0)


@pytest.mark.parametrize('bad', [None, INSTALLER, COREML, PHOTOS])
def test_installer_deployment_targets(bad):
    def binary(name):
        return executable(0x1b0200 if name == bad else 0x1a0000)

    payload = BytesIO()
    with ZipFile(payload, 'w') as runtime:
        for name in (COREML, PHOTOS):
            runtime.writestr(name, binary(name))
    with ZipFile(BytesIO(), 'w') as installer:
        installer.writestr(INSTALLER, binary(INSTALLER))
        if bad:
            with pytest.raises(ValueError, match='LC_BUILD_VERSION') as error:
                check_installer(installer, payload.getvalue())
            assert bad in str(error.value)
        else:
            check_installer(installer, payload.getvalue())
