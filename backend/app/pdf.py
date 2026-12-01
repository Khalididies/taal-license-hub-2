"""A tiny PDF writer for invoices and the audit report (text only, no extra packages).

Standard PDF fonts cover Latin-1 only, so Hebrew and Arabic characters print as '?'.
"""


def _esc(text: str) -> str:
    safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(title: str, lines: list[str]) -> bytes:
    per_page = 48
    chunks = [lines[i:i + per_page] for i in range(0, max(len(lines), 1), per_page)] or [[]]
    objects: list[bytes] = []

    def add(body: str) -> int:
        objects.append(body.encode("latin-1"))
        return len(objects)

    add("<< /Type /Catalog /Pages 2 0 R >>")  # 1
    add("")  # 2, filled in below
    font_id = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")  # 3
    bold_id = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")  # 4

    page_ids = []
    for index, chunk in enumerate(chunks):
        ops = ["BT", "/F2 14 Tf", "50 790 Td", f"({_esc(title)}) Tj", "/F1 10 Tf", "0 -26 Td", "14 TL"]
        for line in chunk:
            ops.append(f"({_esc(line)}) Tj T*")
        ops.append("ET")
        ops.append(f"BT /F1 8 Tf 50 30 Td (Page {index + 1} of {len(chunks)}) Tj ET")
        stream = "\n".join(ops)
        content_id = add(f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream")
        page_ids.append(add(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 {font_id} 0 R /F2 {bold_id} 0 R >> >> /Contents {content_id} 0 R >>"
        ))

    kids = " ".join(f"{p} 0 R" for p in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
