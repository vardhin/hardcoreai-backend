# HardcoreAI Backend

A copilot backend for PlatformIO ESP32 projects. This system uses AI to help users build hardware projects from component selection to code generation and error resolution.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        FRONTEND (React)                         │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI Server (server.py)                   │
│  ┌──────────────┬──────────────┬──────────────┬──────────────┐  │
│  │   Phase 1    │   Phase 2    │   Phase 3    │   Project    │  │
│  │  Onboarding  │    Code      │    Error     │   Manager    │  │
│  │   Service    │  Generation  │  Resolution  │              │  │
│  └──────────────┴──────────────┴──────────────┴──────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
          ┌─────────────────┐    ┌─────────────────┐
          │   SQLite DB     │    │   Gemini API    │
          │  (hardware.db)  │    │                 │
          └─────────────────┘    └─────────────────┘
```

## Three Phases of Operation

### Phase 1: Onboarding
- User selects if they're a **beginner** or **expert**
- **Beginners**: Describe their project → AI suggests components
- **Experts**: Browse catalog → manually add components
- Components get added to the project workbench

### Phase 2: Code Generation
- User describes what the code should do
- AI generates `main.cpp` based on workbench components
- Auto-generates `platformio.ini`, `pin_config.h`, `README.md`

### Phase 3: Error Resolution
- User clicks "Flash" → compilation error occurs
- Error message sent to AI → AI suggests fixes
- Fixes get applied → User tries again

## Project Structure

```
hardcoreai-backend/
├── server.py                  # FastAPI server with all endpoints
├── database.py                # SQLite database operations
├── gemini_api.py              # Gemini AI API wrapper
├── onboarding_service.py      # Phase 1: Component suggestion
├── code_generation_service.py # Phase 2: Code generation
├── error_resolution_service.py# Phase 3: Error fixing
├── project_manager.py         # Full project generation
├── pin_config_generator.py    # Generates pin_config.h
├── build_config_generator.py  # Generates platformio.ini
├── populate_db.py             # Populates component catalog
├── hardware.db                # SQLite database
├── requirements.txt           # Python dependencies
├── .env.example               # Environment template
└── generated_projects/        # Generated PlatformIO projects
```

## Generated PlatformIO Project Structure

```
generated_projects/
└── My_Project/
    ├── platformio.ini         # Build configuration (ESP32)
    ├── include/
    │   └── pin_config.h       # Auto-generated pin definitions
    ├── src/
    │   └── main.cpp           # AI-generated or template code
    ├── lib/
    │   └── README             # Private libraries folder
    ├── test/
    │   └── README             # Unit tests folder
    └── README.md              # Project documentation
```

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd hardcoreai-backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Setup environment
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY

# Initialize database and start server
python server.py
```

## Quick Start

```bash
# 1. Start the server
python server.py

# 2. Populate the component catalog (in another terminal)
python populate_db.py

# 3. Access API docs
open http://localhost:8000/docs
```

## API Endpoints

### Health
- `GET /` - API status
- `GET /health` - Health check

### Components (Catalog Management)
- `POST /components` - Create component
- `GET /components` - List all components
- `GET /components/{id}` - Get component
- `PUT /components/{id}` - Update component
- `DELETE /components/{id}` - Delete component

### Pins
- `POST /pins` - Create pin
- `GET /pins` - List all pins
- `GET /components/{id}/pins` - Get component pins
- `PUT /pins/{id}` - Update pin
- `DELETE /pins/{id}` - Delete pin

### Projects
- `POST /projects` - Create project
- `GET /projects` - List projects
- `GET /projects/{id}` - Get project
- `GET /projects/{id}/complete` - Get project with components/connections
- `PUT /projects/{id}` - Update project
- `DELETE /projects/{id}` - Delete project

### Project Components (Workbench)
- `POST /projects/{id}/components` - Add component to workbench
- `GET /projects/{id}/components` - List workbench components
- `DELETE /project-components/{id}` - Remove from workbench

### Connections (Wiring)
- `POST /projects/{id}/connections` - Create wire connection
- `GET /projects/{id}/connections` - List connections
- `DELETE /connections/{id}` - Delete connection

### Phase 1: Onboarding
- `GET /onboarding/catalog` - Get component catalog for display
- `POST /onboarding/suggest` - AI suggests components from description
- `POST /onboarding/apply` - Apply AI suggestions to project

