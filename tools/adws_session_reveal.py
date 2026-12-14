"""Own one Niri login reveal and restore recognized gate commands in place."""
import fcntl
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from contextlib import contextmanager

import adws_reveal_library as library
from adws_i18n import tr
from adws_install_kdl import include, spawn
from adws_install_startup import validate_candidates, verify_sources
from adws_niri_compat import niri_binary
from adws_windows import config_path

RENDERER = Path(__file__).with_name('adws_session_fade.py').resolve()
LIBRARY = Path(library.__file__).resolve()
BEGIN = '// ==== ADWS session reveal BEGIN ===='
END = '// ==== ADWS session reveal END ===='
SUSPEND = '// ADWS saved reveal: '
GATE = ' // ADWS saved reveal gate: '
NODE = re.compile(r'^(\s*spawn-at-startup[ \t]+)("(?:[^"\\]|\\.)*")([ \t]+)')
MODES = ('system', 'fade', 'off')
LEX = re.compile(r'^(?:[ \t]*(?:spawn(?:-sh)?-at-startup|include)\b|// ADWS saved reveal:[^\n]*)'
                 r'|//[^\n]*|/\*|r(?P<hash>#{0,255})".*?"(?P=hash)|"(?:\\.|[^"\\])*"|[{}]'
                 r'|(?<![\w-])include(?=\s)', re.M | re.S)
COMMENT = re.compile(r'/\*|\*/')


def gate(path):
    return path in ('~/.local/libexec/kaleidxscope-session-gate',
                    str(Path.home()/'.local/libexec/kaleidxscope-session-gate'))


def provider(args):
    return ((len(args) == 2 and gate(args[0]) and args[1] == '--reveal') or
            (len(args) == 1 and args[0] in ('~/.local/libexec/kaleidxscope-session-reveal',
             str(Path.home()/'.local/libexec/kaleidxscope-session-reveal'))))


def editable_nodes(text, takeover):
    """Only consider line-leading, top-level nodes, not shader text or comments."""
    start = depth = comment = 0
    active_line = -1
    while match := (COMMENT if comment else LEX).search(text, start):
        start = match.end()
        token = match[0]
        if token == '/*':
            comment += 1
        elif token == '*/':
            comment -= 1
        elif token == '{':
            depth += 1
        elif token == '}':
            depth -= 1
        elif depth == 0 and token in (BEGIN, END):
            yield match.start()
        elif depth == 0 and token.lstrip().startswith(('spawn', 'include', SUSPEND)):
            active_line = match.start()
            if token == 'include' and active_line and text[active_line - 1] != '\n':
                prefix = text[text.rfind('\n', 0, active_line) + 1:active_line].strip()
                if prefix.endswith('/-'):
                    continue
                raise ValueError(tr('无法完整读取 Niri 引用的配置文件。'))
            yield match.start()
        elif depth == 0 and takeover and token.startswith(('"', 'r')) and 'kaleidxscope-session-' in token:
            line = text.rfind('\n', 0, match.start()) + 1
            if line != active_line and not text[line:match.start()].lstrip().startswith('/-'):
                # A continuation or an additional node on the same line can
                # start a second reveal. Leave its original wiring intact.
                raise ValueError(tr('检测到自定义开屏启动命令，请先检查其配置。'))


def managed(text):
    if BEGIN not in text and END not in text:
        return 'system', text
    block = re.compile(r'\n?^' + re.escape(BEGIN) + r'\n(.*?)\n^' + re.escape(END) + r'(?:\n|$)', re.M | re.S)
    found = block.search(text)
    if text.count(BEGIN) != 1 or text.count(END) != 1 or not found:
        raise ValueError(tr('开屏动画的 ADWS 配置标记不完整。'))
    markers = set(editable_nodes(text, False))
    if text.index(BEGIN) not in markers or text.index(END) not in markers:
        raise ValueError(tr('开屏动画的 ADWS 配置标记不完整。'))
    mode = 'off'
    if found[1] != '// off':
        signature, _, command = found[1].partition('\n')
        if (signature != '// sha256 ' + hashlib.sha256(command.encode()).hexdigest()
                or '\n' in command):
            raise ValueError(tr('开屏动画的托管配置已有手动修改，请先检查。'))
        node, args = spawn(command)
        if len(args) < 2 or node != 'spawn-at-startup' or args[0] != 'python3' or not Path(args[1]).is_absolute():
            raise ValueError(tr('开屏动画的托管配置已有手动修改，请先检查。'))
        target = Path(args[1]).parts[-2:]
        if target == ('tools', RENDERER.name) and len(args) == 2:
            mode = 'fade'
        elif (target == ('tools', LIBRARY.name) and len(args) == 4 and args[2] == '--play'
              and library.ID.fullmatch(args[3])):
            mode = args[3]
        else:
            raise ValueError(tr('开屏动画的托管配置已有手动修改，请先检查。'))
    return mode, text[:found.start()] + text[found.end():]


def original(line):
    """Undo only our tagged changes, keeping subsequent edits to the client argv."""
    if line.startswith(SUSPEND):
        saved = line[len(SUSPEND):]
        node, args = spawn(saved)
        if node == 'spawn-at-startup' and provider(args):
            return saved
        raise ValueError(tr('原开屏动画的保留记录已有修改，请先检查。'))
    head, tag, token = line.rpartition(GATE)
    if not tag:
        return line
    value = json.loads(token)
    start = re.match(r'^\s*spawn-at-startup[ \t]+', head)
    if not start or not gate(value):
        raise ValueError(tr('原开屏动画的保留记录已有修改，请先检查。'))
    if not token[-1].isspace():
        token += ' '
    return head[:start.end()] + token + head[start.end():]


