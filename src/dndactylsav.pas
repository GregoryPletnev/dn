{ dndactylsav — native port of DACTYL.SS from the RIT Labs ssavers.zip pack
  (Dos Navigator, 1995): a pterodactyl flaps its way across a black screen.

  The original (a COM-style image at ORG 100h; addresses below are the file
  offset + 0x100; tools/re/dactyl_oracle.py is the reference model):
  - Entry 0x16CA saves the text screen, sets VGA mode 12h (640x480) and
    calls the step handler 0x1AD once per BIOS tick until a key.
  - Every DURATION ticks (word 0x12F, 3) the step blits frame [0x184] at
    x [0x180], y [0x182] = 80, then frame = (frame + 1) mod 12 and
    x = (x + 16) mod 640. Nothing else is erased: each blit clears the 16
    pixels left of the sprite (the strip the last frame left behind).
  - Frames: the word table at 0x192 points to twelve run-length streams
    ($00 n / $FF n runs, other bytes literal) of 320 rows x 32 bytes, one
    bit per pixel, rows bottom-up. Each decodes to exactly 10240 bytes.
  - Color: only plane 3 takes the bits (set/reset zeroes planes 0..2), so a
    set bit is color 8, and DAC 1..15 hold the RED/GREEN/BLUE sliders
    (0x15, 0x0E, 0x00: a dark orange). The bird is one flat color.

  The port keeps the plane-3 memory and runs the blitter register for
  register, including its quirks: the trail word is AX as the last row left
  it, and a sprite near x = 640 runs on into the next scan line, as in VRAM.
  The terminal shows the 640x480 screen with half-block characters. }
unit dndactylsav;

{$mode objfpc}{$H+}

interface

const
  DcScreenW = 640;
  DcScreenH = 480;
  DcFrames  = 12;
  DcRowBytes = 80;              { 640 pixels, 1 bit each }

type
  TDactylSim = record
    X, Y: Integer;              { [0x180], [0x182] }
    Frame: Integer;             { [0x184] }
    Duration: Integer;          { BIOS ticks per step }
    Tick: Integer;              { ticks since the last blit }
    Vram: array of Byte;        { plane 3 of segment A000, 64 KiB }
  end;

