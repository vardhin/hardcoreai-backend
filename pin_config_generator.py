import os
from typing import Dict, List, Any, Set
import sqlite3
from database import get_db_connection

class PinConfigGenerator:
    """Handles generation of C++ configuration files from database for ESP32"""
    
    def __init__(self, base_path: str = "./generated_projects"):
        self.base_path = base_path
    
    def generate_pin_config(self, project_id: int) -> Dict[str, Any]:
        """
        Generate pin_config.h from project connections for ESP32.
        Returns the generated content and file path.
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Fetch all connections for the project
            cursor.execute("""
                SELECT 
                    comp_target.instance_name as target_instance,
                    conn.to_pin_label as target_pin,
                    conn.from_pin_label as source_gpio,
                    comp_source.instance_name as source_instance,
                    comp_target_cat.name as target_component,
                    comp_source_cat.name as source_component
                FROM project_connections conn
                JOIN project_components comp_target ON conn.to_instance_id = comp_target.id
                JOIN project_components comp_source ON conn.from_instance_id = comp_source.id
                JOIN components comp_target_cat ON comp_target.component_id = comp_target_cat.id
                JOIN components comp_source_cat ON comp_source.component_id = comp_source_cat.id
                WHERE conn.project_id = ?
                ORDER BY comp_target.instance_name, conn.to_pin_label
            """, (project_id,))
            
            connections = cursor.fetchall()
            
            if not connections:
                return {
                    "error": "No connections found in project",
                    "status": "no_connections"
                }
            
            # Get project name for folder structure
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            project_name = project_row['name'].replace(" ", "_") if project_row else f"project_{project_id}"
            
            # Build header content
            header_content = self._build_header_content(connections)
            
            # Create directory structure
            project_path = os.path.join(self.base_path, project_name)
            include_path = os.path.join(project_path, "include")
            os.makedirs(include_path, exist_ok=True)
            
            # Write file
            config_file_path = os.path.join(include_path, "pin_config.h")
            with open(config_file_path, "w") as f:
                f.write(header_content)
            
            return {
                "status": "success",
                "file_path": config_file_path,
                "content": header_content,
                "connections_count": len(connections),
                "project_name": project_name
            }
    
    def _build_header_content(self, connections: List[sqlite3.Row]) -> str:
        """Build the C++ header file content for ESP32"""
        lines = [
            "#pragma once",
            "",
            "// ============================================",
            "// AUTOMATICALLY GENERATED - DO NOT EDIT",
            "// Generated from Hardware Project Database",
            "// Target Board: ESP32 DevKit V1",
            "// ============================================",
            ""
        ]
        
        # Group by target instance for better organization
        current_instance = None
        
        for conn in connections:
            target_instance = conn['target_instance']
            target_pin = conn['target_pin']
            source_gpio = conn['source_gpio']
            target_component = conn['target_component']
            
            # Add section header for new instance
            if target_instance != current_instance:
                if current_instance is not None:
                    lines.append("")  # Add blank line between instances
                
                lines.append(f"// {target_instance} ({target_component})")
                current_instance = target_instance
            
            # Create macro name: PIN_MYSERVO_SIG
            macro_name = f"PIN_{target_instance.upper()}_{target_pin.upper()}"
            lines.append(f"#define {macro_name} {source_gpio}")
        
        lines.append("")
        return "\n".join(lines)
    
    def generate_component_declarations(self, project_id: int) -> Dict[str, Any]:
        """
        Generate C++ component declarations based on project components.
        NOW FULLY DYNAMIC - reads from database!
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get all non-controller components with C++ metadata
            cursor.execute("""
                SELECT 
                    pc.instance_name,
                    c.name as component_name,
                    c.library_name,
                    c.cpp_class_name,
                    c.header_file
                FROM project_components pc
                JOIN components c ON pc.component_id = c.id
                WHERE pc.project_id = ? AND c.is_controller = 0
                ORDER BY pc.instance_name
            """, (project_id,))
            
            components = cursor.fetchall()
            
            if not components:
                return {
                    "error": "No components found in project",
                    "status": "no_components"
                }
            
            # Build declarations and collect headers
            declarations, headers = self._build_component_declarations(components)
            
            return {
                "status": "success",
                "declarations": declarations,
                "headers": headers,
                "component_count": len(components)
            }
    
    def _build_component_declarations(self, components: List[sqlite3.Row]) -> tuple[str, Set[str]]:
        """Build C++ component declaration code DYNAMICALLY from database"""
        lines = [
            "// Component Declarations",
            ""
        ]
        
        headers_needed = set()
        
        for comp in components:
            component_name = comp['component_name']
            instance_name = comp['instance_name']
            cpp_class = comp['cpp_class_name']
            header_file = comp['header_file']
            
            # Collect header files
            if header_file:
                headers_needed.add(header_file)
            
            # Generate declaration
            if cpp_class:
                lines.append(f"{cpp_class} {instance_name};")
            else:
                lines.append(f"// {instance_name} ({component_name}) - No class needed (direct GPIO control)")
        
        lines.append("")
        return "\n".join(lines), headers_needed
    
    def generate_full_project_scaffold(self, project_id: int) -> Dict[str, Any]:
        """
        Generate complete PlatformIO project structure for ESP32 with all configuration files.
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get project details
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {
                    "error": f"Project with ID {project_id} not found",
                    "status": "project_not_found"
                }
            
            project_name = project_row['name'].replace(" ", "_")
            project_path = os.path.join(self.base_path, project_name)
            
            # Create directory structure
            directories = [
                project_path,
                os.path.join(project_path, "include"),
                os.path.join(project_path, "src"),
                os.path.join(project_path, "lib"),
            ]
            
            for directory in directories:
                os.makedirs(directory, exist_ok=True)
            
            # Generate files
            pin_config = self.generate_pin_config(project_id)
            component_decl = self.generate_component_declarations(project_id)
            platformio_ini = self._generate_platformio_ini(project_id)
            main_cpp_template = self._generate_main_cpp_template(project_id)
            
            # Write platformio.ini
            with open(os.path.join(project_path, "platformio.ini"), "w") as f:
                f.write(platformio_ini)
            
            # Write main.cpp template
            with open(os.path.join(project_path, "src", "main.cpp"), "w") as f:
                f.write(main_cpp_template)
            
            return {
                "status": "success",
                "project_path": project_path,
                "project_name": project_name,
                "pin_config": pin_config,
                "component_declarations": component_decl,
                "files_generated": [
                    "platformio.ini",
                    "include/pin_config.h",
                    "src/main.cpp"
                ]
            }
    
    def _generate_platformio_ini(self, project_id: int) -> str:
        """Generate platformio.ini configuration for ESP32"""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get required libraries from components
            cursor.execute("""
                SELECT DISTINCT c.library_name
                FROM project_components pc
                JOIN components c ON pc.component_id = c.id
                WHERE pc.project_id = ? 
                AND c.library_name IS NOT NULL
                AND c.is_controller = 0
            """, (project_id,))
            
            libraries = cursor.fetchall()
            
            lib_deps = "\n".join([f"    {lib['library_name']}" for lib in libraries]) if libraries else "    ; No additional libraries required"
            
            return f"""[env:esp32dev]
