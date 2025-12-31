import streamlit as st
import requests
import websockets
import json
import threading
import queue
import time
from streamlit_webrtc import WebRtcMode, webrtc_streamer
import av
import numpy as np
from io import BytesIO
import base64
import asyncio

# Configuration
st.set_page_config(
    page_title="VocalEdge",
    page_icon="🎤",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS to match the original design
st.markdown("""
<style>
    .stApp {
        background-color: #0b1020;
        color: #eef3ff;
    }
    .main-header {
        background: linear-gradient(180deg, #0b1020 0%, rgba(11,16,32,0.6) 100%);
        padding: 16px 20px;
        border-bottom: 1px solid #1d2547;
        margin: -2rem -2rem 2rem -2rem;
        backdrop-filter: blur(6px);
    }
    .card {
        background-color: #121833;
        border: 1px solid #1d2547;
        border-radius: 12px;
        padding: 16px;
        margin-bottom: 16px;
        box-shadow: 0 6px 20px rgba(0,0,0,0.25);
    }
    .status-indicator {
        padding: 4px 8px;
        border-radius: 4px;
        font-weight: bold;
    }
    .status-idle { background-color: #6b7280; }
    .status-connecting { background-color: #f59e0b; }
    .status-connected { background-color: #10b981; }
    .status-recording { background-color: #ef4444; }
</style>
""", unsafe_allow_html=True)

# Header
st.markdown("""
<div class="main-header">
    <h1 style="margin: 0; font-size: 18px; letter-spacing: 0.4px;">🎤 VocalEdge</h1>
</div>
""", unsafe_allow_html=True)

# Initialize session state
if 'session_id' not in st.session_state:
    st.session_state.session_id = None
if 'ws_connected' not in st.session_state:
    st.session_state.ws_connected = False
if 'transcript' not in st.session_state:
    st.session_state.transcript = ""
if 'ai_text' not in st.session_state:
    st.session_state.ai_text = ""
if 'status' not in st.session_state:
    st.session_state.status = "idle"
if 'audio_queue' not in st.session_state:
    st.session_state.audio_queue = queue.Queue()

# Sidebar for configuration
with st.sidebar:
    st.markdown('<div class="card"><h2>Configuration</h2>', unsafe_allow_html=True)
    
    track = st.selectbox(
        "Track",
        ["INTERVIEW", "PITCH"],
        index=0
    )
    
    persona = st.text_area(
        "Persona context",
        placeholder="Who should the AI be?",
        height=100
    )
    
    if st.button("Create Session", type="primary"):
        try:
            response = requests.post(
                "http://localhost:8000/api/sessions/",
                json={"track_type": track, "context_metadata": {"persona": persona}}
            )
            if response.status_code in [200, 201]:
                data = response.json()
                st.session_state.session_id = data['id']
                st.success(f"Session created: {data['id']}")
            else:
                st.error(f"Failed to create session: {response.text}")
        except requests.exceptions.RequestException as e:
            st.error(f"Connection error: {e}")
    
    st.markdown('</div>', unsafe_allow_html=True)
    
    if st.session_state.session_id:
        st.markdown(f'<div class="card"><p><strong>Session ID:</strong> <code>{st.session_state.session_id}</code></p></div>', unsafe_allow_html=True)

# WebSocket connection handling
class WebSocketManager:
    def __init__(self):
        self.connected = False
        self.status = "idle"
        self.transcript_updates = queue.Queue()
        self.ai_text_updates = queue.Queue()
        self.audio_updates = queue.Queue()
        self.status_updates = queue.Queue()
    
    def update_state(self):
        # Process all pending updates from WebSocket thread
        try:
            while True:
                update_type, data = self.transcript_updates.get_nowait()
                st.session_state.transcript += data
        except queue.Empty:
            pass
        
        try:
            while True:
                update_type, data = self.ai_text_updates.get_nowait()
                st.session_state.ai_text += data
        except queue.Empty:
            pass
        
        try:
            while True:
                update_type, data = self.audio_updates.get_nowait()
                st.session_state.audio_queue.put(data)
        except queue.Empty:
            pass
        
        try:
            while True:
                update_type, data = self.status_updates.get_nowait()
                if update_type == "error":
                    st.error(data)
                else:
                    st.session_state.status = data
                    if data == "connected":
                        st.session_state.ws_connected = True
                    elif data == "idle":
                        st.session_state.ws_connected = False
        except queue.Empty:
            pass

ws_manager = WebSocketManager()

async def websocket_handler(session_id: str):
    if not session_id:
        return
        
    ws_url = f"ws://localhost:8000/ws/live?session_id={session_id}"
    
    try:
        async with websockets.connect(ws_url) as websocket:
            ws_manager.status_updates.put(("status", "connected"))
            
            async for message in websocket:
                try:
                    data = json.loads(message)
                    msg_type = data.get('type')
                    
                    if msg_type == 'transcript':
                        ws_manager.transcript_updates.put(("transcript", data.get('text', '') + '\n'))
                    elif msg_type == 'ai_text':
                        ws_manager.ai_text_updates.put(("ai_text", data.get('text', '') + '\n'))
                    elif msg_type == 'ai_audio':
                        # Handle audio data
                        audio_data = base64.b64decode(data.get('audio', ''))
                        ws_manager.audio_updates.put(("audio", audio_data))
                    elif msg_type == 'status':
                        ws_manager.status_updates.put(("status", data.get('status', 'idle')))
                except Exception as e:
                    ws_manager.status_updates.put(("error", f"WebSocket message error: {e}"))
                    
    except Exception as e:
        ws_manager.status_updates.put(("error", f"WebSocket connection error: {e}"))
        ws_manager.status_updates.put(("status", "idle"))

def start_websocket(session_id: str):
    if not session_id or st.session_state.ws_connected:
        return
    
    # Run WebSocket in an event loop in a separate thread
    def run_websocket():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(websocket_handler(session_id))
        loop.close()
    
    ws_thread = threading.Thread(target=run_websocket, daemon=True)
    ws_thread.start()

# Main content area
col1, col2 = st.columns([2, 1])

with col1:
    # Controls
    st.markdown('<div class="card"><h2>Controls</h2>', unsafe_allow_html=True)
    
    control_col1, control_col2, control_col3 = st.columns(3)
    
    with control_col1:
        if st.button("Connect", disabled=st.session_state.ws_connected or not st.session_state.session_id):
            start_websocket(st.session_state.session_id)
            time.sleep(1)  # Give connection time to establish
    
    with control_col2:
        if st.button("Disconnect", disabled=not st.session_state.ws_connected):
            st.session_state.ws_connected = False
            st.session_state.status = "idle"
    
    with control_col3:
        if st.button("Barge-in", disabled=not st.session_state.ws_connected):
            # Send barge-in message
            if st.session_state.ws_connected:
                try:
                    requests.post(
                        f"http://localhost:8000/api/sessions/{st.session_state.session_id}/barge/"
                    )
                except requests.exceptions.RequestException as e:
                    st.error(f"Barge-in error: {e}")
    
    # Status display
    status_class = f"status-{st.session_state.status}"
    st.markdown(
        f'<p>Status: <span class="status-indicator {status_class}">{st.session_state.status.upper()}</span></p>',
        unsafe_allow_html=True
    )
    
    st.markdown('</div>', unsafe_allow_html=True)
    
    # Audio recording with WebRTC
    st.markdown('<div class="card"><h2>Audio Input</h2>', unsafe_allow_html=True)
    
    webrtc_ctx = webrtc_streamer(
        key="audio",
        mode=WebRtcMode.SENDONLY,
        media_stream_constraints={"audio": True, "video": False}
    )
    
    if webrtc_ctx.state.playing:
        st.success("🎤 Microphone is active")
    else:
        st.info("🎤 Microphone is inactive")
        if st.button("Start Microphone") and st.session_state.ws_connected:
            st.rerun()
    
    st.markdown('</div>', unsafe_allow_html=True)

with col2:
    # AI Audio Player
    st.markdown('<div class="card"><h3>AI Audio</h3>', unsafe_allow_html=True)
    
    # Check for audio in queue and play it
    if not st.session_state.audio_queue.empty():
        try:
            audio_data = st.session_state.audio_queue.get_nowait()
            st.audio(audio_data, format='audio/wav')
        except queue.Empty:
            pass
    else:
        st.info("Waiting for AI audio...")
    
    st.markdown('</div>', unsafe_allow_html=True)

# Bottom section for transcript and AI text
st.markdown('<div class="grid" style="display: grid; grid-template-columns: 1fr 1fr; gap: 16px;">', unsafe_allow_html=True)

col_transcript, col_ai = st.columns(2)

with col_transcript:
    st.markdown('<div class="card"><h3>Transcript</h3>', unsafe_allow_html=True)
    transcript_area = st.text_area(
        "Transcript",
        value=st.session_state.transcript,
        height=200,
        key="transcript_display",
        label_visibility="collapsed"
    )
    st.markdown('</div>', unsafe_allow_html=True)

with col_ai:
    st.markdown('<div class="card"><h3>AI Text</h3>', unsafe_allow_html=True)
    ai_text_area = st.text_area(
        "AI Text",
        value=st.session_state.ai_text,
        height=200,
        key="ai_text_display",
        label_visibility="collapsed"
    )
    st.markdown('</div>', unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)

# Auto-refresh for real-time updates
if st.session_state.ws_connected:
    # Process WebSocket updates
    ws_manager.update_state()
    time.sleep(0.5)
    st.rerun()
