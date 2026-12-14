import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import adws_desktop_groups_model as groups
from adws_monitor_identity import assign

class GroupsTests(unittest.TestCase):
    def test_monitor_identity_survives_port_change(self):
        a=assign([dict(name='DP-1',make='V',model='4K',serial='123')])[0]
        b=assign([dict(name='HDMI-A-2',make='V',model='4K',serial='123')])[0]
        self.assertEqual(a['monitor_id'],b['monitor_id'])
        self.assertEqual(b['selector'],'V 4K 123')

    def test_identical_displays_do_not_share_identity(self):
        values=assign([dict(name=n,make='V',model='4K',serial=None) for n in ('DP-1','DP-2')])
        self.assertNotEqual(values[0]['monitor_id'],values[1]['monitor_id'])
        self.assertTrue(all(v['identity_ambiguous'] for v in values))

    def test_migration_preserves_legacy_grid(self):
        with tempfile.TemporaryDirectory() as folder:
            data=groups.load(Path(folder)/'groups.json',folder,{'DP-1:0':{folder+'/a.txt':[2,3]}})
            self.assertEqual(data['groups'][0]['cells']['a.txt'],[2,3])
            groups.validate(data)

    def test_group_motion_and_resolution_do_not_change_grid(self):
        row=groups.new_group('/tmp');row['cells']={'a':[1,2]}
        groups.move(row,500,350,1920,1080)
        x,y,w,h=groups.geometry(row,800,600)
        self.assertGreaterEqual(x,0);self.assertLessEqual(x+w,800)
        self.assertLessEqual(y+h,600);self.assertEqual(row['cells'],{'a':[1,2]})

    def test_new_files_fill_free_cells_without_resorting(self):
        row=groups.new_group('/tmp');row['cells']={'b':[2,1]}
        cells=groups.grid(row,['a','b','c'])
        self.assertEqual(cells['b'],[2,1]);self.assertEqual(cells['a'],[0,0])
        groups.move_icon(row,'a',2,1)
        self.assertEqual(row['cells']['b'],[0,0])

    def test_malformed_geometry_rejected(self):
        row=groups.new_group('/tmp');row['x']=float('nan')
        with self.assertRaises(ValueError):groups.validate({'version':1,'groups':[row]})

    def test_changing_fixed_columns_rewraps_saved_slots_and_survives_reload(self):
        row = groups.new_group('/tmp')
        names = list('abcdefg')
        original = groups.grid(row, names)
        groups.set_columns(row, 2)
        self.assertEqual(groups.grid(row, names), dict(zip(names, [
            [0, 0], [1, 0], [0, 1], [1, 1], [0, 2], [1, 2], [0, 3]])))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'groups.json'
            path.write_text(json.dumps({'version': 1, 'groups': [row]}))
            reloaded = groups.load(path, directory)['groups'][0]
        groups.set_columns(reloaded, 4)
        self.assertEqual(groups.grid(reloaded, names), original)

    def test_auto_mirrors_share_order_and_drag_but_not_column_count(self):
        row = groups.new_group('/tmp')
        groups.set_columns(row, 0)
        names = list('abcdefg')
        narrow, _ = groups.grid_dimensions(row, 269)
        wide, _ = groups.grid_dimensions(row, 535)
        self.assertEqual((narrow, wide), (3, 6))
        self.assertEqual(groups.grid(row, names, narrow)['f'], [2, 1])
        saved = {name: list(cell) for name, cell in row['cells'].items()}
        self.assertEqual(groups.grid(row, names, wide)['f'], [5, 0])
        self.assertEqual(row['cells'], saved)
        groups.move_icon(row, 'a', 2, 1, narrow)
        wide_cells = groups.grid(row, names, wide)
        self.assertEqual((wide_cells['a'], wide_cells['f']), ([5, 0], [0, 0]))

    def test_old_off_grid_and_duplicate_cells_are_all_reachable(self):
        row = groups.new_group('/tmp')
        row.update(columns=2, cells={'a': [3, 0], 'b': [1, 1], 'c': [3, 0]})
        cells = groups.grid(row, 'abc')
        self.assertTrue(all(0 <= col < 2 for col, _ in cells.values()))
        self.assertEqual(len(set(map(tuple, cells.values()))), 3)

    def test_drag_swaps_visible_file_when_a_hidden_file_shares_the_target(self):
        row = groups.new_group('/tmp')
        row['cells'] = {'.hidden': [1, 1], 'a': [0, 0], 'b': [1, 1]}
        groups.set_columns(row, 0)
        visible = groups.grid(row, ['a', 'b'], 3)
        self.assertEqual(visible['b'], [1, 0])
        groups.move_icon(row, 'a', *visible['b'], 3, visible)
        self.assertEqual(groups.grid(row, visible, 3), {'a': [1, 0], 'b': [0, 0]})
        self.assertEqual(row['cells']['.hidden'], [1, 1])

    def test_legacy_four_column_downloads_recovers_six_full_columns(self):
        row = groups.new_group('/tmp')
        names = [f'entry-{i}' for i in range(126)]
        original = {name: [i % 4, i // 4] for i, name in enumerate(names)}
        row.update(cells=original.copy(), columns=6, cell_columns=8)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'groups.json'
            for _ in range(2):
                path.write_text(json.dumps({'version': 1, 'groups': [row]}))
                row = groups.load(path, directory)['groups'][0]
                cells = groups.grid(row, reversed(names))
                self.assertEqual(cells, {name: [i % 6, i // 6] for i, name in enumerate(names)})
                self.assertEqual(row['cell_columns'], 4)
                self.assertEqual(row['cells'], original)

    def test_deliberate_empty_drop_in_compact_view_survives_reload(self):
        row = groups.new_group('/tmp')
        row.update(columns=3, cell_columns=4, cells={'a': [0, 0], 'b': [0, 2], 'c': [3, 5]})
        names = ['c', 'a', 'b']
        visible = groups.grid(row, names)
        groups.move_icon(row, 'a', 2, 4, 3, visible)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'groups.json'
            path.write_text(json.dumps({'version': 1, 'groups': [row]}))
            row = groups.load(path, directory)['groups'][0]
        self.assertEqual(groups.grid(row, names), {'a': [2, 4], 'b': [1, 0], 'c': [2, 0]})
        groups.set_columns(row, 2)
        self.assertEqual(groups.grid(row, names), {'b': [0, 0], 'c': [1, 0], 'a': [0, 1]})

    def test_sparse_rows_wider_than_recorded_count_keep_their_reading_order(self):
        row = groups.new_group('/tmp')
        row.update(columns=2, cell_columns=3, cells={'a': [0, 0], 'b': [6, 0], 'c': [0, 1]})
        self.assertEqual(groups.grid(row, 'cba'), {'a': [0, 0], 'b': [1, 0], 'c': [0, 1]})

    def test_explicit_arrangement_preserves_grid_after_refresh(self):
        row=groups.new_group('/tmp')
        row.update(columns=2,cells={'a':[1,8],'.hidden':[2,5]})
        groups.arrange_visible(row, ['c','b','a'])
        expected={'c':[0,0], 'b':[1,0], 'a':[0,1]}
        self.assertEqual(groups.grid(row,['a','b','c']),expected)
        self.assertEqual(row['cells']['.hidden'],[2,5])
        groups.move_icon(row,'c',1,3)
        self.assertEqual(groups.grid(row,['a','b','c'])['c'],[1,3])

if __name__=='__main__':unittest.main()
