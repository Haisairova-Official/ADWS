"""Persistent folder groups; screen movement never rewrites internal grid cells."""
from itertools import chain
import json
import math
from pathlib import Path
import uuid

DEFAULT_COLUMNS = 4
MAX_COLUMNS = 16


def new_group(directory, monitor='primary', name=None):
    directory = str(Path(directory).expanduser().absolute())
    return {'id':uuid.uuid4().hex, 'name': name or Path(directory).name or '桌面',
            'directory':directory, 'monitor':monitor, 'x':0.04, 'y':0.06,
            'width':448, 'height':360, 'columns':DEFAULT_COLUMNS, 'icon_size':40, 'cells':{},
            'material':'mica', 'background_color':'', 'background_image':'',
            'image_fit':'cover', 'opacity':0.78}


def validate(data):
    if not isinstance(data,dict) or data.get('version') != 1 or not isinstance(data.get('groups'),list):
        raise ValueError('Invalid desktop group configuration')
    if not isinstance(data.get('default_monitor','primary'),str):
        raise ValueError('Invalid default monitor')
    ids = set()
    for row in data['groups']:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or row['id'] in ids:
            raise ValueError('Invalid or duplicate desktop group id')
        ids.add(row['id'])
        for key in ('name','directory','monitor'):
            if not isinstance(row.get(key),str) or not row[key] or len(row[key])>4096:
                raise ValueError('Invalid desktop group '+key)
        if not Path(row['directory']).is_absolute():
            raise ValueError('Group directory must be absolute')
        for key,lo,hi in [('x',0,1),('y',0,1),('width',220,2400),('height',160,2000),('columns',0,MAX_COLUMNS),('icon_size',24,96)]:
            value=row.get(key)
            if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
                raise ValueError('Invalid desktop group '+key)
            if key not in ('x','y') and type(value) is not int:
                raise ValueError('Group size must be integral')
        if 'cell_columns' in row and (type(row['cell_columns']) is not int or not 1 <= row['cell_columns'] <= MAX_COLUMNS):
            raise ValueError('Invalid saved grid column count')
        if not isinstance(row.get('manual_grid', False), bool):
            raise ValueError('Invalid manual grid preference')
        if row.get('material','mica') not in ('mica','acrylic','candy') or row.get('image_fit','cover') not in ('cover','contain','stretch','center','tile'):
            raise ValueError('Invalid group background style')
        opacity=row.get('opacity',0.78)
        if type(opacity) not in (int,float) or not math.isfinite(opacity) or not 0<=opacity<=1:
            raise ValueError('Invalid group opacity')
        for key in ('background_color','background_image'):
            if not isinstance(row.get(key,''),str):raise ValueError('Invalid group background')
        if not isinstance(row.get('show_hidden', False), bool):
            raise ValueError('Invalid hidden file preference')
        if not isinstance(row.get('cells'),dict):
            raise ValueError('Invalid desktop grid')
        for key,cell in row['cells'].items():
            if not isinstance(key,str) or not isinstance(cell,list) or len(cell)!=2 or any(type(v)is not int or v<0 or v>100000 for v in cell):
                raise ValueError('Invalid desktop cell')
    return data


def load(path, directory, old_positions=None):
    if path.exists():
        data = validate(json.loads(path.read_text()))
        for row in data['groups']:
            recover_packed_width(row)
        return data
    row=new_group(directory)
    # Preserve one legacy per-output layout; no mirrored copies on every screen.
    layouts=old_positions or {}
    chosen=next((v for k,v in layouts.items() if k.endswith(':0') and v),{})
    for filename, cell in chosen.items():
        if Path(filename).parent == Path(directory) and isinstance(cell,(list,tuple)) and len(cell)==2 and all(type(v)is int and 0<=v<=100000 for v in cell):
            row['cells'][Path(filename).name]=list(cell)
    if row['cells']:
        row['columns']=min(16,max(row['columns'],max(c[0] for c in row['cells'].values())+1))
    return {'version':1,'default_monitor':'primary','groups':[row]}


def geometry(row, width, height):
    w,h=min(row['width'],max(1,width)),min(row['height'],max(1,height))
    return round(row['x']*max(0,width-w)),round(row['y']*max(0,height-h)),w,h


def move(row, x, y, width, height):
    _,_,w,h=geometry(row,width,height)
    row['x']=max(0,min(1,x/max(1,width-w)))
    row['y']=max(0,min(1,y/max(1,height-h)))