{ the original's state after its init: blank screen, x 0, frame 0 }
procedure DactylInit(var S: TDactylSim);

{ one BIOS tick: every Duration ticks blit the frame and move on }
procedure DactylStep(var S: TDactylSim);

{ blit the current frame at (X, Y), as the routine at 0x290 does }
procedure DactylBlit(var S: TDactylSim);

{ pixel (x, y) of the 640x480 screen is lit }
function DactylPixel(const S: TDactylSim; x, y: Integer): Boolean;

{ h = (h*31 + byte) mod 2^32 over the visible 38400 bytes of plane 3;
  matches tools/re/dactyl_oracle.py }
function DactylChecksum(const S: TDactylSim): LongWord;

procedure InitDactylPairs;
procedure PaintDactylRect(const S: TDactylSim; py, px, ph, pw: Integer);
procedure RunDactylSaver;

implementation

uses
  SysUtils, ncurses;

const
  { color pairs 52..59, shared with the other DOS savers (only one saver
    paints at a time); clear of the interface pairs and of the 64-pair
    limit of TERM=screen and linux }
  cpDactyl = 52;

{$I dactyl_tok.inc}

procedure DactylInit(var S: TDactylSim);
begin
  S.X := DcStartX;
  S.Y := DcStartY;
  S.Frame := 0;
  S.Duration := DcDefDuration;
  S.Tick := 0;
  SetLength(S.Vram, 0);
  SetLength(S.Vram, $10000);   { zeroed: mode 12h starts black }
end;

procedure DactylBlit(var S: TDactylSim);
var
  si, di, cx, dx, run, cnt, i: Integer;
  ax: Word;
  al, fill: Byte;

  procedure StosB(v: Byte);
  begin
    S.Vram[di] := v;
    di := (di + 1) and $FFFF;
  end;

  procedure StosW(v: Word);
  begin
    StosB(v and $FF);
    StosB(v shr 8);
  end;

const
  bx = $20;                     { bytes per row }
  bp = $52 + bx;                { back to the row above, past its trail }
begin
  si := DcFrameOfs[S.Frame];
  di := ((S.Y + $13F) * $50 + (S.X shr 3)) and $FFFF;
  dx := $140;
  ax := 0;
  StosW(ax);                                    { 0x2BC }
  cx := bx;
  while True do
  begin
    al := DcStream[si]; Inc(si);                { 0x2BF }
    ax := (ax and $FF00) or al;
    if (al = $00) or (al = $FF) then
    begin
      run := DcStream[si]; Inc(si);
      ax := run;
      fill := al;
      while True do
      begin
        Dec(run, cx);
        if run < 0 then
        begin                                   { 0x306: ends in this row }
          cnt := cx + run;
          for i := 1 to cnt do StosB(fill);
          ax := cnt;
          Dec(cx, cnt);
          Break;
        end;
        if fill = 0 then ax := 0 else ax := $FFFF;
        for i := 1 to cx do StosB(fill);
        di := (di - bp) and $FFFF;
        StosW(ax);
        cx := bx;
        Dec(dx);
        if dx = 0 then Exit;
      end;
      Continue;
    end;
    StosB(al);                                  { 0x2FC }
    Dec(cx);
    if cx <> 0 then Continue;
    di := (di - bp) and $FFFF;
    Dec(dx);
    if dx = 0 then Exit;
    StosW(ax);                                  { back to 0x2BC }
    cx := bx;
  end;
end;

procedure DactylStep(var S: TDactylSim);
begin
  Inc(S.Tick);
  if S.Tick < S.Duration then Exit;
  S.Tick := 0;
  DactylBlit(S);
  S.Frame := (S.Frame + 1) mod DcFrames;
  S.X := (S.X + $10) mod $280;
end;

function DactylPixel(const S: TDactylSim; x, y: Integer): Boolean;
begin
  if (x < 0) or (x >= DcScreenW) or (y < 0) or (y >= DcScreenH) then
    Exit(False);
  Result := (S.Vram[y * DcRowBytes + x shr 3] shr (7 - x and 7)) and 1 <> 0;
end;

function DactylChecksum(const S: TDactylSim): LongWord;
var
  i: Integer;
begin
  Result := 0;
  for i := 0 to DcRowBytes * DcScreenH - 1 do
    Result := LongWord(QWord(Result) * 31 + S.Vram[i]);
end;

procedure InitDactylPairs;
var
  fg: Integer;
begin
  { the slider color (21,14,0)/63 is a dark orange: xterm 94 (#875f00)
    where there are 256 colors, brown (non-bold yellow) on 8/16 }
  if COLORS >= 256 then fg := 94 else fg := COLOR_YELLOW;
  init_pair(cpDactyl, fg, COLOR_BLACK);
end;

{ the share of lit pixels in [x0,x1) x [y0,y1) is at least a third }
function AreaLit(const S: TDactylSim; x0, x1, y0, y1: Integer): Boolean;
var
  x, y, n, lit: Integer;
begin
  if x1 <= x0 then x1 := x0 + 1;
  if y1 <= y0 then y1 := y0 + 1;
  n := 0; lit := 0;
  for y := y0 to y1 - 1 do
    for x := x0 to x1 - 1 do
    begin
      Inc(n);
      if DactylPixel(S, x, y) then Inc(lit);
    end;
  Result := lit * 3 >= n;
end;

procedure PaintDactylRect(const S: TDactylSim; py, px, ph, pw: Integer);
var
  cx, cy, x0, x1, ya, yb, yc: Integer;
  top, bot: Boolean;
  ch: AnsiString;
begin
  if (ph <= 0) or (pw <= 0) then Exit;
  attrset(COLOR_PAIR(cpDactyl));
  for cy := 0 to ph - 1 do
    for cx := 0 to pw - 1 do
    begin
      x0 := (cx * DcScreenW) div pw;
      x1 := ((cx + 1) * DcScreenW) div pw;
      ya := (cy * 2 * DcScreenH) div (2 * ph);
      yb := ((cy * 2 + 1) * DcScreenH) div (2 * ph);
      yc := ((cy * 2 + 2) * DcScreenH) div (2 * ph);
      top := AreaLit(S, x0, x1, ya, yb);
      bot := AreaLit(S, x0, x1, yb, yc);
      if top and bot then ch := '█'
      else if top then ch := '▀'
      else if bot then ch := '▄'
      else ch := ' ';
      mvaddstr(py + cy, px + cx, PChar(ch));
    end;
end;

procedure RunDactylSaver;
var
  S: TDactylSim;
  ch: LongInt;
  mev: MEVENT;
  t0, due, done: QWord;
  drawn: Boolean;
begin
  InitDactylPairs;
  curs_set(0);
  DactylInit(S);
  erase;
  { BIOS ticks follow the wall clock (18.2 per second), not the loop:
    painting and the terminal take time of their own }
  t0 := GetTickCount64;
  done := 0;
  timeout(20);
  repeat
    due := ((GetTickCount64 - t0) * 182) div 10000;
    drawn := False;
    while done < due do
    begin
      DactylStep(S);
      Inc(done);
      if S.Tick = 0 then drawn := True;
    end;
    if drawn then
    begin
      PaintDactylRect(S, 0, 0, LINES, COLS);
      refresh;
    end;
    ch := ncurses.getch;
    if ch = KEY_MOUSE then
    begin
      getmouse(@mev);
      Break;
    end;
    if ch = KEY_RESIZE then
    begin
      erase;
      ch := ERR;
    end;
  until ch <> ERR;
end;

end.
