"""The public Store package must not inherit development-only infrastructure."""
import importlib.util
from hashlib import sha1
import json
from pathlib import Path
import shutil
import zipfile
import pytest


SEALED_RUNTIME_MANIFEST = {
    'version': '0.7.2',
    'sha256': 'e862ed3081f16123edee5624ddba56a408e4ed1d7b90690f282b80168c8f3656',
    'platform': 'darwin-arm64',
    'unpacked_bytes': 1078451695,
}
DIRECT_INSTALLER_URL = 'https://github.com/nikusti/semantic-search/releases/download/v0.7.2/semantic-search-engine-v0.7.2-unsigned.zip'


def test_store_changelog_preserves_the_verified_merged_initial_history():
    root = Path(__file__).resolve().parents[1]
    changelog = (root / 'packaging/store-CHANGELOG.md').read_text()
    initial = changelog[changelog.index('## [Initial Version] - 2026-11-03'):]
    merged = ('# Semantic File Search Changelog\n\n' + initial).encode()
    # GitHub raycast/extensions main blob verified on 2026-11-03. Updates must
    # prepend entries rather than rewrite the already merged Store history.
    assert sha1(f'blob {len(merged)}\0'.encode() + merged).hexdigest() == '0befcfd0291f95537036024749890ce3d5824e3d'


