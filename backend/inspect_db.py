"""Quick script to inspect what's actually stored in the DB for flashcards."""
import asyncio
import json
from sqlalchemy import select, text
from app.database import AsyncSessionLocal
from app.models.study import Flashcard
from app.models.concept import Concept, ConceptChunk
from app.models.chunk import Chunk
from app.models.document import Document

async def main():
    async with AsyncSessionLocal() as db:
        # Get ALL documents
        docs = (await db.execute(select(Document))).scalars().all()
        if not docs:
            print("No documents found")
            return
        
        for doc in docs:
            print(f"\n=== Document: {doc.original_filename} (id={doc.id}, status={doc.status}) ===")
        
        # Use the last document (most recently uploaded, likely the clustering one)
        doc = docs[-1]
        print(f"\n*** Inspecting: {doc.original_filename} ***\n")

        # Check a few chunks for LaTeX content
        chunks = (await db.execute(
            select(Chunk).where(Chunk.document_id == doc.id).limit(5)
        )).scalars().all()
        print(f"--- {len(chunks)} sample chunks ---")
        for c in chunks:
            text_preview = (c.content or "")[:300]
            has_backslash = '\\' in text_preview
            has_frac = 'frac' in text_preview.lower()
            print(f"  Chunk {c.id} (p{c.page_start}-{c.page_end}): "
                  f"len={len(c.content or '')}, has_backslash={has_backslash}, has_frac={has_frac}")
            if has_frac or has_backslash:
                print(f"    TEXT: {text_preview[:200]}")
            print()

        # Check concepts
        concepts = (await db.execute(
            select(Concept).where(Concept.document_id == doc.id).limit(10)
        )).scalars().all()
        print(f"\n--- {len(concepts)} sample concepts ---")
        for c in concepts:
            print(f"  {c.name}: {(c.description or '')[:150]}")

        # Check concept-chunk evidence
        if concepts:
            cids = [c.id for c in concepts]
            links = (await db.execute(
                select(ConceptChunk).where(ConceptChunk.concept_id.in_(cids)).limit(10)
            )).scalars().all()
            print(f"\n--- {len(links)} sample concept-chunk links ---")
            for lk in links:
                ev = (lk.evidence or "")[:200]
                print(f"  concept_id={str(lk.concept_id)[:8]}...: {ev}")

        # Check flashcards
        cards = (await db.execute(
            select(Flashcard).where(Flashcard.document_id == doc.id).limit(10)
        )).scalars().all()
        print(f"\n--- {len(cards)} sample flashcards ---")
        for fc in cards:
            print(f"\n  FRONT: {fc.front[:150]}")
            back_preview = fc.back[:200]
            # Check for corruption
            has_formfeed = '\f' in back_preview or '\x0c' in back_preview
            has_backspace = '\b' in back_preview or '\x08' in back_preview
            has_tab = '\t' in back_preview or '\x09' in back_preview
            corrupted = has_formfeed or has_backspace or has_tab
            print(f"  BACK: {repr(back_preview)}")
            print(f"  CORRUPTED: {corrupted} (ff={has_formfeed}, bs={has_backspace}, tab={has_tab})")
            if fc.figure_data:
                fd = fc.figure_data
                mc = fd.get('math_content', [])
                print(f"  MATH_CONTENT: {mc}")
                if mc:
                    for m in mc:
                        print(f"    repr: {repr(m)}")

asyncio.run(main())
