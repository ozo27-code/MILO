# 🤖 MILO — Personal AI Companion & Desktop Robot

**MILO** is an interactive, expressive desktop AI companion powered by **Google Gemini** and an **ESP32-S3** hardware body[cite: 17]. Unlike standard voice assistants, MILO combines real-time conversational AI, Windows desktop automation, screen vision, and a living physical face with dynamic emotions, lip-syncing, and autonomous idle behaviors[cite: 17].

---

## ✨ Key Features

* **🎙️ Real-Time Voice Conversation:** Natural, low-latency bilingual (English & Arabic) voice interaction using Google Gemini (`gemini-2.5-flash`), Speech-to-Text (`SpeechRecognition`), and neural Text-to-Speech (`edge-tts`) with automatic audio ducking[cite: 17].
* **🎭 Expressive OLED Face & Lip-Sync:** Real-time mouth animation synced to voice output amplitude, paired with 14 dynamic facial emotions (`happy`, `excited`, `sarcastic`, `sad`, `surprised`, `love`, `angry`, `confused`, `cool`, `shy`, `laughing`, `sleepy`, `wink`, `neutral`)[cite: 17].
* **🕹️ Autonomous Idle Personality:** When left idle, MILO behaves like a living companion—sipping coffee, whistling, daydreaming, scrolling a mini phone, playing Pong, solving a Rubik's cube, reacting to Spotify/YouTube playback, and eventually dozing off into a deep sleep after 90 minutes of inactivity[cite: 17].
* **🖥️ Windows PC Automation & Tools:**
  * Launch/close applications, control system volume, lock/sleep/restart PC, and capture screenshots[cite: 17].
  * **Screen Vision:** Ask MILO *"What's on my screen?"* to analyze your active window using Gemini Vision[cite: 17].
  * **Google Workspace Integration:** Read/send Gmail messages and view/create Google Calendar events[cite: 17].
  * **Media & Web:** Play songs on Spotify, search/play YouTube videos, browse the web, check weather, and maintain persistent personal memory across sessions (`memory.json`)[cite: 17].
* **💻 PC-Only Mode (No Hardware Required):** Includes a built-in hardware simulator (`fake_device.py`) and local PC microphone/speaker fallback so anyone can run and test MILO without physical parts[cite: 17].

---

## 🏗️ System Architecture

```text
┌─────────────────────────────┐         WebSocket (Port 8765)         ┌──────────────────────────────┐
│      MILO Python Brain      │ ◄────────── 16kHz PCM Audio ──────────│       ESP32-S3 Hardware      │
│                             │                                       │                              │
│ • Gemini 2.5 Flash + Tools  │ ─────────── 16kHz PCM Audio ────────► │ • INMP441 I2S Microphone     │
│ • Edge-TTS / SpeechRec      │ ── JSON (state, emotion, activity) ─► │ • MAX98357A I2S Amp + Spk    │
│ • Screen Vision & Memory    │ ◄─────── JSON (hello, heartbeat) ─────│ • SSD1306 0.96" OLED Face    │
└─────────────────────────────┘                                       └──────────────────────────────┘

```

---

## 🛒 Hardware Bill of Materials (BOM)

To build the physical MILO unit, you will need the following components:

| Component | Recommended Model / Specs | Purpose |
| --- | --- | --- |
| **Microcontroller** | **ESP32-S3-N16R8** (16MB Flash, 8MB Octal PSRAM) | Main controller; PSRAM is used for the 512KB audio ring buffer.

 |
| **Display** | **0.96" I2C OLED Display** (`SSD1306`, 128×64, Addr `0x3C`) | Renders MILO's animated eyes, mouth, and idle props.

 |
| **Microphone** | **INMP441** Omnidirectional I2S MEMS Microphone | Captures 16kHz mono voice input.

 |
| **Audio Amplifier** | **MAX98357A** I2S Class-D Mono Amplifier | Drives the speaker with 16kHz PCM audio.

 |
| **Speaker** | **3W 4Ω Mini Speaker** | Outputs MILO's voice and wake chimes.

 |
| **Power & Wiring** | USB-C Data Cable + Breadboard / Jumper Wires | Power supply and connections.

 |

---

## 🔌 Hardware Pinout Wiring (ESP32-S3)

Wire the peripherals to the **ESP32-S3** using the exact GPIO mapping below:

### 1. OLED Display (`SSD1306` — I2C)

| OLED Pin | ESP32-S3 GPIO |
| --- | --- |
| `VCC` / `VDD` | `3.3V` |
| `GND` | `GND` |
| `SDA` | `GPIO 8` |
| `SCL` | `GPIO 9` |

### 2. Microphone (`INMP441` — I2S RX)

| INMP441 Pin | ESP32-S3 GPIO |
| --- | --- |
| `VDD` | `3.3V` |
| `GND` | `GND` |
| `L/R` | `GND` *(Selects Left Channel)* |
| `SCK` (BCLK) | `GPIO 4` |
| `WS` (LRC) | `GPIO 5` |
| `SD` (DOUT) | `GPIO 6` |

