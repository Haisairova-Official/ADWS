"""Folder group settings and default-screen routing in an isolated GTK display."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,Gdk,GLib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'));sys.path.insert(0,str(ROOT/'src/niri-desktop-layer'))
from adws_desktop_groups import Manager,Layer
from adws_desktop_groups_model import new_group, validate
from desktop_layer.app import apply_menu_palette
from desktop_layer.i18n import tr
Gtk.init([])

def children(widget):
    yield widget
    if isinstance(widget,Gtk.Container):
        for child in widget.get_children():yield from children(child)

def menu_rows(menu):
    rows = {}
    for item in menu.get_children():
        if isinstance(item, Gtk.SeparatorMenuItem):
            continue
        label = next(w.get_text() for w in children(item) if isinstance(w, Gtk.Label))
        assert label not in rows
        rows[label] = item
    return rows

def pump(condition):
    until=time.monotonic()+5
    while time.monotonic()<until:
        while Gtk.events_pending():Gtk.main_iteration()
        if condition():return
        time.sleep(.01)
    raise AssertionError('Timed out')


def check_group_columns(manager, layer, root):
    directory = root / 'spacing'
    directory.mkdir()
    names = [f'{index}.txt' for index in range(6)] + ['z' * 180 + '.txt']
    for name in names:
        (directory / name).touch()
    group = new_group(directory, monitor=layer.window.monitor_key)
    # An existing Downloads group can carry old rows, missing files, and
    # user-defined order that differs from the directory scan's sort order.
    order = [names[i] for i in (4, 0, 1, 3, 6, 2, 5)]
    legacy_slots = (0, 1, 6, 9, 17, 18, 40)
    saved = {name: [slot % 4, slot // 4] for name, slot in zip(order, legacy_slots)}
    saved.update({'.hidden.txt': [2, 0], 'already-deleted.txt': [3, 0]})
    (directory / '.hidden.txt').touch()
    group.update(width=460, columns=3, cell_columns=4, cells=saved)
    manager.data['groups'] = [group]
    manager.refresh()
    pump(lambda: len(layer.cards) == 1 and layer.cards[0].row is group
         and len(layer.cards[0].entries) == len(names) and not manager.loading)

    def choose_columns(value):
        previous = str(group['columns'])
        def choose(dialog):
            combo = next(w for w in children(dialog) if isinstance(w, Gtk.ComboBoxText)
                         and w.get_active_id() == previous and w.get_active_id().isdecimal())
            assert combo.get_model() is not None
            ids = [r[combo.get_id_column()] for r in combo.get_model()]
            assert ids == [str(number) for number in range(17)], ids
            assert combo.set_active_id('0') and combo.get_active_text() == tr('自动')
            assert combo.set_active_id(value)
            wheel = Gdk.Event.new(Gdk.EventType.SCROLL)
            wheel.direction = Gdk.ScrollDirection.DOWN
            wheel.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
            assert combo.emit('scroll-event', wheel) and combo.get_active_id() == value
            return Gtk.ResponseType.OK
        with patch.object(Gtk.Dialog, 'run', choose):
            manager.edit(layer.window, group)
        assert group['columns'] == int(value)
        assert json.loads(manager.path.read_text())['groups'][0]['columns'] == int(value)
        pump(lambda: not manager.pending and not manager.loading and len(layer.cards[0].entries) == len(names))

    def rows():
        card = layer.cards[0]
        by_y = {}
        for button in card.grid.get_children():
            if isinstance(button, Gtk.Button):
                a = button.get_allocation()
                by_y.setdefault(a.y, []).append((a.x, a.width))
        return [sorted(by_y[y]) for y in sorted(by_y)]

    def adjustment():
        scroll = next(w for w in children(layer.cards[0]) if isinstance(w, Gtk.ScrolledWindow))
        return scroll.get_hadjustment()

    def assert_packed(expected, columns):
        buttons = [w for w in layer.cards[0].grid.get_children() if isinstance(w, Gtk.Button)]
        buttons.sort(key=lambda w: (w.get_allocation().y, w.get_allocation().x))
        assert [w.get_tooltip_text() for w in buttons] == expected, 'Saved file order changed'
        canvas = round(adjustment().get_upper())
        for index, button in enumerate(buttons):
            rect = button.get_allocation()
            row_index, column = divmod(index, columns)
            assert (rect.x, rect.y) == (column * canvas // columns, row_index * rect.height), (
                f'Gap before visible item {index + 1}: expected row {row_index + 1}, column {column + 1}, '
                f'got x={rect.x}, y={rect.y} in {canvas}px of content')

    def fixed_layout_ready():
        grid = layer.cards[0].grid
        buttons = [w for w in grid.get_children() if isinstance(w, Gtk.Button)]
        if len(buttons) != len(order) or min(w.get_allocated_width() for w in buttons) < 2:
            return False
        return abs(buttons[0].get_allocated_width() * 3 - adjustment().get_page_size()) <= 3
    pump(fixed_layout_ready)
    assert_packed(order, 3)
    first, second, last = rows()
    assert first == second and last == first[:1], (first, second, last)
    width = adjustment().get_page_size()
    for index, (x, button_width) in enumerate(first):
        expected_center = (index + 0.5) * width / 3
        assert abs(x + button_width / 2 - expected_center) <= 3, (first, width)
    assert max(w for _, w in first) - min(w for _, w in first) <= 1, first
    assert adjustment().get_upper() <= width + 1, 'A long filename overflows three usable columns'

    choose_columns('16')
    pump(lambda: len(rows()) == 1 and adjustment().get_upper() > adjustment().get_page_size() + 1)
    assert_packed(order, 16)
    assert all(width >= group['icon_size'] for _, width in rows()[0])
    choose_columns('0')
    pump(lambda: len(rows()) > 1 and adjustment().get_upper() <= adjustment().get_page_size() + 1)
    narrow_count = len(rows()[0])
    assert_packed(order, narrow_count)
    card = layer.cards[0]
    group['width'] = 730
    layer.place()
    pump(lambda: len(rows()[0]) > narrow_count)
    assert_packed(order, layer.cards[0].columns)
    group['width'] = 460
    layer.place()
    pump(lambda: len(rows()[0]) == narrow_count)
    assert layer.cards[0] is card, 'Resizing an automatic grid replaced the whole card'
    assert adjustment().get_upper() <= adjustment().get_page_size() + 1
    assert_packed(order, narrow_count)
    removed = order.pop(1)
    (directory / removed).unlink()
    pump(lambda: len(layer.cards[0].entries) == len(order) and
         sum(map(len, rows())) == len(order) and rows()[0][0][1] > 1)
    assert_packed(order, narrow_count)
    print('PASS: sparse saved groups fill each row in saved order, including after resize and file removal')

with tempfile.TemporaryDirectory() as folder:
    root=Path(folder);os.environ['XDG_CONFIG_HOME']=str(root/'config');(root/'a.txt').write_text('fixture')
    application=SimpleNamespace(views=[],hidden=False,overview_active=False)
    manager=Manager(application,root/'groups.json',root,{})
    windows=[]
    try:
        for index in (1,2):
            window=Gtk.Window();window.set_default_size(800,600);window.monitor_key='screen-'+str(index);window.monitor_label='Screen '+str(index);window.monitor=Gdk.Display.get_default().get_monitor(0)
            def popup(menu, event, anchor, window=window):
                window.menu = menu
                apply_menu_palette(menu, None)
                menu.show_all()
                if event is None:
                    menu.popup_at_widget(anchor, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)
                else:
                    menu.popup_at_pointer(event)
            window.show_context_menu = popup
            window.area=Gtk.DrawingArea();window.overlay=Gtk.Overlay();window.overlay.add(window.area);window.add(window.overlay);window.show_all()
            windows.append(window);application.views.append(window)
        layers=[Layer(manager,w) for w in windows]
        pump(lambda:bool(layers[0].cards) and not manager.loading)
        assert len(layers[0].cards)==1 and not layers[1].cards
        card = layers[0].cards[0]
        icon = next(w for w in children(card.grid) if isinstance(w, Gtk.Button) and w.get_tooltip_text() == 'a.txt')
        event = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        event.button.button = 3
        event.button.window = icon.get_window()
        event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        assert icon.emit('button-press-event', event)
        menu = Gtk.grab_get_current()
        assert isinstance(menu, Gtk.Menu) and menu.get_style_context().has_class('adws-context-menu')
        files = menu_rows(menu)
        for label in ('打开','用指定应用打开…','打开所在文件夹','复制文件路径','重命名…','移到回收站','属性'):
            assert tr(label) in files, (label, list(files))
        files[tr('复制文件路径')].activate()
        assert Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text() == str(root/'a.txt')
        menu.popdown();menu.destroy()
        assert card.emit('popup-menu')
        menu = windows[0].menu
        groups = menu_rows(menu)
        submenu = groups[tr('新建')].get_submenu()
        assert list(menu_rows(submenu)) == [tr(label) for label in ('文件夹','文本文档','Markdown 文档')]
        for label in ('打开文件夹','刷新','图标组设置','移除图标组'):
            assert tr(label) in groups
        assert isinstance(menu.get_children()[-2], Gtk.SeparatorMenuItem)
        assert menu.get_children()[-1].get_style_context().has_class('adws-destructive')
        menu.popdown()
        menu.destroy()
        # Two presentations of the same folder must still have independent grids.
        (root/'.hidden.txt').write_text('hidden fixture')
        original = manager.data['groups'][0]
        duplicate = new_group(root, name='Second group')
        duplicate['cells']['a.txt'] = [2, 3]
        manager.data['groups'].append(duplicate)
        manager.refresh()
        pump(lambda: len(layers[0].cards) == 2 and not manager.loading)
        # A group whose column setting was never edited keeps its manual gap.
        manual = layers[0].cards[1]
        button = next(w for w in manual.grid.get_children() if w.get_tooltip_text() == 'a.txt')
        pump(lambda: button.get_allocated_height() > 1)
        assert button.get_allocation().y == 3 * button.get_allocated_height()
        def activate_group_submenu(parent, label):
            card = layers[0].cards[0]
            assert card.emit('popup-menu')
            popup = windows[0].menu
            submenu = menu_rows(popup)[tr(parent)].get_submenu()
            menu_rows(submenu)[tr(label)].activate()
            popup.popdown()
            popup.destroy()
        activate_group_submenu('查看', '显示隐藏文件')
        def filenames(card):
            return {w.get_tooltip_text() for w in card.grid.get_children() if isinstance(w,Gtk.Button)}
        pump(lambda: '.hidden.txt' in filenames(layers[0].cards[0]) and not manager.loading)
        assert '.hidden.txt' not in filenames(layers[0].cards[1])
        original['cells']['a.txt'] = [2, 4]
        activate_group_submenu('排列图标', '名称')
        assert original['cells']['a.txt'] != [2, 4]
        assert duplicate['cells']['a.txt'] == [2, 3]
        manager.data['groups'].remove(duplicate)
        manager.render()
        def choose_default():
            dialog=next(w for w in Gtk.Window.list_toplevels() if isinstance(w,Gtk.Dialog) and w.get_visible())
            combo=next(w for w in children(dialog) if isinstance(w,Gtk.ComboBoxText));combo.set_active_id('screen-2');dialog.response(Gtk.ResponseType.OK);return False
        GLib.timeout_add(80,choose_default);manager.choose_default(windows[0])
        assert manager.data['default_monitor']=='screen-2'
        assert not layers[0].cards and len(layers[1].cards)==1
        def edit():
            dialog=next(w for w in Gtk.Window.list_toplevels() if isinstance(w,Gtk.Dialog) and w.get_visible())
            assert not dialog.get_resizable(),'Group settings would become a tiled window'
            assert dialog.get_transient_for() is None,'Editor still inherits a layer-surface parent'
            assert dialog.get_header_bar() is not None
            button=dialog.get_widget_for_response(Gtk.ResponseType.OK)
            assert button.get_mapped(),'Save button is hidden or inside scroll content'
            assert dialog.get_allocated_height()<=600
            image=Gdk.pixbuf_get_from_window(dialog.get_window(),0,0,dialog.get_allocated_width(),dialog.get_allocated_height())
            image.savev('/tmp/adws-group-editor.png','png',[],[])
            combos=[w for w in children(dialog) if isinstance(w,Gtk.ComboBox) and not isinstance(w,Gtk.FileChooserButton)]
            combos=[w for w in combos if w.get_active_id() in ('screen','primary','all','mica','acrylic','candy','cover','contain','stretch','center','tile')]
            assert len(combos)==3
            scope=next(w for w in combos if not isinstance(w,Gtk.ComboBoxText))
            assert [r[0] for r in scope.get_model()]==['screen','primary','all']
            assert scope.get_model()[1][2], 'Chosen default display must allow primary scope'
            for widget in combos:
                previous=widget.get_active_id()
                wheel=Gdk.Event.new(Gdk.EventType.SCROLL);wheel.direction=Gdk.ScrollDirection.DOWN;wheel.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
                assert widget.emit('scroll-event',wheel),'Wheel guard did not consume native combo changes'
                assert widget.get_active_id()==previous
            for widget in combos:
                if widget.get_active_id() in ('mica','acrylic','candy'):widget.set_active_id('candy')
                elif widget.get_active_id() in ('cover','contain','stretch','center','tile'):widget.set_active_id('tile')
                else:widget.set_active_id('all')
            scale=next(w for w in children(dialog) if isinstance(w,Gtk.Scale));scale.set_value(42)
            dialog.response(Gtk.ResponseType.OK);return False
        GLib.timeout_add(250,edit);manager.edit(windows[1],manager.data['groups'][0])
        assert manager.data['groups'][0]['material']=='candy'
        assert manager.data['groups'][0]['image_fit']=='tile'
        assert abs(manager.data['groups'][0]['opacity']-.42)<.0001
        validate(json.loads((root/'groups.json').read_text()))
        pump(lambda:not manager.loading)
        assert manager.data['groups'][0]['monitor']=='all'
        assert all(len(layer.cards)==1 for layer in layers),'All-screen group missing a replica'
        # Changing the state file in the watched parent must not rescan endlessly.
        original=manager.cache
        pump(lambda:not manager.pending)
        for _ in range(20):
            while Gtk.events_pending():Gtk.main_iteration()
            time.sleep(.02)
        assert manager.cache is original,'Own state writes triggered a rescan loop'
        palette=root/'config/waybar/colors.css';palette.parent.mkdir(parents=True,exist_ok=True)
        palette.write_text('@define-color surface #112233;\n@define-color on_surface #eeeeee;\n@define-color primary #99aaff;\n')
        pump(lambda:manager.palette.get('surface')=='#112233')
        cards=[layer.cards[0] for layer in layers];provider=manager.provider
        replacement=palette.with_suffix('.new');replacement.write_text('@define-color surface #332211;\n@define-color on_surface #eeeeee;\n@define-color primary #ffaa99;\n');replacement.replace(palette)
        pump(lambda:manager.palette.get('surface')=='#332211')
        assert provider is manager.provider and cards==[layer.cards[0] for layer in layers],'Theme change recreated live UI'
        print('PASS: palette update and atomic replacement reuse widgets; closed combos ignore wheel')
        print('PASS: default-screen routing, floating settings, material/opacity roundtrip, no state-file rescan loop')
        check_group_columns(manager, layers[1], root)
    finally:
        manager.close()
        for window in windows:window.destroy()
