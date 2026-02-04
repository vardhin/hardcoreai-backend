"""
Project Manager Service
Handles complete project lifecycle and file generation
"""

import os
import json
from typing import Dict, List, Any, Optional
from database import get_db_connection
from pin_config_generator import PinConfigGenerator
from build_config_generator import BuildConfigGenerator
from code_generation_service import CodeGenerationService


class ProjectManager:
    """Manages complete PlatformIO project generation for ESP32"""
    
    def __init__(self, base_path: str = "./generated_projects"):
        self.base_path = base_path
        self.pin_generator = PinConfigGenerator(base_path)
        self.build_generator = BuildConfigGenerator(base_path)
        self.code_service = CodeGenerationService()
    
    def create_full_project(
        self,
        project_id: int,
        user_requirements: str,
        generate_code: bool = True
    ) -> Dict[str, Any]:
        """
        Create a complete PlatformIO project with all necessary files.
        
        Standard PlatformIO ESP32 project structure:
        project_name/
        ├── platformio.ini          # Build configuration
        ├── include/
        │   └── pin_config.h        # Auto-generated pin mappings
        ├── src/
        │   └── main.cpp            # Main application code
        ├── lib/
        │   └── README              # Private libraries folder
        ├── test/
        │   └── README              # Unit tests folder
        └── README.md               # Project documentation
        
        Args:
            project_id: The project ID
            user_requirements: What the user wants the code to do
            generate_code: Whether to generate AI code or just scaffold
        
        Returns:
            Result with all generated files
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {"status": "error", "error": "Project not found"}
            
            project_name = project_row['name'].replace(" ", "_")
        
        project_path = os.path.join(self.base_path, project_name)
        
        results = {
            "status": "success",
            "project_path": project_path,
            "project_name": project_name,
            "files": {}
        }
        
        try:
            # 1. Create directory structure
            self._create_directory_structure(project_path)
            results['files']['directories'] = "Created"
            
            # 2. Generate platformio.ini
            platformio_result = self.build_generator.generate_platformio_ini(project_id)
            results['files']['platformio.ini'] = platformio_result
            
            # 3. Generate pin_config.h
            pin_config_result = self.pin_generator.generate_pin_config(project_id)
            results['files']['pin_config.h'] = pin_config_result
            
            # 4. Generate README.md
            readme_result = self.build_generator.generate_readme(project_id)
            results['files']['README.md'] = readme_result
            
            # 5. Generate main.cpp
            if generate_code:
                code_result = self.code_service.generate_code(project_id, user_requirements)
                if code_result['status'] == 'success':
                    main_cpp_path = os.path.join(project_path, "src", "main.cpp")
                    with open(main_cpp_path, 'w') as f:
                        f.write(code_result['code'])
                    results['files']['main.cpp'] = {
                        "status": "success",
                        "file_path": main_cpp_path
                    }
                else:
                    results['files']['main.cpp'] = code_result
            else:
                # Create template main.cpp
                template_result = self._create_template_main(project_id, project_path)
                results['files']['main.cpp'] = template_result
            
            # 6. Create lib and test READMEs
            self._create_lib_readme(project_path)
            self._create_test_readme(project_path)
            
            return results
            
        except Exception as e:
            return {
                "status": "error",
                "error": str(e),
                "project_path": project_path
            }
    
    def _create_directory_structure(self, project_path: str):
        """Create the standard PlatformIO directory structure"""
        directories = [
            project_path,
            os.path.join(project_path, "include"),
            os.path.join(project_path, "src"),
            os.path.join(project_path, "lib"),
            os.path.join(project_path, "test"),
        ]
        
        for directory in directories:
            os.makedirs(directory, exist_ok=True)
    
    def _create_template_main(self, project_id: int, project_path: str) -> Dict[str, Any]:
        """Create a template main.cpp without AI generation"""
        
        # Get component info for template
        decl_result = self.pin_generator.generate_component_declarations(project_id)
        
        headers = sorted(decl_result.get('headers', set()))
        header_includes = "\n".join([f"#include {h}" for h in headers]) if headers else "// No additional libraries"
        declarations = decl_result.get('declarations', '// No components declared')
        
        template = f'''#include <Arduino.h>
#include "pin_config.h"

// Library includes
{header_includes}

// Component declarations
{declarations}

void setup() {{
    Serial.begin(115200);
    delay(1000);
    
    Serial.println("ESP32 Project Started!");
    Serial.println("========================");
    
    // TODO: Initialize your components here
    // Example for servo:
    // myServo.attach(PIN_MYSERVO_SIG);
    
    // Example for digital output:
    // pinMode(PIN_LED_IO, OUTPUT);
    
    Serial.println("Setup complete!");
}}

void loop() {{
    // TODO: Add your main logic here
    
    delay(100);
}}
'''
        
        main_cpp_path = os.path.join(project_path, "src", "main.cpp")
        with open(main_cpp_path, 'w') as f:
            f.write(template)
        
        return {
            "status": "success",
            "file_path": main_cpp_path,
            "template": True
        }
    
    def _create_lib_readme(self, project_path: str):
        """Create the lib folder README"""
        content = '''
This directory is intended for project specific (private) libraries.
PlatformIO will compile them to static libraries and link into executable file.

https://docs.platformio.org/page/librarymanager/ldf.html
'''
        readme_path = os.path.join(project_path, "lib", "README")
        with open(readme_path, 'w') as f:
            f.write(content)
    
    def _create_test_readme(self, project_path: str):
        """Create the test folder README"""
        content = '''
This directory is intended for PlatformIO Test Runner and project tests.

Unit Testing is a software testing method by which individual units of
source code are tested to determine whether they are fit for use.

https://docs.platformio.org/page/advanced/unit-testing/index.html
'''
        readme_path = os.path.join(project_path, "test", "README")
        with open(readme_path, 'w') as f:
            f.write(content)
    
    def update_main_cpp(
        self, 
        project_id: int, 
        new_code: str
    ) -> Dict[str, Any]:
        """
        Update only the main.cpp file (for manual edits).
        
        Args:
            project_id: The project ID
            new_code: The new code content
        
        Returns:
            Update result
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {"status": "error", "error": "Project not found"}
            
            project_name = project_row['name'].replace(" ", "_")
        
        main_cpp_path = os.path.join(self.base_path, project_name, "src", "main.cpp")
        
        try:
            with open(main_cpp_path, 'w') as f:
                f.write(new_code)
            
            return {
                "status": "success",
                "file_path": main_cpp_path,
                "message": "main.cpp updated successfully"
            }
        except Exception as e:
            return {
                "status": "error",
                "error": str(e)
            }
    
    def regenerate_configs(self, project_id: int) -> Dict[str, Any]:
        """
        Regenerate only the configuration files (after connection changes).
        Does not touch main.cpp.
        
        Args:
            project_id: The project ID
        
        Returns:
            Regeneration result
        """
        results = {
            "status": "success",
            "regenerated": []
        }
        
        try:
            # Regenerate platformio.ini
            platformio_result = self.build_generator.generate_platformio_ini(project_id)
            if platformio_result.get('status') == 'success':
                results['regenerated'].append('platformio.ini')
            
            # Regenerate pin_config.h
            pin_config_result = self.pin_generator.generate_pin_config(project_id)
            if pin_config_result.get('status') == 'success':
                results['regenerated'].append('pin_config.h')
            
            # Regenerate README.md
            readme_result = self.build_generator.generate_readme(project_id)
            if readme_result.get('status') == 'success':
                results['regenerated'].append('README.md')
            
            return results
            
        except Exception as e:
            return {
                "status": "error",
                "error": str(e)
            }
    
    def get_project_status(self, project_id: int) -> Dict[str, Any]:
        """
        Get the current status of a project's generated files.
        
        Args:
            project_id: The project ID
        
        Returns:
            Status of all project files
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {"status": "error", "error": "Project not found"}
            
            project_name = project_row['name'].replace(" ", "_")
        
        project_path = os.path.join(self.base_path, project_name)
        
        files_to_check = {
            "platformio.ini": os.path.join(project_path, "platformio.ini"),
            "pin_config.h": os.path.join(project_path, "include", "pin_config.h"),
            "main.cpp": os.path.join(project_path, "src", "main.cpp"),
            "README.md": os.path.join(project_path, "README.md"),
        }
        
        file_status = {}
        for name, path in files_to_check.items():
            if os.path.exists(path):
                stat = os.stat(path)
                file_status[name] = {
                    "exists": True,
                    "size": stat.st_size,
                    "modified": stat.st_mtime
                }
            else:
                file_status[name] = {"exists": False}
        
        return {
            "status": "success",
            "project_path": project_path,
            "project_name": project_name,
            "files": file_status,
            "ready_to_build": all(f.get('exists', False) for f in file_status.values())
        }


# ==================== CLI USAGE ====================

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python project_manager.py <project_id> [requirements]")
        sys.exit(1)
    
    project_id = int(sys.argv[1])
    requirements = sys.argv[2] if len(sys.argv) > 2 else "Create a basic test program"
    
    manager = ProjectManager()
    
    print("="*60)
    print(f"🚀 PROJECT MANAGER - Creating Project {project_id}")
    print("="*60)
    
    result = manager.create_full_project(project_id, requirements)
    
    if result['status'] == 'success':
        print(f"\n✅ Project created successfully!")
        print(f"📁 Location: {result['project_path']}")
        print("\n📄 Files generated:")
        for name, status in result['files'].items():
            if isinstance(status, dict):
                print(f"   - {name}: {status.get('status', 'done')}")
            else:
                print(f"   - {name}: {status}")
    else:
        print(f"\n❌ Error: {result.get('error')}")