### Phase 2: Code Generation
- `GET /projects/{id}/workbench-context` - Get workbench context
- `POST /projects/{id}/generate-code` - Generate main.cpp with AI
- `PUT /projects/{id}/code` - Update main.cpp manually

### Phase 3: Error Resolution
- `POST /projects/{id}/resolve-error` - AI resolves compilation error
- `POST /projects/{id}/apply-fixes` - Apply AI-suggested fixes
- `GET /error-patterns` - Get common error patterns
- `POST /categorize-error` - Categorize an error message

### Project Generation
- `POST /projects/{id}/generate` - Generate full PlatformIO project
- `POST /projects/{id}/regenerate-configs` - Regenerate config files only
- `GET /projects/{id}/status` - Get project file status
- `GET /projects/{id}/files` - Get all project file contents

## Example Flow

### 1. Beginner User Flow

```bash
# Step 1: Create a project
curl -X POST http://localhost:8000/projects \
  -H "Content-Type: application/json" \
  -d '{"name": "Smart Thermometer"}'
# Returns: {"id": 1, "message": "Project created successfully"}

# Step 2: Get AI component suggestions
curl -X POST http://localhost:8000/onboarding/suggest \
  -H "Content-Type: application/json" \
  -d '{"project_description": "I want to make a temperature monitor with an OLED display"}'

# Step 3: Apply suggestions to workbench
curl -X POST http://localhost:8000/onboarding/apply \
  -H "Content-Type: application/json" \
  -d '{"project_id": 1, "components": [...]}'

# Step 4: Add connections (wiring)
curl -X POST http://localhost:8000/projects/1/connections \
  -H "Content-Type: application/json" \
  -d '{"from_instance_name": "esp32", "from_pin_label": "D4", "to_instance_name": "dht", "to_pin_label": "DATA"}'

# Step 5: Generate full project
curl -X POST http://localhost:8000/projects/1/generate \
  -H "Content-Type: application/json" \
  -d '{"user_requirements": "Read temperature every 5 seconds and display on OLED"}'

# Step 6: If error during flash, resolve it
curl -X POST http://localhost:8000/projects/1/resolve-error \
  -H "Content-Type: application/json" \
  -d '{"error_message": "fatal error: DHT.h: No such file or directory"}'
```

### 2. Expert User Flow

```bash
# Step 1: Create project
curl -X POST http://localhost:8000/projects \
  -d '{"name": "Robot Arm"}'

# Step 2: Browse catalog
curl http://localhost:8000/onboarding/catalog

# Step 3: Manually add components
curl -X POST http://localhost:8000/projects/1/components \
  -d '{"type_name": "ESP32 DevKit V1", "instance_name": "esp32"}'

curl -X POST http://localhost:8000/projects/1/components \
  -d '{"type_name": "SG90 Micro Servo", "instance_name": "servo1"}'

# Step 4: Add connections
curl -X POST http://localhost:8000/projects/1/connections \
  -d '{"from_instance_name": "esp32", "from_pin_label": "D5", "to_instance_name": "servo1", "to_pin_label": "SIG"}'

# Step 5: Generate project
curl -X POST http://localhost:8000/projects/1/generate \
  -d '{"user_requirements": "Control servo with potentiometer", "generate_code": true}'
```

## Component Catalog

The system comes with pre-defined ESP32 compatible components:

| Component | Library | Description |
|-----------|---------|-------------|
| ESP32 DevKit V1 | - | Main controller (3.3V logic) |
| DHT11 Sensor | DHT sensor library | Temperature & humidity |
| HC-SR04 Ultrasonic | NewPing | Distance sensor |
| PIR Motion Sensor | - | Motion detection |
| SG90 Micro Servo | ESP32Servo | 180° servo motor |
| OLED Display 0.96 | Adafruit SSD1306 | 128x64 I2C display |
| Relay Module | - | High voltage switching |
| Active Buzzer | - | Audio alerts |
| RGB LED Module | - | Color LED |
| Logic Level Converter | - | 5V to 3.3V conversion |

## Pin Configuration

The `pin_config.h` file is auto-generated based on your connections:

```cpp
#pragma once

// AUTOMATICALLY GENERATED - DO NOT EDIT
// Target Board: ESP32 DevKit V1

// dht (DHT11 Sensor)
#define PIN_DHT_DATA D4

// oled (OLED Display 0.96)
#define PIN_OLED_SDA D21
#define PIN_OLED_SCL D22
```

## License

MIT
