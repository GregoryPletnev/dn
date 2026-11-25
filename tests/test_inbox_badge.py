"""The unread-inbox badge in the menu bar (dnlsinbox, dn.pas DrawMenuBar).

No network: the journal is seeded on disk, the way dn keeps it."""
import time

from conftest import make_session


def seed_inbox(cfg, home, n):
    cfg.mkdir(exist_ok=True)
    rows = []
    for i in range(n):
        f = home / ('got%d.txt' % i)
        f.write_text('x\n')
        rows.append('%d\t2\t0\tPhone\t%s' % (int(time.time()) - i, f))
    (cfg / 'localsend-inbox').write_text('\n'.join(rows) + '\n')


def badge_cells(s):
    line = s.display()[0]
    at = line.find('! ')
    assert at >= 0, 'no badge in the menu bar:\n' + s.dump()
    return line, at


def test_badge_is_marked_and_red_and_survives_a_saver(sandbox):
    cfg = sandbox / 'cfg'
    seed_inbox(cfg, sandbox / 'left', 2)
    # the DACTYL saver paints with pair 52, where the badge used to live
    (cfg / 'options').write_text('saver_type=9\nsaver_delay=1\n')
    s = make_session(sandbox, env={'DN_SAVER_SECONDS': '2'})
    try:
        s.wait_text('a.txt')
        s.wait_text(' ! 2 ')
        line, at = badge_cells(s)
        c = s.cell(0, at)
        assert c.data == '!'
        assert c.bg == 'red', (c.fg, c.bg)
        assert c.fg in ('yellow', 'brown', 'brightyellow', 'brightbrown'), (c.fg, c.bg)
        s.wait_gone('Left', timeout=10)      # the saver runs
        s.send('Z')
        s.wait_text('Left', timeout=5)
        s.wait_text(' ! 2 ')
        line, at = badge_cells(s)
        c = s.cell(0, at)
        assert c.bg == 'red' and c.fg in ('yellow', 'brown', 'brightyellow', 'brightbrown'), \
            'the saver recolored the badge: %s/%s' % (c.fg, c.bg)
    finally:
        s.close()


def test_move_all_selected_out_of_the_inbox(sandbox):
    cfg = sandbox / 'cfg'
    dl = sandbox / 'dl'
    dl.mkdir()
    seed_inbox(cfg, dl, 3)
    s = make_session(sandbox)
    try:
        s.wait_text('a.txt')
        s.key('CTRL_K')                       # the inbox, in the other panel
        s.wait_text('got2.txt')
        for _ in range(4):                    # '..'? then the three files
            s.key('INS')
            s.pump(0.15)
        s.key('F6')
        s.wait_text('Move')
        s.key('ENTER')
        s.pump(1.0)
        moved = sorted(p.name for p in (sandbox / 'left').glob('got*.txt'))
        assert moved == ['got0.txt', 'got1.txt', 'got2.txt'], \
            '%s\n%s' % (moved, s.dump())
        assert not list(dl.glob('got*.txt')), s.dump()
    finally:
        s.close()
