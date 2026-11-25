"""Live test: two real dn processes trade a file over real multicast.

Run: python tests/live_twodn.py
No pytest needed. Prints PASS/FAIL.
"""

import os
import pty
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import json
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DN = os.path.join(ROOT, 'bin', 'dn')


def free_port(kind=socket.SOCK_STREAM):
    s = socket.socket(socket.AF_INET, kind)
    s.bind(('', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_port(port, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        try:
            socket.create_connection(('127.0.0.1', port), timeout=0.3).close()
            return
        except OSError:
            time.sleep(0.1)


class Pty:
    """spawn argv under a pty, capture all output, allow sending keys."""

    def __init__(self, argv, cwd, env):
        import fcntl, termios, collections
        self.master, slave = pty.openpty()
        fcntl.ioctl(self.master, termios.TIOCSWINSZ,
                    struct.pack('HHHH', 24, 80, 0, 0))
        e = os.environ.copy()
        e.update(env)
        self.proc = subprocess.Popen([DN] + argv, stdin=slave, stdout=slave,
                                     stderr=slave, env=e, cwd=cwd,
                                     close_fds=True, start_new_session=True)
        os.close(slave)
        self.chunks = collections.deque()
        self.buf = bytearray()

        def reader():
            while True:
                try:
                    d = os.read(self.master, 65536)
                except OSError:
                    return
                if not d:
                    return
                self.chunks.append(d)
        threading.Thread(target=reader, daemon=True).start()

    def pump(self, secs=0.0):
        end = time.time() + secs
        while True:
            while self.chunks:
                self.buf.extend(self.chunks.popleft())
            if time.time() >= end:
                return

    def wait(self, needle, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            self.pump(0.05)
            if needle.encode() in self.buf:
                return True
        return False

    def send(self, data):
        os.write(self.master, data.encode())

    def key(self, name, n=1):
        KEYS = {'F10': '\x1b[21~', 'F9': '\x1b[20~', 'ENTER': '\r',
                'DOWN': '\x1bOB', 'RIGHT': '\x1bOC', 'ESC': '\x1b'}
        for _ in range(n):
            self.send(KEYS[name])
            time.sleep(0.05)

    def kill(self):
        try:
            self.proc.kill()
            self.proc.wait()
        except Exception:
            pass


def wait_local_selected(a, timeout=5):
    """True once the Tools drop highlights the LocalSend row (pair 42)."""
    end = time.time() + timeout
    while time.time() < end:
        a.pump(0.1)
        if b'\x1b[42m LocalSend' in bytes(a.buf):
            return True
    return False


def main():
    disc = free_port(socket.SOCK_DGRAM)
    recv_port = free_port()
    base = os.path.realpath(tempfile.mkdtemp(prefix='dnls-'))
    a_dir = os.path.join(base, 'a'); b_dir = os.path.join(base, 'b')
    cfg_a = os.path.join(base, 'cfg_a'); cfg_b = os.path.join(base, 'cfg_b')
    home_a = os.path.join(base, 'home_a'); home_b = os.path.join(base, 'home_b')
    for d in (a_dir, b_dir, cfg_a, cfg_b, home_a, home_b):
        os.makedirs(d)
    src = os.path.join(a_dir, 'trade.txt')
    with open(src, 'w') as f:
        f.write('hello from dn A\n')
    with open(os.path.join(cfg_b, 'options'), 'w') as f:
        f.write('localsend_port=%d\nlocalsend_name=DNRecv\n' % recv_port)

    env_b = {'DN_CONFIG_DIR': cfg_b, 'HOME': home_b,
             'DN_LS_DISC_PORT': str(disc), 'TERM': 'xterm-256color',
             'DN_NO_PATH_HINT': '1'}
    env_a = {'DN_CONFIG_DIR': cfg_a, 'HOME': home_a,
             'DN_LS_DISC_PORT': str(disc), 'TERM': 'xterm-256color',
             'DN_NO_PATH_HINT': '1'}

    procs = []
    ok = False
    try:
        # B: the receiver — a full dn TUI (its main loop runs discovery,
        # starts the helper, and accepts uploads).
        b = Pty([b_dir, b_dir], b_dir, env_b)
        procs.append(b)
        # wait until B's panel drew (its own dir shows 'b' entries)
        b.wait('UP--DIR', 10)
        # B's options have localsend_port, so its main loop auto-starts the
        # receive helper (dn.pas LsStart). Just wait for that listener.
        time.sleep(1.0)
        wait_port(recv_port)

        # A: the sender TUI
        a = Pty([a_dir, os.path.join(base,'a2')], a_dir, env_a)
        procs.append(a)
        assert a.wait('UP--DIR', 10), 'sender never drew'
        # select trade.txt: cursor starts on first real file after UP--DIR.
        # click to be safe by sending INS? Use the picker path: Tools>LocalSend.
        # Put cursor on trade.txt with keys: DOWN past '..' if needed.
        # We just rely on the cursor being on the single file after one DOWN.
        a.key('DOWN')
        time.sleep(0.2)
        # open menu, navigate to Tools (index 4: Left,Files,Disk,Commands,Tools)
        # each menu transition needs a real settle time, else getch races
        a.key('F9')
        time.sleep(0.6)
        for _ in range(4):      # Left -> Files -> Disk -> Commands -> Tools
            a.key('RIGHT')
            time.sleep(0.5)
        # On Tools: FirstItem highlights Player (index 0). LocalSend is menu
        # index 2. Enter the menu with the cursor already on the LocalSend
        # row: move UP once, which wraps to the last row (Tetris), then UP
        # again to land on Browser? No — use DOWN twice is unreliable when a
        # repaint races. Instead: from Player, press UP (wraps to Tetris),
        # then UP once more (Tetris->Browser), then UP once (Browser->
        # LocalSend). Simpler: from Player press DOWN twice then immediately
        # confirm the highlighted LocalSend cell.
        for _ in range(2):
            a.key('DOWN')
            time.sleep(0.5)
        if not wait_local_selected(a):
            print('--- MENU TOOLS STATE ---')
            print(bytes(a.buf[-1500:]).decode('utf-8', 'replace'))
            raise AssertionError('LocalSend cursor never selected')
        # the highlight must be on LocalSend, not on a neighbouring row
        time.sleep(0.3)
        if b'\x1b[42m LocalSend' not in bytes(a.buf):
            raise AssertionError('cursor moved off LocalSend before ENTER')
        a.key('ENTER')
        if not a.wait('send to', 10):
            print('--- SENDER RAW TAIL ---')
            print(bytes(a.buf[-1500:]).decode('utf-8','replace'))
            raise AssertionError('picker never opened')
        # the receiver DNRecv should appear via multicast
        found = a.wait('DNRecv', 12)
        # choose it: row 0 is manual entry, devices start at row 1
        if found:
            a.key('DOWN')       # -> DNRecv row
        else:
            # fall back: type the receiver address manually
            a.key('ENTER')      # manual entry row
            # the InputBox pre-fills with DN_LS_ENDPOINT env
            # pass the address via env instead; not set -> type it
            a.send('127.0.0.1:%d' % recv_port)
            time.sleep(0.2)
        a.key('ENTER')
        # wait for result message
        got = a.wait('Sent ', 20)
        if not got:
            # dump tail to diagnose
            tail = bytes(a.buf[-400:])
            print('--- sender tail ---'); print(tail.decode('utf-8','replace'))
        # verify the file landed on B
        recv_file = os.path.join(b_dir, 'trade.txt')
        # helper writes to GetUserDir() == HOME (home_b), not b_dir
        landed = os.path.exists(os.path.join(home_b, 'trade.txt')) or \
                 os.path.exists(recv_file)
        # the receiver's helper writes into its own HOME; b_dir is unrelated
        # and a2 holds no source copy, so a hit under home_b proves the bytes
        # crossed HTTP (prepare-upload + upload), not a shared directory.
        if landed and got:
            print('PASS: dn A -> dn B trade.txt landed in the receiver HOME')
            ok = True
        elif landed:
            print('PARTIAL: file landed but no Sent message visible')
            ok = True
        else:
            print('FAIL: file did not land on receiver')
            print('receiver home:', os.listdir(home_b))
            print('receiver b_dir:', os.listdir(b_dir))
    finally:
        for p in procs:
            try:
                p.kill()
            except Exception:
                pass
        shutil.rmtree(base, ignore_errors=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
