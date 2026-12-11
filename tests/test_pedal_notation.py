import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import mido
from ultimate import score
from ultimate.pedal_notation import add_pedal_directions

class PedalNotationTests(unittest.TestCase):
    def test_pedal_directions_preserve_music_and_offsets(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.musicxml'; target=Path(tmp)/'pedal.musicxml'
            score.save_musicxml([score.Note(72,0,1,80,0),score.Note(48,0,2,80,1)],source,piano_hands=True)
            events=[(.25,mido.Message('control_change',control=64,value=127)),(1.5,mido.Message('control_change',control=64,value=0))]
            result=add_pedal_directions(source,target,events,(4,4))
            self.assertEqual(result['directions'],2)
            tree=ET.parse(target); pedals=tree.findall('.//pedal')
            self.assertEqual([x.get('type') for x in pedals],['start','stop'])
            self.assertEqual(len(tree.findall('.//note/pitch')),2)
            self.assertEqual([d.findtext('offset') for d in tree.findall('.//direction') if d.find('direction-type/pedal') is not None],['2520','15120'])
            self.assertEqual(len(ET.parse(source).findall('.//pedal')),0)

    def test_short_pedal_presses_are_hidden_but_retained_and_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.musicxml'; target=Path(tmp)/'pedal.musicxml'
            score.save_musicxml([score.Note(72,0,4,80,0),score.Note(48,0,4,80,1)],source,piano_hands=True)
            events=[(.25,mido.Message('control_change',control=64,value=127)),(.5,mido.Message('control_change',control=64,value=0)),(1,mido.Message('control_change',control=64,value=127)),(2,mido.Message('control_change',control=64,value=0))]
            result=add_pedal_directions(source,target,events,(4,4),minimum_visible_press=.375)
            directions=[d for d in ET.parse(target).findall('.//direction') if d.find('direction-type/pedal') is not None or d.find('sound[@damper-pedal]') is not None]
            self.assertEqual(len(directions),4)
            self.assertEqual([d.find('direction-type/pedal') is not None for d in directions],[False,False,True,True])
            self.assertEqual([d.find('sound').get('damper-pedal') for d in directions[:2]],['yes','no'])
            self.assertEqual(result['hidden_short_presses'],[{'channel':0,'start':.25,'end':.5}])
