import os
from typing import Dict, List, Any, Optional
from database import get_db_connection

class BuildConfigGenerator:
    """Handles generation of build configuration files (platformio.ini, etc.) for ESP32"""
    
    def __init__(self, base_path: str = "./generated_projects"):
        self.base_path = base_path
    
    def generate_platformio_ini(self, project_id: int) -> Dict[str, Any]:
        """
        Generate platformio.ini from project components for ESP32.
        Automatically detects required libraries.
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
            
            # Fetch required libraries from components
            cursor.execute("""
                SELECT DISTINCT c.library_name, c.name as component_name
                FROM project_components pc
                JOIN components c ON pc.component_id = c.id
                WHERE pc.project_id = ? 
                AND c.library_name IS NOT NULL
                AND c.is_controller = 0
                ORDER BY c.name
            """, (project_id,))
            
            libraries = cursor.fetchall()
            
            # Build platformio.ini content for ESP32
            ini_content = self._build_platformio_ini_content(libraries)
            
            # Write to file
            project_path = os.path.join(self.base_path, project_name)
            os.makedirs(project_path, exist_ok=True)
            
            ini_file_path = os.path.join(project_path, "platformio.ini")
            with open(ini_file_path, "w") as f:
                f.write(ini_content)
            
            return {
                "status": "success",
                "file_path": ini_file_path,
                "content": ini_content,
                "board": "esp32dev",
                "platform": "espressif32",
                "libraries_count": len(libraries),
                "libraries": [lib['library_name'] for lib in libraries]
            }
    
    def _build_platformio_ini_content(self, libraries: List[Dict[str, Any]]) -> str:
        """Build the complete platformio.ini file content for ESP32"""
        lines = [
            "; PlatformIO Project Configuration File",
            "; Auto-generated from Hardware Project Database",
            "; Please do not modify manually",
            "",
            "[env:esp32dev]",
            "platform = espressif32",
            "board = esp32dev",
            "framework = arduino",
            "upload_speed = 921600",
            "monitor_speed = 115200",
            "",
            "; Build options",
            "build_flags = ",
            "    -DCORE_DEBUG_LEVEL=0",
            "    -DBOARD_HAS_PSRAM",
        ]
        
        # Add library dependencies
        if libraries:
            lines.extend([
                "",
                "; Library dependencies",
                "lib_deps = "
            ])
            
            for lib in libraries:
                lines.append(f"    {lib['library_name']}")
        
        # Add common libraries
        lines.extend([
            "",
            "; Common utility libraries",
            "lib_extra_dirs = ",
            "    lib",
        ])
        
        return "\n".join(lines) + "\n"
    
    def generate_library_manifest(self, project_id: int) -> Dict[str, Any]:
        """
        Generate a library manifest with version information and documentation links.
        Useful for tracking dependencies.
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT 
                    c.name as component_name,
                    c.library_name,
                    c.description,
                    COUNT(pc.id) as usage_count
                FROM project_components pc
                JOIN components c ON pc.component_id = c.id
                WHERE pc.project_id = ? 
                AND c.library_name IS NOT NULL
                AND c.is_controller = 0
                GROUP BY c.id
                ORDER BY c.name
            """, (project_id,))
            
            libraries = cursor.fetchall()
            
            # Get project name
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            project_name = project_row['name'] if project_row else f"project_{project_id}"
            
            manifest = {
                "project_name": project_name,
                "project_id": project_id,
                "libraries": []
            }
            
            for lib in libraries:
                manifest["libraries"].append({
                    "component": lib['component_name'],
                    "library": lib['library_name'],
                    "description": lib['description'],
                    "instances_used": lib['usage_count']
                })
            
            return {
                "status": "success",
                "manifest": manifest
            }
    
    def generate_readme(self, project_id: int) -> Dict[str, Any]:
        """
        Generate a README.md file for the project with setup instructions.
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            
            # Get project details
            cursor.execute("SELECT name, created_at FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {
                    "error": f"Project with ID {project_id} not found",
                    "status": "project_not_found"
                }
            
            project_name = project_row['name']
            project_name_safe = project_name.replace(" ", "_")
            
            # Get components
            cursor.execute("""
                SELECT 
                    pc.instance_name,
                    c.name as component_name,
                    c.description
                FROM project_components pc
                JOIN components c ON pc.component_id = c.id
                WHERE pc.project_id = ?
                ORDER BY c.is_controller DESC, pc.instance_name
            """, (project_id,))
            
            components = cursor.fetchall()
            
            # Get connections
            cursor.execute("""
                SELECT 
                    from_comp.instance_name as from_instance,
                    conn.from_pin_label as from_pin,
                    to_comp.instance_name as to_instance,
                    conn.to_pin_label as to_pin
                FROM project_connections conn
                JOIN project_components from_comp ON conn.from_instance_id = from_comp.id
                JOIN project_components to_comp ON conn.to_instance_id = to_comp.id
                WHERE conn.project_id = ?
                ORDER BY from_comp.instance_name, conn.from_pin_label
            """, (project_id,))
            
            connections = cursor.fetchall()
            
            # Build README content
            readme_content = self._build_readme_content(
                project_name, 
                project_row['created_at'],
                components, 
                connections
            )
            
            # Write to file
            project_path = os.path.join(self.base_path, project_name_safe)
            os.makedirs(project_path, exist_ok=True)
            
            readme_file_path = os.path.join(project_path, "README.md")
            with open(readme_file_path, "w") as f:
                f.write(readme_content)
            
            return {
                "status": "success",
                "file_path": readme_file_path,
                "content": readme_content
            }
    
    def _build_readme_content(self, project_name: str, created_at: str,
                             components: List[Dict[str, Any]], 
                             connections: List[Dict[str, Any]]) -> str:
        """Build the README.md content for ESP32 projects"""
        lines = [
            f"# {project_name}",
            "",
            f"*Auto-generated ESP32 Project from Hardware Configuration Database*",
            f"*Created: {created_at}*",
            "",
            "## Project Overview",
            "",
            "This is an ESP32 embedded systems project generated from a hardware configuration database.",
            "",
            "## Hardware Components",
            ""
        ]
        
        # List components
        for comp in components:
            desc = comp['description'] or "No description"
            lines.append(f"- **{comp['instance_name']}** ({comp['component_name']}): {desc}")
        
        lines.extend([
            "",
            "## Wiring Diagram",
            "",
            "| From | Pin | To | Pin |",
            "|------|-----|----|----|"
        ])
        
        # List connections
        for conn in connections:
            lines.append(
                f"| {conn['from_instance']} | {conn['from_pin']} | "
                f"{conn['to_instance']} | {conn['to_pin']} |"
            )
        
        lines.extend([
            "",
            "## Setup Instructions",
            "",
            "### Prerequisites",
            "",
            "1. Install [PlatformIO](https://platformio.org/)",
            "2. Install [VS Code](https://code.visualstudio.com/) with PlatformIO extension",
            "3. ESP32 development board (ESP32 DevKit V1 or compatible)",
            "",
            "### Building the Project",
            "",
            "```bash",
            "# Navigate to project directory",
            f"cd {project_name.replace(' ', '_')}",
            "",
            "# Build the project",
            "pio run",
            "",
            "# Upload to ESP32",
            "pio run --target upload",
            "",
            "# Monitor serial output",
            "pio device monitor",
            "```",
            "",
            "## Configuration Files",
            "",
            "- `platformio.ini` - ESP32 build configuration and library dependencies",
            "- `include/pin_config.h` - Auto-generated pin mappings (DO NOT EDIT)",
            "- `src/main.cpp` - Main application code",
            "",
            "## Notes",
            "",
            "⚠️ **Important**: The `pin_config.h` file is auto-generated. Do not modify it manually.",
            "Any changes should be made through the hardware configuration database.",
            "",
            "📌 **Board**: ESP32 DevKit V1 (espressif32 platform)",
            ""
        ])
        
        return "\n".join(lines)


