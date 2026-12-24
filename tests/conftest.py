import pytest


def minimal_pdf(lines_by_page: list[list[str]]) -> bytes:
    """Tiny valid PDF with Helvetica text, one list of lines per page."""
    objs: list[bytes] = []
    n_pages = len(lines_by_page)
    kids = " ".join(f"{3 + i * 2} 0 R" for i in range(n_pages))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    font_id = 3 + n_pages * 2
    for i, lines in enumerate(lines_by_page):
        content_id = 4 + i * 2
        objs.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
            ).encode()
        )
        ops = "BT /F1 12 Tf 14 TL 50 740 Td " + " T* ".join(f"({t}) Tj" for t in lines) + " ET"
        objs.append(f"<< /Length {len(ops)} >>\nstream\n{ops}\nendstream".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


@pytest.fixture
def tree(tmp_path):
    """A folder with one file of each supported type, all containing 'needle'."""
    import docx
    import openpyxl
    from pptx import Presentation

    (tmp_path / "notes.txt").write_text("first line\nthe Needle is here.\nlast\n")
    (tmp_path / "data.csv").write_text("a,b,c\n1,needle,3\n")
    (tmp_path / "data.tsv").write_text("x\ty\n1\tNEEDLE\n")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet One"
    ws["A1"] = "head"
    ws["A2"] = "other"
    ws["C2"] = "has needle inside"
    wb.save(tmp_path / "book.xlsx")

    d = docx.Document()
    d.add_paragraph("intro text")
    d.add_paragraph("a needle paragraph")
    t = d.add_table(rows=2, cols=2)
    t.cell(1, 1).text = "table needle"
    d.save(tmp_path / "doc.docx")

    (tmp_path / "doc.pdf").write_bytes(minimal_pdf([["nothing"], ["x", "pdf needle here"]]))

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "slide needle title"
    prs.save(tmp_path / "deck.pptx")

    (tmp_path / "mail.eml").write_text(
        "From: a@example.com\nTo: b@example.com\nSubject: needle subject\n"
        "Content-Type: text/plain\n\nhello\nbody needle\n"
    )
    return tmp_path
