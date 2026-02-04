#!/usr/bin/env python3
"""
HardcoreAI Backend - Full Flow Test Script
Tests the complete flow from onboarding to flashing

This script tests:
1. Phase 1: Onboarding (Component Selection)
2. Phase 2: Code Generation
3. Phase 3: Error Resolution (if needed)
4. PlatformIO: Compile & Flash

Usage:
    python test_flow.py                    # Run all tests (no upload)
    python test_flow.py --upload           # Include upload to ESP32
    python test_flow.py --port /dev/ttyUSB0 --upload  # Specify port
"""

import json
import time
import argparse
import urllib.request
import urllib.error
from typing import Dict, Any, Optional

# ==================== CONFIGURATION ====================

BASE_URL = "http://localhost:8000"
TEST_PROJECT_NAME = "Test_Smart_Sensor"
TEST_PROJECT_DESCRIPTION = "A smart temperature and humidity monitor with OLED display and buzzer alerts"
TEST_CODE_REQUIREMENTS = """
Create a program that:
1. Reads temperature and humidity from DHT11 every 5 seconds
2. Displays the readings on the OLED screen
3. Sounds the buzzer if temperature exceeds 30°C
4. Prints readings to Serial for debugging
"""

# ==================== HELPERS ====================

class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'

def print_header(text: str):
    print(f"\n{Colors.HEADER}{'='*60}{Colors.END}")
    print(f"{Colors.HEADER}{Colors.BOLD}{text}{Colors.END}")
    print(f"{Colors.HEADER}{'='*60}{Colors.END}")

def print_step(step_num: int, text: str):
    print(f"\n{Colors.CYAN}[Step {step_num}]{Colors.END} {Colors.BOLD}{text}{Colors.END}")

def print_success(text: str):
    print(f"  {Colors.GREEN}✅ {text}{Colors.END}")

def print_error(text: str):
    print(f"  {Colors.FAIL}❌ {text}{Colors.END}")

def print_warning(text: str):
    print(f"  {Colors.WARNING}⚠️ {text}{Colors.END}")

def print_info(text: str):
    print(f"  {Colors.BLUE}ℹ️ {text}{Colors.END}")

def make_request(method: str, endpoint: str, data: Optional[Dict] = None) -> Dict[str, Any]:
    """Make HTTP request to the API"""
    url = f"{BASE_URL}{endpoint}"
    
    try:
        if method == "GET":
            req = urllib.request.Request(url)
        else:
            json_data = json.dumps(data).encode('utf-8') if data else None
            req = urllib.request.Request(url, data=json_data, method=method)
            req.add_header('Content-Type', 'application/json')
        
        with urllib.request.urlopen(req, timeout=300) as response:
            return json.loads(response.read().decode())
            
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        try:
            return {"error": json.loads(error_body), "status_code": e.code}
        except:
            return {"error": error_body, "status_code": e.code}
    except urllib.error.URLError as e:
        return {"error": f"Connection failed: {e.reason}", "status_code": 0}
    except Exception as e:
        return {"error": str(e), "status_code": 0}

# ==================== TEST FUNCTIONS ====================

def test_health_check() -> bool:
    """Test if server is running"""
    print_step(0, "Checking Server Health")
    
    result = make_request("GET", "/health")
    
    if result.get("status") == "healthy":
        print_success("Server is running")
        return True
    else:
        print_error(f"Server not responding: {result}")
        return False

def test_platformio_check() -> bool:
    """Check if PlatformIO is installed"""
    print_step(0, "Checking PlatformIO Installation")
    
    result = make_request("GET", "/platformio/status")
    
    if result.get("installed"):
        print_success(f"PlatformIO found: {result.get('version')}")
        return True
    else:
        print_warning(f"PlatformIO not installed: {result.get('message')}")
        print_info("Install with: pip install platformio")
        return False

def test_list_ports() -> list:
    """List available serial ports"""
    print_step(0, "Listing Serial Ports")
    
    result = make_request("GET", "/platformio/ports")
    
    if result.get("status") == "success":
        all_ports = result.get("all_ports", [])
        esp_ports = result.get("esp32_likely", [])
        
        print_info(f"Found {len(all_ports)} total ports")
        
        if esp_ports:
            print_success(f"Found {len(esp_ports)} likely ESP32 ports:")
            for port in esp_ports:
                print(f"      - {port['port']}: {port['description']}")
            return [p['port'] for p in esp_ports]
        else:
            print_warning("No ESP32 devices detected")
            return []
    else:
        print_error(f"Failed to list ports: {result}")
        return []

