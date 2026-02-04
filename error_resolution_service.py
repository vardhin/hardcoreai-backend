"""
Error Resolution Service - Phase 3
Handles compilation errors and AI-assisted debugging
"""

import json
import re
from typing import Dict, List, Any, Optional
from database import get_db_connection
from gemini_api import GeminiAPI


class ErrorResolutionService:
    """Handles error resolution for ESP32 projects"""
    
    def __init__(self):
        self.gemini = GeminiAPI()
    
    def get_project_files(self, project_id: int, base_path: str = "./generated_projects") -> Dict[str, Any]:
        """
        Get all relevant project files for error context.
        
        Args:
            project_id: The project ID
            base_path: Base path for generated projects
        
        Returns:
            Dictionary with file contents
        """
        import os
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {"error": "Project not found"}
            
            project_name = project_row['name'].replace(" ", "_")
        
        project_path = os.path.join(base_path, project_name)
        
        if not os.path.exists(project_path):
            return {"error": f"Project directory not found: {project_path}"}
        
        files = {}
        
        # Key files to read
        file_paths = [
            ("platformio.ini", os.path.join(project_path, "platformio.ini")),
            ("pin_config.h", os.path.join(project_path, "include", "pin_config.h")),
            ("main.cpp", os.path.join(project_path, "src", "main.cpp")),
        ]
        
        for name, path in file_paths:
            if os.path.exists(path):
                try:
                    with open(path, 'r') as f:
                        files[name] = f.read()
                except Exception as e:
                    files[name] = f"[Error reading file: {e}]"
            else:
                files[name] = None
        
        return {
            "status": "success",
            "project_path": project_path,
            "project_name": project_name,
            "files": files
        }
    
    def get_error_resolution_prompt(
        self, 
        files: Dict[str, str],
        error_message: str
    ) -> str:
        """Generate the system prompt for error resolution AI"""
        
        file_contents = []
        for name, content in files.items():
            if content:
                file_contents.append(f"=== {name} ===\n{content}")
        
        return f"""You are an expert ESP32 debugger helping fix compilation/runtime errors.

PROJECT FILES:
{chr(10).join(file_contents)}

ERROR MESSAGE:
{error_message}

RULES:
1. Identify the root cause of the error
2. Provide the COMPLETE fixed code for any files that need changes
3. Explain what was wrong and how you fixed it
4. If multiple files need changes, provide all of them
5. Maintain compatibility with pin_config.h macro format: PIN_<INSTANCE>_<PIN>
6. Don't change the overall structure unless necessary

RESPONSE FORMAT:
{{
    "diagnosis": "Brief explanation of what went wrong",
    "root_cause": "The specific cause of the error",
    "fixes": [
        {{
            "file": "filename.ext",
            "description": "What was changed",
            "content": "COMPLETE new file content"
        }}
    ],
    "additional_notes": ["Any other suggestions or warnings"]
}}

Respond with ONLY the JSON, no additional text."""
    
    def resolve_error(
        self, 
        project_id: int,
        error_message: str,
        base_path: str = "./generated_projects"
    ) -> Dict[str, Any]:
        """
        Use AI to resolve compilation/runtime errors.
        
        Args:
            project_id: The project ID
            error_message: The error message from compilation or runtime
            base_path: Base path for generated projects
        
        Returns:
            AI's diagnosis and fixes
        """
        # Get project files
        project_files = self.get_project_files(project_id, base_path)
        
        if 'error' in project_files and project_files.get('status') != 'success':
            return {"status": "error", "error": project_files['error']}
        
        files = project_files['files']
        
        # Filter out None files
        valid_files = {k: v for k, v in files.items() if v is not None}
        
        if not valid_files:
            return {
                "status": "error",
                "error": "No project files found to analyze"
            }
        
        # Build prompt
        prompt = self.get_error_resolution_prompt(valid_files, error_message)
        
        try:
            response = self.gemini.generate_content(
                prompt=prompt,
                temperature=0.1  # Very low temperature for precise fixes
            )
            
            # Parse the response
            parsed = self._parse_resolution_response(response)
            
            if parsed['status'] == 'success':
                parsed['project_path'] = project_files['project_path']
                parsed['project_name'] = project_files['project_name']
            
            return parsed
            
        except Exception as e:
            return {
                "status": "error",
                "error": f"Error resolution failed: {str(e)}"
            }
    
    def _parse_resolution_response(self, response: str) -> Dict[str, Any]:
        """Parse the AI's error resolution response"""
        try:
            # Try to find JSON in the response
            json_match = re.search(r'\{[\s\S]*\}', response)
            
            if json_match:
                json_str = json_match.group()
                data = json.loads(json_str)
                
                return {
                    "status": "success",
                    "diagnosis": data.get('diagnosis', ''),
                    "root_cause": data.get('root_cause', ''),
                    "fixes": data.get('fixes', []),
                    "additional_notes": data.get('additional_notes', []),
                    "raw_response": response
                }
            else:
                return {
                    "status": "parse_error",
                    "error": "No JSON found in response",
                    "raw_response": response
                }
                
        except json.JSONDecodeError as e:
            return {
                "status": "parse_error",
                "error": f"JSON parsing failed: {str(e)}",
                "raw_response": response
            }
    
    def apply_fixes(
        self, 
        project_id: int,
        fixes: List[Dict[str, Any]],
        base_path: str = "./generated_projects"
    ) -> Dict[str, Any]:
        """
        Apply the AI-suggested fixes to project files.
        
        Args:
            project_id: The project ID
            fixes: List of fixes from resolve_error
            base_path: Base path for generated projects
        
        Returns:
            Result of applying fixes
        """
        import os
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM projects WHERE id = ?", (project_id,))
            project_row = cursor.fetchone()
            
            if not project_row:
                return {"status": "error", "error": "Project not found"}
            
            project_name = project_row['name'].replace(" ", "_")
        
        project_path = os.path.join(base_path, project_name)
        
        applied = []
        errors = []
        
        # Map of filenames to paths
        file_map = {
            "platformio.ini": os.path.join(project_path, "platformio.ini"),
            "pin_config.h": os.path.join(project_path, "include", "pin_config.h"),
            "main.cpp": os.path.join(project_path, "src", "main.cpp"),
        }
        
        for fix in fixes:
            filename = fix.get('file', '')
            content = fix.get('content', '')
            
            if filename in file_map:
                file_path = file_map[filename]
                
                try:
                    # Ensure directory exists
                    os.makedirs(os.path.dirname(file_path), exist_ok=True)
                    
                    with open(file_path, 'w') as f:
                        f.write(content)
                    
                    applied.append({
                        "file": filename,
                        "path": file_path,
                        "description": fix.get('description', 'Updated')
                    })
                except Exception as e:
                    errors.append({
                        "file": filename,
                        "error": str(e)
                    })
            else:
                errors.append({
                    "file": filename,
                    "error": "Unknown file"
                })
        
        return {
            "status": "success" if not errors else "partial_success",
            "applied": applied,
            "errors": errors,
            "total_applied": len(applied)
        }
    
    def get_common_error_patterns(self) -> List[Dict[str, str]]:
        """
        Get common ESP32/PlatformIO error patterns and quick fixes.
        Useful for pre-filtering before AI resolution.
        """
        return [
            {
                "pattern": "fatal error: .*.h: No such file or directory",
                "category": "missing_header",
                "quick_fix": "Add the required library to lib_deps in platformio.ini"
            },
            {
                "pattern": "undefined reference to",
                "category": "linking_error",
                "quick_fix": "Check if the library is properly installed and function exists"
            },
            {
                "pattern": "'\\w+' was not declared in this scope",
                "category": "undeclared_variable",
                "quick_fix": "Declare the variable or include the correct header"
            },
            {
                "pattern": "PIN_\\w+ was not declared",
                "category": "missing_pin_define",
                "quick_fix": "Check pin_config.h and ensure connections are defined"
            },
            {
                "pattern": "error: 'class \\w+' has no member named",
                "category": "wrong_method",
                "quick_fix": "Check the library documentation for correct method name"
            },
            {
                "pattern": "guru meditation error|watchdog|panic",
                "category": "runtime_crash",
                "quick_fix": "Check for infinite loops, memory issues, or invalid pin access"
            },
            {
                "pattern": "Serial port .* not found",
                "category": "upload_error",
                "quick_fix": "Check USB connection and driver installation"
            }
        ]
    
    def categorize_error(self, error_message: str) -> Dict[str, Any]:
        """
        Categorize an error message for faster resolution.
        
        Args:
            error_message: The error message
        
        Returns:
            Error category and quick fix suggestion
        """
        patterns = self.get_common_error_patterns()
        
        for pattern_info in patterns:
            if re.search(pattern_info['pattern'], error_message, re.IGNORECASE):
                return {
                    "matched": True,
                    "category": pattern_info['category'],
                    "quick_fix": pattern_info['quick_fix'],
                    "pattern": pattern_info['pattern']
                }
        
        return {
            "matched": False,
            "category": "unknown",
            "quick_fix": "Use AI-assisted error resolution"
        }


