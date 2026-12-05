"""Deck mode: run the action saved for each F13-F21 key the keyboard sends from its navigation cluster."""
import ctypes
import ctypes.wintypes as wintypes
import json
import os
from pathlib import Path
import re
import threading
import uuid

BUTTONS=9
KEYS=('PrtSc','ScrLk','Pause','Insert','Home','PgUp','Delete','End','PgDn')
TYPES=('none','open','url')
VK_F13=0x7C
WM_HOTKEY=0x0312
WM_QUIT=0x0012
MOD_NOREPEAT=0x4000
URL=re.compile(r'^[A-Za-z][A-Za-z0-9+.-]*:\S+$')


def blank():
    return dict(label='',type='none',target='',arguments='')


def default():
    return dict(version=1,buttons=[blank() for _ in range(BUTTONS)])


def validate(value):
    if not isinstance(value,dict) or value.get('version')!=1 or not isinstance(value.get('buttons'),list) or len(value['buttons'])!=BUTTONS:
        raise ValueError('Expected nine deck buttons')
    buttons=[]
    for number,button in enumerate(value['buttons'],1):
        if not isinstance(button,dict) or set(button)!={'label','type','target','arguments'}:raise ValueError(f'Invalid deck button {number}')
        if button['type'] not in TYPES:raise ValueError(f'Unknown action for deck button {number}')
        for field,limit in (('label',40),('target',1024),('arguments',1024)):
            if not isinstance(button[field],str) or len(button[field])>limit:raise ValueError(f'Deck button {number}: {field} is too long')
        label=button['label'].strip();target=button['target'].strip();arguments=button['arguments'].strip()
        if button['type']=='none':target=arguments=''
        elif button['type']=='url':
            # file: links belong in Open, where the target is plainly a path
            if not URL.match(target) or target.lower().startswith('file:'):raise ValueError(f'Deck button {number}: enter a link such as https://example.com or steam://open/main')
            arguments=''
        elif not target:raise ValueError(f'Deck button {number}: enter a program, shortcut, file or folder')
        buttons.append(dict(label=label,type=button['type'],target=target,arguments=arguments))
    return dict(version=1,buttons=buttons)


def launch(button,start=None):
    """Open a button's target the way Explorer would. Returns False for an empty button."""
    start=start or os.startfile
    if button['type']=='none':return False
    if button['type']=='url':
        start(button['target'])
        return True
    target=os.path.expandvars(button['target'].strip('"'))
    folder=os.path.dirname(target)
    start(target,'open',button['arguments'],folder if os.path.isdir(folder) else None)
    return True


class Deck:
    def __init__(self,data_dir,logger):
        self.path=Path(data_dir)/'deck.json';self.logger=logger;self.lock=threading.Lock()
        self.config=default();self.status='Deck keys are not active';self.thread=None;self.thread_id=None
        if self.path.exists():
            try:self.config=validate(json.loads(self.path.read_text(encoding='utf-8')))
            except (ValueError,TypeError,KeyError,OSError) as exc:
                backup=self.path.with_name('deck.invalid-'+uuid.uuid4().hex+'.json')
                try:backup.write_bytes(self.path.read_bytes())
                except OSError:pass
                self.logger.warning('Could not load deck buttons, original preserved as %s: %s',backup.name,exc)

    def snapshot(self):
        with self.lock:return dict(json.loads(json.dumps(self.config)),status=self.status,keys=list(KEYS))

    def save(self,value):
        config=validate(value)
        temporary=self.path.with_suffix('.tmp')
        with temporary.open('w',encoding='utf-8') as stream:
            json.dump(config,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,self.path)
        with self.lock:self.config=config
        self.logger.info('Deck buttons saved')
        return self.snapshot()

    def trigger(self,index):
        if type(index) is not int or not 0<=index<BUTTONS:raise ValueError('Invalid deck button')
        with self.lock:button=dict(self.config['buttons'][index])
        if button['type']=='none':return False
        try:launch(button)
        except OSError as exc:
            self.logger.warning('Deck button %s (%s) could not open: %s',index+1,button['label'] or KEYS[index],exc)
            raise RuntimeError(f'Could not open {button["label"] or button["target"]}: {exc.strerror or exc}') from exc
        self.logger.info('Deck button %s (%s) opened',index+1,button['label'] or KEYS[index])
        return True

    def start(self):
        self.thread=threading.Thread(target=self.run,name='deck-keys',daemon=True);self.thread.start()

    def run(self):
        user32=ctypes.WinDLL('user32',use_last_error=True);kernel32=ctypes.WinDLL('kernel32')
        user32.RegisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int,wintypes.UINT,wintypes.UINT]
        user32.UnregisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int]
        user32.GetMessageW.argtypes=[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT]
        self.thread_id=kernel32.GetCurrentThreadId()
        # Registering takes F13-F21 for this app alone, so a deck press never reaches the window in front.
        registered=[i for i in range(BUTTONS) if user32.RegisterHotKey(None,i+1,MOD_NOREPEAT,VK_F13+i)]
        missing=[KEYS[i] for i in range(BUTTONS) if i not in registered]
        with self.lock:
            self.status='Deck keys ready' if not missing else 'Another app is using the deck keys for: '+', '.join(missing)
        if missing:self.logger.warning('Deck keys unavailable: %s',', '.join(missing))
        message=wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(message),None,0,0)>0:
                if message.message==WM_HOTKEY:
                    index=message.wParam-1
                    # ShellExecute can take a moment; keep the key loop free for the next press.
                    threading.Thread(target=self.press,args=(index,),name='deck-action',daemon=True).start()
        finally:
            for i in registered:user32.UnregisterHotKey(None,i+1)

    def press(self,index):
        try:self.trigger(index)
        except (RuntimeError,ValueError):pass

    def close(self):
        if self.thread_id:ctypes.WinDLL('user32').PostThreadMessageW(self.thread_id,WM_QUIT,0,0)
        if self.thread:self.thread.join(timeout=2)
