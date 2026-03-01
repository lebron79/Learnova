import asyncio
from app.database import AsyncSessionLocal
from sqlalchemy import select
from app.models.study import Flashcard
from app.models.document import Document

async def main():
    async with AsyncSessionLocal() as db:
        # Get the newest document
        docs = (await db.execute(select(Document).order_by(Document.created_at.desc()).limit(2))).scalars().all()
        for d in docs:
            print(f"DOC: {d.original_filename} id={d.id} created={d.created_at}")
        
        if not docs:
            print("No documents")
            return
        
        doc = docs[0]
        print(f"\n=== Latest doc: {doc.original_filename} ===\n")
        
        cards = (await db.execute(
            select(Flashcard)
            .where(Flashcard.document_id == doc.id)
            .order_by(Flashcard.created_at.desc())
            .limit(8)
        )).scalars().all()
        
        print(f"Total cards fetched: {len(cards)}\n")
        for i, c in enumerate(cards):
            print(f"Card {i+1}:")
            print(f"  FRONT: {c.front[:120]}")
            print(f"  BACK:  {repr(c.back[:250])}")
            if c.figure_data:
                mc = c.figure_data.get("math_content", [])
                fd = c.figure_data.get("figure_description", "")
                fids = c.figure_data.get("figure_ids", [])
                print(f"  MATH_CONTENT: {mc}")
                if fd:
                    print(f"  FIG_DESC: {fd}")
                if fids:
                    print(f"  FIG_IDS: {fids}")
            print()

asyncio.run(main())
