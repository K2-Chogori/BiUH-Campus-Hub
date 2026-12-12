"""Generate a single page with no metadata or identifying content."""
from pathlib import Path

def sheet():
    stream = b'BT /F1 20 Tf 72 740 Td (BiUH Campus Hub) Tj 0 -38 Td /F1 12 Tf (Web Print verification - one page - do not release) Tj ET'
    parts = [b'<</Type/Catalog/Pages 2 0 R>>', b'<</Type/Pages/Kids[3 0 R]/Count 1>>',
             b'<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Resources<</Font<</F1 4 0 R>>>>/Contents 5 0 R>>',
             b'<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>',
             b'<</Length %d>>\nstream\n'%len(stream)+stream+b'\nendstream']
    out = b'%PDF-1.4\n'
    offsets = []
    for i, part in enumerate(parts,1):
        offsets.append(len(out))
        out += b'%d 0 obj\n'%i + part + b'\nendobj\n'
    start = len(out)
    out += b'xref\n0 6\n0000000000 65535 f \n' + b''.join(b'%010d 00000 n \n'%n for n in offsets)
    return out + b'trailer\n<</Root 1 0 R/Size 6>>\nstartxref\n%d\n%%%%EOF\n'%start

if __name__=='__main__':
    Path('Hub-check.pdf').write_bytes(sheet())
