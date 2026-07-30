import asyncio
import asyncpg
import os
import sys

async def wait_for_db():
    url = os.getenv("DATABASE_URL")
    
    for i in range(30):
        try:
            conn = await asyncpg.connect(url)
            await conn.close()
            print("Database is ready!")
            return
        except Exception:
            print(f"Waiting for database... {i+1}/30")
            await asyncio.sleep(1)
    
    print("Database not ready after 30 seconds")
    sys.exit(1)

if __name__ == "__main__":
    asyncio.run(wait_for_db())