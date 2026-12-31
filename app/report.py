import io

from docx import Document


def label(k):
    return k.replace("_", " ").capitalize()


def lines(v, depth=0):
    """Flatten the extraction into (depth, text) rows for the Word report."""
    items = v.items() if isinstance(v, dict) else enumerate(v, 1)
    for k, x in items:
        name = label(k) if isinstance(k, str) else f"#{k}"
        if isinstance(x, (dict, list)) and x:
            yield depth, name
            yield from lines(x, depth + 1)
        else:
            yield depth, f"{name}: {'—' if x in (None, '', [], {}) else x}"


def to_docx(data):
    doc = Document()
    doc.add_heading("Sherlock extraction report", 0)
    doc.add_paragraph("Machine-extracted. Check every fact against the original document.")
    for key, value in data.items():
        doc.add_heading(label(key), 1)
        if isinstance(value, (dict, list)) and value:
            for depth, text in lines(value):
                doc.add_paragraph(text).paragraph_format.left_indent = depth * 228600
        else:
            doc.add_paragraph("—")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