def stored_columns(row):
    # Mirrored groups can have different viewport widths. File positions use
    # one stable row-major coordinate space, independent of either view.
    return row.get('cell_columns', row['columns'] or DEFAULT_COLUMNS)


def recover_packed_width(row):
    # Old releases changed the setting without rewrapping saved cells. Only
    # infer a stride from a complete row-major sequence, using the entire
    # saved grid (never a filtered folder or a single monitor's viewport).
    cells = row['cells'].values()
    if not cells or row.get('manual_grid'):
        return
    width = max(x for x, _ in cells) + 1
    if width == stored_columns(row) or width > MAX_COLUMNS or len(cells) <= width:
        return
    slots = {y * width + x for x, y in cells}
    if len(slots) == len(cells) and max(slots) == len(cells) - 1:
        row['cell_columns'] = width


def set_columns(row, value):
    if row['columns'] != value:
        recover_packed_width(row)
        row['cell_columns'] = stored_columns(row)
        row['columns'] = value
        row.pop('manual_grid', None)


def grid_dimensions(row, width):
    preferred = max(88, row['icon_size'] + 36)
    columns = row['columns'] or max(1, width // preferred)
    # Fixed layouts scroll when the icons physically cannot fit in the group.
    canvas = max(width, columns * (row['icon_size'] + 24))
    return columns, canvas


def slot_cell(index, columns):
    line, column = divmod(index, columns)
    return [column, line]


def packs_visible_icons(row):
    return ('cell_columns' in row or row['columns'] == 0) and not row.get('manual_grid')


def grid(row, names, columns=None):
    names = list(names)
    base = stored_columns(row)
    columns = columns or row['columns'] or base
    compact = packs_visible_icons(row)
    slots, used = {}, set()
    for name in names:
        cell = row['cells'].get(name)
        if cell is not None:
            x, y = cell
            # Reflow reads the original rows in screen order, even if an
            # older setting declared fewer columns than those rows contain.
            slot = (y, x) if compact else divmod(y * base + x, base)
            if slot not in used:
                slots[name] = slot
                used.add(slot)
    next_index = 0
    for name in names:
        if name not in slots:
            while divmod(next_index, base) in used:
                next_index += 1
            y, x = divmod(next_index, base)
            slots[name] = (y, x)
            used.add((y, x))
            row['cells'][name] = [x, y]
            next_index += 1
    if compact:
        ordered = sorted(slots, key=slots.__getitem__)
        return {name: slot_cell(rank, columns) for rank, name in enumerate(ordered)}
    return {name: slot_cell(y * base + x, columns) for name, (y, x) in slots.items()}


def arrange_visible(row, ordered_names):
    """Apply one explicit arrangement; keep off-screen and hidden file positions."""
    columns = stored_columns(row)
    row.pop('manual_grid', None)
    for index, name in enumerate(ordered_names):
        row['cells'][name] = [index % columns, index // columns]


def move_icon(row, name, column, line, columns=None, visible=()):
    base = stored_columns(row)
    columns = columns or row['columns'] or base
    index = max(0, line) * columns + max(0, min(columns - 1, column))
    # Persist in the same coordinate space as older entries and mirrored views.
    index = min(index, 100001 * base - 1)
    target = slot_cell(index, base)
    if packs_visible_icons(row):
        # Hit-test in the compact view; its visible index can differ from the
        # saved slot after a resize, deletion, or hidden-file toggle.
        layout = visible if isinstance(visible, dict) else grid(row, visible or row['cells'], columns)
        drop = slot_cell(index, columns)
        occupant = next((key for key, cell in layout.items() if cell == drop), None)
        if occupant is not None:
            cells = row['cells']
            cells[name], cells[occupant] = cells[occupant], cells[name]
            return
        # A drop into empty space explicitly requests a gap. Preserve the
        # on-screen arrangement before saving this manual position.
        for key, (x, y) in layout.items():
            row['cells'][key] = slot_cell(y * columns + x, base)
    row['manual_grid'] = True
    previous = row['cells'].get(name, [0, 0])
    # A hidden file can retain the same slot as a visible file. Swap the
    # visible occupant first so the drop matches the card on screen.
    for other in chain(visible, row['cells']):
        cell = row['cells'][other]
        if other != name and cell[1] * base + cell[0] == index:
            row['cells'][other] = previous
            break
    row['cells'][name] = target
