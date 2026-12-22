"""Hot letters (~X~ captions): shown in their own color, and live keys --
Alt+letter on the menu bar, a letter in an open menu, Alt+O / Alt+C (and
plain O / C where letters are not typed) on the dialog buttons."""


def _col(dn, row, text):
    c = dn.display()[row].find(text)
    assert c >= 0, '%r not on row %d\n%s' % (text, row, dn.dump())
    return c


def test_menu_bar_hot_letters_colored(dn):
    c = _col(dn, 0, 'Files')
    hot, rest = dn.cell(0, c), dn.cell(0, c + 1)
    assert (hot.fg, hot.bg) != (rest.fg, rest.bg), 'F of Files is hot'
    assert hot.bg == rest.bg, 'the hot letter keeps the bar background'


def test_dropdown_item_hot_letter_colored(dn):
    dn.key('F9')
    dn.wait_text('Re-read')
    r = dn.row_of('Sort by')
    c = _col(dn, r, 'Sort by')
    assert dn.cell(r, c + 1).fg != dn.cell(r, c).fg or \
        dn.cell(r, c + 1).bg != dn.cell(r, c).bg, 'S of Sort by is hot'
    dn.key('ESC')


def test_alt_letter_switches_menu_and_letter_runs_item(dn):
    dn.key('F9')
    dn.wait_text('Re-read')             # Left
    dn.send('\x1bt')                    # Alt+T: Tools
    dn.wait_text('LocalSend')
    dn.send('t')                        # ~T~etris
    dn.wait_text('TETRIS')
    dn.send('q')
    dn.wait_gone('TETRIS')
    assert dn.alive()


def test_letter_in_files_menu_exits(dn):
    dn.key('F9')
    dn.wait_text('Re-read')
    dn.send('\x1bf')                    # Alt+F: Files
    dn.wait_text('Make directory')
    dn.send('x')                        # E~x~it
    assert dn.wait_exit() == 0


def test_input_box_alt_c_cancels_letters_type(dn):
    dn.send('+')                        # select by mask
    dn.wait_text('Mask:')
    dn.send('c')                        # a plain letter types
    dn.pump(0.2)
    assert dn.row_of('Mask:') is not None
    dn.send('\x1bc')                    # Alt+C: Cancel
    dn.wait_gone('Mask:')
    dn.send('x')                        # nothing leaked into the command line
    dn.wait_for(lambda d: d.display()[d.rows - 2].rstrip().endswith('>x'),
                desc='only the x on the command line')
    assert dn.alive()


def test_input_box_buttons_hot(dn):
    dn.send('+')
    dn.wait_text('Mask:')
    r = dn.row_of('[ OK ]')
    c = _col(dn, r, '[ OK ]') + 2
    assert dn.cell(r, c).fg != dn.cell(r, c + 1).fg, 'O of OK is hot'
    dn.send('\x1bo')                    # Alt+O: OK
    dn.wait_gone('Mask:')
    assert dn.alive()


CTRL_LEFT = '\x1b[1;5D'                 # a sequence dn has no key for


def test_unknown_sequence_is_no_hot_letter(dn):
    """The D that ends Ctrl+Left must not run ~D~elete / press [ Delete ]."""
    dn.key('F9')
    dn.wait_text('Re-read')
    dn.send('\x1bf')                    # Alt+F: Files
    dn.wait_text('Make directory')
    dn.send(CTRL_LEFT)
    dn.pump(0.4)
    assert dn.row_of('Make directory') is not None, dn.dump()


def test_unknown_sequence_types_nothing(dn):
    dn.send('+')
    dn.wait_text('Mask:')
    dn.send(CTRL_LEFT)
    dn.pump(0.4)
    assert dn.row_of('Mask:') is not None, dn.dump()
    assert not any('1;5D' in l for l in dn.display()), dn.dump()
