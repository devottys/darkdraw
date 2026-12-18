from copy import copy as _copy

from visidata import vd

from .drawing import DrawingSheet, Drawing


### DUPLICATE-FRAME ##########################################################
@Drawing.api
def duplicate_frame(sheet, before=False):
    src = sheet.source
    idx = sheet.cursorFrameIndex
    if not src.frames:
        return src.new_between_frame(-1, 0)

    cur = src.frames[idx]
    newf = src.new_between_frame(idx-1, idx) if before else src.new_between_frame(idx, idx+1)
    newf.duration_ms = cur.duration_ms or 100

    dup_rows = [_copy(r) for r in src.rows if cur.id in (r.frame or '').split()]
    for r in dup_rows:
        r.frame = newf.id
        src.addRow(r)
    return newf

Drawing.addCommand('gz[', 'duplicate-frame-before', 'sheet.duplicate_frame(before=True)', 'insert new frame before current with copy of current frame objects')
Drawing.addCommand('gz]', 'duplicate-frame-after', 'sheet.duplicate_frame(before=False); sheet.cursorFrameIndex += 1', 'insert new frame after current with copy of current frame objects')
##############################################################################

### PRUNE UNUSED ##############################################
@DrawingSheet.api
def prune_unused(self):
    'Delete elements whose .frame references no existing frame id.'
    valid = {r.id for r in self.rows if r.type == 'frame'}
    orphans = [r for r in self.rows
               if not r.type and r.frame
               and not (set(r.frame.split()) & valid)]
    if not orphans:
        vd.status('no orphans')
        return
    oids = set(map(id, orphans))
    self.deleteBy(lambda r, oids=oids: id(r) in oids)
    vd.status(f'deleted {len(orphans)} orphan(s)')

DrawingSheet.addCommand(None, 'prune-unused', 'sheet.prune_unused()', 'delete elements whose frame field references no existing frame')
Drawing.addCommand(None, 'prune-unused', 'sheet.source.prune_unused()', 'delete elements whose frame field references no existing frame')
##############################################################################

### DEDUPLICATE TEXT ###################################################
@DrawingSheet.api
def deduplicate_text(self):
    'Merge elements sharing x,y,text,color,tags,group: union their frame ids onto one, delete the rest.'
    groups = {}
    for r in self.rows:
        if r.type: continue
        key = (r.x, r.y, r.text, r.color, frozenset((r.tags or '').split()), r.group)
        groups.setdefault(key, []).append(r)

    to_delete = []
    merged = 0
    for rs in groups.values():
        if len(rs) < 2: continue
        frames = set()
        any_empty = False
        for r in rs:
            if not r.frame:
                any_empty = True
            else:
                frames.update(r.frame.split())
        keeper = rs[0]
        new_frame = '' if any_empty else ' '.join(sorted(frames))
        if keeper.frame != new_frame:
            vd.addUndo(setattr, keeper, 'frame', keeper.frame)
            keeper.frame = new_frame
        to_delete.extend(rs[1:])
        merged += 1

    if not to_delete:
        vd.status('no duplicates')
        return
    oids = set(map(id, to_delete))
    self.deleteBy(lambda r, oids=oids: id(r) in oids)
    vd.status(f'combined {merged} group(s), removed {len(to_delete)} duplicate(s)')

DrawingSheet.addCommand(None, 'deduplicate-text', 'sheet.deduplicate_text()', 'merge elements with same x,y,text,color,tags,group: union frame ids, delete extras')
Drawing.addCommand(None, 'deduplicate-text', 'sheet.source.deduplicate_text()', 'merge elements with same x,y,text,color,tags,group: union frame ids, delete extras')
##############################################################################

### deDUPLICATE-FRAMES #################################################
@DrawingSheet.api
def deduplicate_frames(self):
    'Replace later duplicate frames with another instance of the first matching frame. Frames are identical when their element sets share the same x,y,text,color,tags,group.'
    frames = [r for r in self.rows if r.type == 'frame']
    if len(frames) < 2:
        vd.status('not enough frames')
        return

    def elem_key(r):
        return (r.x, r.y, r.text, r.color, frozenset((r.tags or '').split()), r.group)

    def frame_sig(fid):
        return frozenset(elem_key(r) for r in self.rows
                         if not r.type and fid in (r.frame or '').split())

    sigs = {}
    merges = []
    for f in frames:
        s = frame_sig(f.id)
        if not s: continue
        if s in sigs:
            merges.append((sigs[s], f))
        else:
            sigs[s] = f

    if not merges:
        vd.status('no duplicate frames')
        return

    to_delete = []
    for first, dup in merges:
        old_id = dup.id
        for r in self.rows:
            if r.type: continue
            ids = (r.frame or '').split()
            if old_id not in ids: continue
            if ids == [old_id]:
                to_delete.append(r)
            else:
                vd.addUndo(setattr, r, 'frame', r.frame)
                r.frame = ' '.join(x for x in ids if x != old_id)
        vd.addUndo(setattr, dup, 'id', old_id)
        dup.id = first.id
    self.setModified()

    if to_delete:
        oids = set(map(id, to_delete))
        self.deleteBy(lambda r, oids=oids: id(r) in oids)
    vd.clearCaches()
    vd.status(f'replaced {len(merges)} duplicate frame(s)')

DrawingSheet.addCommand(None, 'deduplicate-frames', 'sheet.deduplicate_frames()', 'replace later duplicate frames with another instance of the first matching frame')
Drawing.addCommand(None, 'deduplicate-frames', 'sheet.source.deduplicate_frames()', 'replace later duplicate frames with another instance of the first matching frame')
##############################################################################

### SELF-CONTAIN FRAMES ######################################################
@DrawingSheet.api
def self_contain_frames(self):
    'Split each element with >1 frame ids into one copy per frame, in place; skips empty/null frame field.'
    oldrows = list(self.rows)
    newrows = []
    n_split = n_copies = 0
    for r in oldrows:
        ids = (r.frame or '').split() if not r.type else []
        if len(ids) < 2:
            newrows.append(r)
            continue
        for fid in ids:
            new_r = _copy(r)
            new_r.frame = fid
            newrows.append(new_r)
        n_split += 1
        n_copies += len(ids)
    if not n_split:
        vd.status('no multi-frame elements')
        return
    vd.addUndo(setattr, self, 'rows', oldrows)
    self.rows = newrows
    self.setModified()
    vd.status(f'split {n_split} element(s) into {n_copies} copies')

DrawingSheet.addCommand(None, 'self-contain-frames', 'sheet.self_contain_frames()', 'split each multi-frame element into one copy per frame; delete originals')
Drawing.addCommand(None, 'self-contain-frames', 'sheet.source.self_contain_frames()', 'split each multi-frame element into one copy per frame; delete originals')
##############################################################################
