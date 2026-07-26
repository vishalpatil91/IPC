import os
import sys
import shutil

def setup_env():
    """Ensure .env exists by copying from .env.example if missing."""
    if not os.path.exists(".env"):
        if os.path.exists(".env.example"):
            print("No .env found. Copying from .env.example...")
            shutil.copy(".env.example", ".env")
        else:
            with open(".env", "w") as f:
                f.write("OPENAI_API_KEY=\nOPENAI_MODEL=gpt-4o\nRECURRING_THRESHOLD=3\n")
            print("Created empty .env file.")

def main():
    setup_env()
    
    try:
        import uvicorn
    except ImportError:
        print("Error: 'uvicorn' is not installed. Please run:")
        print("  pip install -r requirements.txt")
        sys.exit(1)
        
    print("Starting FastAPI Incident Management Server...")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)

if __name__ == "__main__":
    main()
