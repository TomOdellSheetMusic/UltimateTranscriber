import tempfile,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from ultimate.notation_cleanup import hide_empty_voice_rests, remove_hidden_tempo_changes, hide_redundant_secondary_rests, hide_all_secondary_voice_rests

class NotationCleanupTests(unittest.TestCase):
    def test_only_empty_voice_rests_are_hidden(self):
        xml='''<score-partwise><part><measure><note><pitch><step>C</step></pitch><voice>1</voice><staff>1</staff></note><note><rest/><voice>2</voice><staff>1</staff></note><note><rest/><voice>1</voice><staff>1</staff></note><note><rest/><voice>1</voice><staff>2</staff></note></measure></part></score-partwise>'''
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'in.xml'; target=Path(tmp)/'out.xml'; source.write_text(xml)
            self.assertEqual(hide_empty_voice_rests(source,target),1)
            notes=ET.parse(target).findall('.//note')
            self.assertEqual([x.get('print-object') for x in notes],[None,'no',None,None])
            self.assertEqual(source.read_text(),xml)
    def test_refuses_to_overwrite_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'score.xml'; source.write_text('<score-partwise/>')
            with self.assertRaises(ValueError): hide_empty_voice_rests(source,source)

    def test_only_empty_tempo_directions_are_removed(self):
        xml='<score-partwise><part><measure><direction><direction-type><words/></direction-type><sound tempo="110"/></direction><direction><direction-type><words>rit.</words></direction-type><sound tempo="90"/></direction><direction><direction-type><metronome/></direction-type><sound tempo="120"/></direction></measure></part></score-partwise>'
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'in.xml'; target=Path(tmp)/'out.xml'; source.write_text(xml)
            self.assertEqual(remove_hidden_tempo_changes(source,target),1)
            self.assertEqual(len(ET.parse(target).findall('.//direction')),2)
            self.assertEqual(source.read_text(),xml)

    def test_secondary_rest_is_hidden_only_when_fully_covered(self):
        xml="""<score-partwise><part><measure><note><pitch><step>C</step></pitch><duration>4</duration><voice>1</voice><staff>1</staff></note><backup><duration>4</duration></backup><note><rest/><duration>2</duration><voice>2</voice><staff>1</staff></note><note><pitch><step>E</step></pitch><duration>1</duration><voice>2</voice><staff>1</staff></note><note><rest/><duration>2</duration><voice>2</voice><staff>1</staff></note></measure></part></score-partwise>"""
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'in.xml'; dst=Path(tmp)/'out.xml'; src.write_text(xml)
            self.assertEqual(hide_redundant_secondary_rests(src,dst),1)
            rests=ET.parse(dst).findall('.//note[rest]')
            self.assertEqual(rests[0].get('print-object'),'no')
            self.assertIsNone(rests[1].get('print-object'))

    def test_all_secondary_rests_uses_first_voice_per_staff_for_entire_part(self):
        xml="""<score-partwise><part><measure>
        <note><rest/><voice>1</voice><staff>1</staff></note>
        <note><rest/><voice>2</voice><staff>1</staff></note>
        <note print-object="yes"><rest/><voice>3</voice><staff>1</staff></note>
        <note><rest/><voice>5</voice><staff>2</staff></note>
        <note><rest/><voice>6</voice><staff>2</staff></note>
        <note><pitch><step>C</step></pitch><voice>2</voice><staff>1</staff></note>
        </measure><measure><note><rest/><voice>2</voice><staff>1</staff></note></measure></part></score-partwise>"""
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'in.xml'; dst=Path(tmp)/'out.xml'; src.write_text(xml)
            self.assertEqual(hide_all_secondary_voice_rests(src,dst),4)
            notes=ET.parse(dst).findall('.//note')
            self.assertEqual([x.get('print-object') for x in notes],[None,'no','no',None,'no',None,'no'])
            self.assertEqual(src.read_text(),xml)

    def test_all_secondary_rests_rejects_ambiguous_voice_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'in.xml'; dst=Path(tmp)/'out.xml'
            src.write_text('<score-partwise><part><measure><note><rest/><voice>upper</voice></note></measure></part></score-partwise>')
            dst.write_text('existing')
            with self.assertRaisesRegex(ValueError,'not numeric'): hide_all_secondary_voice_rests(src,dst)
            self.assertEqual(dst.read_text(),'existing')