def adapt(line, takeover):
    clean = original(line)
    if 'kaleidxscope-session-' not in clean or not re.match(r'^\s*spawn(?:-sh)?-at-startup\s+', clean):
        return clean, False
    node, args = spawn(clean)
    if node == 'spawn-at-startup' and provider(args):
        return (SUSPEND + clean if takeover else clean), True
    if node != 'spawn-at-startup' or not gate(args[0]):
        if takeover and (node == 'spawn-sh-at-startup' or Path(args[0]).name.startswith('kaleidxscope-session-')):
            raise ValueError(tr('检测到自定义开屏启动命令，请先检查其配置。'))
        return clean, False
    if not takeover:
        return clean, False
    first = NODE.match(clean)
    if len(args) < 2 or args[1].startswith('--') or not first:
        raise ValueError(tr('检测到自定义开屏启动命令，请先检查其配置。'))
    # Store the original literal and its following whitespace at the end of
    # the line so removing the gate preserves the client's argv and comments.
    return clean[:first.start(2)] + clean[first.end():] + GATE + clean[first.start(2):first.end()], False


def documents(path):
    path = path.resolve(strict=True)
    graph = {'niri_path': str(path), 'source_hashes': {}, 'niri_includes': []}
    texts = {}
    def read(file):
        if file in texts:
            return
        if len(texts) >= 64:
            raise ValueError(tr('无法完整读取 Niri 引用的配置文件。'))
        raw = file.read_bytes()
        text = raw.decode()
        texts[file] = text
        graph['source_hashes'][str(file)] = hashlib.sha256(raw).hexdigest()
        for offset in editable_nodes(text, False):
            end = text.find('\n', offset)
            reference = include(text[offset:end if end >= 0 else len(text)])
            if reference:
                name, optional = reference
                target = (file.parent / Path(name).expanduser()).resolve()
                graph['niri_includes'].append({'path': str(file), 'target': str(target)})
                if not optional or target.exists():
                    read(target)
    read(path)
    return graph, texts


def proposal(path, mode=None):
    path = path.resolve(strict=True)
    custom = isinstance(mode, str) and bool(library.ID.fullmatch(mode))
    takeover = mode in ('fade', 'off') or custom
    if mode is not None and mode not in MODES and not custom:
        raise ValueError('Unknown session reveal mode')
    if custom:
        library.command(mode)
    graph, texts = documents(path)
    current, main = managed(texts[path])
    changes = {}
    providers = 0
    for file, text in texts.items():
        clean = main if file == path else text
        rows = []
        offsets = set(editable_nodes(clean, takeover))
        offset = 0
        for row in clean.splitlines(keepends=True):
            body = row.rstrip('\r\n')
            updated, reveal = (adapt(body, takeover)
                               if offset in offsets else (body, False))
            providers += int(reveal)
            rows.append(updated + row[len(body):])
            offset += len(row)
        result = ''.join(rows)
        if file == path and takeover:
            start = '// off'
            if mode != 'off':
                args = ['python3', str(LIBRARY), '--play', mode] if custom else ['python3', str(RENDERER)]
                command = 'spawn-at-startup ' + ' '.join(json.dumps(arg, ensure_ascii=False) for arg in args)
                start = '// sha256 ' + hashlib.sha256(command.encode()).hexdigest() + '\n' + command
            result += '\n' + BEGIN + '\n' + start + '\n' + END + '\n'
        if result != text:
            changes[str(file)] = result
    return current, providers, graph, changes


def inspect(path=None):
    mode, providers, graph, _ = proposal(path or config_path())
    return {'mode': mode, 'kaleid': bool(providers), 'sources': graph['source_hashes']}


@contextmanager
def config_lock(path):
    lock = path.parent / '.adws-session-reveal.lock'
    with lock.open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def apply(mode, snapshot=None, path=None, uninstall=False):
    from adws_atomic import replace_files
    path = (path or config_path()).resolve(strict=True)
    with config_lock(path):
        _, _, graph, files = proposal(path, mode)
        if snapshot is not None and graph['source_hashes'] != snapshot['sources']:
            raise ValueError(tr('Niri 配置已变化，请重新检测。'))
        if not files:
            return
        binary = niri_binary()
        if not binary and not uninstall:
            raise ValueError(tr('未找到 Niri，无法校验开屏动画配置。'))
        if binary:
            def validate(candidate):
                result = subprocess.run([binary, 'validate', '-c', str(candidate)], capture_output=True,
                                        text=True, timeout=12)
                if result.returncode:
                    raise ValueError(result.stderr.strip() or tr('Niri 配置校验失败。'))
            validate_candidates(graph, files, validate)
        verify_sources(graph['source_hashes'])
        replace_files({Path(name): data.encode() for name, data in files.items()})


def remove_custom(key, path=None):
    path = (path or config_path()).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with config_lock(path):
        if path.is_file():
            active, _ = managed(path.read_bytes().decode())
            if key == active:
                raise ValueError(tr('请先应用其他开屏动画，再移除当前动画。'))
        library.remove(key)


def preview(mode='fade'):
    if mode == 'fade':
        return subprocess.Popen([sys.executable, str(RENDERER)], start_new_session=True)
    args, cwd = library.command(mode)
    return subprocess.Popen(args, cwd=cwd, start_new_session=True)