### 3. Amplifier (`MAX98357A` — I2S TX)

| MAX98357A Pin | ESP32-S3 GPIO |
| --- | --- |
| `VIN` | `5V` (or `3.3V`) |
| `GND` | `GND` |
| `BCLK` | `GPIO 15` |
| `LRC` | `GPIO 16` |
| `DIN` | `GPIO 17` |

> **⚠️ Firmware Notice:** The full custom ESP32-S3 firmware (`sketch_nov29a.ino` with advanced OLED animations & PSRAM audio buffering) is **private / not published** in this repository. A basic skeleton (`firmware/esp32/milo_firmware/`) and a full **Python Hardware Simulator** (`backend/hardware/fake_device.py`) are provided so you can test the WebSocket protocol and run MILO immediately.
> 
> 

---

## 🚀 Installation & Setup Guide

### Prerequisites

* **OS:** Windows 10 / 11 *(required for Windows automation, Spotify/YouTube media detection, and app launching)*.


* **Python:** Python **3.10** or **3.11**.


* **API Key:** A free or paid **Google Gemini API Key** from [Google AI Studio](https://aistudio.google.com/).



### Step 1: Clone the Repository

```bash
git clone [https://github.com/ozo27-code/MILO.git](https://github.com/ozo27-code/MILO.git)
cd MILO

```

### Step 2: Create a Virtual Environment & Install Dependencies

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

```

*(Note: If you plan to use PC microphone fallback without the ESP32, ensure `PyAudio` is installed: `pip install pyaudio`)*.

### Step 3: Configure Environment Variables

Copy `.env.example` to `.env` and fill in your credentials:

```bash
copy .env.example .env

```

Open `.env` and configure the following keys:

```env
# Required: Google Gemini API Key
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

# Optional: Your Name & Voice Settings
USER_NAME=YourName
MILO_TTS_BACKEND=edge
MILO_TTS_VOICE=en-US-GuyNeural

# Optional: Spotify API (for advanced playback control)
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
SPOTIFY_REDIRECT_URI=[http://127.0.0.1:8888/callback](http://127.0.0.1:8888/callback)

# Hardware WebSocket Server Settings
MILO_HARDWARE_ENABLED=true
MILO_HARDWARE_HOST=0.0.0.0
MILO_HARDWARE_PORT=8765

```

### Step 4: (Optional) Google Gmail & Calendar Setup

To let MILO read/send emails and manage your calendar:

1. Go to the [Google Cloud Console](https://console.cloud.google.com/), create a project, and enable the **Gmail API** and **Google Calendar API**.


2. Create **OAuth 2.0 Client ID** credentials (Desktop App) and download the JSON file.


3. Save it as `credentials.json` inside the project root directory.


4. On first run, a browser window will open to authorize your account and generate `token.json`.



---

## ▶️ Running MILO

### Option A: Running with ESP32-S3 Hardware

1. Ensure your PC and ESP32-S3 are on the **same Wi-Fi network / Hotspot**.


2. Start the MILO backend server:
```bash
python -m backend.main

```


3. Power on your ESP32-S3. Once connected, you will see `[WS] Connected to MILO Backend!` in the console and MILO's eyes will wake up.



### Option B: Running Without Hardware (Simulator / PC Mode)

If you don't have the ESP32-S3 hardware yet, you can still run MILO using your PC's microphone and speakers:

1. Set `MILO_HARDWARE_ENABLED=false` in `.env` and run `python -m backend.main` to use your PC mic & speakers directly.


2. **Or** test the WebSocket hardware protocol using the virtual device simulator in a second terminal:
```bash
python -m backend.hardware.fake_device

```



---

## 💬 Example Voice Commands

* *"Hey Milo, how's it going?"*
* *"What's on my screen right now?"* *(Triggers Screen Vision)*


* *"Play Blinding Lights on Spotify"*


* *"Search YouTube for ESP32 robotics projects"*


* *"Open Chrome / Close Notepad"*


* *"Check my unread emails"*


* *"What's on my calendar today?"*


* *"Remember that my Wi-Fi password is..."* *(Saves to `memory.json`)*


* *"Set volume to 50%"* or *"Take a screenshot"*



---

## 📂 Project Structure

```text
MILO/
├── backend/
│   ├── audio/           # Speech recognition, Edge-TTS, audio ducking & playback
│   ├── core/            # Main app loop, config, memory, media monitor & command router
│   ├── hardware/        # WebSocket server, binary/JSON protocol & fake_device simulator
│   ├── integrations/    # Gemini AI client, tools, screen vision, Spotify & Google OAuth
│   └── main.py          # Application entry point
├── docs/                # Hardware wiring notes & WebSocket protocol specification
├── firmware/            # ESP32-S3 starter firmware template
├── tests/               # Unit tests (pytest)
├── .env.example         # Environment configuration template
└── requirements.txt     # Python dependencies

```

---

## 🧪 Running Tests

To verify that all backend modules, protocol handlers, and tools are working properly:

```bash
pytest
