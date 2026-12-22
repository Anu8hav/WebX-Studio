"""Prepare a secret-free, unstaged source snapshot. Never transfers or deploys."""
import hashlib
import json
import re
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT.parent / 'Temp_Push/AI_Web'
OUT = ROOT / 'deploy/.artifacts'
INVENTORY = ROOT / 'docs/DEPLOYMENT_COMMIT_INVENTORY.md'


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.DEVNULL)


def files(root):
    return sorted(set(git(root, 'ls-files', '-z').decode().split('\0')[:-1]) |
                  set(git(root, 'ls-files', '--others', '--exclude-standard', '-z').decode().split('\0')[:-1]))


def changes(root):
    records = git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all').decode().split('\0')
    result = []
    for record in filter(None, records):
        assert not any(c in record[:2] for c in 'RC'), 'Review renamed/copied paths explicitly before packaging'
        result.append((record[:2], record[3:]))
    return result


def excluded(path):
    p = Path(path)
    denied = {'.git', '.artifacts', '.venv', 'venv', 'node_modules', '.next', '__pycache__',
              '.pytest_cache', 'state', 'checkpoints', '.aws', '.ssh', '.codex', '.agents'}
    return (any(x in denied for x in p.parts) or
            (p.name.startswith('.env') and p.name != '.env.example') or
            p.name in {'id_rsa', 'id_ed25519', '.netrc', '.npmrc', '.pypirc'} or
            p.suffix.lower() in {'.pem', '.key', '.pfx', '.p12', '.db', '.sqlite', '.sqlite3', '.dump', '.backup', '.log', '.zip', '.tgz', '.gz'})


def runtime(repo, path):
    if excluded(path):
        return False
    if repo == 'ai':
        return path.startswith('app/') or path in {'requirements.txt', '.env.example', '.dockerignore'}
    return (path.startswith(('frontend/', 'backend/db/migrations/', 'deploy/')) or
            path.startswith(('backend/workspace-service/app/', 'backend/build-service/app/')) or
            path in {'compose.azure.yaml', 'backend/workspace-service/requirements.txt',
                     'backend/workspace-service/Dockerfile', 'backend/workspace-service/.dockerignore',
                     'backend/build-service/requirements.txt', 'backend/build-service/Dockerfile',
                     'backend/build-service/.dockerignore', 'backend/workspace-service/.env.example',
                     'backend/build-service/.env.example'})


