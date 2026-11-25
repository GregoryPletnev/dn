{ dnlsinbox — the journal of files received over LocalSend, and the inbox
  panel that lists them.

  The helper saves an upload to disk; the main process learns the full path
  through a leSaved event (see dnls/dnlsproto) and appends one row here.
  The badge by the clock counts rows not yet opened; opening the inbox
  clears it.

  Storage: <config>/localsend-inbox, one row per line, tab-separated:
    <unix-seconds> TAB <size> TAB <seen 0|1> TAB <peer> TAB <full path>
  Newest first. Peer and path come from SafeLocalName / the receive dir, so
  a stored name carries no tab or newline. Newest rows win when the file
  exceeds MaxInbox.

  TLsInboxVFS shows the journal in a panel: names are the saved file names,
  the bytes come from the on-disk file (the journal's size is only a
  fallback), and GetFile copies the real file, so F3/F4/F5 work unchanged. }

unit dnlsinbox;

{$mode objfpc}{$H+}

interface

uses
  Classes, SysUtils, strutils, dnvfs;

type
  TLsInboxItem = record
    Path: AnsiString;     // full local path of the saved file
    Peer: AnsiString;     // the sender's alias
    Size: Int64;
    When: TDateTime;
    Seen: Boolean;
  end;
  TLsInboxItems = array of TLsInboxItem;

{ record one received file (newest first); persists immediately }
procedure InboxAdd(const LocalPath, Peer: AnsiString; Size: Int64;
                   When: TDateTime);
{ clear the unread count (opening the inbox) }
procedure InboxMarkRead;
{ rows not yet opened }
function InboxUnread: Integer;
{ the whole journal, newest first }
function InboxItems: TLsInboxItems;
{ the journal file (for tests) }
function InboxFile: AnsiString;
{ drop every row (used by the tests) }
procedure InboxClear;
{ load the journal file (call once at startup) }
procedure InboxLoad;
{ write the journal file }
procedure InboxSave;
{ drop the row whose path matches (used after the file is deleted) }
procedure InboxDrop(const LocalPath: AnsiString);

{ the received-files list as a panel VFS }
type
  TLsInboxVFS = class(TVFS)
  public
    function List(const Dir: AnsiString; out Items: TVfsItems;
                  out Err: AnsiString): Boolean; override;
    function GetFile(const Path, LocalDest: AnsiString;
                     out Err: AnsiString): Boolean; override;
    function GetTree(const Path, LocalDest: AnsiString;
                     out Err: AnsiString): Boolean; override;
    function DeletePath(const Path: AnsiString; IsDir: Boolean;
                        out Err: AnsiString): Boolean; override;
    function Display(const Path: AnsiString): AnsiString; override;
    function IsRootPath(const Path: AnsiString): Boolean; override;
    function ParentExit(out LocalDir, CursorName: AnsiString): Boolean; override;
    function KeepWhenLeft: Boolean; override;
    function FullPath(const Name: AnsiString): AnsiString;
  end;

implementation

uses
  dnconfig, dnfileops, dateutils;

const
  MaxInbox = 500;

var
  Items: TLsInboxItems;       // newest first
  Loaded: Boolean = False;

function InboxFile: AnsiString;
begin
  Result := ConfigDir + '/localsend-inbox';
end;

procedure InboxSave;
var
  L: TStringList;
  i: Integer;
