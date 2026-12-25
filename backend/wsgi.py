"""
Production deployment script for GeoTracker backend.
Uses Waitress WSGI server (pure Python, no C extensions needed on Windows).

Install:
    pip install waitress

Run:
    python wsgi.py
"""

from waitress import serve
from server import app
import os
import sys

PORT = int(os.environ.get('PORT', '5000'))
HOST = os.environ.get('HOST', '0.0.0.0')

if __name__ == '__main__':
    debug = os.environ.get('FLASK_DEBUG', '0') == '1'
    if debug:
        print("WARNING: Debug mode is enabled — not recommended for production!")
        sys.exit(1)
    
    print(f"Starting GeoTracker in production mode on {HOST}:{PORT}")
    serve(app, host=HOST, port=PORT, threads=16, connection_limit=100, request_queue_size=50)
