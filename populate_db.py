import json
import urllib.request
import urllib.error

# CONFIGURATION
BASE_URL = "http://localhost:8000"

# --- HELPER FUNCTIONS ---
def post_request(endpoint, payload):
    url = f"{BASE_URL}{endpoint}"
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    
    try:
        with urllib.request.urlopen(req) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as e:
        print(f"  ❌ HTTP {e.code} Error: {e.read().decode()}")
        return None
    except Exception as e:
        print(f"  ❌ Connection Error: {e}")
        return None

def create_component(name, library, desc, is_controller, cpp_class=None, header=None):
    print(f"\n🔧 Creating: {name}...")
    payload = {
        "name": name,
        "library_name": library,
        "description": desc,
        "is_controller": is_controller,
        "cpp_class_name": cpp_class,
        "header_file": header
    }
    
    resp = post_request("/components", payload)
    if resp and 'id' in resp:
        print(f"  ✅ Success (ID: {resp['id']})")
        if cpp_class:
            print(f"     C++ Class: {cpp_class}")
        return resp['id']
    return None

def create_pin(comp_id, label, voltage, is_in, is_out, caps):
    payload = {
        "component_id": comp_id,
        "label": label,
        "voltage": voltage,
        "is_input": is_in,
        "is_output": is_out,
        "capabilities": caps
    }
    resp = post_request("/pins", payload)
    if resp:
        print(f"    📌 Pin: {label} ({voltage}V) [{caps}]")
    return resp

