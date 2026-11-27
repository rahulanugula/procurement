import uvicorn
import os
from app.seed_data import seed_all

if __name__ == "__main__":
    # Ensure database is ready and seeded
    seed_all()
    
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"\n==================================================================")
    print(f" EduProcure AI - School Procurement Management Platform")
    print(f" Server starting at: http://{host}:{port}")
    print(f" API Documentation at: http://{host}:{port}/docs")
    print(f"==================================================================\n")
    uvicorn.run("app.main:app", host=host, port=port, reload=True)
