import json
import re
import sys
import zipfile
from xml.sax.saxutils import escape

COLS = {"충족": 2, "미충족": 3, "해당없음": 4}
PLAIN = "7"
ROWS = {"1-1": 2, "1-2": 3, "1-3": 4, "2-1": 5, "3-1": 6, "4-1": 7, "5-1": 8, "5-2": 9, "5-3": 10}


def tables(xml):
    out, depth, start = [], 0, None
    for m in re.finditer(r"<hp:tbl\b|</hp:tbl>", xml):
        if m.group(0) != "</hp:tbl>":
            if depth == 0:
                start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                out.append((start, m.end()))
    return out


def para(template, text, cid=None):
    p = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", template, flags=re.S)
    cid = cid or re.search(r'<hp:run charPrIDRef="(\d+)"', p).group(1)
    head = p[: p.index("<hp:run")]
    return f'{head}<hp:run charPrIDRef="{cid}"><hp:t>{escape(text)}</hp:t></hp:run></hp:p>'


def set_cell(tbl, col, row, lines, cid=None):
    for m in re.finditer(r"<hp:tc\b.*?</hp:tc>", tbl, re.S):
        c = m.group(0)
        if f'<hp:cellAddr colAddr="{col}" rowAddr="{row}"/>' not in c:
            continue
        sub = re.search(r"(<hp:subList\b[^>]*>)(.*?)(</hp:subList>)", c, re.S)
        first = re.search(r"<hp:p\b.*?</hp:p>", sub.group(2), re.S).group(0)
        body = "".join(para(first, t, cid) for t in lines)
        new = c[: sub.start(2)] + body + c[sub.end(2):]
        return tbl[: m.start()] + new + tbl[m.end():]
    raise KeyError(f"cell {col},{row} not found")


def fill(xml, d):
    spans = tables(xml)
    t0, t1, t2 = [xml[a:b] for a, b in spans[:3]]
    t0 = set_cell(t0, 1, 0, [d["product"]])
    t0 = set_cell(t0, 3, 0, [d["supplier"]], PLAIN)
    t0 = set_cell(t0, 1, 1, [d["access"]], PLAIN)
    t0 = set_cell(t0, 1, 2, ["◦ " + f for f in d["features"]])
    for key, (status, evidence) in d["items"].items():
        row = ROWS[key]
        for name, col in COLS.items():
            t1 = set_cell(t1, col, row, ["■" if name == status else "□"])
        t1 = set_cell(t1, 5, row, [evidence], PLAIN)
    t2 = set_cell(t2, 1, 0, [d["date"]])
    t2 = set_cell(t2, 1, 1, [d["contact"]])
    parts, last = [], 0
    for (a, b), t in zip(spans[:3], (t0, t1, t2)):
        parts += [xml[last:a], t]
        last = b
    xml = "".join(parts) + xml[last:]
    note = "URL 또는 접속방법 기재,, 개인정보처리방침 및 추가 증빙은 별도 파일로 업로드"
    xml = xml.replace(note, escape(d["privacy_url"]) + " (개인정보처리방침은 별도 파일로 업로드)")
    return xml


def main():
    template, data_path, out = sys.argv[1:4]
    d = json.load(open(data_path, encoding="utf-8"))
    missing = [k for k in ROWS if k not in d["items"]]
    if missing:
        sys.exit(f"items missing: {missing}")
    zin = zipfile.ZipFile(template)
    with zipfile.ZipFile(out, "w") as zout:
        zout.writestr(zipfile.ZipInfo("mimetype"), zin.read("mimetype"), compress_type=zipfile.ZIP_STORED)
        for info in zin.infolist():
            if info.filename == "mimetype":
                continue
            data = zin.read(info.filename)
            if info.filename == "Contents/section0.xml":
                data = fill(data.decode("utf-8"), d).encode("utf-8")
            zout.writestr(info.filename, data, compress_type=zipfile.ZIP_DEFLATED)
    print(out)


if __name__ == "__main__":
    main()