# ==================== CLI USAGE ====================

if __name__ == "__main__":
    import sys
    
    service = ErrorResolutionService()
    
    print("="*60)
    print("🔧 ERROR RESOLUTION SERVICE TEST")
    print("="*60)
    
    # Test error categorization
    print("\n📋 Testing Error Categorization:")
    
    test_errors = [
        "fatal error: DHT.h: No such file or directory",
        "'myServo' was not declared in this scope",
        "PIN_LED_SIG was not declared in this scope",
        "error: 'class Servo' has no member named 'attach2'",
        "Guru Meditation Error: Core 1 panic'ed"
    ]
    
    for error in test_errors:
        result = service.categorize_error(error)
        print(f"\n  Error: {error[:50]}...")
        print(f"  Category: {result['category']}")
        print(f"  Quick Fix: {result['quick_fix']}")
    
    # Test with project if provided
    if len(sys.argv) >= 3:
        project_id = int(sys.argv[1])
        error_msg = sys.argv[2]
        
        print(f"\n\n🔍 Resolving Error for Project {project_id}:")
        print(f"   Error: {error_msg[:100]}...")
        
        result = service.resolve_error(project_id, error_msg)
        
        if result['status'] == 'success':
            print(f"\n✅ Diagnosis: {result['diagnosis']}")
            print(f"   Root Cause: {result['root_cause']}")
            print(f"   Fixes: {len(result['fixes'])} files to update")
            
            for fix in result['fixes']:
                print(f"     - {fix['file']}: {fix['description']}")
        else:
            print(f"\n❌ Error: {result.get('error')}")