platform = espressif32
board = esp32dev
framework = arduino
upload_speed = 921600
monitor_speed = 115200

lib_deps = 
{lib_deps}
"""
    
    def _generate_main_cpp_template(self, project_id: int) -> str:
        """Generate main.cpp template for ESP32 with DYNAMIC headers and declarations"""
        component_decl = self.generate_component_declarations(project_id)
        
        # Build header includes dynamically
        header_includes = "\n".join([f"#include {header}" for header in sorted(component_decl.get('headers', []))])
        
        return f"""#include <Arduino.h>
#include "pin_config.h"

// Component library includes (auto-generated from database)
{header_includes if header_includes else "// No additional libraries needed"}

// Component declarations (auto-generated from database)
{component_decl['declarations']}

void setup() {{
    Serial.begin(115200);
    
    // TODO: Initialize components
    // Example:
    // servo.attach(PIN_MYSERVO_SIG);
    
    Serial.println("ESP32 Project initialized!");
}}

void loop() {{
    // TODO: Add main logic
    
    delay(1000);
}}
"""


# ==================== CLI USAGE ====================

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python pin_config_generator.py <project_id>")
        sys.exit(1)
    
    project_id = int(sys.argv[1])
    generator = PinConfigGenerator()
    
    print(f"Generating ESP32 project scaffold for project ID: {project_id}")
    print("="*50)
    
    result = generator.generate_full_project_scaffold(project_id)
    
    if result['status'] == 'success':
        print(f"✅ ESP32 project generated successfully!")
        print(f"📁 Location: {result['project_path']}")
        print(f"📄 Files created:")
        for file in result['files_generated']:
            print(f"   - {file}")
        print("\n📋 Pin Configuration Preview:")
        print(result['pin_config']['content'][:500])  # First 500 chars
    else:
        print(f"❌ Error: {result.get('error', 'Unknown error')}")
        print(f"Status: {result.get('status')}")