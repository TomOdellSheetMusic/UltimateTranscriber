import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from ultimate import style_profile

class StyleProfileTests(unittest.TestCase):
    def _rows(self):
        return [{'features':[48,1,0,.1,.7,1],'duration':1,'beat':i} for i in range(75)]
    def test_validate_rejects_training_files_as_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref=Path(tmp)/'reference.mscx'; midi=Path(tmp)/'midi.mid';ref.write_bytes(b'a');midi.write_bytes(b'b')
            profile={'version':1,'source':{'reference_sha256':style_profile.sha256(ref),'midi_sha256':style_profile.sha256(midi)},'examples':self._rows()}
            with self.assertRaisesRegex(ValueError,'different reference'):style_profile.validate(profile,ref,midi,[0,1,2,3])
    def test_insufficient_validation_cannot_pass_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref=Path(tmp)/'new.mscx'; midi=Path(tmp)/'new.mid';ref.write_bytes(b'new');midi.write_bytes(b'different')
            profile={'version':1,'source':{'reference_sha256':'old','midi_sha256':'old'},'examples':self._rows()}
            with patch.object(style_profile,'examples_from_files',return_value=(self._rows()[:1],{})):
                result=style_profile.validate(profile,ref,midi,[0,1,2,3])
            self.assertFalse(result['gate_passed'])
            self.assertEqual(result['metrics']['suggestions'],1)
    def test_invalid_profile_and_failed_write_do_not_replace_file(self):
        with self.assertRaises(ValueError):style_profile.check_profile({'version':1,'examples':[{'features':[1]*6,'duration':float('nan'),'beat':0}]*15})
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'model.json';target.write_text('existing')
            with self.assertRaises(ValueError):style_profile.write_profile(target,{'invalid':float('nan')})
            self.assertEqual(target.read_text(),'existing')
            self.assertEqual(list(Path(tmp).iterdir()),[target])
