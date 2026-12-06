"""Engrave MusicXML to a multipage PDF without a system notation app."""
import io
import os
from pathlib import Path
import sys
import tempfile


def main():
    import verovio
    from svglib.svglib import svg2rlg
    from reportlab.graphics import renderPDF
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    source,target=map(Path,sys.argv[1:3]); engine=verovio.toolkit()
    if not engine.loadFile(str(source)): raise RuntimeError('The score renderer could not open the MusicXML.')
    pages=engine.getPageCount()
    if pages < 1: raise RuntimeError('The score renderer produced no pages.')
    with tempfile.NamedTemporaryFile(suffix='.pdf',dir=target.parent,delete=False) as handle: temporary=Path(handle.name)
    try:
        pdf=canvas.Canvas(str(temporary),pagesize=A4); visible=0
        for page in range(1,pages+1):
            print(f'UT_PROGRESS|{page-1}|{pages}|Engraving score',flush=True)
            svg=engine.renderToSVG(page); visible+=svg.count('class="note"')
            drawing=svg2rlg(io.BytesIO(svg.encode('utf-8')))
            if not drawing or not drawing.width or not drawing.height: raise RuntimeError(f'Could not render score page {page}.')
            scale=min(A4[0]/drawing.width,A4[1]/drawing.height)
            pdf.saveState(); pdf.translate((A4[0]-drawing.width*scale)/2,(A4[1]-drawing.height*scale)/2); pdf.scale(scale,scale)
            renderPDF.draw(drawing,pdf,0,0); pdf.restoreState(); pdf.showPage()
        if not visible: raise RuntimeError('The rendered score contains no visible notes; no PDF was saved.')
        pdf.save(); os.replace(temporary,target)
        print(f'UT_PROGRESS|{pages}|{pages}|Engraving score',flush=True)
    finally: temporary.unlink(missing_ok=True)


if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('ERROR: '+str(exc),flush=True)
        raise
