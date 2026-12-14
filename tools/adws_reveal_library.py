"""User-owned login animation assets and their shell-free session launcher."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tempfile
import uuid

from adws_i18n import tr

ID = re.compile(r'custom:[0-9a-f]{32}')
MEDIA = {'.gif', '.mp4', '.webm'}
PLAYER = Path(__file__).with_name('adws_session_media.py').resolve()


def directory():
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share') / 'adws/session-animations'


def item(key):
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise ValueError(tr('无效的自定义开屏动画。'))
    folder = directory() / key.removeprefix('custom:')
    if folder.is_symlink():
        raise ValueError(tr('无效的自定义开屏动画。'))
    return folder


def read(key):
    folder = item(key)
    try:
        manifest = folder / 'animation.json'
        if manifest.is_symlink() or not manifest.is_file():
            raise ValueError
        record = json.loads(manifest.read_text(encoding='utf-8'))
        if not isinstance(record, dict) or not isinstance(record.get('name'), str) or not record['name'].strip():
            raise ValueError
        if record.get('kind') == 'media' and record.get('file') in {'clip' + ext for ext in MEDIA}:
            return record
        if (record.get('kind') == 'program' and isinstance(record.get('path'), str)
                and Path(record['path']).is_absolute() and '\0' not in record['path']
                and isinstance(record.get('arguments'), list)
                and all(isinstance(arg, str) and '\0' not in arg for arg in record['arguments'])):
            return record
    except (OSError, ValueError, TypeError):
        pass
    raise ValueError(tr('无法读取该开屏动画，请重新添加。'))


def entries():
    result = {}
    for folder in directory().glob('*'):
        key = 'custom:' + folder.name
        if ID.fullmatch(key):
            try:
                result[key] = read(key)
            except ValueError:
                continue
    return dict(sorted(result.items(), key=lambda pair: (pair[1]['name'].casefold(), pair[0])))


def publish(record, media=None):
    name = record['name'].strip()
    if not name:
        raise ValueError(tr('请输入开屏动画名称。'))
    record['name'] = name
    root = directory()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = 'custom:' + uuid.uuid4().hex
    stage = Path(tempfile.mkdtemp(prefix='.import-', dir=root))
    try:
        if media is not None:
            from adws_session_media import validate_media
            target = stage / record['file']
            shutil.copyfile(media, target)
            validate_media(target)
        (stage/'animation.json').write_text(json.dumps(record, ensure_ascii=False), encoding='utf-8')
        stage.rename(item(key))
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return key


def add_media(name, path):
    source = Path(path).expanduser()
    if not source.is_file() or source.suffix.lower() not in MEDIA:
        raise ValueError(tr('请选择 GIF、MP4 或 WebM 动画文件。'))
    return publish({'kind': 'media', 'name': name, 'file': 'clip' + source.suffix.lower()}, source)


def require_program(path):
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError(tr('找不到动画程序或没有执行权限：%s') % path)


def add_program(name, path, arguments=''):
    # Keep an executable symlink's original name: some programs depend on argv[0].
    program = Path(path).expanduser().absolute()
    require_program(program)
    try:
        args = shlex.split(arguments)
        if any('\0' in arg for arg in args):
            raise ValueError
    except ValueError as exc:
        raise ValueError(tr('动画程序参数无效，请检查引号。')) from exc
    return publish({'kind': 'program', 'name': name, 'path': str(program), 'arguments': args})


def command(key):
    """Resolve and validate the selected animation just before preview or login."""
    record = read(key)
    if record['kind'] == 'media':
        path = item(key) / record['file']
        if path.is_symlink() or not path.is_file():
            raise ValueError(tr('找不到已导入的动画文件，请重新添加。'))
        return [sys.executable, str(PLAYER), str(path)], path.parent
    program = Path(record['path'])
    require_program(program)
    return [str(program), *record['arguments']], program.parent


def remove(key):
    """Called while holding the configuration lock, after checking the active key."""
    folder = item(key)
    record = read(key)
    files = {'animation.json'}
    if record['kind'] == 'media':
        files.add(record['file'])
    if any(file.name not in files or (file.is_dir() and not file.is_symlink()) for file in folder.iterdir()):
        raise ValueError(tr('动画目录中有其他文件，请先检查。'))
    # Hide the entry atomically. Never follow symlinks or touch a registered program.
    retired = folder.with_name('.remove-' + uuid.uuid4().hex)
    folder.rename(retired)
    for name in files:
        (retired / name).unlink(missing_ok=True)
    retired.rmdir()


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != '--play':
        raise SystemExit('Usage: adws_reveal_library.py --play ANIMATION_ID')
    try:
        argv, cwd = command(sys.argv[2])
        os.chdir(cwd)
        os.execv(argv[0], argv)
    except (ValueError, OSError) as error:
        raise SystemExit(str(error))
