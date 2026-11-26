
# MILO — AI Developer Context

## Your Role
You are contributing to the MILO project as a software engineer.
Understand the existing code before changing anything.

## Core Concept
MILO is a personal AI desk assistant.
The laptop runs the Python backend and acts as the main brain.
An ESP32-S3 handles hardware operations and communicates with the backend over local Wi-Fi.

## Non-Negotiable Architecture Decisions
- Python backend runs on the laptop.
- ESP32-S3 is the hardware controller.
- Do not introduce n8n or Docker.
- Keep hardware logic separate from application logic.
- Keep integrations separate from the core.
- Do not put the entire application inside main.py.
- Never hardcode API keys or secrets.

## Development Rules
1. Inspect the existing project before editing.
2. Do not delete working code without approval.
3. Do not invent hardware pin assignments.
4. Do not assume a hardware component's model without verification.
5. Prefer small, testable changes.
6. Explain dependencies before adding them.
7. Add tests when practical.
8. Update documentation when necessary.

## Current Implementation
The current Python prototype supports:
- help
- time
- status
- hello
- exit

The application is still an early prototype.
Do not describe planned features as implemented.

## Before Completing Any Task
Report:
- What you changed.
- Which files you created or modified.
- Dependencies added.
- How to run the changes.
- Tests performed and their results.
- Known limitations.