def test_create_project() -> Optional[int]:
    """Create a test project"""
    print_step(1, "Creating Test Project")
    
    result = make_request("POST", "/projects", {"name": TEST_PROJECT_NAME})
    
    if "id" in result:
        print_success(f"Project created with ID: {result['id']}")
        return result["id"]
    else:
        print_error(f"Failed to create project: {result}")
        return None

def test_onboarding_suggest() -> Optional[list]:
    """Test AI component suggestion"""
    print_step(2, "Testing AI Component Suggestion (Phase 1)")
    
    print_info(f"Description: {TEST_PROJECT_DESCRIPTION[:60]}...")
    
    result = make_request("POST", "/onboarding/suggest", {
        "project_description": TEST_PROJECT_DESCRIPTION
    })
    
    if result.get("status") in ["success", "partial_success"]:
        components = result.get("components", [])
        print_success(f"AI suggested {len(components)} components:")
        for comp in components:
            print(f"      - {comp['name']} as '{comp['instance_name']}'")
        
        if result.get("invalid_components"):
            print_warning(f"Invalid suggestions: {result['invalid_components']}")
        
        print_info(f"Project summary: {result.get('project_summary', 'N/A')[:80]}...")
        print_info(f"Difficulty: {result.get('estimated_difficulty', 'N/A')}")
        
        return components
    else:
        print_error(f"AI suggestion failed: {result}")
        return None

def test_apply_suggestions(project_id: int, components: list) -> bool:
    """Apply AI suggestions to project"""
    print_step(3, "Applying Component Suggestions to Workbench")
    
    result = make_request("POST", "/onboarding/apply", {
        "project_id": project_id,
        "components": components
    })
    
    if result.get("status") in ["success", "partial_success"]:
        added = result.get("added", [])
        print_success(f"Added {len(added)} components to workbench:")
        for comp in added:
            print(f"      - {comp['name']} (instance_id: {comp['instance_id']})")
        
        if result.get("errors"):
            print_warning(f"Some components failed: {result['errors']}")
        
        return True
    else:
        print_error(f"Failed to apply suggestions: {result}")
        return False

def test_manual_component_add(project_id: int) -> Dict[str, str]:
    """Test manual component addition - returns mapping of component type to instance name"""
    print_step(3, "Testing Manual Component Addition (Alternative)")
    
    instance_map = {}
    
    # Add ESP32
    result = make_request("POST", f"/projects/{project_id}/components", {
        "type_name": "ESP32 DevKit V1",
        "instance_name": "esp32"
    })
    
    if "id" in result:
        print_success(f"Added ESP32 (instance_id: {result['id']})")
        instance_map["ESP32 DevKit V1"] = "esp32"
    else:
        print_error(f"Failed to add ESP32: {result}")
        return instance_map
    
    # Add DHT11
    result = make_request("POST", f"/projects/{project_id}/components", {
        "type_name": "DHT11 Sensor",
        "instance_name": "dht"
    })
    
    if "id" in result:
        print_success(f"Added DHT11 (instance_id: {result['id']})")
        instance_map["DHT11 Sensor"] = "dht"
    else:
        print_warning(f"Note: {result}")
    
    # Add OLED
    result = make_request("POST", f"/projects/{project_id}/components", {
        "type_name": "OLED Display 0.96 (I2C)",
        "instance_name": "oled"
    })
    
    if "id" in result:
        print_success(f"Added OLED (instance_id: {result['id']})")
        instance_map["OLED Display 0.96 (I2C)"] = "oled"
    else:
        print_warning(f"Note: {result}")
    
    # Add Buzzer
    result = make_request("POST", f"/projects/{project_id}/components", {
        "type_name": "Active Buzzer",
        "instance_name": "buzzer"
    })
    
    if "id" in result:
        print_success(f"Added Buzzer (instance_id: {result['id']})")
        instance_map["Active Buzzer"] = "buzzer"
    else:
        print_warning(f"Note: {result}")
    
    return instance_map