def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    OUT.mkdir(parents=True, exist_ok=True)
    # Known private values are compared in memory. Never print their content.
    secrets = []
    private_files = [ROOT / p for p in ('.env.mvp.postgres', '.env.mvp.workspace', '.env.mvp.ai', '.env.mvp.build')]
    private_files += [ROOT/'backend/workspace-service/.env', ROOT/'backend/build-service/.env', AI/'.env']
    for p in private_files:
        if not p.exists():
            continue
        assert subprocess.run(['git', '-C', str(AI if p.is_relative_to(AI) else ROOT), 'check-ignore', '--quiet', str(p)]).returncode == 0, 'Private env is not Git-ignored'
        for key, value in dotenv_values(p).items():
            if value and len(value) >= 12 and re.search(r'KEY|TOKEN|SECRET|PASSWORD|DATABASE_DSN', key):
                secrets.append((p.name + ':' + key, value.encode()))
    demo = ROOT / '.env.mvp.demo-state'
    if demo.exists():
        assert subprocess.run(['git', '-C', str(ROOT), 'check-ignore', '--quiet', str(demo)]).returncode == 0
        data = json.loads(demo.read_text())
        for key in ('password', 'preview_url'):
            if data.get(key): secrets.append(('demo:' + key, data[key].encode()))
    heads = {}
    lines = ['# Prepared commit inventories', '', 'Nothing staged or committed. Each list is exact for the preparation snapshot.',
             'Private environments, demo credentials, signed preview capabilities, databases and source archives are excluded.', '']
    all_files = {}
    for name, root in [('primary', ROOT), ('ai', AI)]:
        assert not git(root, 'diff', '--cached', '--name-only').strip(), 'Existing index requires explicit review'
        heads[name] = dict(branch=git(root, 'branch', '--show-current').decode().strip(), head=git(root, 'rev-parse', 'HEAD').decode().strip())
        changed = changes(root)
        if name == 'primary' and not any(p == INVENTORY.relative_to(ROOT).as_posix() for _,p in changed):
            changed.append(('??', INVENTORY.relative_to(ROOT).as_posix()))
        lines += [f'## {name}: {heads[name]["branch"]}', '', f'HEAD `{heads[name]["head"]}`. {len(changed)} paths.', '', '```text']
        for status, path in sorted(changed, key=lambda item:item[1]):
            assert not excluded(path), 'Excluded artifact appears in commit inventory: ' + path
            lines.append(status + ' ' + path)
        lines += ['```', '']
        all_files[name] = files(root)
    INVENTORY.write_text('\n'.join(lines), encoding='utf-8')
    # Scan all Git candidates against actual local secrets, not only deployment files.
    for name, root in [('primary', ROOT), ('ai', AI)]:
        for path in all_files[name]:
            p = root / path
            if not p.is_file(): continue
            assert not p.is_symlink() and p.resolve().is_relative_to(root), 'Unsafe source path'
            content = p.read_bytes()
            for label, value in secrets:
                if value in content:
                    raise SystemExit('Private value found in Git candidate: ' + name + '/' + path + ' [' + label + ']')
    archive = OUT / ('webx-source-' + stamp + '.tgz')
    manifest = dict(created_at=stamp, repositories=heads, files=[])
    token_pattern = re.compile(rb'AIza[0-9A-Za-z_-]{30,}|hf_[A-Za-z0-9]{25,}|sk-[A-Za-z0-9_-]{25,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----')
    with tarfile.open(archive, 'x:gz') as tar:
        for name, root, prefix in [('primary', ROOT, 'Webx-Studio'), ('ai', AI, 'Temp_Push/AI_Web')]:
            for path in all_files[name]:
                if not runtime(name, path): continue
                source = root / path
                content = source.read_bytes()
                assert not token_pattern.search(content), 'Possible private key/token in runtime source: ' + name + '/' + path
                entry = prefix + '/' + path
                # Runtime source has no secrets; normalize Windows tar modes for Linux readers.
                info = tar.gettarinfo(str(source), arcname=entry)
                info.mode = 0o644
                info.uid = info.gid = 0
                info.uname = info.gname = ''
                with source.open('rb') as stream:
                    tar.addfile(info, stream)
                manifest['files'].append(dict(path=entry, sha256=hashlib.sha256(content).hexdigest(), bytes=len(content)))
    manifest['archive'] = archive.name
    manifest['archive_sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
    report = OUT / (archive.stem + '.manifest.json')
    report.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    expected = {f['path']: f['sha256'] for f in manifest['files']}
    with tarfile.open(archive, 'r:gz') as tar:
        assert len(tar.getmembers()) == len(expected)
        for entry in tar.getmembers():
            assert entry.isfile() and not excluded(entry.name)
            content = tar.extractfile(entry).read()
            assert hashlib.sha256(content).hexdigest() == expected.pop(entry.name)
            assert all(value not in content for _, value in secrets)
    assert not expected
    assert any(f['path'] == 'Temp_Push/AI_Web/app/demo_quicknotes/frontend/package.json' for f in manifest['files'])
    (OUT / 'LATEST.json').write_text(json.dumps(dict(archive=archive.name, manifest=report.name, sha256=manifest['archive_sha256'])), encoding='utf-8')
    print('Prepared', archive.name, len(manifest['files']), 'source files. Secret/path/hash checks passed.')
    print('SHA256', manifest['archive_sha256'])
    print('Exact inventories: docs/DEPLOYMENT_COMMIT_INVENTORY.md. No Git or remote writes performed.')


if __name__ == '__main__':
    main()
