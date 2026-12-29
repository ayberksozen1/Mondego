"""Shorten a button caption to its room without cutting a number or a sentence in half."""

import re

from yard_sim.ui.style import _button_text_width

_NUMBER_MARKS = frozenset('0123456789€$£')
_PART = ' · '
# A count of one written with a plural noun by a template, such as "1 days" or "+1 shifts".
_ONE = r'(?<![\d.,/])([+\u2212-]?1)'
_SINGULAR_NOUNS = re.compile(_ONE + r' (day|shift|worker|engineer|requirement|hour|point|offer|vessel|order|week)s\b')
_ONE_PERSON = re.compile(_ONE + r' people\b')
_ONE_SHIFT = re.compile(_ONE + r' shift\(s\)')
_SHIFTS = re.compile(r'(\d) shift\(s\)')


def _singular_counts(text):
    """Write a count of one with a singular noun: "1 day", "1 person", "+1 shift"."""
    if '1 ' not in text and 'shift(s)' not in text:
        return text
    text = _ONE_PERSON.sub(r'\1 person', _SINGULAR_NOUNS.sub(r'\1 \2', text))
    return _SHIFTS.sub(r'\1 shifts', _ONE_SHIFT.sub(r'\1 shift', text))


def _cut_caption(font, text, room, ending):
    """Return the longest start of `text` that fits `room` ems with `ending` after it, and whether
    it can be shown without an ellipsis: it ends at a ' · ' part and leaves out no figure. The cut
    never splits or ends on a word that holds a number or an amount, so a shortened caption never
    shows a wrong figure, and it does not leave a word stub shorter than four letters."""
    short = text
    while short and _button_text_width(font, short + ending) > room:
        short = short[:-1]
    if short == text:
        return short, True
    short = short.rstrip()
    while short and not text[len(short) :].startswith(_PART):
        partial = short.split()[-1]
        start = len(short) - len(partial)
        whole = text[start:].split(maxsplit=1)[0]
        if not (_NUMBER_MARKS.intersection(whole) or (partial != whole and len(partial) < 4)):
            break
        short = short[:start].rstrip(' ·,;:–-')
    short = short.rstrip(' ·,;:–-')
    rest = text[len(short) :]
    return short, rest.startswith(_PART) and not _NUMBER_MARKS.intersection(rest)


def _complete_sentences(text, short):
    """The complete sentences at the start of `short`, when they fill at least half of it. A short
    capitalised word before a full stop, such as "Est.", is an abbreviation, not a sentence end."""

    def sentence_end(index):
        word = text[:index].split()[-1] if text[:index].split() else ''
        return (
            text[index] in '.!?'
            and text[index + 1 : index + 2] == ' '
            and text[index + 2 : index + 3].isupper()
            and not (len(word) <= 3 and word[:1].isupper())
        )

    end = max((index + 1 for index in range(len(short)) if sentence_end(index)), default=0)
    return text[:end] if end >= max(1, len(short) // 2) else ''


def _shorten_caption(font, text, room):
    """Shorten a caption to `room` ems without showing a figure it does not hold.

    A last ' · ' part that holds a value (a day, an amount, a quantity) stays whole and the text
    before it is shortened instead. It counts as a value when it holds a number and ends with
    one or is short; a long name such as "14 m Glass-Bottom Reef Catamaran" and a list count
    such as "+2 more" are cut like other text. A part before the value that would keep less than
    40% of itself is dropped whole ("Before…" says nothing) unless it holds a figure. Parts
    dropped whole leave no ellipsis unless they hold a figure, so a figure is never left out
    silently. Text that ends a sentence in time stops at the end of that sentence."""
    head, separator, tail = text.rpartition(_PART)
    value = (
        any(ch.isdigit() for ch in tail)
        and not tail.startswith('+')
        and (tail[-1:].isdigit() or tail.endswith('%') or _button_text_width(font, tail) <= 0.6 * room)
    )
    if separator and value:
        ending = _PART + tail
        short, whole = _cut_caption(font, head, room, '…' + ending)
        parts, kept = head.split(_PART), short.split(_PART)
        if short and whole:
            return short + ending
        cut_part = parts[len(kept) - 1]
        dropped = _PART.join(kept[:-1] + [tail])
        if (
            len(kept[-1]) < 0.4 * len(cut_part)
            and not _NUMBER_MARKS.intersection(cut_part)
            and _button_text_width(font, dropped) <= room
        ):
            return dropped
        if short:
            return short + '…' + ending
    short, whole = _cut_caption(font, text, room, '…')
    if whole and short:
        return short
    return _complete_sentences(text, short) or short + '…'
