import os
import socket
import pytest

from tuitest import TuiSession

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DN = os.path.join(ROOT, 'bin', 'dn')


@pytest.fixture
def sandbox(tmp_path):
    left = tmp_path / 'left'
    right = tmp_path / 'right'
    left.mkdir()
    right.mkdir()
    (left / 'alpha').mkdir()
    (left / 'beta').mkdir()
    (left / 'alpha' / 'inner.txt').write_text('hello\n')
    (left / 'a.txt').write_text('aaa\n')
    (left / 'b.txt').write_text('bbbbbb\n')
    (right / 'r.txt').write_text('rrr\n')
    return tmp_path


@pytest.fixture
def dn(sandbox):
    s = make_session(sandbox)
    s.wait_text('a.txt')
    yield s
    s.close()


def private_disc_port():
    """A free UDP port for a session's LocalSend discovery."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(('', 0))
        return s.getsockname()[1]
    finally:
        s.close()


def make_session(sandbox, env=None, left=None, right=None):
    # keep tests off ~/.config, and off the real LocalSend group: receive
    # is on by default, and every dn here has a fresh identity, so on port
    # 53317 each one would show up as a new "DN" in every dn and LocalSend
    # app on the LAN. Tests that talk to a peer pass their own port.
    e = {'DN_CONFIG_DIR': str(sandbox / 'cfg'),
         'DN_LS_DISC_PORT': str(private_disc_port())}
    e.update(env or {})
    s = TuiSession([DN, str(left or sandbox / 'left'),
                    str(right or sandbox / 'right')], env=e)
    return s
