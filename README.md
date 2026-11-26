# MILO — Personal AI Desk Assistant

> A modular, hardware-connected AI assistant designed to live on your desk.

**Project Status:** Early Development — V1  
**Version:** 1.0.0  
**Platform:** Windows / Python / ESP32-S3

---

## 1. Overview

MILO is a personal AI desk assistant designed to provide a natural, interactive experience through voice, audio, software integrations, and physical hardware.

Unlike a traditional chatbot, MILO is intended to interact with its environment, respond to the user's presence, understand voice commands, and perform useful actions on the user's computer.

The project is being developed as a modular system so that multiple developers can work on different components independently.

## 2. Project Vision

MILO aims to become a desk companion capable of:

- Holding natural voice conversations.
- Responding to a configurable wake word, such as "Hey MILO".
- Detecting when someone approaches the desk.
- Playing audio responses through its built-in speaker.
- Interacting with Spotify.
- Opening and controlling YouTube playback.
- Managing reminders and useful tasks.
- Communicating with physical sensors and hardware.
- Using AI services for language understanding and responses.

These are project goals. Not all features are implemented yet.

## 3. System Architecture

MILO follows a two-part architecture.

### A. Laptop — Main Brain

The laptop runs the Python backend and handles:

- Application logic.
- AI processing and conversation management.
- Voice recognition and speech generation.
- External service integrations.
- Reminders and task management.
- Communication with the ESP32.

### B. ESP32-S3 — Hardware Controller

The ESP32-S3 handles hardware-related operations, including:

- Sensor readings.
- Presence detection.
- Hardware input/output.
- Audio-related hardware communication where applicable.
- Sending sensor information to the Python backend.

The ESP32 communicates with the laptop over the local network.

### Architecture Overview

```text
                 USER
                  |
             Voice / Input
                  |
                  v
          PYTHON BACKEND
                  |
       +----------+----------+
       |          |          |
       v          v          v
      AI       AUDIO     INTEGRATIONS
       |          |          |
       |          |      Spotify / YouTube
       |          |      Reminders / APIs
       +----------+----------+
                  |
                  v
             HARDWARE
                  |
                  v
               ESP32-S3
                  |
          Sensors / Components
```

## 4. Technology Stack

| Component | Technology |
|---|---|
| Main Backend | Python |
| Hardware Controller | ESP32-S3 |
| Firmware | Arduino / ESP32 |
| AI | External AI APIs (provider to be selected/configured) |
| Audio | Python audio libraries (to be selected) |
| Communication | Local Wi-Fi |
| Version Control | Git / GitHub |

Technology choices may evolve as the project develops. Document significant changes in `docs/ARCHITECTURE.md`.

## 5. Repository Structure

```text
MILO/
│
├── backend/
│   ├── main.py
│   ├── core/
│   │   ├── app.py
│   │   ├── command_handler.py
│   │   └── config.py
│   │
│   ├── audio/
│   ├── integrations/
│   └── hardware/
│
├── firmware/
│   └── esp32/
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DEVELOPMENT.md
│   └── AI_CONTEXT.md
│
├── tests/
│
├── .env.example
├── .gitignore
├── requirements.txt
├── CONTRIBUTING.md
└── README.md
```

### Folder Responsibilities

- `backend/core/`: Application lifecycle, configuration, and command handling.
- `backend/audio/`: Microphone input, speech recognition, and audio output.
- `backend/integrations/`: AI providers and external services.
- `backend/hardware/`: Communication between Python and the ESP32.
- `firmware/esp32/`: ESP32 firmware.
- `docs/`: Technical documentation and project decisions.
- `tests/`: Automated tests.

Keep `backend/main.py` as a lightweight application entry point.

## 6. Development Setup

### Requirements

- Python 3.13 or a compatible supported version.
- Git.
- Visual Studio Code (recommended).
- Arduino IDE 2 for firmware development.
- An ESP32-S3 development board for hardware development.

### Clone the Repository

```bash
git clone YOUR_REPOSITORY_URL
cd MILO
```

### Create a Virtual Environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### Install Dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Configure Environment Variables

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Add your own API keys and local configuration to `.env`.

### Run MILO

```powershell
python backend/main.py
```

## 7. Environment Variables & Security

**Never commit secrets to GitHub.**

- `.env` contains private local configuration and must never be committed.
- `.env.example` contains variable names and safe placeholder values only.
- Each developer must provide their own API credentials.
- Never hardcode API keys, passwords, or access tokens in source code.
- Never share personal API credentials with other contributors.
- If a secret is exposed, revoke or rotate it immediately.

Use environment variables through the configuration module instead of accessing secrets throughout the application.

## 8. Collaboration Workflow

MILO is developed collaboratively using Git and GitHub.

### Branch Strategy

- `main`: Stable and reviewed code.
- `develop`: Shared integration branch.
- `feature/feature-name`: New features.
- `fix/issue-name`: Bug fixes.

### Development Rules

1. Never work directly on `main`.
2. Create a branch for each task.
3. Keep commits focused and descriptive.
4. Pull the latest changes before starting work.
5. Open a Pull Request before merging.
6. Test your changes before requesting review.
7. Do not commit `.env`, virtual environments, or generated files.

Example:

```bash
git checkout develop
git pull origin develop
git checkout -b feature/voice-input
```

After completing the task:

```bash
git add .
git commit -m "Add initial voice input module"
git push -u origin feature/voice-input
```

Then open a Pull Request on GitHub.

## 9. AI-Assisted Development Rules

AI coding assistants working on this repository must follow these rules:

1. Read `README.md` and `docs/AI_CONTEXT.md` before making changes.
2. Read the relevant module documentation before modifying a component.
3. Understand the existing architecture before proposing replacements.
4. Do not rewrite working modules without a clear technical reason.
5. Do not introduce dependencies without explaining their purpose.
6. Keep modules independent and maintain clear interfaces.
7. Never hardcode secrets or commit local configuration.
8. Do not assume hardware pin assignments. Verify them against the actual hardware documentation.
9. Do not claim a feature is implemented unless it has been tested.
10. Update documentation when architecture, setup instructions, or interfaces change.
11. Run relevant tests after modifications.
12. Explain changed files, implementation decisions, and remaining limitations.

AI-generated changes must follow the same review and testing process as human contributions.

## 10. Current Development Status

### Implemented

- Initial Python project setup.
- Virtual environment.
- Basic MILO application entry point.
- Interactive terminal command loop.
- Initial commands: `help`, `time`, `status`, `hello`, and `exit`.

### In Progress

- Modular backend architecture.
- Configuration management.
- Hardware communication design.
- Audio input/output.
- AI conversation engine.

### Planned

- Wake-word detection.
- Voice recognition.
- Natural speech responses.
- ESP32 sensor communication.
- Presence detection.
- Spotify integration.
- YouTube control.
- Reminder system.

## 11. Project Principles

- Modular architecture.
- Readable and maintainable code.
- Secure configuration.
- Clear documentation.
- Hardware/software separation.
- Collaborative development.
- Test before merging.

---

**MILO is a collaborative project.**  
The goal is not just to make an assistant that works, but to build a reliable and extensible system that can grow through teamwork.