# --- MAIN EXECUTION ---
def populate():
    print("=" * 60)
    print(f"🚀 POPULATING HARDWARE CATALOG")
    print(f"   Target: {BASE_URL}")
    print("=" * 60)

    # ===========================================================================
    # 1. ESP32 DEVELOPMENT BOARD (THE BRAIN)
    # ===========================================================================
    esp_id = create_component(
        "ESP32 DevKit V1", 
        None, 
        "The main microcontroller. Logic Level 3.3V. Has WiFi/Bluetooth.", 
        True,
        None,  # Controllers don't need C++ class
        None
    )
    if esp_id:
        # Power Pins
        create_pin(esp_id, "VIN", 5.0, True, False, "POWER_IN_5V")
        create_pin(esp_id, "3V3", 3.3, False, True, "POWER_OUT_3V3")
        create_pin(esp_id, "GND", 0.0, True, True, "GROUND")
        
        # GPIO Pins
        create_pin(esp_id, "D2", 3.3, True, True, "GPIO,PWM,BUILTIN_LED,ADC")
        create_pin(esp_id, "D4", 3.3, True, True, "GPIO,PWM,ADC")
        create_pin(esp_id, "D5", 3.3, True, True, "GPIO,PWM,VSPI_SS")
        create_pin(esp_id, "D18", 3.3, True, True, "GPIO,PWM,VSPI_SCK")
        create_pin(esp_id, "D19", 3.3, True, True, "GPIO,PWM,VSPI_MISO")
        create_pin(esp_id, "D21", 3.3, True, True, "GPIO,I2C_SDA")
        create_pin(esp_id, "D22", 3.3, True, True, "GPIO,I2C_SCL")
        create_pin(esp_id, "D23", 3.3, True, True, "GPIO,PWM,VSPI_MOSI")
        create_pin(esp_id, "D32", 3.3, True, True, "GPIO,ADC")
        create_pin(esp_id, "D33", 3.3, True, True, "GPIO,ADC")
        
        # Input-Only Pins
        create_pin(esp_id, "D34", 3.3, True, False, "INPUT_ONLY,ADC")
        create_pin(esp_id, "D35", 3.3, True, False, "INPUT_ONLY,ADC")
        create_pin(esp_id, "VP", 3.3, True, False, "INPUT_ONLY,ADC")
        create_pin(esp_id, "VN", 3.3, True, False, "INPUT_ONLY,ADC")

    # ===========================================================================
    # 2. SENSORS (WITH C++ METADATA)
    # ===========================================================================
    
    # DHT11
    dht_id = create_component(
        "DHT11 Sensor", 
        "DHT sensor library", 
        "Basic digital temperature & humidity sensor. Slow but cheap.", 
        False,
        "DHT",
        "<DHT.h>"
    )
    if dht_id:
        create_pin(dht_id, "VCC", 5.0, True, False, "POWER_IN")
        create_pin(dht_id, "GND", 0.0, True, True, "GROUND")
        create_pin(dht_id, "DATA", 3.3, True, True, "DIGITAL_BIDIRECTIONAL")

    # HC-SR04
    sonic_id = create_component(
        "HC-SR04 Ultrasonic", 
        "NewPing", 
        "Distance sensor. Requires 5V. ECHO outputs 5V (Needs Voltage Divider!).", 
        False,
        "NewPing",
        "<NewPing.h>"
    )
    if sonic_id:
        create_pin(sonic_id, "VCC", 5.0, True, False, "POWER_IN_5V")
        create_pin(sonic_id, "GND", 0.0, True, True, "GROUND")
        create_pin(sonic_id, "TRIG", 5.0, True, False, "DIGITAL_IN")
        create_pin(sonic_id, "ECHO", 5.0, False, True, "DIGITAL_OUT_5V")

    # PIR Motion
    pir_id = create_component(
        "PIR Motion Sensor", 
        None, 
        "Infrared motion detector. Sensitivity/Delay adjustable on board.", 
        False,
        None,  # Simple digital read, no class needed
        None
    )
    if pir_id:
        create_pin(pir_id, "VCC", 5.0, True, False, "POWER_IN")
        create_pin(pir_id, "GND", 0.0, True, True, "GROUND")
        create_pin(pir_id, "OUT", 3.3, False, True, "DIGITAL_OUT_3V3")

    # Potentiometer
    pot_id = create_component(
        "Potentiometer (10k)", 
        None, 
        "Rotary knob. Provides variable voltage (0-VCC). Needs ADC pin.", 
        False,
        None,  # Simple analogRead, no class
        None
    )
    if pot_id:
        create_pin(pot_id, "VCC", 3.3, True, False, "POWER_IN")
        create_pin(pot_id, "GND", 0.0, True, True, "GROUND")
        create_pin(pot_id, "SIG", 3.3, False, True, "ANALOG_OUT")

    # Push Button
    btn_id = create_component(
        "Push Button (Tactile)", 
        None, 
        "Momentary switch. Connect one side to GND, other to GPIO (Input Pullup).", 
        False,
        None,  # Simple digitalRead, no class
        None
    )
    if btn_id:
        create_pin(btn_id, "PIN_A", 0.0, True, True, "PASSIVE")
        create_pin(btn_id, "PIN_B", 0.0, True, True, "PASSIVE")

    # ===========================================================================
    # 3. ACTUATORS (WITH C++ METADATA)
    # ===========================================================================
    
    # SG90 Servo
    servo_id = create_component(
        "SG90 Micro Servo", 
        "ESP32Servo", 
        "180-degree positional motor. Requires PWM signal.", 
        False,
        "Servo",
        "<ESP32Servo.h>"
    )
    if servo_id:
        create_pin(servo_id, "VCC", 5.0, True, False, "POWER_IN_5V")
        create_pin(servo_id, "GND", 0.0, True, True, "GROUND")
        create_pin(servo_id, "SIG", 3.3, True, False, "PWM_IN")

    # Relay Module
    relay_id = create_component(
        "Relay Module (1ch)", 
        None, 
        "High voltage switch for lamps/fans. Active LOW trigger.", 
        False,
        None,  # Simple digitalWrite, no class
        None
    )
    if relay_id:
        create_pin(relay_id, "VCC", 5.0, True, False, "POWER_IN_5V")
        create_pin(relay_id, "GND", 0.0, True, True, "GROUND")
        create_pin(relay_id, "IN", 3.3, True, False, "DIGITAL_IN")

    # Active Buzzer
    buzz_id = create_component(
        "Active Buzzer", 
        None, 
        "Makes sound when powered (Digital High). Internal oscillator.", 
        False,
        None,  # Simple digitalWrite, no class
        None
    )
    if buzz_id:
        create_pin(buzz_id, "VCC", 3.3, True, False, "POWER_IN")
        create_pin(buzz_id, "GND", 0.0, True, True, "GROUND")
        create_pin(buzz_id, "IO", 3.3, True, False, "DIGITAL_IN")

    # RGB LED
    rgb_id = create_component(
        "RGB LED Module", 
        None, 
        "Red-Green-Blue LED. Needs 3 PWM pins. Common Cathode (GND).", 
        False,
        None,  # Simple PWM, no class needed
        None
    )
    if rgb_id:
        create_pin(rgb_id, "GND", 0.0, True, True, "GROUND")
        create_pin(rgb_id, "R", 3.3, True, False, "PWM_IN")
        create_pin(rgb_id, "G", 3.3, True, False, "PWM_IN")
        create_pin(rgb_id, "B", 3.3, True, False, "PWM_IN")

    # ===========================================================================
    # 4. DISPLAYS & INFRASTRUCTURE (WITH C++ METADATA)
    # ===========================================================================
    
    # OLED Display
    oled_id = create_component(
        "OLED Display 0.96 (I2C)", 
        "Adafruit SSD1306", 
        "128x64 Pixel Screen. Uses I2C (SDA/SCL).", 
        False,
        "Adafruit_SSD1306",
        "<Adafruit_SSD1306.h>"
    )
    if oled_id:
        create_pin(oled_id, "VCC", 3.3, True, False, "POWER_IN")
        create_pin(oled_id, "GND", 0.0, True, True, "GROUND")
        create_pin(oled_id, "SDA", 3.3, True, True, "I2C_SDA")
        create_pin(oled_id, "SCL", 3.3, True, True, "I2C_SCL")

    # Logic Level Converter
    llc_id = create_component(
        "Logic Level Converter", 
        None, 
        "Safely connects 5V sensors (like Ultrasonic) to 3.3V ESP32.", 
        False,
        None,  # Passive component, no class
        None
    )
    if llc_id:
        create_pin(llc_id, "LV", 3.3, True, False, "POWER_IN_3V3")
        create_pin(llc_id, "GND", 0.0, True, True, "GROUND")
        create_pin(llc_id, "LV1", 3.3, True, True, "DIGITAL_BIDIRECTIONAL")
        create_pin(llc_id, "LV2", 3.3, True, True, "DIGITAL_BIDIRECTIONAL")
        create_pin(llc_id, "HV", 5.0, True, False, "POWER_IN_5V")
        create_pin(llc_id, "HV1", 5.0, True, True, "DIGITAL_BIDIRECTIONAL")
        create_pin(llc_id, "HV2", 5.0, True, True, "DIGITAL_BIDIRECTIONAL")

    # ===========================================================================
    # VERIFICATION
    # ===========================================================================
    print("\n" + "=" * 60)
    print("✅ DATABASE POPULATION COMPLETE!")
    print("=" * 60)
    
    try:
        with urllib.request.urlopen(f"{BASE_URL}/components") as resp:
            components = json.loads(resp.read().decode())
            print(f"\n📦 Total Components: {len(components)}")
        
        with urllib.request.urlopen(f"{BASE_URL}/pins") as resp:
            pins = json.loads(resp.read().decode())
            print(f"📌 Total Pins: {len(pins)}")
        
        print(f"\n🌐 API Ready at: {BASE_URL}")
        print("🤖 Ready for AI Agent operations!\n")
        
    except Exception as e:
        print(f"\n⚠️ Could not fetch summary: {e}")

if __name__ == "__main__":
    populate()