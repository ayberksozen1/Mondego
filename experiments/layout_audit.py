"""Find layout faults on the screen the interface shows now: collected, not asserted.

Used by interface_exploration.py after every click. Each fault is a tuple
(kind, caption or button label, other caption or detail, box in logical pixels).

Kinds of fault
  control-offscreen    a visible button reaches past the window edge
  control-overlap      two visible buttons overlap by more than 2 px
  text-offscreen       a caption reaches past the window edge
  text-outside-panel   a caption that starts inside the side panel ends outside it
  text-overlap         two captions overlap by more than 2.4 px
  text-crosses-button  a caption partly covers a button it is not inside
  text-tiny            a caption is drawn smaller than 9.5 physical pixels
  text-truncated       a caption was shortened with an ellipsis

Covered elements do not count: a button or caption hidden under an opaque rectangle drawn
later, or two elements separated by one, is not reported.
"""

from itertools import combinations

from direct.gui import DirectGuiGlobals as DGG
from panda3d.core import ScissorEffect


def widget_box(widget, layer):
    left, right, bottom, top = widget['frameSize']
    x, y = widget.getX(layer), -widget.getZ(layer)
    return x + left, y - top, x + right, y - bottom


def overlap(a, b, tolerance):
    return min(a[2], b[2]) - max(a[0], b[0]) > tolerance and min(a[3], b[3]) - max(a[1], b[1]) > tolerance


def contains(outer, inner, tolerance=1.0):
    return (
        inner[0] >= outer[0] - tolerance
        and inner[2] <= outer[2] + tolerance
        and inner[1] >= outer[1] - tolerance
        and inner[3] <= outer[3] + tolerance
    )


def clip_rect(node, hud):
    """The scissor rectangle that clips this node, in HUD coordinates, or None."""
    rect = None
    for path in node.getAncestors():
        clip = path.getEffect(ScissorEffect)
        if clip and not clip.getNumPoints():
            x1, x2, z1, z2 = clip.getFrame()
            box = (x1 * hud.w, (1 - z2) * hud.h, x2 * hud.w, (1 - z1) * hud.h)
            rect = (
                box
                if rect is None
                else (max(rect[0], box[0]), max(rect[1], box[1]), min(rect[2], box[2]), min(rect[3], box[3]))
            )
    return rect


def text_box(node, hud):
    bounds = node.getTightBounds(hud.layer)
    if node.isHidden() or not bounds:
        return None, None
    low, high = bounds
    raw = (low.x, -high.z, high.x, -low.z)
    clip = clip_rect(node, hud)
    if clip is None:
        return raw, raw
    seen = (max(raw[0], clip[0]), max(raw[1], clip[1]), min(raw[2], clip[2]), min(raw[3], clip[3]))
    if seen[0] < seen[2] and seen[1] < seen[3]:
        return raw, seen
    return raw, None


def is_hidden(node):
    return node.isHidden() or any(p.isHidden() for p in node.getAncestors())


def opaque_rects(h):
    rects = []
    for node in h.layer.findAllMatches('**/rectangle'):
        if is_hidden(node):
            continue
        color = node.getColor() if node.hasColor() else None
        if color is None or color[3] < 0.9:
            continue
        w, _, hh = node.getScale(h.layer)
        x, y = node.getX(h.layer), -node.getZ(h.layer)
        if w < 4 or hh < 4:
            continue
        rects.append((node.getBinDrawOrder(), (x, y, x + w, y + hh)))
    return rects


def hidden_under(rects, order, box):
    """True when an opaque rectangle drawn later covers the whole box."""
    return any(o > order and contains(r, box, 0.5) for o, r in rects)


def separated(rects, order_a, box_a, order_b, box_b):
    """True when an opaque rectangle drawn between the two covers their overlap."""
    lo, hi = sorted((order_a, order_b))
    inter = (max(box_a[0], box_b[0]), max(box_a[1], box_b[1]), min(box_a[2], box_b[2]), min(box_a[3], box_b[3]))
    return any(lo < o < hi and contains(r, inter, 0.5) for o, r in rects)


def audit(hud):
    """Every layout fault on the current screen of `hud`."""
    h = hud
    issues = []
    widgets = []
    rects = opaque_rects(h)
    for w in h.widgets:
        try:
            if w.isEmpty() or is_hidden(w):
                continue
            b = widget_box(w, h.layer)
        except Exception:
            continue
        if b[2] - b[0] < 1 or b[3] - b[1] < 1:
            continue
        label = w.getPythonTag('replay-label') if w.hasPythonTag('replay-label') else ''
        clip = clip_rect(w, h)
        if clip is not None:
            seen = (max(b[0], clip[0]), max(b[1], clip[1]), min(b[2], clip[2]), min(b[3], clip[3]))
            if not (seen[0] < seen[2] and seen[1] < seen[3]):
                continue
            b = seen
        order = w.getBinDrawOrder()
        if hidden_under(rects, order, b):
            continue
        widgets.append((str(label), b, w['state'] == DGG.NORMAL, order))
    for label, b, _, _ in widgets:
        if b[0] < -0.5 or b[1] < -0.5 or b[2] > h.w + 0.5 or b[3] > h.h + 0.5:
            issues.append(('control-offscreen', label, '', b))
    for (la, a, _, oa), (lb, b, _, ob) in combinations(widgets, 2):
        if overlap(a, b, 2) and not contains(a, b, 0) and not contains(b, a, 0) and not separated(rects, oa, a, ob, b):
            issues.append(('control-overlap', la, lb, (a, b)))
    texts = []
    for node in h.layer.findAllMatches('**/+TextNode'):
        caption = node.node().getText().strip()
        if not caption or is_hidden(node):
            continue
        raw, seen = text_box(node, h)
        if seen is None:
            continue
        order = node.getBinDrawOrder()
        if hidden_under(rects, order, seen):
            continue
        texts.append((caption, seen, raw, abs(node.getSx(h.layer)), order))

    def in_panel(b):
        return b[0] >= h.panel_x - 2 and h.panel_y <= b[1] < h.navigation_y - 2

    for caption, b, _, size, _ in texts:
        if b[0] < -0.5 or b[1] < -0.5 or b[2] > h.w + 0.5 or b[3] > h.h + 0.5:
            issues.append(('text-offscreen', caption, '', b))
        if h.tab and not h.modal and in_panel(b):
            if b[2] > h.panel_x + h.panel_w + 0.5 or b[3] > h.panel_y + h.panel_h + 0.5:
                issues.append(('text-outside-panel', caption, '', b))
        if size * h.scale < 9.5 and len(caption) > 1:
            issues.append(('text-tiny', caption, f'{size:.1f}px logical, {size * h.scale:.1f}px on screen', b))
        if '…' in caption and not caption.endswith('...'):
            issues.append(('text-truncated', caption, '', b))
    for (ca, a, _, _, oa), (cb, b, _, _, ob) in combinations(texts, 2):
        if overlap(a, b, 2.4) and not separated(rects, oa, a, ob, b):
            issues.append(('text-overlap', ca, cb, (a, b)))
    for caption, b, _, _, ot in texts:
        for label, wb, _, ow in widgets:
            if (
                overlap(b, wb, 2)
                and not contains(wb, b, 1.0)
                and not contains(b, wb, 1.0)
                and not separated(rects, ot, b, ow, wb)
            ):
                # Captions centred in a button that spill over its edges, or labels under a button.
                issues.append(('text-crosses-button', caption, label, (b, wb)))
    return issues
