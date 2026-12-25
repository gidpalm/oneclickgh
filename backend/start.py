#!/usr/bin/env python3
"""
Startup script for GeoTracker backend.
Installs dependencies and starts the Flask server.
"""
import subprocess
import sys
import os

def install_requirements():
    """Install Python dependencies."""
    req_path = os.path.join(os.path.dirname(__file__), 'requirements.txt')
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-r', req_path])

def check_env():
    """Check if .env file exists, create from example if not."""
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    if not os.path.exists(env_path):
        print("No .env file found. Creating from .env.example...")
        print("Please edit .env with your credentials before running.")
        example_path = os.path.join(os.path.dirname(__file__), '.env.example')
        if os.path.exists(example_path):
            import shutil
            shutil.copy(example_path, env_path)

def load_env():
    """Load environment variables from .env file."""
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ.setdefault(key.strip(), value.strip())

if __name__ == '__main__':
    install_requirements()
    check_env()
    load_env()

    # Initialize and start
    os.chdir(os.path.dirname(__file__))
    import server
    server.init_db()
    port = int(os.environ.get('PORT', 8080))
    print(f"Starting GeoTracker backend on port {port}")
    server.app.run(host='0.0.0.0', port=port, threaded=True)
