"""Per-user Windows launcher. Folder lookup adapted from the local Canvas Study desktop."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import threading
import winreg

ROOT=Path(__file__).resolve().parents[1]
TITLE='BiUH Campus Hub'
RUN_KEY=r'Software\Microsoft\Windows\CurrentVersion\Run'
ENTRY='BiUHCampusHub'
SHELL=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
LOCK=threading.Lock()

def known_folder(folder_id):
    import ctypes
    import uuid
    guid = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(folder_id).bytes_le)
    path = ctypes.c_wchar_p()
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p))
    shell.SHGetKnownFolderPath.restype = ctypes.c_long
    code = shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path))
    if code:
        raise OSError('无法读取 Windows 文件夹位置。')
    try:
        return Path(path.value)
    finally:
        free = ctypes.windll.ole32.CoTaskMemFree
        free.argtypes = (ctypes.c_void_p,)
        free.restype = None
        free(ctypes.cast(path, ctypes.c_void_p))

def shortcut_paths():
    if sys.platform != 'win32':
        raise OSError('快捷方式目前仅支持 Windows。')
    return {'desktop': known_folder('B4BFCC3A-DB2C-424C-B029-7FE99A87C641') / 'BiUH Campus Hub.lnk',
            'start_menu': known_folder('A77F5D77-2E2B-44C3-A6A2-ABA601054A51') / 'BiUH Campus Hub.lnk'}



def target():
    if getattr(sys,'frozen',False):
        return Path(sys.executable),None
    exe=Path(sys.executable).with_name('pythonw.exe')
    if not exe.is_file():
        raise FileNotFoundError
    return exe,ROOT/'main.py'


def startup_command():
    exe,script=target()
    if script is None:
        return f'"{exe}" --autostart'
    return f'"{exe}" "{script}" --autostart'


def startup_state():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as key:
            cmd,_=winreg.QueryValueEx(key,ENTRY)
        return 'on' if cmd==startup_command() else 'conflict'
    except FileNotFoundError:
        return 'off'


def startup(enable):
    if type(enable)!=bool:
        raise ValueError
    with LOCK:
        state=startup_state()
        if state=='conflict':
            raise PermissionError
        if (state=='on')==enable:
            return
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as key:
            if enable:
                winreg.SetValueEx(key,ENTRY,0,winreg.REG_SZ,startup_command())
            else:
                winreg.DeleteValue(key,ENTRY)
        if startup_state()!=('on' if enable else 'off'):
            raise OSError


def shortcut_state():
    return {k:path.is_file() for k,path in shortcut_paths().items()}


def shortcut(kind):
    with LOCK:
        paths=shortcut_paths()
        if kind not in paths:
            raise ValueError
        path=paths[kind]
        if path.exists():
            return False
        exe,script=target()
        path.parent.mkdir(exist_ok=True,parents=True)
        env=os.environ.copy()
        env.pop('CANVAS_TOKEN',None)
        env.update(HUB_LINK=str(path),HUB_EXE=str(exe),HUB_FILE=str(script or ''),HUB_ICON=str(ROOT/'src/hub.ico'))
        # Reserve a unique file and rename without replacing any existing shortcut.
        import tempfile
        with tempfile.TemporaryDirectory(dir=path.parent,prefix='hub-link-') as tmp:
            partial=Path(tmp)/path.name
            env['HUB_LINK']=str(partial)
            command="""$ErrorActionPreference='Stop'
$ws=New-Object -ComObject WScript.Shell
$s=$ws.CreateShortcut($env:HUB_LINK)
$s.TargetPath=$env:HUB_EXE
$argsForHub=if($env:HUB_FILE){'"'+$env:HUB_FILE+'"'}else{''}
$s.Arguments=$argsForHub
$s.WorkingDirectory=if($env:HUB_FILE){[IO.Path]::GetDirectoryName($env:HUB_FILE)}else{[IO.Path]::GetDirectoryName($env:HUB_EXE)}
$s.IconLocation=$env:HUB_ICON+',0'
$s.Description='BiUH Campus Hub'
$s.Save()
$check=$ws.CreateShortcut($env:HUB_LINK)
if($check.TargetPath -ne $env:HUB_EXE -or $check.Arguments -ne $argsForHub){throw 'Shortcut verification failed'}
"""
            subprocess.run([str(SHELL),'-NoProfile','-NonInteractive','-Command',command],
                           capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,
                           timeout=15,env=env,check=True)
            try:
                partial.rename(path)
            except FileExistsError:
                return False
        return True


def claim(autostart):
    """A second manual launch wakes the hidden window of the first instance."""
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateEventW.restype=ctypes.c_void_p
    ctypes.set_last_error(0)
    handle=kernel.CreateEventW(None,False,False,r'Local\BiUHCampusHub.Restore')
    exists=ctypes.get_last_error()==183
    if not handle:
        raise OSError
    h=ctypes.c_void_p(handle)
    if exists:
        if not autostart:
            kernel.SetEvent(h)
        kernel.CloseHandle(h)
        return None
    return h


def configure_window(w,event,silent):
    from System import Action
    from System.Drawing import Icon
    from System.Windows.Forms import NotifyIcon, ContextMenuStrip
    tray=NotifyIcon()
    app_icon=Icon(str(ROOT/'src/hub.ico'))
    w.native.Icon=app_icon
    def restore(*_):
        w.native.Show()
        from System.Windows.Forms import FormWindowState
        w.native.WindowState=FormWindowState.Normal
        w.native.Activate()
        tray.Visible=False
    def dispose(*_):
        tray.Visible=False
        tray.Dispose()
        app_icon.Dispose()
    tray.Text=TITLE
    tray.Icon=app_icon
    tray.DoubleClick+=restore
    menu=ContextMenuStrip()
    menu.Items.Add('Open BiUH Campus Hub').Click+=restore
    def quit_app(*_):
        w.native.Close()
    menu.Items.Add('Exit').Click+=quit_app
    tray.ContextMenuStrip=menu
    w.native.FormClosed+=dispose
    tray.Visible=silent
    if event:
        def wait():
            while ctypes.windll.kernel32.WaitForSingleObject(event,0xffffffff)==0:
                if w.native.IsDisposed:
                    return
                w.native.BeginInvoke(Action(restore))
        threading.Thread(target=wait,daemon=True).start()