def test_get_workbench_components(project_id: int) -> Dict[str, str]:
    """Get current workbench components and return mapping of component type to instance name"""
    result = make_request("GET", f"/projects/{project_id}/components")
    
    instance_map = {}
    if isinstance(result, list):
        for comp in result:
            # Map component name to instance name
            comp_name = comp.get('component_name', comp.get('name', ''))
            inst_name = comp.get('instance_name', '')
            if comp_name and inst_name:
                instance_map[comp_name] = inst_name
    
    return instance_map

def test_add_connections(project_id: int, instance_map: Optional[Dict[str, str]] = None) -> bool:
    """Add wiring connections using actual instance names from workbench"""
    print_step(4, "Adding Wiring Connections")
    
    # If no instance map provided, get it from the workbench
    if not instance_map:
        instance_map = test_get_workbench_components(project_id)
    
    print_info(f"Workbench components: {instance_map}")
    
    # Find the ESP32 instance name (controller)
    esp32_name = instance_map.get("ESP32 DevKit V1", "esp32")
    dht_name = instance_map.get("DHT11 Sensor", "dht")
    oled_name = instance_map.get("OLED Display 0.96 (I2C)", "oled")
    buzzer_name = instance_map.get("Active Buzzer", "buzzer")
    
    connections = []
    
    # DHT11 connections (if present)
    if dht_name:
        connections.extend([
            {"from_instance_name": esp32_name, "from_pin_label": "D4", "to_instance_name": dht_name, "to_pin_label": "DATA"},
            {"from_instance_name": esp32_name, "from_pin_label": "3V3", "to_instance_name": dht_name, "to_pin_label": "VCC"},
            {"from_instance_name": esp32_name, "from_pin_label": "GND", "to_instance_name": dht_name, "to_pin_label": "GND"},
        ])
    
    # OLED connections (if present)
    if oled_name:
        connections.extend([
            {"from_instance_name": esp32_name, "from_pin_label": "D21", "to_instance_name": oled_name, "to_pin_label": "SDA"},
            {"from_instance_name": esp32_name, "from_pin_label": "D22", "to_instance_name": oled_name, "to_pin_label": "SCL"},
            {"from_instance_name": esp32_name, "from_pin_label": "3V3", "to_instance_name": oled_name, "to_pin_label": "VCC"},
            {"from_instance_name": esp32_name, "from_pin_label": "GND", "to_instance_name": oled_name, "to_pin_label": "GND"},
        ])
    
    # Buzzer connections (if present)
    if buzzer_name:
        connections.extend([
            {"from_instance_name": esp32_name, "from_pin_label": "D5", "to_instance_name": buzzer_name, "to_pin_label": "IO"},
            {"from_instance_name": esp32_name, "from_pin_label": "GND", "to_instance_name": buzzer_name, "to_pin_label": "GND"},
        ])
    
    if not connections:
        print_warning("No components found to connect")
        return False
    
    success_count = 0
    for conn in connections:
        result = make_request("POST", f"/projects/{project_id}/connections", conn)
        if "id" in result:
            success_count += 1
        else:
            print_warning(f"Connection failed: {conn['from_instance_name']}.{conn['from_pin_label']} -> {conn['to_instance_name']}.{conn['to_pin_label']}")
    
    print_success(f"Added {success_count}/{len(connections)} connections")
    return success_count > 0

def test_generate_project(project_id: int, generate_code: bool = True) -> bool:
    """Generate the full PlatformIO project"""
    print_step(5, "Generating PlatformIO Project (Phase 2)")
    
    result = make_request("POST", f"/projects/{project_id}/generate", {
        "user_requirements": TEST_CODE_REQUIREMENTS,
        "generate_code": generate_code
    })
    
    if result.get("status") == "success":
        print_success(f"Project generated at: {result.get('project_path')}")
        
        files = result.get("files", {})
        for name, status in files.items():
            if isinstance(status, dict):
                file_status = status.get('status', 'unknown')
                print_info(f"  {name}: {file_status}")
            else:
                print_info(f"  {name}: {status}")
        
        return True
    else:
        print_error(f"Project generation failed: {result}")
        return False

