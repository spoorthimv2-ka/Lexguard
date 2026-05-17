import asyncio
import sys
sys.path.insert(0, r'c:\Users\Spoorthi\OneDrive\Desktop\Lexgaurd')

from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import get_settings

async def check_and_fix():
    s = get_settings()
    engine = create_async_engine(s.async_database_url, echo=False)
    async with engine.begin() as conn:
        # Check user_role enum
        q1 = "SELECT enumlabel FROM pg_enum e JOIN pg_type t ON e.enumtypid=t.oid WHERE t.typname='user_role' ORDER BY e.enumsortorder"
        r = await conn.execute(text(q1))
        rows = r.fetchall()
        print('user_role enum values:', [row[0] for row in rows])

        # Check document_status enum
        q2 = "SELECT enumlabel FROM pg_enum e JOIN pg_type t ON e.enumtypid=t.oid WHERE t.typname='document_status' ORDER BY e.enumsortorder"
        r2 = await conn.execute(text(q2))
        rows2 = r2.fetchall()
        print('document_status enum values:', [row[0] for row in rows2])

        # Check risk_level enum
        q3 = "SELECT enumlabel FROM pg_enum e JOIN pg_type t ON e.enumtypid=t.oid WHERE t.typname='risk_level' ORDER BY e.enumsortorder"
        r3 = await conn.execute(text(q3))
        rows3 = r3.fetchall()
        print('risk_level enum values:', [row[0] for row in rows3])

    await engine.dispose()

asyncio.run(check_and_fix())