# ==================== CLI USAGE ====================

if __name__ == "__main__":
    import sys
    from database import init_db
    
    if len(sys.argv) < 2:
        print("Usage: python build_config_generator.py <project_id>")
        sys.exit(1)
    
    project_id = int(sys.argv[1])
    generator = BuildConfigGenerator()
    
    print(f"Generating ESP32 build configuration for project ID: {project_id}")
    print("="*50)
    
    # Generate platformio.ini
    print("\n📄 Generating platformio.ini for ESP32...")
    platformio_result = generator.generate_platformio_ini(project_id)
    
    if platformio_result['status'] == 'success':
        print(f"✅ Generated: {platformio_result['file_path']}")
        print(f"   Board: {platformio_result['board']}")
        print(f"   Platform: {platformio_result['platform']}")
        print(f"   Libraries: {platformio_result['libraries_count']}")
        for lib in platformio_result['libraries']:
            print(f"      - {lib}")
    else:
        print(f"❌ Error: {platformio_result.get('error')}")
    
    # Generate README
    print("\n📄 Generating README.md...")
    readme_result = generator.generate_readme(project_id)
    
    if readme_result['status'] == 'success':
        print(f"✅ Generated: {readme_result['file_path']}")
    else:
        print(f"❌ Error: {readme_result.get('error')}")
    
    # Generate library manifest
    print("\n📄 Generating library manifest...")
    manifest_result = generator.generate_library_manifest(project_id)
    
    if manifest_result['status'] == 'success':
        print(f"✅ Library manifest:")
        import json
        print(json.dumps(manifest_result['manifest'], indent=2))