def test_compile_project(project_id: int) -> Dict[str, Any]:
    """Compile the project"""
    print_step(6, "Compiling Project")
    
    print_info("This may take a minute for first build...")
    
    result = make_request("POST", f"/projects/{project_id}/compile", {"verbose": False})
    
    status = result.get("status", "unknown")
    duration = result.get("duration", 0)
    
    if status == "success":
        print_success(f"Compilation successful! ({duration:.1f}s)")
        
        warnings = result.get("warnings", [])
        if warnings:
            print_warning(f"Warnings: {len(warnings)}")
            for w in warnings[:3]:
                print(f"      {w[:80]}...")
        
        return result
    else:
        print_error(f"Compilation failed ({duration:.1f}s)")
        
        errors = result.get("errors", [])
        print_error(f"Errors: {len(errors)}")
        for e in errors[:5]:
            print(f"      {e[:100]}...")
        
        return result

def test_error_resolution(project_id: int, error_message: str) -> Dict[str, Any]:
    """Test AI error resolution"""
    print_step(7, "Testing AI Error Resolution (Phase 3)")
    
    print_info(f"Error: {error_message[:80]}...")
    
    result = make_request("POST", f"/projects/{project_id}/resolve-error", {
        "error_message": error_message
    })
    
    if result.get("status") == "success":
        print_success("AI provided fix suggestions:")
        print_info(f"Diagnosis: {result.get('diagnosis', 'N/A')[:80]}...")
        print_info(f"Root cause: {result.get('root_cause', 'N/A')[:80]}...")
        
        fixes = result.get("fixes", [])
        print_info(f"Suggested fixes: {len(fixes)} files")
        for fix in fixes:
            print(f"      - {fix.get('file')}: {fix.get('description', 'N/A')[:50]}...")
        
        return result
    else:
        print_error(f"Error resolution failed: {result}")
        return result

def test_apply_fixes(project_id: int, fixes: list) -> bool:
    """Apply AI-suggested fixes"""
    print_step(8, "Applying AI Fixes")
    
    result = make_request("POST", f"/projects/{project_id}/apply-fixes", {
        "fixes": fixes
    })
    
    if result.get("status") in ["success", "partial_success"]:
        applied = result.get("applied", [])
        print_success(f"Applied fixes to {len(applied)} files")
        for fix in applied:
            print_info(f"  Updated: {fix['file']}")
        return True
    else:
        print_error(f"Failed to apply fixes: {result}")
        return False

def test_upload_project(project_id: int, port: Optional[str] = None) -> bool:
    """Upload/flash project to ESP32"""
    print_step(9, "Flashing to ESP32")
    
    if port:
        print_info(f"Using port: {port}")
    else:
        print_info("Auto-detecting port...")
    
    result = make_request("POST", f"/projects/{project_id}/flash", {
        "port": port
    } if port else None)
    
    status = result.get("status", "unknown")
    duration = result.get("duration", 0)
    
    if status == "upload_success":
        print_success(f"Upload successful! ({duration:.1f}s)")
        return True
    else:
        print_error(f"Upload failed: {status}")
        errors = result.get("errors", [])
        for e in errors[:3]:
            print(f"      {e[:100]}...")
        return False

def test_serial_monitor(project_id: int, port: Optional[str] = None, duration: int = 5) -> bool:
    """Test serial monitor"""
    print_step(10, f"Testing Serial Monitor ({duration}s)")
    
    # Start monitor
    result = make_request("POST", f"/projects/{project_id}/serial/start", {
        "port": port,
        "baud_rate": 115200
    } if port else {"baud_rate": 115200})
    
    if result.get("status") != "success":
        print_error(f"Failed to start serial monitor: {result}")
        return False
    
    print_success("Serial monitor started")
    print_info(f"Reading output for {duration} seconds...")
    
    # Read for a few seconds
    time.sleep(duration)
    
    output_result = make_request("GET", f"/projects/{project_id}/serial/output?max_lines=50")
    
    lines = output_result.get("lines", [])
    if lines:
        print_success(f"Received {len(lines)} lines:")
        for line in lines[:10]:
            print(f"      {line}")
        if len(lines) > 10:
            print(f"      ... and {len(lines) - 10} more lines")
    else:
        print_warning("No serial output received")
    
    # Stop monitor
    make_request("POST", f"/projects/{project_id}/serial/stop")
    print_info("Serial monitor stopped")
    
    return True

