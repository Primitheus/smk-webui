import json
import logging
import os
from pathlib import Path
import tempfile
import unittest

from smk_webui import deck, onboard


def buttons(**changes):
    value=deck.default()
    for index,button in changes.items():value['buttons'][int(index[1:])].update(button)
    return value


class DeckTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.logger=logging.getLogger('deck-test');self.logger.addHandler(logging.NullHandler());self.logger.propagate=False

    def test_validation_normalises_and_rejects(self):
        value=deck.validate(buttons(b0=dict(label=' Photoshop ',type='open',target=' C:\\Apps\\ps.exe ',arguments=' -x '),
                                    b1=dict(type='none',target='left over',arguments='args'),
                                    b2=dict(type='url',target='steam://open/main',arguments='ignored')))
        self.assertEqual(value['buttons'][0],dict(label='Photoshop',type='open',target='C:\\Apps\\ps.exe',arguments='-x'))
        self.assertEqual(value['buttons'][1],deck.blank())
        self.assertEqual(value['buttons'][2]['arguments'],'')
        for bad in (dict(type='open',target=' '),dict(type='url',target='not a link'),dict(type='url',target='file:///C:/x'),
                    dict(type='run'),dict(label='x'*41)):
            with self.subTest(bad=bad),self.assertRaises(ValueError):deck.validate(buttons(b4=bad))
        with self.assertRaises(ValueError):deck.validate(dict(version=1,buttons=[deck.blank()]*8))
        with self.assertRaises(ValueError):deck.validate(dict(version=1,buttons=[dict(deck.blank(),extra=1)]+[deck.blank()]*8))

    def test_launch_uses_shell_open_with_working_folder(self):
        calls=[]
        folder=self.directory.name
        self.assertFalse(deck.launch(deck.blank(),lambda *a:calls.append(a)))
        deck.launch(dict(label='',type='url',target='https://example.com',arguments=''),lambda *a:calls.append(a))
        os.environ['SMK_DECK_TEST']=folder
        deck.launch(dict(label='',type='open',target='"%SMK_DECK_TEST%\\app.exe"',arguments='--fast'),lambda *a:calls.append(a))
        deck.launch(dict(label='',type='open',target='Z:\\missing\\app.exe',arguments=''),lambda *a:calls.append(a))
        self.assertEqual(calls,[('https://example.com',),(folder+'\\app.exe','open','--fast',folder),('Z:\\missing\\app.exe','open','',None)])

    def test_save_persists_and_corrupt_file_is_preserved(self):
        store=deck.Deck(self.directory.name,self.logger)
        saved=store.save(buttons(b8=dict(label='Steam',type='url',target='steam://open/main')))
        self.assertEqual(saved['buttons'][8]['label'],'Steam');self.assertEqual(saved['keys'][8],'PgDn')
        self.assertEqual(deck.Deck(self.directory.name,self.logger).snapshot()['buttons'][8]['target'],'steam://open/main')
        path=Path(self.directory.name)/'deck.json';path.write_text('{broken',encoding='utf-8')
        fresh=deck.Deck(self.directory.name,self.logger)
        self.assertEqual(fresh.snapshot()['buttons'],deck.default()['buttons'])
        self.assertEqual(len(list(Path(self.directory.name).glob('deck.invalid-*.json'))),1)

    def test_trigger_reports_failures(self):
        store=deck.Deck(self.directory.name,self.logger)
        self.assertFalse(store.trigger(0))
        with self.assertRaises(ValueError):store.trigger(9)
        store.config=deck.validate(buttons(b3=dict(type='open',target='Z:\\definitely\\missing\\app.exe')))
        with self.assertRaises(RuntimeError):store.trigger(3)

    def test_firmware_capability_and_fn_names(self):
        for minor,expected in ((3,False),(4,True)):
            control=onboard.Control(lambda report:bytes((12,83,77,75,2,minor,127,1)),lambda packet:None)
            self.assertEqual(control.capabilities['key_modes'],expected)
        self.assertEqual([onboard.fn_description(0x7e40+i) for i in (19,20,21)],['Lighting on / off','Numpad mode','Deck mode'])


if __name__=='__main__':unittest.main()