begin
  L := TStringList.Create;
  try
    for i := 0 to High(Items) do
      L.Add(IntToStr(DateTimeToUnix(Items[i].When, False)) + #9 +
            IntToStr(Items[i].Size) + #9 +
            IntToStr(Ord(Items[i].Seen)) + #9 +
            Items[i].Peer + #9 + Items[i].Path);
    L.SaveToFile(InboxFile);
  finally
    L.Free;
  end;
end;

procedure InboxLoad;
var
  L: TStringList;
  i, a, b, c, d: Integer;
  it: TLsInboxItem;
  n: Integer;
begin
  Loaded := True;
  SetLength(Items, 0);
  if not FileExists(InboxFile) then Exit;
  L := TStringList.Create;
  try
    try
      L.LoadFromFile(InboxFile);
    except
      Exit;
    end;
    n := 0;
    for i := 0 to L.Count - 1 do
    begin
      a := Pos(#9, L[i]);
      if a = 0 then Continue;
      b := PosEx(#9, L[i], a + 1);
      if b = 0 then Continue;
      c := PosEx(#9, L[i], b + 1);
      if c = 0 then Continue;
      d := PosEx(#9, L[i], c + 1);
      if d = 0 then Continue;
      it.When := UnixToDateTime(StrToInt64Def(Copy(L[i], 1, a - 1), 0), False);
      it.Size := StrToInt64Def(Copy(L[i], a + 1, b - a - 1), 0);
      it.Seen := Copy(L[i], b + 1, c - b - 1) = '1';
      it.Peer := Copy(L[i], c + 1, d - c - 1);
      it.Path := Copy(L[i], d + 1, Length(L[i]));
      if it.Path = '' then Continue;
      Inc(n);
      SetLength(Items, n);
      Items[High(Items)] := it;
      if n >= MaxInbox then Break;
    end;
  finally
    L.Free;
  end;
end;

procedure Touch;
begin
  if not Loaded then InboxLoad;
end;

procedure InboxAdd(const LocalPath, Peer: AnsiString; Size: Int64;
                   When: TDateTime);
var
  it: TLsInboxItem;
  i, n: Integer;
begin
  Touch;
  it.Path := LocalPath;
  it.Peer := Peer;
  it.Size := Size;
  it.When := When;
  it.Seen := False;
  n := Length(Items) + 1;
  if n > MaxInbox then n := MaxInbox;
  SetLength(Items, n);
  for i := High(Items) downto 1 do
    Items[i] := Items[i - 1];
  Items[0] := it;
  InboxSave;
end;

procedure InboxMarkRead;
var
  i: Integer;
begin
  Touch;
  for i := 0 to High(Items) do
    Items[i].Seen := True;
  InboxSave;
end;

procedure InboxClear;
begin
  SetLength(Items, 0);
  Loaded := True;
  if FileExists(InboxFile) then
    try
      DeleteFile(InboxFile);
    except
      { non-fatal }
    end;
end;

function InboxUnread: Integer;
var
  i: Integer;
begin
  Touch;
  Result := 0;
  for i := 0 to High(Items) do
    if not Items[i].Seen then Inc(Result);
end;

function InboxItems: TLsInboxItems;
begin
  Touch;
  Result := Items;
end;

procedure InboxDrop(const LocalPath: AnsiString);
var
  i, n: Integer;
begin
  Touch;
  n := 0;
  for i := 0 to High(Items) do
    if Items[i].Path <> LocalPath then
    begin
      if n <> i then Items[n] := Items[i];
      Inc(n);
    end;
  if n <> Length(Items) then
  begin
    SetLength(Items, n);
    InboxSave;
  end;
end;

{ --- the panel VFS ------------------------------------------------------- }

function TLsInboxVFS.FullPath(const Name: AnsiString): AnsiString;
var
  it: TLsInboxItems;
  i: Integer;
begin
  Result := '';
  it := InboxItems;
  for i := 0 to High(it) do
    if ExtractFileName(it[i].Path) = Name then Exit(it[i].Path);
end;

function TLsInboxVFS.List(const Dir: AnsiString; out Items: TVfsItems;
                          out Err: AnsiString): Boolean;
var
  it: TLsInboxItems;
  i, n: Integer;
  sr: TSearchRec;
begin
  Err := '';
  SetLength(Items, 0);
  it := InboxItems;
  n := 0;
  for i := 0 to High(it) do
  begin
    if FindFirst(it[i].Path, faAnyFile, sr) <> 0 then Continue;
    FindClose(sr);
    SetLength(Items, n + 1);
    Items[n].Name := ExtractFileName(it[i].Path);
    Items[n].IsDir := False;
    if FindFirst(it[i].Path, faAnyFile, sr) = 0 then
    begin
      Items[n].Size := sr.Size;
      Items[n].MTime := FileDateToDateTime(sr.Time);
      FindClose(sr);
    end
    else
    begin
      Items[n].Size := it[i].Size;
      Items[n].MTime := it[i].When;
    end;
    Inc(n);
  end;
  Result := True;
end;

function TLsInboxVFS.GetFile(const Path, LocalDest: AnsiString;
                             out Err: AnsiString): Boolean;
begin
  Result := CopyTree(FullPath(ExtractFileName(Path)), LocalDest, Err);
end;

function TLsInboxVFS.GetTree(const Path, LocalDest: AnsiString;
                             out Err: AnsiString): Boolean;
begin
  Result := GetFile(Path, LocalDest, Err);
end;

function TLsInboxVFS.DeletePath(const Path: AnsiString; IsDir: Boolean;
                                out Err: AnsiString): Boolean;
var
  full: AnsiString;
begin
  full := FullPath(ExtractFileName(Path));
  Result := DeleteTree(full, Err);
  if Result then InboxDrop(full);
end;

function TLsInboxVFS.Display(const Path: AnsiString): AnsiString;
begin
  Result := 'Inbox';
end;

function TLsInboxVFS.IsRootPath(const Path: AnsiString): Boolean;
begin
  Result := Path = '';
end;

function TLsInboxVFS.ParentExit(out LocalDir, CursorName: AnsiString): Boolean;
var
  it: TLsInboxItems;
begin
  LocalDir := '';
  CursorName := '';
  Result := False;
  it := InboxItems;
  if Length(it) > 0 then
    LocalDir := ExtractFileDir(it[0].Path);
  if (LocalDir <> '') and DirectoryExists(LocalDir) then
    Result := True;
end;

function TLsInboxVFS.KeepWhenLeft: Boolean;
begin
  Result := True;
end;

end.