def cleanup_project(project_id: int):
    """Delete test project"""
    print_step(99, "Cleanup")
    
    result = make_request("DELETE", f"/projects/{project_id}")
    
    if "message" in result:
        print_success("Test project deleted")
    else:
        print_warning(f"Cleanup note: {result}")

# ==================== MAIN TEST FLOW ====================

def run_full_test(upload: bool = False, port: Optional[str] = None, cleanup: bool = True):
    """Run the complete test flow"""
    
    print_header("🚀 HARDCOREAI BACKEND - FULL FLOW TEST")
    print(f"Server: {BASE_URL}")
    print(f"Upload: {'Yes' if upload else 'No (compile only)'}")
    if port:
        print(f"Port: {port}")
    
    project_id = None
    
    try:
        # Pre-checks
        if not test_health_check():
            print_error("Server not running. Start with: python server.py")
            return False
        
        pio_installed = test_platformio_check()
        
        if upload:
            ports = test_list_ports()
            if not ports and not port:
                print_warning("No ESP32 detected. Upload may fail.")
        
        # Phase 1: Onboarding
        print_header("📦 PHASE 1: ONBOARDING")
        
        project_id = test_create_project()
        if not project_id:
            return False
        
        # Try AI suggestion first
        components = test_onboarding_suggest()
        
        instance_map = {}
        
        if components:
            if not test_apply_suggestions(project_id, components):
                print_warning("AI apply failed, trying manual...")
                instance_map = test_manual_component_add(project_id)
            else:
                # Get the instance names from workbench after AI apply
                instance_map = test_get_workbench_components(project_id)
        else:
            print_warning("AI suggestion failed, using manual component add...")
            instance_map = test_manual_component_add(project_id)
        
        # Add connections using actual instance names
        test_add_connections(project_id, instance_map)
        
        # Phase 2: Code Generation
        print_header("💻 PHASE 2: CODE GENERATION")
        
        if not test_generate_project(project_id, generate_code=True):
            print_error("Project generation failed")
            return False
        
        # Compile
        compile_result = test_compile_project(project_id)
        
        # Phase 3: Error Resolution (if needed)
        if compile_result.get("status") != "success":
            print_header("🔧 PHASE 3: ERROR RESOLUTION")
            
            errors = compile_result.get("errors", [])
            if errors:
                error_msg = "\n".join(errors[:5])
                resolution = test_error_resolution(project_id, error_msg)
                
                if resolution.get("status") == "success":
                    fixes = resolution.get("fixes", [])
                    if fixes:
                        test_apply_fixes(project_id, fixes)
                        
                        # Try compiling again
                        print_info("Retrying compilation after fixes...")
                        compile_result = test_compile_project(project_id)
        
        # Upload (if requested and compile succeeded)
        if upload and compile_result.get("status") == "success":
            print_header("📤 UPLOAD TO ESP32")
            
            if pio_installed:
                if test_upload_project(project_id, port):
                    # Try serial monitor
                    test_serial_monitor(project_id, port, duration=5)
            else:
                print_warning("Skipping upload - PlatformIO not installed")
        
        # Summary
        print_header("📊 TEST SUMMARY")
        
        if compile_result.get("status") == "success":
            print_success("✅ All tests passed!")
            print_info(f"Project ID: {project_id}")
            print_info(f"Project Path: ./generated_projects/{TEST_PROJECT_NAME}")
            return True
        else:
            print_warning("⚠️ Tests completed with errors")
            return False
            
    except KeyboardInterrupt:
        print_warning("\nTest interrupted by user")
        return False
        
    except Exception as e:
        print_error(f"Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        if project_id and cleanup:
            cleanup_project(project_id)

# ==================== ENTRY POINT ====================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="HardcoreAI Backend Test Flow")
    parser.add_argument("--upload", action="store_true", help="Upload to ESP32 after compilation")
    parser.add_argument("--port", type=str, help="Serial port for upload (e.g., /dev/ttyUSB0)")
    parser.add_argument("--no-cleanup", action="store_true", help="Don't delete test project after")
    parser.add_argument("--server", type=str, default="http://localhost:8000", help="Server URL")
    
    args = parser.parse_args()
    
    BASE_URL = args.server
    
    success = run_full_test(
        upload=args.upload,
        port=args.port,
        cleanup=not args.no_cleanup
    )
    
    exit(0 if success else 1)
