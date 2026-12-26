"""AI text may only use IDs and numbers that the code returned to that AI."""
import re

UNTRUSTED = {"name_from_file", "system_from_file", "type_from_file", "file", "note", "reason"}
ID = re.compile(r"\b(?:U-\d+|C-[0-9a-f]{6,}|S-\d+)\b")
GUID = re.compile(r"(?<![0-9A-Za-z_$])[0-3][0-9A-Za-z_$]{21}(?![0-9A-Za-z_$])")
NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:[ ,]\d{3})*(?:\.\d+)?")
SMALL = ("two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
         "nineteen twenty").split()
WORDS = {w: i + 2 for i, w in enumerate(SMALL)} | {
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
    "thousand": 1000, "dozen": 12}


class Ledger:
    def __init__(self):
        self.ids, self.nums, self.names = set(), set(), set()

    def learn(self, x, key=None):
        if isinstance(x, dict):
            for k, v in x.items():
                if isinstance(k, str):
                    self._text(k)
                self.learn(v, k)
        elif isinstance(x, (list, tuple)):
            for v in x:
                self.learn(v, key)
        elif isinstance(x, bool) or x is None:
            pass
        elif isinstance(x, (int, float)):
            self.nums.add(float(x))
        elif isinstance(x, str):
            if key in UNTRUSTED:
                self.names.add(x)  # may be quoted whole; its digits prove nothing
            else:
                self._text(x)

    def _text(self, s):
        self.ids |= set(ID.findall(s)) | set(GUID.findall(s))
        for n in NUM.findall(GUID.sub(" ", ID.sub(" ", s))):
            self.nums.add(float(re.sub("[ ,]", "", n)))

    def _known(self, raw):
        v = float(re.sub("[ ,]", "", raw))
        places = len(raw.split(".")[1]) if "." in raw else 0
        for n in self.nums:
            # the same value, or that value rounded, or mm and m swapped
            for m in (n, n / 1000, n * 1000):
                if abs(abs(m) - abs(v)) < 1e-9 or places and round(abs(m), places) == abs(v):
                    return True
                if not places and abs(m) >= 10 and m != int(m) and round(abs(m)) == abs(v):
                    return True
        return False

    def check(self, text):
        """The IDs and numbers in the text that the code never returned."""
        bad = []
        for n in sorted(self.names, key=len, reverse=True):
            if len(n) > 6:
                text = text.replace(n, " ")
        for i in ID.findall(text) + GUID.findall(text):
            if i not in self.ids:
                bad.append(i)
        rest = GUID.sub(" ", ID.sub(" ", text))
        bad += [n for n in NUM.findall(rest) if not self._known(n)]
        bad += [w for w in re.findall(r"[a-z]+", rest.lower()) if w in WORDS and float(WORDS[w]) not in self.nums]
        return sorted(set(bad))