def test_store_export_keeps_shared_tests_and_host_support_outside_package(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('build_store', root / 'scripts/build_store.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    project = tmp_path / 'project'
    source = project / 'extension'
    source.mkdir(parents=True)
    for name in ('package.json', 'package-lock.json', 'tsconfig.json', 'eslint.config.js', 'CHANGELOG.md'):
        shutil.copyfile(root / 'extension' / name, source / name)
    shutil.copytree(root / 'extension/src', source / 'src')
    (source / 'assets').mkdir()
    (source / 'assets/store-icon.png').write_bytes(b'store icon fixture')
    version = json.loads((source / 'package.json').read_text())['version']
    assert version == SEALED_RUNTIME_MANIFEST['version']
    runtime_manifest = json.dumps(SEALED_RUNTIME_MANIFEST, indent=2) + '\n'
    (source / 'assets/runtime-manifest.json').write_text(runtime_manifest)
    (source / 'assets/runtime.zip').write_bytes(b'engine payload must stay outside Store source')
    (source / 'assets/model.safetensors').write_bytes(b'model weights must stay outside Store source')
    (project / 'LICENSE').write_text('MIT')
    (source / 'tests').mkdir()
    (source / 'tests/keep.test.ts').write_text('development regression')
    (source / 'scripts').mkdir()
    (source / 'scripts/test.mjs').write_text('development runner')
    (source / 'metadata').mkdir()
    (source / 'metadata/shared.png').write_bytes(b'shared screenshot fixture')
    store_metadata = project / 'packaging/store-metadata'
    store_metadata.mkdir(parents=True)
    (store_metadata / 'semantic-file-search-1.png').write_bytes(b'Store screenshot fixture')
    original_store_changelog = (root / 'packaging/store-CHANGELOG.md').read_text()
    (project / 'packaging/store-CHANGELOG.md').write_text(original_store_changelog)
    original = (source / 'src/launcher-probe.ts').read_text()
    original_launcher = (source / 'src/launcher.ts').read_text()
    original_changelog = (source / 'CHANGELOG.md').read_text()
    monkeypatch.setattr(builder, 'ROOT', project)
    installs = []

    def reconcile_lock(command, cwd, **kwargs):
        installs.append(command)
        assert command[:2] == ['npm', 'install']
        assert '--ignore-scripts' in command and '--package-lock-only' in command
        lock = json.loads((cwd / 'package-lock.json').read_text())
        package = json.loads((cwd / 'package.json').read_text())
        lock['name'] = package['name']
        lock['packages'][''] = package
        (cwd / 'package-lock.json').write_text(json.dumps(lock))

    monkeypatch.setattr(builder.subprocess, 'run', reconcile_lock)
    builder.main()
    output = project / '.build/store/semantic-file-search'
    package = json.loads((output / 'package.json').read_text())
    assert package['name'] == 'semantic-file-search'
    assert package['title'] == 'Semantic File Search'
    assert package['commands'][0]['name'] == 'semantic-search'
    assert package['commands'][0]['title'] == 'Search Files'
    assert package['version'] == '0.7.2'
    assert set(package['scripts']) == {'build', 'dev', 'lint', 'publish'}
    assert not {'esbuild', 'react-test-renderer', '@types/react-test-renderer'} & package['devDependencies'].keys()
    assert 'tests' not in json.loads((output / 'tsconfig.json').read_text())['include']
    assert not (output / 'tests').exists() and not (output / 'scripts').exists()
    assert (source / 'tests/keep.test.ts').exists()
    assert (source / 'metadata/shared.png').read_bytes() == b'shared screenshot fixture'
    assert sorted(p.name for p in (output / 'metadata').iterdir()) == ['semantic-file-search-1.png']
    assert (output / 'metadata/semantic-file-search-1.png').read_bytes() == b'Store screenshot fixture'
    assert (source / 'src/launcher-probe.ts').read_text() == original
    assert (source / 'src/launcher.ts').read_text() == original_launcher
    assert 'Run this command from the Semantic Search extension in Tinycast or Raycast and try again.' in original_launcher
    assert (source / 'CHANGELOG.md').read_text() == original_changelog
    store_changelog = (output / 'CHANGELOG.md').read_text()
    assert store_changelog == original_store_changelog
    assert store_changelog.count('\n## ') == 2
    assert '## [Simpler Engine Setup] - {PR_MERGE_DATE}' in store_changelog
    assert '## [Initial Version] - 2026-11-03' in store_changelog
    assert '## [Initial Version] - {PR_MERGE_DATE}' not in store_changelog
    assert store_changelog.index('{PR_MERGE_DATE}') < store_changelog.index('2026-11-03')
    assert (output / 'assets/runtime-manifest.json').read_text() == runtime_manifest
    assert (source / 'assets/runtime-manifest.json').read_text() == runtime_manifest
    assert json.loads((output / 'assets/distribution.json').read_text()) == {
        'mode': 'companion', 'installer_url': DIRECT_INSTALLER_URL}
    readme = (output / 'README.md').read_text()
    assert f']({DIRECT_INSTALLER_URL})' in readme
    assert '### 1. Install the local engine' in readme
    assert '### 2. Download a model and choose folders' in readme
    assert 'does **not** include model weights' in readme
    assert '**Download & Apply** to download model weights separately from Hugging Face' in readme
    assert '**Download**' not in readme
    assert '**Apply** to save changed settings' in readme
    assert '**Update Search Index** when the settings are already saved' in readme
    assert 'installer is unsigned' in readme
    assert 'preserves existing models, indexes and settings' in readme
    assert 'Run this command from Raycast' in (output / 'src/launcher-probe.ts').read_text()
    assert 'Run this command from the Semantic File Search extension in Raycast and try again.' in (output / 'src/launcher.ts').read_text()
    assert 'while Raycast is running' in (output / 'src/automatic-settings.tsx').read_text()
    assert 'Open Manage Library, add folders' in (output / 'src/semantic-search.tsx').read_text()
    assert installs
    with zipfile.ZipFile(tmp_path / f'semantic-file-search-store-v{version}-review.zip') as archive:
        assert all(name.startswith('semantic-file-search/') for name in archive.namelist())
        assert not any({'tests', 'scripts', 'node_modules'} & set(Path(name).parts) for name in archive.namelist())
        assert not any(name.endswith(('.safetensors', '/runtime.zip')) for name in archive.namelist())
        assert json.loads(archive.read('semantic-file-search/assets/runtime-manifest.json')) == SEALED_RUNTIME_MANIFEST
        assert archive.read('semantic-file-search/CHANGELOG.md').decode() == original_store_changelog


def test_store_export_rejects_a_runtime_from_a_different_version_before_writing(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('build_store', root / 'scripts/build_store.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    source = tmp_path / 'extension'
    (source / 'assets').mkdir(parents=True)
    (source / 'package.json').write_text(json.dumps({'version': '0.7.2'}))
    (source / 'assets/runtime-manifest.json').write_text(json.dumps({**SEALED_RUNTIME_MANIFEST, 'version': '0.7.1'}))
    existing_output = tmp_path / '.build/store/semantic-file-search'
    existing_output.mkdir(parents=True)
    (existing_output / 'preserve').write_text('existing package')
    monkeypatch.setattr(builder, 'ROOT', tmp_path)
    with pytest.raises(AssertionError, match='Build the matching runtime first'):
        builder.main()
    assert (existing_output / 'preserve').read_text() == 'existing package'
