# MILO V1 — Hardware Inventory & Technical Reference

**Project:** MILO — Personal AI Desk Assistant  
**Hardware Revision:** V1  
**Status:** Early Development  
**Last Updated:** November 2026

---

## 1. Project Hardware Architecture

MILO uses a laptop as its main processing unit and an ESP32-S3 microcontroller as its hardware controller.

The laptop runs the Python backend and handles AI processing, application logic, audio processing, and external integrations.

The ESP32-S3 communicates with the laptop over Wi-Fi and interfaces with the physical components and sensors.

### Main Architecture

```text
              USER
                |
        Microphone / Sensors
                |
                v
             ESP32-S3
                |
             Wi-Fi
                |
                v
          LAPTOP BACKEND
                |
       +--------+---------+
       |        |         |
       AI      Audio   Integrations
                         Spotify
                         YouTube
                         Reminders
                |
                v
          Audio Output
                |
          MAX98357A
                |
             Speaker
```

---

## 2. Confirmed Main Components

These are the selected components for MILO V1.

### 2.1 Microcontroller

| Property | Specification |
|---|---|
| Component | ESP32-S3 Development Board |
| Model | ESP32-S3-N16R8 |
| Flash | 16 MB |
| PSRAM | 8 MB |
| Wireless | Wi-Fi / Bluetooth |
| USB | USB-C |
| Role | Main hardware controller |

**Responsibilities:**
- Read sensor data.
- Control hardware peripherals.
- Communicate with the Python backend.
- Handle hardware-related input/output.

### 2.2 Digital Microphone

| Property | Specification |
|---|---|
| Component | Digital MEMS Microphone |
| Model | INMP441 |
| Interface | I2S |
| Channels | Mono microphone module |
| Role | Audio input |

**Responsibilities:**
- Capture the user's voice.
- Send digital audio data to the ESP32-S3.
- Provide audio input for the MILO backend.

**Important:** Verify the module's pin labels and orientation before wiring.

### 2.3 Audio Amplifier

| Property | Specification |
|---|---|
| Component | I2S Class-D Audio Amplifier |
| Model | MAX98357A |
| Output | Up to approximately 3W under suitable conditions |
| Interface | I2S |
| Role | Speaker driver |

**Responsibilities:**
- Receive digital audio from the ESP32-S3.
- Amplify the audio signal.
- Drive the connected speaker.

**Important:** The speaker must connect to the amplifier output, not directly to ESP32 GPIO pins.

### 2.4 Speaker

| Property | Specification |
|---|---|
| Component | Oval Dynamic Speaker |
| Impedance | 4Ω |
| Rated Power | 3W |
| Dimensions | 53 × 32.5 mm |
| Construction | Double-magnet |
| Connections | Positive (+) / Negative (-) |
| Role | MILO audio output |

The speaker is driven by the MAX98357A amplifier.

### 2.5 OLED Display

| Property | Specification |
|---|---|
| Component | OLED Display |
| Controller | SSD1306 |
| Size | 0.96 inch |
| Role | Visual feedback and status display |

**Potential uses:**
- Display MILO's status.
- Show listening/thinking states.
- Display short messages.
- Show connection status.

**Important:** Confirm the exact interface and pin labels on the physical display before wiring.

---

## 3. Sensors — Proposed Components

The following models have been considered for presence detection. Their purchase and final installation are not confirmed.

### 3.1 PIR Motion Sensor

| Property | Specification |
|---|---|
| Proposed Model | HC-SR501 |
| Sensor Type | Passive Infrared (PIR) |
| Purpose | Detect movement near the desk |
| Status | Proposed |

### 3.2 Ultrasonic Distance Sensor

| Property | Specification |
|---|---|
| Proposed Model | RCWL-1005 |
| Sensor Type | Ultrasonic distance sensor |
| Purpose | Detect approximate distance or presence |
| Status | Proposed — verify exact module model before implementation |

Do not write firmware for these sensors until their actual hardware models are confirmed.

---

## 4. Wiring Accessories

The following accessories are relevant to assembly.

| Component | Model / Specification | Status |
|---|---|---|
| Breadboard | MB-102, 830-point | Not currently available |
| Jumper wires | Male-to-Male | Needed |
| Jumper wires | Male-to-Female | Needed |
| Jumper wires | Female-to-Female | Needed |

The microphone, amplifier, and speaker require particular attention during assembly because their connections differ from standard pin-header modules.

---

## 5. Main Development Computer

The laptop is MILO's main processing unit.

| Property | Specification |
|---|---|
| Laptop | Lenovo LOQ Essential |
| Machine Type | 83SC001NED |
| CPU | Intel Core i7-13650HX |
| GPU | NVIDIA GeForce RTX 5050 Laptop GPU, 8GB |
| RAM | 16GB DDR5 |
| Operating System | Windows 11 |
| Main Backend | Python 3.13 |
| Development IDE | Visual Studio Code |

The laptop handles AI processing and application-level operations. The ESP32-S3 is not intended to replace the laptop as the main AI processing unit.

---

## 6. Hardware Communication Rules

All contributors and AI coding assistants must follow these rules:

1. The laptop is the main processing unit.
2. The ESP32-S3 is the hardware controller.
3. Communication between the laptop and ESP32 is intended to use local Wi-Fi.
4. Hardware-specific code must remain separate from the Python application core.
5. Do not invent GPIO pin assignments.
6. Do not assume a module's interface without checking its exact model.
7. Verify voltage requirements before connecting components.
8. Never connect the speaker directly to ESP32 GPIO pins.
9. Disconnect power before changing wiring.
10. Document every confirmed wiring connection.

---

## 7. Hardware Pin Mapping

**Status: Not finalized.**

No GPIO pin assignments are considered official until they have been physically verified.

When wiring is finalized, document connections using this format:

| Component | Module Pin | ESP32-S3 GPIO | Notes |
|---|---|---|---|
| INMP441 | Not finalized | Not finalized | I2S |
| MAX98357A | Not finalized | Not finalized | I2S |
| OLED SSD1306 | Not finalized | Not finalized | Verify interface |
| PIR sensor | Not finalized | Not finalized | Proposed |
| Ultrasonic sensor | Not finalized | Not finalized | Proposed |

Do not generate production firmware based on this unfinished table.

---

## 8. Instructions for AI Coding Assistants

Before writing hardware-related code:

1. Read this entire document.
2. Identify which components are confirmed and which are only proposed.
3. Use the exact model numbers listed here.
4. Never substitute a similar-looking module without approval.
5. Never invent pin mappings.
6. Ask for a clear photograph or the module's pin labels when hardware identification is uncertain.
7. Verify voltage compatibility and communication interfaces.
8. Keep hardware drivers modular.
9. Update this document whenever a component is replaced, added, or removed.
10. Do not claim a physical component has been tested unless the test was actually performed.

---

## 9. Hardware Change Log

| Date | Change |
|---|---|
| November 2026 | Initial MILO V1 hardware inventory |
| November 2026 | Selected ESP32-S3-N16R8 |
| November 2026 | Documented INMP441 microphone |
| November 2026 | Documented MAX98357A amplifier |
| November 2026 | Documented 4Ω 3W speaker |
| November 2026 | Documented SSD1306 0.96-inch OLED |

---

**End of MILO V1 Hardware Reference**