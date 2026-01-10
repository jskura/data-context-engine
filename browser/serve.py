#!/usr/bin/env python3
"""
Knowledge Graph Browser Server

Serves the browser UI and starts the FastAPI backend together.
Run with: python browser/serve.py
"""

import asyncio
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from threading import Thread
import signal


class CORSHandler(SimpleHTTPRequestHandler):
    """HTTP handler with CORS support for development."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(Path(__file__).parent), **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()


def start_browser_server(port=3000):
    """Start the static file server for the browser."""
    server = HTTPServer(('localhost', port), CORSHandler)
    print(f"  Browser server running at http://localhost:{port}")
    server.serve_forever()


def start_api_server():
    """Start the FastAPI backend."""
    api_dir = Path(__file__).parent.parent / "knowledge_extraction" / "api"

    # Find python executable
    if sys.platform == "win32":
        python = Path(__file__).parent.parent / "venv" / "Scripts" / "python.exe"
    else:
        python = Path(__file__).parent.parent / "venv" / "bin" / "python"

    if not python.exists():
        python = sys.executable

    cmd = [
        str(python), "-m", "uvicorn",
        "knowledge_extraction.api.main:app",
        "--host", "0.0.0.0",
        "--port", "8000",
        "--reload"
    ]

    return subprocess.Popen(
        cmd,
        cwd=str(Path(__file__).parent.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT
    )


def main():
    print("""
╔═══════════════════════════════════════════════════════════════╗
║                                                               ║
║   🚀 Knowledge Graph Explorer                                 ║
║                                                               ║
║   Starting services...                                        ║
║                                                               ║
╚═══════════════════════════════════════════════════════════════╝
    """)

    # Start API server
    print("📡 Starting API server on port 8000...")
    api_process = start_api_server()

    # Give the API a moment to start
    time.sleep(2)

    # Start browser server
    print("🌐 Starting browser server on port 3000...")
    browser_thread = Thread(target=start_browser_server, args=(3000,), daemon=True)
    browser_thread.start()

    print("""
╔═══════════════════════════════════════════════════════════════╗
║                                                               ║
║   ✅ All services running!                                    ║
║                                                               ║
║   🌐 Browser:  http://localhost:3000                          ║
║   📡 API:      http://localhost:8000                          ║
║   📚 API Docs: http://localhost:8000/docs                     ║
║                                                               ║
║   Press Ctrl+C to stop all services                           ║
║                                                               ║
╚═══════════════════════════════════════════════════════════════╝
    """)

    # Open browser automatically
    time.sleep(1)
    webbrowser.open('http://localhost:3000')

    # Wait for API output
    try:
        while True:
            output = api_process.stdout.readline()
            if output:
                print(f"  API: {output.decode().strip()}")
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down...")
        api_process.terminate()
        api_process.wait()
        print("👋 Goodbye!")


if __name__ == "__main__":
    main()
